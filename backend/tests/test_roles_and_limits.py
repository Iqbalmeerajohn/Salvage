"""Who may release money, and how fast anyone may ask."""
from __future__ import annotations

import time

import pytest

import salvage.app as appmod
from salvage import auth
from salvage.auth import Role
from salvage.config import settings
from salvage.ratelimit import TokenBucket

RID = "evt_pay_hero_recover"  # Rs 170 incentive, awaiting approval


def _as(client, role):
    token = client.post("/demo/login", json={"role": role}).json()["token"]
    return {"Authorization": f"Bearer {token}"}


def _approve(client, headers=None):
    return client.post(f"/recoveries/{RID}/approve", headers=headers or {})


def test_each_role_gets_exactly_its_authority(client):
    client.post("/demo/run-batch?limit=1000")
    assert _approve(client).status_code == 403
    assert _approve(client, _as(client, "viewer")).status_code == 403
    assert _approve(client, _as(client, "operator")).status_code == 403
    assert client.get(f"/recoveries/{RID}").json()["status"] == "awaiting_approval"
    assert _approve(client, _as(client, "owner")).status_code == 200
    row = [a for a in client.get(f"/recoveries/{RID}").json()["audit"] if a["stage"] == "APPROVED"]
    assert '"approved_by":"owner"' in row[0]["detail_json"]


def test_operator_can_approve_within_the_limit():
    auth.check_can_approve(Role.OPERATOR, auth.OPERATOR_LIMIT_PAISE)


@pytest.mark.parametrize("bad", ["Bearer nonsense", "Bearer a.b", "Bearer é.é"])
def test_forged_tokens_are_rejected(client, bad):
    assert _approve(client, {"Authorization": bad.encode()}).status_code == 401


def test_role_cannot_be_upgraded_by_editing_the_token(client):
    viewer, owner = auth.issue(Role.VIEWER), auth.issue(Role.OWNER)
    forged = owner.split(".")[0] + "." + viewer.split(".")[1]
    assert _approve(client, {"Authorization": f"Bearer {forged}"}).status_code == 401


def test_expired_token_is_rejected(client):
    old = auth.issue(Role.OWNER, now=time.time() - 2 * auth.TOKEN_TTL_SECONDS)
    assert _approve(client, {"Authorization": f"Bearer {old}"}).status_code == 401


def test_demo_login_closes_when_real_keys_are_set(client):
    prev = settings.razorpay_key_id, settings.razorpay_key_secret
    object.__setattr__(settings, "razorpay_key_id", "rzp_test_placeholder")
    object.__setattr__(settings, "razorpay_key_secret", "placeholder")
    try:
        assert client.post("/demo/login", json={"role": "owner"}).status_code == 403
    finally:
        object.__setattr__(settings, "razorpay_key_id", prev[0])
        object.__setattr__(settings, "razorpay_key_secret", prev[1])


def test_bucket_allows_a_burst_then_refills_steadily():
    b = TokenBucket(capacity=3, refill_per_second=1)
    assert [b.allow("a", now=0) for _ in range(4)] == [True, True, True, False]
    assert b.allow("b", now=0)  # callers are independent
    assert b.allow("a", now=1) and not b.allow("a", now=1)


def test_bucket_memory_is_bounded():
    b = TokenBucket(capacity=1, refill_per_second=1, max_callers=100)
    for i in range(1000):
        b.allow(str(i), now=0)
    assert len(b._buckets) == 100


def test_flooding_the_api_returns_429_but_reads_still_work(client, monkeypatch):
    monkeypatch.setattr(appmod, "_limiter", TokenBucket(capacity=2, refill_per_second=0))
    codes = [client.post("/sandbox/attempt", json={"amount_paise": 100}).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.get("/metrics").status_code == 200
