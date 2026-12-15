from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import unittest

from propguard import Account, Instrument, NewsEvent, Proposal, Quote, evaluate, load_preset

AT = datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)  # Tuesday, 15:00 Prague, 09:00 New York
FTMO = load_preset("ftmo_2step")
ACCOUNT = Account(initial_balance=D("100000"), day_start_balance=D("100000"), equity=D("100000"),
                  high_water_equity=D("100000"))
EURUSD = Instrument(symbol="EURUSD", contract_size=D("100000"), min_lots=D("0.01"), lot_step=D("0.01"),
                    max_lots=D("50"), commission_per_lot_round_trip=D("5"))
QUOTE = Quote(symbol="EURUSD", bid=D("1.10000"), ask=D("1.10005"), time=AT - timedelta(seconds=1))
BUY = Proposal(symbol="EURUSD", side="BUY", stop_loss=D("1.0980"), take_profit=D("1.1040"),
               horizon_minutes=60, entry=D("1.10005"))


def run(rules=FTMO, account=ACCOUNT, proposal=BUY, quote=QUOTE, instrument=EURUSD, at=AT, news=()):
    return evaluate(rules, account, proposal, quote, instrument, at, news)


class ApprovalTests(unittest.TestCase):
    def test_valid_buy_is_sized_to_the_risk_budget(self):
        decision = run()
        self.assertTrue(decision.approved)
        self.assertEqual(decision.reasons, ())
        self.assertEqual(decision.sizing["lots"], "2.15")
        self.assertEqual(decision.sizing["risk_budget"], "500.00")
        self.assertLessEqual(D(decision.sizing["planned_loss"]), D("500"))
        self.assertEqual(decision.sizing["daily_floor"], "95000.00")
        self.assertEqual(decision.sizing["max_loss_floor"], "90000.00")
        self.assertEqual(decision.sizing["rules"], "ftmo_2step@1")

    def test_valid_sell_is_approved(self):
        sell = Proposal(symbol="EURUSD", side="SELL", stop_loss=D("1.1020"), take_profit=D("1.0960"),
                        horizon_minutes=60, entry=D("1.10000"))
        self.assertTrue(run(proposal=sell).approved)


class RejectionTests(unittest.TestCase):
    def assertRejected(self, decision, *reasons):
        self.assertFalse(decision.approved)
        self.assertEqual(decision.reasons, reasons)
        self.assertIsNone(decision.sizing)

    def test_account_halted(self):
        self.assertRejected(run(account=replace(ACCOUNT, halted=True)), "ACCOUNT_HALTED")

    def test_stale_quote(self):
        self.assertRejected(run(quote=replace(QUOTE, time=AT - timedelta(seconds=10))), "STALE_QUOTE")

    def test_quote_from_the_future_is_stale(self):
        self.assertRejected(run(quote=replace(QUOTE, time=AT + timedelta(seconds=1))), "STALE_QUOTE")

    def test_session_closed(self):
        rules = load_preset("conservative_sessions")
        late = AT + timedelta(hours=4)  # 13:00 New York, outside 08:00-11:00
        proposal = replace(BUY, take_profit=D("1.1050"))  # meets this preset's 2R minimum
        self.assertRejected(run(rules=rules, at=late, quote=replace(QUOTE, time=late), proposal=proposal),
                            "SESSION_CLOSED")

    def test_news_window(self):
        self.assertRejected(run(news=(NewsEvent(AT + timedelta(minutes=10), "CPI"),)), "NEWS_WINDOW")

    def test_news_window_crossing(self):
        self.assertRejected(run(news=(NewsEvent(AT + timedelta(minutes=50), "FOMC"),)), "NEWS_WINDOW_CROSSING")

    def test_day_reset_crossing(self):
        late = datetime(2026, 12, 15, 22, 30, tzinfo=timezone.utc)  # 23:30 Prague, horizon 60 crosses midnight
        self.assertRejected(run(at=late, quote=replace(QUOTE, time=late)), "DAY_RESET_CROSSING")

    def test_position_limit(self):
        self.assertRejected(run(account=replace(ACCOUNT, open_positions=1)), "POSITION_LIMIT")

    def test_loss_streak(self):
        self.assertRejected(run(account=replace(ACCOUNT, consecutive_losses=3)), "LOSS_STREAK")

    def test_spread_limit(self):
        self.assertRejected(run(quote=replace(QUOTE, ask=D("1.1015")), proposal=replace(BUY, entry=D("1.1015"), take_profit=D("1.1080"))),
                            "SPREAD_LIMIT")

    def test_entry_drift(self):
        self.assertRejected(run(proposal=replace(BUY, entry=D("1.0990"))), "ENTRY_DRIFT")

    def test_price_geometry(self):
        self.assertRejected(run(proposal=replace(BUY, stop_loss=D("1.1010"))), "PRICE_GEOMETRY")

    def test_rr_too_low_after_costs(self):
        self.assertRejected(run(proposal=replace(BUY, take_profit=D("1.1030"))), "RR_TOO_LOW")

    def test_size_too_small(self):
        self.assertRejected(run(instrument=replace(EURUSD, min_lots=D("5"))), "SIZE_TOO_SMALL")

    def test_daily_loss_budget(self):
        self.assertRejected(run(account=replace(ACCOUNT, equity=D("95400"))), "DAILY_LOSS_BUDGET")

    def test_max_loss_budget_static(self):
        account = replace(ACCOUNT, day_start_balance=D("90500"), equity=D("90500"))
        self.assertRejected(run(account=account), "MAX_LOSS_BUDGET")

    def test_max_loss_budget_trailing(self):
        rules = load_preset("conservative_sessions")
        proposal = replace(BUY, take_profit=D("1.1050"), entry=D("1.10005"))
        ok = run(rules=rules, proposal=proposal, account=replace(ACCOUNT, equity=D("104000"), high_water_equity=D("104000")))
        self.assertTrue(ok.approved, ok.reasons)
        breached = run(rules=rules, proposal=proposal,
                       account=replace(ACCOUNT, equity=D("104000"), high_water_equity=D("111000")))
        self.assertRejected(breached, "MAX_LOSS_BUDGET")

    def test_every_broken_rule_is_reported_together(self):
        account = replace(ACCOUNT, halted=True, open_positions=1)
        self.assertRejected(run(account=account, quote=replace(QUOTE, time=AT - timedelta(minutes=1))),
                            "ACCOUNT_HALTED", "STALE_QUOTE", "POSITION_LIMIT")


class InputValidationTests(unittest.TestCase):
    def test_naive_datetime_raises(self):
        with self.assertRaisesRegex(ValueError, "TIMEZONE_REQUIRED"):
            run(at=AT.replace(tzinfo=None))

    def test_unknown_side_raises(self):
        with self.assertRaisesRegex(ValueError, "SIDE_INVALID"):
            run(proposal=replace(BUY, side="LONG"))

    def test_symbol_mismatch_raises(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_MISMATCH"):
            run(quote=replace(QUOTE, symbol="GBPUSD"))

    def test_non_positive_horizon_raises(self):
        with self.assertRaisesRegex(ValueError, "HORIZON_INVALID"):
            run(proposal=replace(BUY, horizon_minutes=0))


if __name__ == "__main__":
    unittest.main()
