from datetime import datetime, timedelta, timezone
from decimal import Decimal as D
import random
import unittest

from propguard import Account, Instrument, Proposal, Quote, evaluate, load_preset

AT = datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)
FTMO = load_preset("ftmo_2step")


class SizingInvariantTests(unittest.TestCase):
    def test_approved_sizing_never_exceeds_risk_budget_and_respects_lot_bounds(self):
        rng = random.Random(20261215)
        approved_count = 0

        for _ in range(200):
            initial = D(rng.choice(["50000", "100000", "200000"]))
            equity = initial + D(rng.randint(-1500, 5000))
            account = Account(
                initial_balance=initial,
                day_start_balance=initial,
                equity=equity,
                high_water_equity=max(initial, equity),
            )

            lot_step = D(rng.choice(["0.01", "0.05", "0.10"]))
            min_lots = lot_step * rng.randint(1, 5)
            max_lots = lot_step * rng.randint(200, 1000)
            instrument = Instrument(
                symbol="EURUSD",
                contract_size=D("100000"),
                min_lots=min_lots,
                lot_step=lot_step,
                max_lots=max_lots,
                commission_per_lot_round_trip=D(rng.choice(["0", "3", "5", "7"])),
            )

            bid = D(f"1.{rng.randint(1000, 2000):04d}0")
            spread = D("0.0001") * rng.randint(1, 3)
            ask = bid + spread
            quote = Quote(symbol="EURUSD", bid=bid, ask=ask, time=AT - timedelta(seconds=1))

            side = rng.choice(["BUY", "SELL"])
            entry = ask if side == "BUY" else bid
            sl_dist = D("0.0005") * rng.randint(2, 12)
            tp_dist = sl_dist * rng.randint(2, 4)
            stop_loss = entry - sl_dist if side == "BUY" else entry + sl_dist
            take_profit = entry + tp_dist if side == "BUY" else entry - tp_dist

            proposal = Proposal(
                symbol="EURUSD",
                side=side,
                stop_loss=stop_loss,
                take_profit=take_profit,
                horizon_minutes=60,
                entry=entry,
            )

            decision = evaluate(FTMO, account, proposal, quote, instrument, AT, ())
            if not decision.approved:
                continue

            approved_count += 1
            lots = D(decision.sizing["lots"])
            self.assertLessEqual(D(decision.sizing["planned_loss"]), D(decision.sizing["risk_budget"]))
            self.assertGreaterEqual(lots, min_lots)
            self.assertLessEqual(lots, max_lots)
            self.assertEqual(lots % lot_step, D("0"))

        self.assertGreaterEqual(approved_count, 50)


if __name__ == "__main__":
    unittest.main()
