from decimal import Decimal
from importlib import resources
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from propguard import available_presets, load_preset


class PresetTests(unittest.TestCase):
    def test_bundled_presets_are_listed_and_load(self):
        self.assertEqual(available_presets(), ["conservative_sessions", "ftmo_2step"])
        for name in available_presets():
            self.assertEqual(load_preset(name).name, name)

    def test_ftmo_firm_limits(self):
        rules = load_preset("ftmo_2step")
        self.assertEqual(rules.daily_loss_limit, Decimal("0.05"))
        self.assertEqual(rules.max_loss_limit, Decimal("0.10"))
        self.assertEqual(rules.max_loss_mode, "static")
        self.assertEqual(rules.day_reset_timezone, "Europe/Prague")

    def test_unknown_preset_raises(self):
        with self.assertRaisesRegex(ValueError, "PRESET_UNKNOWN:nope"):
            load_preset("nope")

    def test_load_from_path_and_missing_field(self):
        source = resources.files("propguard.presets").joinpath("ftmo_2step.toml")
        with TemporaryDirectory() as tmp:
            ok = Path(tmp) / "mine.toml"
            ok.write_text(source.read_text().replace('name = "ftmo_2step"', 'name = "mine"'))
            self.assertEqual(load_preset(str(ok)).name, "mine")
            broken = Path(tmp) / "broken.toml"
            broken.write_text(source.read_text().replace('min_net_rr = "1.5"\n', ""))
            with self.assertRaisesRegex(ValueError, "PRESET_FIELD_MISSING:min_net_rr"):
                load_preset(str(broken))


if __name__ == "__main__":
    unittest.main()
