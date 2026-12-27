"""POST /webhooks/orders: only genuine deliveries count, and each one counts once."""

from __future__ import annotations

import json

import pytest


def test_a_genuine_delivery_is_stored(deliver, client):
    r = deliver()
    assert (r.status_code, r.json()) == (201, {"id": "A-1001", "duplicate": False})
    assert client.get("/orders/A-1001").json()["total_cents"] == 4200


@pytest.mark.parametrize(
    "change",
    [
        {"secret": "some other secret"},
        {"sender": "nobody"},
        {"signature": "sha256=" + "0" * 64},
        {"signature": ""},
        {"signature": "sha256=\u00e9".encode()},
        {"timestamp": "not a number"},
    ],
    ids=["wrong secret", "unknown sender", "wrong signature", "no signature", "odd bytes", "bad time"],
)
def test_a_delivery_that_is_not_genuine_is_refused(deliver, client, change):
    r = deliver(**change)
    assert (r.status_code, r.json()["error"]) == (401, "not_genuine")
    assert client.get("/orders/A-1001").status_code == 404


def test_the_signature_covers_the_raw_body(client, deliver, clock):
    """The same JSON with other spacing is another body."""
    from order_webhooks.signature import sign

    signed = b'{"id": "A-1", "total_cents": 1, "currency": "EUR"}'
    sent = b'{"id":"A-1","total_cents":1,"currency":"EUR"}'
    r = deliver(body=sent, signature=sign("acme-test-secret", str(int(clock.now)), signed))
    assert r.status_code == 401


@pytest.mark.parametrize(("age", "status"), [(299, 201), (301, 401), (-301, 401)])
def test_old_and_future_deliveries_are_refused(deliver, clock, age, status):
    assert deliver(timestamp=str(int(clock.now - age))).status_code == status


def test_a_repeated_delivery_changes_nothing(deliver, client, clock):
    assert deliver().status_code == 201
    first = client.get("/orders/A-1001").json()
    clock.advance(60)
    r = deliver()
    assert (r.status_code, r.json()) == (200, {"id": "A-1001", "duplicate": True})
    assert client.get("/orders/A-1001").json() == first


def test_the_same_order_in_a_new_delivery_is_a_duplicate(deliver):
    assert deliver(delivery_id="d-1").status_code == 201
    assert deliver(delivery_id="d-2").json() == {"id": "A-1001", "duplicate": True}


def test_an_id_cannot_be_used_again_for_something_else(deliver, client):
    deliver()
    changed = {"id": "A-1001", "total_cents": 1, "currency": "EUR"}
    assert deliver(changed).status_code == 409
    assert deliver(changed, delivery_id="d-2").status_code == 409
    assert deliver(sender="globex", delivery_id="d-3").status_code == 409
    assert client.get("/orders/A-1001").json()["total_cents"] == 4200


def test_two_senders_may_use_the_same_delivery_id(deliver):
    assert deliver().status_code == 201
    other = {"id": "G-1", "total_cents": 5, "currency": "USD"}
    assert deliver(other, sender="globex").status_code == 201


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        json.dumps({"id": "", "total_cents": 1, "currency": "EUR"}).encode(),
        json.dumps({"id": "A", "total_cents": "1", "currency": "EUR"}).encode(),
        json.dumps({"id": "A", "total_cents": True, "currency": "EUR"}).encode(),
        json.dumps({"id": "A", "total_cents": -1, "currency": "EUR"}).encode(),
        json.dumps({"id": "A", "total_cents": 1}).encode(),
    ],
)
def test_a_bad_order_is_refused(deliver, body):
    r = deliver(body=body)
    assert (r.status_code, r.json()["error"]) == (400, "bad_order")


def test_a_delivery_needs_an_id(deliver):
    assert deliver(delivery_id="").json()["error"] == "no_delivery_id"


def test_a_large_body_is_refused(deliver, settings):
    assert deliver(body=b"x" * (settings.max_body_bytes + 1)).status_code == 413
