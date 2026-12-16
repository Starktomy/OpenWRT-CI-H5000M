"""Exercise mirror selection and first-boot migration without changing the host."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]


def executable(path, content):
    path.write_text(content)
    path.chmod(0o755)


class MirrorTests(unittest.TestCase):
    def select(self, speeds):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            apt = root / "apt"
            (apt / "sources.list.d").mkdir(parents=True)
            source = apt / "sources.list.d/ubuntu.sources"
            source.write_text("Types: deb\nURIs: http://us-east-2.ec2.archive.ubuntu.com/ubuntu/\nSuites: resolute\n")
            legacy = apt / "sources.list"
            legacy.write_text("deb http://eu-west-1.ec2.archive.ubuntu.com/ubuntu resolute main\n"
                              "deb https://security.ubuntu.com/ubuntu/ resolute-security main\n"
                              "deb https://example.org/packages stable main\n")
            bindir = root / "bin"
            bindir.mkdir()
            executable(bindir / "sudo", '#!/bin/sh\nexec "$@"\n')
            executable(bindir / "curl", '''#!/usr/bin/env python3
import json, os, sys
url = sys.argv[-1]
with open(os.environ['PROBES'], 'a') as out:
    out.write(url + '\\n')
host = url.split('/')[2]
print(json.loads(os.environ['SPEEDS']).get(host, '206 100000'))
''')
            log = root / "probes"
            env = {**os.environ, "PATH": f'{bindir}:{os.environ["PATH"]}',
                   "APT_CONFIG_ROOT": str(apt), "SPEEDS": json.dumps(speeds), "PROBES": str(log)}
            result = subprocess.run(["bash", str(REPO / ".github/scripts/select-apt-mirror.sh")],
                                    env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            return source.read_text(), legacy.read_text(), log.read_text()

    def test_slow_regional_sources_are_measured_and_replaced(self):
        source, legacy, probes = self.select({"archive.ubuntu.com": "206 2000000"})
        self.assertIn("us-east-2.ec2.archive.ubuntu.com", probes)
        self.assertIn("eu-west-1.ec2.archive.ubuntu.com", probes)
        self.assertNotIn("ec2.archive", source + legacy)
        self.assertIn("https://archive.ubuntu.com/ubuntu/", source)
        self.assertIn("https://example.org/packages", legacy)

    def test_healthy_actual_source_can_win(self):
        source, _, _ = self.select({"us-east-2.ec2.archive.ubuntu.com": "206 5000000"})
        self.assertIn("us-east-2.ec2.archive.ubuntu.com/ubuntu/", source)

    def test_http_errors_and_cache_spikes_do_not_win(self):
        source, _, _ = self.select({"azure.archive.ubuntu.com": "404 9000000",
                                   "security.ubuntu.com": "206 90000000",
                                   "archive.ubuntu.com": "206 2000000"})
        self.assertIn("https://archive.ubuntu.com/ubuntu/", source)


UCI = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
p = Path(os.environ['UCI_TEST_STATE'])
data = json.loads(p.read_text())
args = [a for a in sys.argv[1:] if a != '-q']
cmd, key = args[:2]
if cmd == 'show':
    rows = [(k, v) for k, v in data.items() if k.startswith(key + '.')]
    if not rows:
        sys.exit(1)
    for k, v in rows:
        print(k + '=' + str(v))
elif cmd == 'get':
    if key not in data:
        sys.exit(1)
    print(data[key])
elif cmd == 'set':
    key, value = key.split('=', 1)
    data[key] = value
elif cmd == 'add_list':
    key, value = key.split('=', 1)
    data.setdefault(key, []).append(value)
elif cmd == 'delete':
    if key not in data:
        sys.exit(1)
    del data[key]
elif cmd == 'commit':
    if os.environ.get('UCI_TEST_FAIL_COMMIT'):
        sys.exit(1)
else:
    sys.exit(2)
p.write_text(json.dumps(data))
'''


class FactoryDefaultsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "bin").mkdir()
        executable(self.root / "bin/uci", UCI)
        self.state = self.root / "uci.json"
        self.state.write_text(json.dumps({
            "wireless.phy2": "wifi-device", "wireless.phy2.band": "2g",
            "wireless.phy5": "wifi-device", "wireless.phy5.band": "5g",
            "wireless.main_ap": "wifi-iface", "wireless.main_ap.mode": "ap",
            "wireless.main_ap.key": "old-password", "wireless.main_ap.ssid": "Old",
            "wireless.uplink": "wifi-iface", "wireless.uplink.mode": "sta",
            "wireless.uplink.ssid": "Keep-uplink", "system.ntp": "timeserver",
            "system.ntp.server": ["old.pool.ntp.org"], "system.@system[0]": "system",
        }))
        self.env = {**os.environ, "PATH": f'{self.root / "bin"}:{os.environ["PATH"]}',
                    "UCI_TEST_STATE": str(self.state), "WRT_SSID": "H5000M",
                    "WRT_WORD": "password123", "WIFI_ENCRYPTION": "psk-mixed"}

    def generate(self, **overrides):
        result = subprocess.run(["bash", str(REPO / "Scripts/Seed-Factory-Defaults.sh")],
                                cwd=self.root, env={**self.env, **overrides}, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        for name, marker in [("wifi", "wireless"), ("ntp", "ntp")]:
            path = self.root / f"files/etc/uci-defaults/99zz-{name}-defaults"
            path.write_text(path.read_text().replace(f"'/etc/{marker}-factory-defaults'",
                                                    repr(str(self.root / f"{marker}.marker"))))

    def run_seed(self, name="wifi", **overrides):
        return subprocess.run(["sh", str(self.root / f"files/etc/uci-defaults/99zz-{name}-defaults")],
                              env={**self.env, **overrides}, capture_output=True, text=True)

    def test_actual_sections_and_user_changes_survive_repeated_seed(self):
        self.generate()
        self.assertEqual(self.run_seed().returncode, 0)
        data = json.loads(self.state.read_text())
        self.assertEqual(data["wireless.phy2.htmode"], "EHT40")
        self.assertEqual(data["wireless.phy5.htmode"], "EHT160")
        self.assertEqual(data["wireless.main_ap.ssid"], "H5000M")
        self.assertEqual(data["wireless.uplink.ssid"], "Keep-uplink")
        self.assertFalse(any("radio0" in key for key in data))
        data["wireless.main_ap.ssid"] = "User-edited"
        self.state.write_text(json.dumps(data))
        self.assertEqual(self.run_seed().returncode, 0)
        self.assertEqual(json.loads(self.state.read_text())["wireless.main_ap.ssid"], "User-edited")
        keep = (self.root / "files/lib/upgrade/keep.d/h5000m-defaults").read_text()
        self.assertIn("/etc/wireless-factory-defaults", keep)

    def test_open_network_removes_key(self):
        self.generate(WIFI_ENCRYPTION="none")
        self.assertEqual(self.run_seed().returncode, 0)
        self.assertNotIn("wireless.main_ap.key", json.loads(self.state.read_text()))

    def test_sdk_cipher_and_ntp_defaults(self):
        path = self.root / "package/mtk/drivers/mt_wifi7/Makefile"
        path.parent.mkdir(parents=True)
        path.write_text("# SDK\n")
        self.generate()
        self.assertEqual(self.run_seed().returncode, 0)
        self.assertEqual(json.loads(self.state.read_text())["wireless.main_ap.encryption"], "psk-mixed+ccmp")
        self.assertEqual(self.run_seed("ntp").returncode, 0)
        data = json.loads(self.state.read_text())
        self.assertEqual(data["system.ntp.server"], ["ntp.tencent.com", "ntp.aliyun.com", "time.cloudflare.com"])
        self.assertEqual(data["system.@system[0].zonename"], "Asia/Shanghai")
        data["system.ntp.server"] = ["user.example.org"]
        self.state.write_text(json.dumps(data))
        self.assertEqual(self.run_seed("ntp").returncode, 0)
        self.assertEqual(json.loads(self.state.read_text())["system.ntp.server"], ["user.example.org"])

    def test_failed_commit_leaves_seed_for_retry(self):
        self.generate()
        self.assertNotEqual(self.run_seed(UCI_TEST_FAIL_COMMIT="1").returncode, 0)
        self.assertFalse((self.root / "wireless.marker").exists())

    def test_legacy_client_keep_upgrade_does_not_reset_user_defaults(self):
        data = json.loads(self.state.read_text())
        data["online-upgrade.settings.keep_config"] = "1"
        self.state.write_text(json.dumps(data))
        self.generate()
        self.assertEqual(self.run_seed().returncode, 0)
        self.assertEqual(self.run_seed("ntp").returncode, 0)
        actual = json.loads(self.state.read_text())
        self.assertEqual(actual["wireless.main_ap.ssid"], "Old")
        self.assertEqual(actual["wireless.main_ap.key"], "old-password")
        self.assertEqual(actual["system.ntp.server"], ["old.pool.ntp.org"])
        self.assertTrue((self.root / "wireless.marker").is_file())


class DefaultsParserTests(unittest.TestCase):
    def test_environment_overrides_and_no_shell_evaluation(self):
        spec = importlib.util.spec_from_file_location("defaults", REPO / ".github/scripts/load-defaults.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        values = module.load(REPO / "Config/OWRT-DEFAULT.txt", {"WRT_SSID": "User-network"})
        self.assertEqual(values["WRT_SSID"], "User-network")
        self.assertEqual(len(values["NTP_SERVERS"].split()), 3)
        with tempfile.TemporaryDirectory() as temp:
            marker = Path(temp) / "must-not-exist"
            config = Path(temp) / "defaults"
            content = (REPO / "Config/OWRT-DEFAULT.txt").read_text()
            config.write_text(content.replace("WRT_SSID=OWRT", f'WRT_SSID="$(touch {marker})"'))
            module.load(config, {})
            self.assertFalse(marker.exists())

    def test_init_patch_is_idempotent_and_skips_runner_upgrade(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "init.sh"
            path.write_text('#!/bin/bash\nVERSION_CODENAME="$(source /etc/os-release; echo "$VERSION_CODENAME")"\n'
                            'case "$VERSION_CODENAME" in\n"noble") : ;;\n*) exit 1 ;;\nesac\napt full-upgrade -y $BPO_FLAG\n')
            env = {**os.environ, "H5000M_INIT_SCRIPT": str(path)}
            cmd = ["python3", str(REPO / ".github/scripts/patch-init-env.py")]
            subprocess.run(cmd, env=env, check=True, capture_output=True)
            first = path.read_text()
            subprocess.run(cmd, env=env, check=True, capture_output=True)
            self.assertEqual(path.read_text(), first)
            self.assertIn('VERSION_CODENAME="noble"', first)
            self.assertNotIn("\napt full-upgrade", first)


class SourceCompatibilityTests(unittest.TestCase):
    def test_only_unavailable_legacy_bonding_request_is_removed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "package").mkdir()
            (root / "feeds").mkdir()
            config = root / ".config"
            requested = "CONFIG_PACKAGE_proto-bonding=y\nCONFIG_PACKAGE_kmod-bonding=y\nCONFIG_PACKAGE_qmodem=y\n"
            command = ["bash", str(REPO / "Scripts/Normalize-Source-Packages.sh")]
            config.write_text(requested)
            subprocess.run(command, cwd=root, check=True, capture_output=True)
            self.assertNotIn("CONFIG_PACKAGE_proto-bonding", config.read_text())
            self.assertIn("CONFIG_PACKAGE_kmod-bonding=y", config.read_text())
            self.assertIn("CONFIG_PACKAGE_qmodem=y", config.read_text())
            (root / "package/Makefile").write_text("define Package/proto-bonding\nendef\n")
            config.write_text(requested)
            subprocess.run(command, cwd=root, check=True, capture_output=True)
            self.assertEqual(config.read_text(), requested)


if __name__ == "__main__":
    unittest.main()
