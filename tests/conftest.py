from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from starlette.testclient import TestClient

from order_webhooks.app import create_app
from order_webhooks.settings import Settings
from order_webhooks.signature import sign

SECRETS = {"acme": "acme-test-secret", "globex": "globex-test-secret"}


@dataclass
class Clock:
    now: float = 1_800_000_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(secrets=SECRETS, database_path=str(tmp_path / "orders.db"))


@pytest.fixture
def client(settings: Settings, clock: Clock) -> Iterator[TestClient]:
    with TestClient(create_app(settings, clock=clock)) as c:
        yield c


@pytest.fixture
def deliver(client: TestClient, clock: Clock) -> Callable[..., Any]:
    """Send a delivery the way a shop does. Change one thing at a time with the arguments."""

    def send(order: Any = None, *, sender="acme", delivery_id="d-1", secret=None, body=None, **headers):
        order = order or {"id": "A-1001", "total_cents": 4200, "currency": "EUR"}
        raw = body if body is not None else json.dumps(order).encode()
        timestamp = headers.pop("timestamp", str(int(clock.now)))
        signature = sign(secret or SECRETS.get(sender, "unknown"), timestamp, raw)
        return client.post(
            "/webhooks/orders",
            content=raw,
            headers={
                "X-Webhook-Sender": sender,
                "X-Webhook-Id": delivery_id,
                "X-Webhook-Timestamp": timestamp,
                "X-Webhook-Signature": headers.pop("signature", signature),
            },
        )

    return send
