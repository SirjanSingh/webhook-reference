"""POST /webhooks/orders: each sender may only make so many deliveries."""

from __future__ import annotations

from dataclasses import replace

import pytest

from order_webhooks.settings import Settings


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return replace(settings, rate_limit_per_minute=6, rate_limit_burst=3)  # one more every 10 seconds


def use_up(deliver, **kwargs):
    for _ in range(3):
        assert deliver(**kwargs).status_code in (200, 201)


def test_over_the_limit_is_refused_and_not_stored(deliver, client):
    use_up(deliver)
    r = deliver({"id": "A-2", "total_cents": 1, "currency": "EUR"}, delivery_id="d-2")
    assert (r.status_code, r.json()["error"], r.headers["retry-after"]) == (429, "rate_limited", "10")
    assert client.get("/orders/A-2").status_code == 404


def test_retry_after_says_when_to_come_back(deliver, clock):
    use_up(deliver)
    clock.advance(4)
    assert deliver().headers["retry-after"] == "6"
    clock.advance(5)
    assert deliver().status_code == 429
    clock.advance(1)
    assert deliver().status_code == 200
    assert deliver().status_code == 429


def test_a_quiet_sender_gets_no_more_than_the_burst(deliver, clock):
    use_up(deliver)
    clock.advance(3600)
    use_up(deliver)
    assert deliver().status_code == 429


def test_each_sender_has_its_own_limit(deliver):
    use_up(deliver)
    assert deliver().status_code == 429
    other = {"id": "G-1", "total_cents": 5, "currency": "USD"}
    assert deliver(other, sender="globex").status_code == 201


def test_deliveries_that_are_not_genuine_do_not_count(deliver):
    for _ in range(10):
        assert deliver(secret="some other secret").status_code == 401
    use_up(deliver)


def test_a_bad_order_counts(deliver):
    for _ in range(3):
        assert deliver(body=b"not json").status_code == 400
    assert deliver().status_code == 429


def test_a_clock_set_back_takes_nothing_away(deliver, clock):
    assert deliver().status_code == 201
    clock.advance(-3600)
    assert deliver().status_code == 200
    assert deliver().status_code == 200
    assert deliver().status_code == 429
    clock.advance(10)
    assert deliver().status_code == 200


@pytest.mark.parametrize("settings", [Settings(secrets={"acme": "acme-test-secret"}, database_path=":memory:",
                                               rate_limit_per_minute=0, rate_limit_burst=1)])
def test_zero_turns_the_limit_off(deliver):
    assert deliver().status_code == 201
    assert deliver().status_code == 200


def test_the_limit_from_the_environment():
    env = {"WEBHOOK_SECRETS": '{"acme": "s"}'}
    default = Settings.from_env(env)
    assert (default.rate_limit_per_minute, default.rate_limit_burst) == (60, 20)
    s = Settings.from_env({**env, "RATE_LIMIT_PER_MINUTE": "0", "RATE_LIMIT_BURST": "5"})
    assert (s.rate_limit_per_minute, s.rate_limit_burst) == (0, 5)


@pytest.mark.parametrize(("name", "value"), [("RATE_LIMIT_PER_MINUTE", "-1"), ("RATE_LIMIT_BURST", "0")])
def test_a_limit_that_makes_no_sense_is_refused(name, value):
    with pytest.raises(ValueError, match=name):
        Settings.from_env({"WEBHOOK_SECRETS": '{"acme": "s"}', name: value})
