"""The hands-on endpoints, and what happens when the cloud database disappears."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest

import salvage.db as db
from salvage.config import settings


def test_absurd_model_request_is_clamped(client):
    r = client.post("/sandbox/attempt", json={"amount_paise": 500_000, "proposed_incentive_pct": 5000}).json()
    assert r["asked_paise"] == 25_000_000
    assert r["granted_paise"] == 20_000
    assert r["requires_approval"] is True


def test_default_replay_matches_the_live_loop(client):
    live = client.post("/demo/run-batch?limit=1000").json()["metrics"]
    dry = client.post("/sandbox/replay", json={}).json()
    assert dry["committed_paise"] == live["treated"]["incentive_cost_paise"]
    assert dry["holdout"] == live["control"]["n"]


def test_attempt_honours_custom_caps_and_abuse_flag(client):
    base = {"amount_paise": 500_000, "proposed_incentive_pct": 90}
    assert client.post("/sandbox/attempt", json=base | {"caps": {"max_incentive_paise": 0}}).json()["granted_paise"] == 0
    abused = client.post("/sandbox/attempt", json=base | {"is_flagged_abuse": True}).json()
    assert abused["granted_paise"] == 0 and abused["final_play"] == "do_nothing"


def test_attempt_rejects_values_outside_the_vocabulary(client):
    bad = {"amount_paise": 1000, "proposed_play": "wire_money_to_me"}
    assert client.post("/sandbox/attempt", json=bad).status_code == 422


@pytest.mark.parametrize("budget", [0, 5_000, 500_000])
def test_replay_never_exceeds_the_budget_and_writes_nothing(client, budget):
    r = client.post("/sandbox/replay", json={"incentive_budget_remaining_paise": budget}).json()
    assert r["committed_paise"] <= budget
    assert r["budget_left_paise"] == budget - r["committed_paise"] >= 0
    assert sum(r["plays"].values()) + r["holdout"] == r["payments"] > 0
    assert client.get("/recoveries").json()["recoveries"] == []


@pytest.fixture()
def dead_postgres(client, tmp_path, monkeypatch):
    """A configured Postgres that refuses every connection."""
    def refuse():
        raise ConnectionError("database is paused")

    object.__setattr__(settings, "db_path", str(tmp_path / "fallback.db"))
    monkeypatch.setattr(db, "IS_PG", True)
    monkeypatch.setattr(db, "_demo_fallback", False)
    monkeypatch.setattr(db, "_connect_pg", refuse)
    return client


def test_demo_survives_a_dead_database_and_says_so(dead_postgres):
    # The dashboard fires these together on first load.
    paths = ["/metrics", "/recoveries", "/audit/verify"] * 2
    with ThreadPoolExecutor(6) as pool:
        got = list(pool.map(dead_postgres.get, paths))
    assert [r.status_code for r in got] == [200] * 6
    assert got[0].json()["value_at_risk_paise"] > 0
    assert got[2].json()["intact"] is True
    assert dead_postgres.get("/health").json()["mode"]["db"] == "sqlite_demo"
    ids = [r["id"] for r in got[1].json()["recoveries"]]
    assert len(ids) == len(set(ids)) > 50


def test_health_checks_the_database_before_naming_it(dead_postgres):
    """Regression: a fresh server said "postgres" until its first real query failed."""
    assert dead_postgres.get("/health").json()["mode"]["db"] == "sqlite_demo"


def test_real_money_mode_fails_closed(dead_postgres):
    prev = settings.razorpay_key_id, settings.razorpay_key_secret
    object.__setattr__(settings, "razorpay_key_id", "rzp_test_placeholder")
    object.__setattr__(settings, "razorpay_key_secret", "placeholder")
    try:
        assert dead_postgres.get("/metrics").status_code == 500
        assert db.engine() == "postgres"
    finally:
        object.__setattr__(settings, "razorpay_key_id", prev[0])
        object.__setattr__(settings, "razorpay_key_secret", prev[1])


def test_live_loop_spends_the_campaign_budget_only_once(client):
    """Regression: every payment used to see the full budget, so a long enough
    batch could commit more than the merchant's campaign total."""
    from salvage.agent import process_failed_payment
    from salvage.db import connect
    from salvage.llm.mock import MockProvider
    from salvage.llm.router import Router
    from salvage.policy import MerchantPolicy

    budget = 15_000
    conn = connect(settings.db_path)
    try:
        for p in conn.execute("SELECT * FROM payments WHERE status='failed'").fetchall():
            process_failed_payment(conn, f"evt_{p['id']}", p, Router([MockProvider()]),
                                   MerchantPolicy(incentive_budget_remaining_paise=budget))
        spent = conn.execute(
            "SELECT SUM(incentive_paise) AS c FROM recoveries "
            "WHERE status IN ('executing','executed','awaiting_approval')"
        ).fetchone()["c"]
    finally:
        conn.close()
    assert 0 < spent <= budget
