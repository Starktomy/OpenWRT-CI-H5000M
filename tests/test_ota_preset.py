# SPDX-License-Identifier: MIT
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "Scripts/OnlineUpgradePreset.sh"


class OtaPresetTests(unittest.TestCase):
    def run_preset(self, name, driver, source, branch, success):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, WRT_CONFIG="H5000M-" + name, WRT_DRIVER=driver,
                       WRT_SOURCE=source, WRT_INFO=source.split("/")[0], WRT_BRANCH=branch,
                       WRT_DATE="26.11.16-20.00.00", ONLINE_UPGRADE_HASH="a"*40, ONLINE_UPGRADE_TREE="b"*40)
            result = subprocess.run(["bash", str(SCRIPT)], cwd=directory, env=env, capture_output=True, text=True)
            path = Path(directory) / "files/usr/share/h5000m/firmware.json"
            self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
            self.assertEqual(path.exists(), success)
            if success:
                identity = json.loads(path.read_text())
                self.assertEqual((identity["driver"], identity["variant"]), (driver, name))
                self.assertEqual(identity["ci_repo"], "Starktomy/OpenWRT-CI-H5000M")
                self.assertEqual(identity["source_repo"], source)
                self.assertEqual(identity["device"], "hiveton,h5000m")
                self.assertEqual(identity["ota_client_commit"], "a"*40)
                self.assertEqual(identity["ota_client_tree"], "b"*40)
                uci = (Path(directory) / "files/etc/config/online-upgrade").read_text()
                self.assertIn("option keep_config '0'", uci)
                self.assertIn("option plugin_repo 'Starktomy/OpenWRT-CI-H5000M'", uci)
                self.assertIn(f"^H5000M-{driver}-{name}-", uci)

    def test_all_six_profiles(self):
        for name in ("qmodem-next", "modem-pro", "mt5700"):
            self.run_preset(name, "mt76", "immortalwrt/immortalwrt", "master", True)
            self.run_preset(name, "mt_wifi7", "chasey-dev/immortalwrt-mt798x-rebase", "25.12-dev-wifi7", True)

    def test_forbidden_combinations(self):
        for old in ("qmodem", "mt5700m"):
            self.run_preset(old, "mt76", "immortalwrt/immortalwrt", "master", False)
        for driver, source, branch in [
            ("mt76", "VIKINGYFY/immortalwrt", "owrt"),
            ("mt76", "chasey-dev/immortalwrt-mt798x-rebase", "25.12"),
            ("mt_wifi7", "immortalwrt/immortalwrt", "master"),
            ("unknown", "immortalwrt/immortalwrt", "master"),
        ]:
            self.run_preset("mt5700", driver, source, branch, False)
