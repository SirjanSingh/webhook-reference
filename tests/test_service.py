"""The read endpoints and the settings."""

from __future__ import annotations

import pytest

from order_webhooks.settings import Settings


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_health_fails_when_the_database_does(client):
    client.app.state.store.close()
    r = client.get("/health")
    assert (r.status_code, r.json()["status"]) == (503, "database unavailable")


def test_an_unknown_order(client):
    r = client.get("/orders/nope")
    assert (r.status_code, r.json()["error"]) == (404, "unknown_order")


def test_settings_from_the_environment():
    s = Settings.from_env({"WEBHOOK_SECRETS": '{"acme": "s"}', "TIMESTAMP_TOLERANCE_SECONDS": "60"})
    assert (s.secrets, s.timestamp_tolerance_seconds) == ({"acme": "s"}, 60)
    assert "'s'" not in repr(s)


@pytest.mark.parametrize("value", [None, "", "[]", "{}", '{"acme": ""}', "not json"])
def test_the_secrets_are_required(value):
    with pytest.raises(ValueError, match="WEBHOOK_SECRETS"):
        Settings.from_env({} if value is None else {"WEBHOOK_SECRETS": value})
