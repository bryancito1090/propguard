"""Pure, deterministic pre-trade risk checks. No I/O, no clock: the caller passes `at`."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from zoneinfo import ZoneInfo

from propguard.models import Account, Decision, Instrument, NewsEvent, Proposal, Quote, Rules

BPS = Decimal("10000")


def _floor_to(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_FLOOR) * step


def _validate(rules: Rules, account: Account, proposal: Proposal, quote: Quote, instrument: Instrument, at: datetime) -> None:
    """Malformed input is a caller bug, not a trading decision: raise instead of rejecting."""
    if at.tzinfo is None or quote.time.tzinfo is None:
        raise ValueError("TIMEZONE_REQUIRED")
    if proposal.side not in ("BUY", "SELL"):
        raise ValueError("SIDE_INVALID")
    if isinstance(proposal.horizon_minutes, bool) or not isinstance(proposal.horizon_minutes, int) or proposal.horizon_minutes <= 0:
        raise ValueError("HORIZON_INVALID")
    if not proposal.symbol == quote.symbol == instrument.symbol:
        raise ValueError("SYMBOL_MISMATCH")
    if quote.bid <= 0 or quote.ask < quote.bid:
        raise ValueError("QUOTE_INVALID")
    if account.initial_balance <= 0 or account.day_start_balance <= 0:
        raise ValueError("ACCOUNT_INVALID")
    if rules.max_loss_mode not in ("static", "trailing"):
        raise ValueError("MAX_LOSS_MODE_INVALID")


def _in_session(rules: Rules, at: datetime) -> bool:
    if rules.session_timezone is None or not rules.session_windows:
        return True
    local = at.astimezone(ZoneInfo(rules.session_timezone))
    clock = local.time().replace(tzinfo=None)
    return local.weekday() in rules.session_weekdays and any(w.start <= clock < w.end for w in rules.session_windows)


def _news_reasons(rules: Rules, events: tuple[NewsEvent, ...], at: datetime, end: datetime) -> list[str]:
    before = timedelta(minutes=rules.news_before_minutes)
    after = timedelta(minutes=rules.news_after_minutes)
    if any(e.at - before <= at <= e.at + after for e in events):
        return ["NEWS_WINDOW"]
    if any(at < e.at - before <= end for e in events):
        return ["NEWS_WINDOW_CROSSING"]
    return []


def evaluate(
    rules: Rules,
    account: Account,
    proposal: Proposal,
    quote: Quote,
    instrument: Instrument,
    at: datetime,
    news: tuple[NewsEvent, ...] = (),
) -> Decision:
    """Return every rule the proposal breaks, or an approved position size. Fails closed."""
    _validate(rules, account, proposal, quote, instrument, at)
    reasons: list[str] = []
    end = at + timedelta(minutes=proposal.horizon_minutes)
    buy = proposal.side == "BUY"

    if account.halted:
        reasons.append("ACCOUNT_HALTED")
    if not 0 <= (at - quote.time).total_seconds() <= rules.max_quote_age_seconds:
        reasons.append("STALE_QUOTE")
    if not _in_session(rules, at):
        reasons.append("SESSION_CLOSED")
    reasons += _news_reasons(rules, news, at, end)
    reset_tz = ZoneInfo(rules.day_reset_timezone)
    if rules.forbid_day_reset_crossing and end.astimezone(reset_tz).date() != at.astimezone(reset_tz).date():
        reasons.append("DAY_RESET_CROSSING")
    if account.open_positions >= rules.max_open_positions:
        reasons.append("POSITION_LIMIT")
    if account.consecutive_losses >= rules.max_consecutive_losses:
        reasons.append("LOSS_STREAK")

    mid = (quote.bid + quote.ask) / 2
    if (quote.ask - quote.bid) / mid * BPS > rules.max_spread_bps:
        reasons.append("SPREAD_LIMIT")

    market = quote.ask if buy else quote.bid
    if proposal.entry is not None and abs(market - proposal.entry) / proposal.entry * BPS > rules.max_entry_drift_bps:
        reasons.append("ENTRY_DRIFT")

    slip = market * rules.slippage_bps / BPS
    entry = market + slip if buy else market - slip
    sl, tp = proposal.stop_loss, proposal.take_profit
    if not ((sl < entry < tp) if buy else (tp < entry < sl)):
        return Decision(False, tuple(reasons + ["PRICE_GEOMETRY"]))

    commission_per_unit = instrument.commission_per_lot_round_trip / instrument.contract_size
    loss_per_unit = abs(entry - sl) + slip + commission_per_unit
    profit_per_unit = abs(tp - entry) - slip - commission_per_unit
    net_rr = profit_per_unit / loss_per_unit
    if net_rr < rules.min_net_rr:
        reasons.append("RR_TOO_LOW")

    risk_base = min(account.equity, account.day_start_balance)
    budget = risk_base * rules.risk_per_trade
    lots = min(_floor_to(budget / loss_per_unit / instrument.contract_size, instrument.lot_step), instrument.max_lots)
    if lots < instrument.min_lots:
        reasons.append("SIZE_TOO_SMALL")
        lots = instrument.min_lots
    planned_loss = lots * instrument.contract_size * loss_per_unit

    daily_floor = account.day_start_balance - account.initial_balance * rules.daily_loss_limit
    if rules.max_loss_mode == "static":
        max_floor = account.initial_balance * (1 - rules.max_loss_limit)
    else:
        max_floor = account.high_water_equity * (1 - rules.max_loss_limit)
    buffer = account.initial_balance * rules.safety_buffer
    worst_equity = account.equity - account.open_risk - planned_loss
    if worst_equity < daily_floor + buffer:
        reasons.append("DAILY_LOSS_BUDGET")
    if worst_equity < max_floor + buffer:
        reasons.append("MAX_LOSS_BUDGET")

    if reasons:
        return Decision(False, tuple(reasons))
    return Decision(True, (), {
        "lots": str(lots),
        "entry_estimate": str(entry.quantize(Decimal("0.00001"), rounding=ROUND_CEILING if buy else ROUND_FLOOR)),
        "planned_loss": str(planned_loss.quantize(Decimal("0.01"))),
        "risk_budget": str(budget.quantize(Decimal("0.01"))),
        "net_rr": str(net_rr.quantize(Decimal("0.01"))),
        "daily_floor": str(daily_floor),
        "max_loss_floor": str(max_floor),
        "rules": f"{rules.name}@{rules.version}",
    })
