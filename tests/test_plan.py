# SPDX-License-Identifier: MIT
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github/scripts"))
from plan import plan, DRIVERS, VARIANTS, SCHEDULES


class BuildPlanTests(unittest.TestCase):
    def test_dates(self):
        workflow = (ROOT / ".github/workflows/MTK-AUTO.yml").read_text()
        for schedule, driver in SCHEDULES.items():
            self.assertIn(f"cron: '{schedule}'", workflow)
            self.assertEqual(plan(schedule, "", ""), {"driver": [driver], "variant": list(VARIANTS)})
        self.assertEqual(plan("17 5 1-31/2 * *", "", "")["driver"], ["mt_wifi7"])
        self.assertEqual(plan("17 5 2-30/2 * *", "", "")["driver"], ["mt76"])

    def test_manual(self):
        self.assertEqual(plan("", "all", "all"), {"driver": list(DRIVERS), "variant": list(VARIANTS)})
        self.assertEqual(plan("", "mt76", "modem-pro"), {"driver": ["mt76"], "variant": ["modem-pro"]})
        for d, v in [("mt76", "mt5700m"), ("mt_wifi7", "qmodem"), ("other", "all")]:
            with self.assertRaises(ValueError):
                plan("", d, v)
