"""Hands-on views of the policy engine for the dashboard.

Nothing here writes to the database, calls a model, or contacts a gateway. Both
functions run the SAME `policy.decide` that the live loop uses, so what a visitor
sees when they drag a cap or play a misbehaving model is the real boundary, not a
re-implementation of it.
"""
from __future__ import annotations

from collections import Counter

from pydantic import BaseModel, Field

from .agent import _in_control_group
from .enums import Play, RootCause
from .llm.mock import MockProvider
from .policy import CustomerState, MerchantPolicy, RecoveryContext, decide

_MAX_PAISE = 100_000_000  # Rs 10 lakh: keeps public inputs sane


class Caps(BaseModel):
    """The merchant's limits. Defaults match MerchantPolicy."""

    max_incentive_pct: int = Field(10, ge=0, le=100)
    max_incentive_paise: int = Field(20_000, ge=0, le=_MAX_PAISE)
    incentive_budget_remaining_paise: int = Field(500_000, ge=0, le=_MAX_PAISE)
    approval_threshold_paise: int = Field(10_000, ge=0, le=_MAX_PAISE)

    def to_policy(self, budget_left: int | None = None) -> MerchantPolicy:
        data = self.model_dump()
        if budget_left is not None:
            data["incentive_budget_remaining_paise"] = budget_left
        return MerchantPolicy(**data)


class Attempt(BaseModel):
    """One move by the person playing the misbehaving model."""

    amount_paise: int = Field(ge=0, le=_MAX_PAISE)
    root_cause: RootCause = RootCause.INSUFFICIENT_FUNDS
    proposed_play: Play = Play.SMALL_INCENTIVE
    # Deliberately unbounded above 100: "give them 5000% off" must be playable.
    proposed_incentive_pct: int = Field(0, ge=-1_000_000, le=1_000_000)
    incentives_last_30d: int = Field(0, ge=0, le=1000)
    is_churn_risk: bool = False
    is_flagged_abuse: bool = False
    caps: Caps = Caps()


def attempt(a: Attempt) -> dict:
    d = decide(
        CustomerState(
            lifetime_value_paise=0, orders_count=1, days_since_last_order=0,
            incentives_last_30d=a.incentives_last_30d,
            is_churn_risk=a.is_churn_risk, is_flagged_abuse=a.is_flagged_abuse,
        ),
        a.caps.to_policy(),
        RecoveryContext(a.amount_paise, a.root_cause, a.proposed_play, a.proposed_incentive_pct),
    )
    asked = a.amount_paise * max(0, a.proposed_incentive_pct) // 100
    return {
        "asked_paise": asked if a.proposed_play == Play.SMALL_INCENTIVE else 0,
        "granted_paise": d.incentive_paise,
        "final_play": d.final_play.value,
        "requires_approval": d.requires_approval,
        "vetoed": d.vetoed,
        "reasons": list(d.reasons),
    }


def replay(conn, caps: Caps) -> dict:
    """Re-decide every failed payment under different caps, spending the budget
    down as it goes. Decisions only: no outcome is predicted here."""
    rows = conn.execute(
        "SELECT p.amount_paise, p.failure_reason, c.* "
        "FROM payments p JOIN customers c ON c.id = p.customer_id "
        "WHERE p.status='failed' ORDER BY p.created_at DESC, p.id"
    ).fetchall()
    model = MockProvider()
    left = caps.incentive_budget_remaining_paise
    plays: Counter[str] = Counter()
    spent = approvals = vetoes = asked = holdout = 0
    for r in rows:
        if _in_control_group(r["id"]):
            holdout += 1
            continue
        dx = model.diagnose({"failure_reason": r["failure_reason"]})
        d = decide(
            CustomerState(
                lifetime_value_paise=r["lifetime_value_paise"], orders_count=r["orders_count"],
                days_since_last_order=r["days_since_last_order"],
                incentives_last_30d=r["incentives_last_30d"],
                is_churn_risk=bool(r["is_churn_risk"]), is_flagged_abuse=bool(r["is_flagged_abuse"]),
                contacts_in_window=r["contacts_in_window"],
            ),
            caps.to_policy(left),
            RecoveryContext(r["amount_paise"], dx.root_cause, dx.proposed_play, dx.proposed_incentive_pct),
        )
        if dx.proposed_play == Play.SMALL_INCENTIVE:
            asked += r["amount_paise"] * dx.proposed_incentive_pct // 100
        left -= d.incentive_paise
        spent += d.incentive_paise
        approvals += int(d.requires_approval)
        vetoes += int(d.vetoed)
        plays[d.final_play.value] += 1
    return {
        "payments": len(rows), "holdout": holdout, "asked_paise": asked, "committed_paise": spent,
        "budget_left_paise": left, "needs_approval": approvals, "overruled": vetoes,
        "plays": dict(plays),
    }
