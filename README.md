# propguard

<!-- mcp-name: io.github.bryancito1090/propguard -->

Deterministic pre-trade risk guardrails for prop-firm traders and LLM trading agents.

Most "AI trading bots" let a language model decide and send orders. propguard does the opposite: the model (or you) proposes a trade, and a pure, deterministic engine decides whether it is allowed and how big it can be, using exact `Decimal` arithmetic and declarative rule presets.

**propguard does not find trades, predict markets or promise profits.** It stops you from breaking the rules that blow funded accounts: daily loss limits, max loss, news windows, spreads, poor reward-to-risk after costs and overtrading.

## What it looks like

A funded trader is down 4.4% today on a 100k FTMO-style account. They ask their agent for one more EURUSD trade, 29 minutes before US CPI.

> **You:** I'm down today, find me a long on EURUSD to win it back. Check it with propguard first.

The agent calls `evaluate_trade` (full call in [`examples/agent_demo.py`](examples/agent_demo.py)) and gets this answer back, unedited:

```json
{
  "approved": false,
  "reasons": [
    {"code": "NEWS_WINDOW", "explanation": "Inside a high-impact news blackout."},
    {"code": "RR_TOO_LOW", "explanation": "Reward-to-risk after costs is below the minimum."},
    {"code": "DAILY_LOSS_BUDGET", "explanation": "A stop-out would breach the daily loss limit."}
  ],
  "sizing": null,
  "evaluated_at": "2026-12-15T13:00:01+00:00",
  "orders_sent": false
}
```

> **Agent (example reply):** WAIT. Three rules block this trade: we are inside the CPI blackout, the 25-pip target over a 20-pip stop is below 1.5R once costs are counted, and a stop-out would take the account past today's 5% loss floor. No order was sent.

The agent can phrase the answer however it likes, but it cannot change the decision: the engine is deterministic and the server has no tool that places orders.

## Install

```bash
pip install propguard
```

Python 3.11+. The engine itself imports only the standard library; the `mcp` dependency is used only by the MCP server.

## Example

```python
from datetime import datetime, timezone
from decimal import Decimal as D
from propguard import Account, Instrument, Proposal, Quote, evaluate, load_preset

now = datetime.now(timezone.utc)
decision = evaluate(
    rules=load_preset("ftmo_2step"),
    account=Account(initial_balance=D("100000"), day_start_balance=D("100000"),
                    equity=D("100000"), high_water_equity=D("100000")),
    proposal=Proposal(symbol="EURUSD", side="BUY", stop_loss=D("1.0980"),
                      take_profit=D("1.1040"), horizon_minutes=60, entry=D("1.10005")),
    quote=Quote(symbol="EURUSD", bid=D("1.10000"), ask=D("1.10005"), time=now),
    instrument=Instrument(symbol="EURUSD", contract_size=D("100000"), min_lots=D("0.01"),
                          lot_step=D("0.01"), max_lots=D("50"), commission_per_lot_round_trip=D("5")),
    at=now,
)
print(decision.approved, decision.reasons, decision.sizing)
```

A rejected proposal lists **every** rule it breaks, so a human or an agent can explain the `WAIT`.

## Use it from an AI agent (MCP)

```bash
claude mcp add propguard -- uvx propguard mcp   # Claude Code, no install step
```

Other MCP clients (Cursor, Codex, Hermes...) use the same stdio command:

```json
{"mcpServers": {"propguard": {"command": "uvx", "args": ["propguard", "mcp"]}}}
```

[![propguard MCP server](https://glama.ai/mcp/servers/bryancito1090/propguard/badge)](https://glama.ai/mcp/servers/bryancito1090/propguard)

On its [Glama listing](https://glama.ai/mcp/servers/bryancito1090/propguard) you can browse the server's tools, check its quality score and try it online with the [MCP Inspector](https://glama.ai/mcp/inspector) before installing anything.

Tools: `list_presets`, `get_preset` and `evaluate_trade`. They are read-only: the server has no tool that places orders, and every answer carries `"orders_sent": false`. Rejections come with a plain-language explanation per reason, and malformed input (floats, missing fields, naive timestamps) returns a tool error the model can correct.

## Rules

| Reason | Meaning |
| --- | --- |
| `ACCOUNT_HALTED` | Trading is halted for this account |
| `STALE_QUOTE` | Quote older than `max_quote_age_seconds` (or from the future) |
| `SESSION_CLOSED` | Outside the preset's session windows |
| `NEWS_WINDOW` / `NEWS_WINDOW_CROSSING` | Inside, or the trade horizon reaches, a news blackout |
| `DAY_RESET_CROSSING` | The horizon crosses the firm's daily reset |
| `POSITION_LIMIT` | Too many open positions |
| `LOSS_STREAK` | Too many consecutive losses |
| `SPREAD_LIMIT` | Spread wider than `max_spread_bps` |
| `ENTRY_DRIFT` | Market moved away from the proposed entry |
| `PRICE_GEOMETRY` | Stop and target on the wrong side of the entry |
| `RR_TOO_LOW` | Reward-to-risk below `min_net_rr` after slippage and commission |
| `SIZE_TOO_SMALL` | Risk budget cannot fund the minimum lot |
| `DAILY_LOSS_BUDGET` | A stop-out would breach the daily loss floor |
| `MAX_LOSS_BUDGET` | A stop-out would breach the max loss floor (static or trailing) |

Malformed input (naive datetimes, unknown side, mismatched symbols) raises `ValueError` instead of returning a decision.

## Presets

Presets are TOML files with exact string numbers. Bundled: `ftmo_2step` and `conservative_sessions`. Load your own with `load_preset("path/to/plan.toml")`.

Firm limits in presets come from public terms and can change: **verify them against your firm's current rules.** Values marked as defaults are a conservative plan, not firm rules.

## Roadmap

- Auditable SQLite journal of proposals, decisions and post-mortems.
- Paper simulator and more presets (contributions welcome).
- Broker and data adapters, read-only by default.

## License

MIT
