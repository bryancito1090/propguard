"""Load declarative rule presets (TOML) bundled with the package or from a file path."""

from __future__ import annotations

from datetime import time
from decimal import Decimal
from importlib import resources
from pathlib import Path
import tomllib

from propguard.models import Rules, SessionWindow

_DECIMAL_FIELDS = ("risk_per_trade", "daily_loss_limit", "max_loss_limit", "min_net_rr", "max_spread_bps",
                   "slippage_bps", "max_entry_drift_bps", "safety_buffer")
_INT_FIELDS = ("max_open_positions", "max_consecutive_losses", "max_quote_age_seconds",
               "news_before_minutes", "news_after_minutes")


def available() -> list[str]:
    return sorted(p.name.removesuffix(".toml") for p in resources.files("propguard.presets").iterdir()
                  if p.name.endswith(".toml"))


def parse(data: dict) -> Rules:
    """Build Rules from a parsed TOML mapping; numbers must be strings to stay exact."""
    try:
        values = {k: Decimal(str(data[k])) for k in _DECIMAL_FIELDS}
        values |= {k: int(data[k]) for k in _INT_FIELDS}
        session = data.get("session", {})
        windows = tuple(SessionWindow(time.fromisoformat(a), time.fromisoformat(b)) for a, b in session.get("windows", []))
        return Rules(
            name=str(data["name"]), version=str(data["version"]),
            max_loss_mode=str(data["max_loss_mode"]), day_reset_timezone=str(data["day_reset_timezone"]),
            forbid_day_reset_crossing=bool(data["forbid_day_reset_crossing"]),
            session_timezone=session.get("timezone"),
            session_weekdays=tuple(session.get("weekdays", (0, 1, 2, 3, 4))),
            session_windows=windows, **values)
    except KeyError as exc:
        raise ValueError(f"PRESET_FIELD_MISSING:{exc.args[0]}") from None


def load(name_or_path: str) -> Rules:
    """Load a bundled preset by name (see `available()`) or a TOML file by path."""
    path = Path(name_or_path)
    if path.suffix == ".toml" and path.is_file():
        return parse(tomllib.loads(path.read_text(encoding="utf-8")))
    if name_or_path not in available():
        raise ValueError(f"PRESET_UNKNOWN:{name_or_path}")
    text = resources.files("propguard.presets").joinpath(f"{name_or_path}.toml").read_text(encoding="utf-8")
    return parse(tomllib.loads(text))
