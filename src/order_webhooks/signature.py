"""Checks that a delivery comes from the sender it names, and that it is recent."""

from __future__ import annotations

import hashlib
import hmac


def sign(secret: str, timestamp: str, body: bytes) -> str:
    mac = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256)
    return "sha256=" + mac.hexdigest()


def is_genuine(secret: str, timestamp: str, body: bytes, signature: str) -> bool:
    """Signed over the raw body: parsing and writing JSON again would change the bytes."""
    return hmac.compare_digest(sign(secret, timestamp, body).encode(), signature.encode())


def is_recent(timestamp: str, now: float, tolerance: float) -> bool:
    """An old delivery could be a recording that someone is playing back."""
    try:
        return abs(now - int(timestamp)) <= tolerance
    except ValueError:
        return False
