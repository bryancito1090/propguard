"""Reproduce the README demo: the exact `evaluate_trade` call an agent makes over MCP.

Scenario: FTMO-style 100k account, down 4.4% today, trader wants one more EURUSD trade
right before US CPI. Run with: python examples/agent_demo.py
"""

import asyncio
import json

from mcp.client import Client

from propguard.mcp_server import server

DEMO_CALL = {
    "preset": "ftmo_2step",
    "account": {"initial_balance": "100000", "day_start_balance": "100000",
                "equity": "95600", "high_water_equity": "100000"},
    "proposal": {"symbol": "EURUSD", "side": "BUY", "entry": "1.10005",
                 "stop_loss": "1.09805", "take_profit": "1.10255", "horizon_minutes": 120},
    "quote": {"symbol": "EURUSD", "bid": "1.10000", "ask": "1.10005",
              "time": "2026-12-15T13:00:00+00:00"},
    "instrument": {"symbol": "EURUSD", "contract_size": "100000", "min_lots": "0.01",
                   "lot_step": "0.01", "max_lots": "50", "commission_per_lot_round_trip": "5"},
    "news": [{"at": "2026-12-15T13:30:00+00:00", "title": "US CPI"}],
    "at": "2026-12-15T13:00:01+00:00",
}


async def run() -> dict:
    async with Client(server) as client:
        result = await client.call_tool("evaluate_trade", DEMO_CALL)
    return result.structured_content


if __name__ == "__main__":
    print(json.dumps(asyncio.run(run()), indent=2))
