"""MCP stdio server exposing propguard to LLM agents. Read-only: it never sends orders.

Install with `pip install "propguard[mcp]"` and register the `propguard-mcp` command in your agent.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from propguard.engine import evaluate
from propguard.models import Account, Instrument, NewsEvent, Proposal, Quote
from propguard.presets import available, load

REASONS = {
    "ACCOUNT_HALTED": "Trading is halted for this account.",
    "STALE_QUOTE": "The quote is too old (or from the future); fetch a fresh one.",
    "SESSION_CLOSED": "Outside the allowed trading session windows.",
    "NEWS_WINDOW": "Inside a high-impact news blackout.",
    "NEWS_WINDOW_CROSSING": "The trade horizon reaches an upcoming news blackout.",
    "DAY_RESET_CROSSING": "The trade horizon crosses the firm's daily reset.",
    "POSITION_LIMIT": "Maximum number of open positions reached.",
    "LOSS_STREAK": "Too many consecutive losses; stop for the day.",
    "SPREAD_LIMIT": "Spread is wider than allowed.",
    "ENTRY_DRIFT": "Price moved too far from the proposed entry.",
    "PRICE_GEOMETRY": "Stop loss and take profit are on the wrong side of the entry.",
    "RR_TOO_LOW": "Reward-to-risk after costs is below the minimum.",
    "SIZE_TOO_SMALL": "The risk budget cannot fund the minimum lot size.",
    "DAILY_LOSS_BUDGET": "A stop-out would breach the daily loss limit.",
    "MAX_LOSS_BUDGET": "A stop-out would breach the maximum loss limit.",
}

ACCOUNT_KEYS = {"initial_balance", "day_start_balance", "equity", "high_water_equity"}
ACCOUNT_OPTIONAL = {"open_positions", "open_risk", "consecutive_losses", "halted"}
INSTRUMENT_KEYS = {"symbol", "contract_size", "min_lots", "lot_step", "max_lots"}
INSTRUMENT_OPTIONAL = {"commission_per_lot_round_trip"}

server = MCPServer("propguard")


def _keys(name: str, data: dict, required: set[str], optional: set[str] = frozenset()) -> None:
    if not isinstance(data, dict):
        raise ToolError(f"{name} must be an object")
    missing, unknown = required - data.keys(), data.keys() - required - optional
    if missing or unknown:
        raise ToolError(f"{name}: missing {sorted(missing)}, unknown {sorted(unknown)}")


def _dec(name: str, value: object) -> Decimal:
    if isinstance(value, float):
        raise ToolError(f"{name} must be a string or integer, not a float, to keep it exact")
    try:
        return Decimal(str(value))
    except InvalidOperation:
        raise ToolError(f"{name} is not a number: {value!r}") from None


def _time(name: str, value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        raise ToolError(f"{name} must be an ISO-8601 timestamp") from None
    if parsed.tzinfo is None:
        raise ToolError(f"{name} must include a timezone offset")
    return parsed


@server.tool(structured_output=True)
def list_presets() -> dict[str, list[str]]:
    """List bundled rule presets that `evaluate_trade` accepts."""
    return {"presets": available()}


@server.tool(structured_output=True)
def get_preset(preset: str) -> dict[str, object]:
    """Show every limit of a preset so you can explain it. Verify firm limits against current official terms."""
    try:
        rules = load(preset)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    return {k: str(v) if isinstance(v, Decimal) else v for k, v in asdict(rules).items()}


@server.tool(structured_output=True)
def evaluate_trade(
    preset: str,
    account: dict[str, object],
    proposal: dict[str, object],
    quote: dict[str, object],
    instrument: dict[str, object],
    news: list[dict[str, str]] | None = None,
    at: str | None = None,
) -> dict[str, object]:
    """Check a proposed trade against deterministic risk rules and size it. Never places orders.

    Pass money and prices as strings (e.g. "1.10005") to keep them exact.
    - account: initial_balance, day_start_balance, equity, high_water_equity
      [+ open_positions, open_risk, consecutive_losses, halted]
    - proposal: symbol, side ("BUY"/"SELL"), stop_loss, take_profit, horizon_minutes [+ entry]
    - quote: symbol, bid, ask, time (ISO-8601 with timezone)
    - instrument: symbol, contract_size, min_lots, lot_step, max_lots [+ commission_per_lot_round_trip]
    - news: high-impact events [{"at": ISO-8601, "title": ...}]; omit only if you verified there are none
    - at: evaluation time (ISO-8601); defaults to now (UTC)

    If `approved` is false, do not trade: report every reason. Missing data means WAIT, not a guess.
    """
    try:
        rules = load(preset)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    _keys("account", account, ACCOUNT_KEYS, ACCOUNT_OPTIONAL)
    _keys("proposal", proposal, {"symbol", "side", "stop_loss", "take_profit", "horizon_minutes"}, {"entry"})
    _keys("quote", quote, {"symbol", "bid", "ask", "time"})
    _keys("instrument", instrument, INSTRUMENT_KEYS, INSTRUMENT_OPTIONAL)
    acc = Account(
        **{k: _dec(f"account.{k}", account[k]) for k in ACCOUNT_KEYS},
        open_positions=int(account.get("open_positions", 0)),
        open_risk=_dec("account.open_risk", account.get("open_risk", "0")),
        consecutive_losses=int(account.get("consecutive_losses", 0)),
        halted=account.get("halted", False) is True,
    )
    prop = Proposal(
        symbol=str(proposal["symbol"]), side=str(proposal["side"]),
        stop_loss=_dec("proposal.stop_loss", proposal["stop_loss"]),
        take_profit=_dec("proposal.take_profit", proposal["take_profit"]),
        horizon_minutes=proposal["horizon_minutes"],
        entry=_dec("proposal.entry", proposal["entry"]) if proposal.get("entry") is not None else None,
    )
    qt = Quote(symbol=str(quote["symbol"]), bid=_dec("quote.bid", quote["bid"]), ask=_dec("quote.ask", quote["ask"]),
               time=_time("quote.time", str(quote["time"])))
    inst = Instrument(
        symbol=str(instrument["symbol"]),
        **{k: _dec(f"instrument.{k}", instrument[k]) for k in INSTRUMENT_KEYS - {"symbol"}},
        commission_per_lot_round_trip=_dec("instrument.commission_per_lot_round_trip",
                                           instrument.get("commission_per_lot_round_trip", "0")),
    )
    events = tuple(NewsEvent(_time("news.at", str(e.get("at"))), str(e.get("title", ""))) for e in news or [])
    when = _time("at", at) if at is not None else datetime.now(timezone.utc)
    try:
        decision = evaluate(rules, acc, prop, qt, inst, when, events)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    return {
        "approved": decision.approved,
        "reasons": [{"code": r, "explanation": REASONS[r]} for r in decision.reasons],
        "sizing": decision.sizing,
        "evaluated_at": when.isoformat(),
        "orders_sent": False,
    }


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
