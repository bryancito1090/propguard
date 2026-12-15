"""Immutable inputs and outputs of the risk engine. All money and prices are Decimal."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, time
from decimal import Decimal


@dataclass(frozen=True)
class SessionWindow:
    start: time
    end: time


@dataclass(frozen=True)
class Rules:
    """Declarative risk rules, usually loaded from a preset file."""

    name: str
    version: str
    risk_per_trade: Decimal
    daily_loss_limit: Decimal
    max_loss_limit: Decimal
    max_loss_mode: str  # "static" (fraction of initial balance) or "trailing" (fraction of high-water equity)
    day_reset_timezone: str
    forbid_day_reset_crossing: bool
    min_net_rr: Decimal
    max_spread_bps: Decimal
    slippage_bps: Decimal
    max_entry_drift_bps: Decimal
    max_open_positions: int
    max_consecutive_losses: int
    max_quote_age_seconds: int
    news_before_minutes: int
    news_after_minutes: int
    safety_buffer: Decimal
    session_timezone: str | None = None
    session_weekdays: tuple[int, ...] = (0, 1, 2, 3, 4)
    session_windows: tuple[SessionWindow, ...] = ()


@dataclass(frozen=True)
class Account:
    initial_balance: Decimal
    day_start_balance: Decimal
    equity: Decimal
    high_water_equity: Decimal
    open_positions: int = 0
    open_risk: Decimal = Decimal("0")
    consecutive_losses: int = 0
    halted: bool = False


@dataclass(frozen=True)
class Instrument:
    """Price must be quoted in the account currency (v0.1 limitation)."""

    symbol: str
    contract_size: Decimal
    min_lots: Decimal
    lot_step: Decimal
    max_lots: Decimal
    commission_per_lot_round_trip: Decimal = Decimal("0")


@dataclass(frozen=True)
class Quote:
    symbol: str
    bid: Decimal
    ask: Decimal
    time: datetime


@dataclass(frozen=True)
class NewsEvent:
    at: datetime
    title: str = ""


@dataclass(frozen=True)
class Proposal:
    symbol: str
    side: str  # "BUY" or "SELL"
    stop_loss: Decimal
    take_profit: Decimal
    horizon_minutes: int
    entry: Decimal | None = None


@dataclass(frozen=True)
class Decision:
    approved: bool
    reasons: tuple[str, ...]
    sizing: dict[str, str] | None = field(default=None)
