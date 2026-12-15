import unittest

try:
    from mcp.client import Client

    from propguard.mcp_server import server
except ImportError:  # optional extra not installed
    server = None

AT = "2026-12-15T14:00:00+00:00"
ACCOUNT = {"initial_balance": "100000", "day_start_balance": "100000", "equity": "100000",
           "high_water_equity": "100000"}
PROPOSAL = {"symbol": "EURUSD", "side": "BUY", "stop_loss": "1.0980", "take_profit": "1.1040",
            "horizon_minutes": 60, "entry": "1.10005"}
QUOTE = {"symbol": "EURUSD", "bid": "1.10000", "ask": "1.10005", "time": "2026-12-15T13:59:59+00:00"}
INSTRUMENT = {"symbol": "EURUSD", "contract_size": "100000", "min_lots": "0.01", "lot_step": "0.01",
              "max_lots": "50", "commission_per_lot_round_trip": "5"}


def trade(**overrides):
    args = {"preset": "ftmo_2step", "account": ACCOUNT, "proposal": PROPOSAL, "quote": QUOTE,
            "instrument": INSTRUMENT, "at": AT}
    return args | overrides


@unittest.skipIf(server is None, "install propguard[mcp] to run MCP tests")
class McpServerTests(unittest.IsolatedAsyncioTestCase):
    async def call(self, name, args):
        async with Client(server) as client:
            return await client.call_tool(name, args)

    async def test_exposes_only_read_only_tools(self):
        async with Client(server) as client:
            tools = await client.list_tools()
        self.assertEqual(sorted(t.name for t in tools.tools), ["evaluate_trade", "get_preset", "list_presets"])

    async def test_list_and_get_preset(self):
        listed = await self.call("list_presets", {})
        self.assertEqual(listed.structured_content, {"presets": ["conservative_sessions", "ftmo_2step"]})
        preset = await self.call("get_preset", {"preset": "ftmo_2step"})
        self.assertEqual(preset.structured_content["daily_loss_limit"], "0.05")
        self.assertEqual(preset.structured_content["day_reset_timezone"], "Europe/Prague")

    async def test_evaluate_trade_approves_and_sizes(self):
        result = await self.call("evaluate_trade", trade())
        self.assertFalse(result.is_error)
        body = result.structured_content
        self.assertTrue(body["approved"])
        self.assertEqual(body["sizing"]["lots"], "2.15")
        self.assertEqual(body["reasons"], [])
        self.assertFalse(body["orders_sent"])

    async def test_evaluate_trade_explains_every_rejection(self):
        result = await self.call("evaluate_trade", trade(
            account=ACCOUNT | {"halted": True},
            news=[{"at": "2026-12-15T14:10:00+00:00", "title": "CPI"}]))
        body = result.structured_content
        self.assertFalse(body["approved"])
        self.assertEqual([r["code"] for r in body["reasons"]], ["ACCOUNT_HALTED", "NEWS_WINDOW"])
        self.assertTrue(all(r["explanation"] for r in body["reasons"]))
        self.assertIsNone(body["sizing"])

    async def test_bad_input_returns_tool_errors_the_model_can_fix(self):
        cases = {
            "float": trade(quote=QUOTE | {"bid": 1.1}),
            "missing": trade(account={"equity": "100000"}),
            "naive time": trade(quote=QUOTE | {"time": "2026-12-15T13:59:59"}),
            "unknown preset": trade(preset="nope"),
            "bad side": trade(proposal=PROPOSAL | {"side": "LONG"}),
        }
        expected = {"float": "not a float", "missing": "missing", "naive time": "timezone",
                    "unknown preset": "PRESET_UNKNOWN", "bad side": "SIDE_INVALID"}
        for name, args in cases.items():
            with self.subTest(name):
                result = await self.call("evaluate_trade", args)
                self.assertTrue(result.is_error)
                self.assertIn(expected[name], result.content[0].text)


if __name__ == "__main__":
    unittest.main()


@unittest.skipIf(server is None, "install propguard[mcp] to run MCP tests")
class ReadmeDemoTests(unittest.IsolatedAsyncioTestCase):
    async def test_readme_demo_output_is_what_the_server_returns(self):
        import importlib.util
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "examples" / "agent_demo.py"
        if not path.exists():
            self.skipTest("source checkout only")
        spec = importlib.util.spec_from_file_location("agent_demo", path)
        demo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(demo)
        result = await demo.run()
        self.assertFalse(result["approved"])
        self.assertEqual([r["code"] for r in result["reasons"]],
                         ["NEWS_WINDOW", "RR_TOO_LOW", "DAILY_LOSS_BUDGET"])
        self.assertIsNone(result["sizing"])
        self.assertFalse(result["orders_sent"])
        readme = (path.parents[1] / "README.md").read_text()
        for reason in result["reasons"]:
            self.assertIn(f'{{"code": "{reason["code"]}", "explanation": "{reason["explanation"]}"}}', readme)
