"""The HTTP interface."""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .ratelimit import RateLimiter
from .settings import Settings
from .signature import is_genuine, is_recent
from .store import OrderStore


def problem(status: int, code: str, detail: str, headers: dict[str, str] | None = None) -> Response:
    return JSONResponse({"error": code, "detail": detail}, status_code=status, headers=headers)


async def read_body(request: Request, limit: int) -> bytes | None:
    """The raw body, or None when it is larger than `limit`. Stops reading as soon as it is."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            return None
    return body


def order_errors(body: bytes) -> str | None:
    """What is wrong with an order, or None. Never repeats what was sent."""
    try:
        order: Any = json.loads(body)
    except ValueError:
        return "The body is not JSON."
    if not isinstance(order, dict):
        return "The body must be a JSON object."
    if not isinstance(order.get("id"), str) or not order["id"]:
        return "`id` must be a text that is not empty."
    if type(order.get("total_cents")) is not int or order["total_cents"] < 0:
        return "`total_cents` must be a whole number of 0 or more."
    if not isinstance(order.get("currency"), str) or len(order["currency"]) != 3:
        return "`currency` must be a code of three letters."
    return None


async def receive_order(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    store: OrderStore = request.app.state.store
    now = request.app.state.clock()

    sender = request.headers.get("x-webhook-sender", "")
    delivery_id = request.headers.get("x-webhook-id", "")
    timestamp = request.headers.get("x-webhook-timestamp", "")
    signature = request.headers.get("x-webhook-signature", "")

    body = await read_body(request, settings.max_body_bytes)
    if body is None:
        return problem(413, "too_large", f"Send at most {settings.max_body_bytes} bytes.")

    # One answer for every reason, so that nobody can find out which senders exist.
    secret = settings.secrets.get(sender)
    recent = is_recent(timestamp, now, settings.timestamp_tolerance_seconds)
    genuine = is_genuine(secret or "", timestamp, body, signature)
    if secret is None or not recent or not genuine:
        return problem(401, "not_genuine", "Check the sender name, the timestamp and the signature.")

    # Only genuine deliveries count, so nobody can use up another sender's limit by writing its name.
    if wait := request.app.state.limiter.wait(sender, now):
        detail = f"Send this delivery again in {wait} seconds or later."
        return problem(429, "rate_limited", detail, headers={"Retry-After": str(wait)})

    if not delivery_id:
        return problem(400, "no_delivery_id", "Send a unique X-Webhook-Id for each delivery.")
    if wrong := order_errors(body):
        return problem(400, "bad_order", wrong)

    outcome, order_id = await run_in_threadpool(store.record, sender, delivery_id, body, now)
    if outcome == "conflict":
        return problem(409, "conflict", "This id was used before with other content.")
    duplicate = outcome == "duplicate"
    return JSONResponse({"id": order_id, "duplicate": duplicate}, status_code=200 if duplicate else 201)


async def get_order(request: Request) -> Response:
    order = await run_in_threadpool(request.app.state.store.get, request.path_params["order_id"])
    if order is None:
        return problem(404, "unknown_order", "There is no order with this id.")
    return JSONResponse(order)


async def health(request: Request) -> Response:
    ok = await run_in_threadpool(request.app.state.store.ping)
    return JSONResponse({"status": "ok" if ok else "database unavailable"}, status_code=200 if ok else 503)


def create_app(settings: Settings, *, clock: Callable[[], float] = time.time) -> Starlette:
    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        app.state.store = OrderStore(settings.database_path)
        yield
        app.state.store.close()

    app = Starlette(
        routes=[
            Route("/health", health),
            Route("/orders/{order_id}", get_order),
            Route("/webhooks/orders", receive_order, methods=["POST"]),
        ],
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.clock = clock
    app.state.limiter = RateLimiter(settings.rate_limit_per_minute, settings.rate_limit_burst)
    return app


def from_env() -> Starlette:
    return create_app(Settings.from_env())
