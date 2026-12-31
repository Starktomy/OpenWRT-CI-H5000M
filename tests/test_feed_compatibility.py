# SPDX-License-Identifier: MIT
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Scripts"))
import check_homeproxy
import patch_dhcp


class FeedCompatibility(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)

    def test_private_helper_and_incompatible_generator(self):
        for name in ("protocol", "subscription_parser", "update_subscriptions"):
            (self.path / (name + ".uc")).write_text("")
        (self.path / "homeproxy.uc").write_text(
            "function removeBlankAttrs() {}\nexport function writeConfig() {}\n")
        (self.path / "generate_server.uc").write_text("writeConfig(ARGV[0], {});")
        client = self.path / "generate_client.uc"
        client.write_text("import {\n removeBlankAttrs, writeConfig\n} from 'homeproxy';\nwriteConfig(ARGV[0], {});")
        with self.assertRaisesRegex(ValueError, "removeBlankAttrs"):
            check_homeproxy.check(self.path)
        client.write_text("import { writeConfig } from 'homeproxy';\nwriteConfig(ARGV[0], {});")
        check_homeproxy.check(self.path)
        (self.path / "update_subscriptions.uc").write_text(
            "import { removed } from '/etc/homeproxy/scripts/protocol.uc';")
        with self.assertRaisesRegex(ValueError, "removed"):
            check_homeproxy.check(self.path)

    def test_no_async_probe_does_not_change_sdk(self):
        init = self.path / "dnsmasq.init"
        init.write_text("dhcp_check() { true; }\n")
        patch_dhcp.patch(self.path)
        self.assertEqual(init.read_text(), "dhcp_check() { true; }\n")

    def test_only_default_lan_gets_force_and_patch_is_idempotent(self):
        init = self.path / "dnsmasq.init"
        init.write_text('dhcp_probe_running() { true; }\ndhcp_check() {\n'
                        '    dhcp_probe_running "$ifname" && return 2\n}\n')
        conf = self.path / "dhcp.conf"
        lan = "config dhcp lan\n option interface lan\n option dhcpv4 server\n"
        wan = "config dhcp wan\n option interface wan\n option ignore 1\n"
        conf.write_text(lan + wan)
        for _ in range(2):
            patch_dhcp.patch(self.path)
        self.assertEqual(init.read_text().count('$ifname.probing'), 1)
        self.assertEqual(conf.read_text(), lan + "\toption force\t1\n\n" + wan)
        for option in ["ignore 1", "force 0"]:
            disabled = lan + " option " + option + "\n" + wan
            conf.write_text(disabled)
            patch_dhcp.patch(self.path)
            self.assertEqual(conf.read_text(), disabled)
