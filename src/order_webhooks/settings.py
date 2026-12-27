"""Settings, read from the environment once at start."""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    # repr=False: a settings object in a log line must not show the secrets.
    secrets: Mapping[str, str] = field(repr=False)
    database_path: str = "orders.db"
    timestamp_tolerance_seconds: int = 300
    max_body_bytes: int = 64 * 1024

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        try:
            secrets = json.loads(env["WEBHOOK_SECRETS"])
        except (KeyError, json.JSONDecodeError) as e:
            raise ValueError("WEBHOOK_SECRETS must be a JSON object of sender names and secrets") from e
        if not isinstance(secrets, dict) or not secrets or not all(secrets.values()):
            raise ValueError("WEBHOOK_SECRETS needs at least one sender, each with a secret")
        return cls(
            secrets=secrets,
            database_path=env.get("DATABASE_PATH", cls.database_path),
            timestamp_tolerance_seconds=int(
                env.get("TIMESTAMP_TOLERANCE_SECONDS", cls.timestamp_tolerance_seconds)
            ),
        )
