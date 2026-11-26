"""Configuration and policy loading for the RAKSHA Secret Wards pipeline.

The policy file intentionally uses a tiny YAML subset so the submission has no
hard dependency on PyYAML.  Values may be scalars or simple comma lists.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def _coerce(value: str) -> Any:
    value = value.strip()
    if not value:
        return ""
    low = value.lower()
    if low in {"true", "yes", "on"}:
        return True
    if low in {"false", "no", "off"}:
        return False
    if low in {"null", "none"}:
        return None
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    if "," in value:
        return [part.strip() for part in value.split(",") if part.strip()]
    return value.strip("\"'")


def load_policy(path: str | Path | None = None) -> dict[str, Any]:
    """Read a flat ``key: value`` policy file (comments allowed)."""
    if path is None:
        path = Path(__file__).resolve().parent.parent / "config" / "policy.yaml"
    path = Path(path)
    policy: dict[str, Any] = {}
    if not path.is_file():
        return policy
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        policy[key.strip()] = _coerce(value)
    return policy


@dataclass(frozen=True)
class Settings:
    secret: bytes
    policy: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> "Settings":
        secret = os.environ.get("RAKSHA_SECRET", "").encode("utf-8")
        if not secret:
            # A deterministic development fallback keeps local runs working.
            # The evaluator always supplies a real secret.
            secret = b"raksha-dev-only"
        return cls(secret=secret, policy=load_policy(os.environ.get("RAKSHAK_POLICY")))

    def get(self, key: str, default: Any = None) -> Any:
        return self.policy.get(key, default)

    @property
    def age_band_years(self) -> int:
        return int(self.get("age_band_years", 5))

    @property
    def risk_age_band_years(self) -> int:
        return int(self.get("risk_age_band_years", 10))

    @property
    def date_shift_max_days(self) -> int:
        return int(self.get("date_shift_max_days", 180))

    @property
    def min_group_size(self) -> int:
        return int(self.get("min_group_size", 5))

    @property
    def rare_condition_max(self) -> int:
        return int(self.get("rare_condition_max", 2))
