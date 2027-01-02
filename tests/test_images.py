import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Scripts"))
from verify_h5000m_image import components, USB, FAN, MODEMS


class Images(unittest.TestCase):
    def setUp(self):
        self.pins = {name: dict(repo="owner/repo", commit="1" * 40)
                     for name in (FAN, "luci-app-h5000m-netmode", "viking", "ota",
                                  "qmodem", "modem-pro-unified", "luci-app-mt5700")}
        self.pkgs = dict.fromkeys(USB | {FAN, "kernel", "luci-app-h5000m-netmode", "sing-box",
                                        "luci-app-online-upgrade", "luci-app-homeproxy"}, "1-r1")

    def test_all_six(self):
        for variant, (name, _, title) in MODEMS.items():
            for driver in ("mt76", "mt_wifi7"):
                pkgs = {**self.pkgs, name: "2.0-r5"}
                if driver == "mt76":
                    pkgs["kmod-mt7996e"] = "1"
                else:
                    pkgs.update(dict.fromkeys(["kmod-mt_wifi7", "kmod-warp", "kmod-mediatek_hnat"], "1"))
                if variant == "qmodem-next":
                    pkgs.update(dict.fromkeys(["qmodem", "ndisc6", "rdisc6", "quectel-CM-5G-M"], "1"))
                def verify(p):
                    return components(p, self.pins, driver, variant, "1-r1")
                info = verify(pkgs)
                self.assertEqual(info['modem']['name'], title)
                self.assertEqual(info['modem']['version'], '2.0-r5')
                for bad in ("samba4-server", "luci-i18n-samba4-zh-cn",
                            "modem-pro" if variant != "modem-pro" else "luci-app-mt5700"):
                    with self.assertRaises(ValueError):
                        verify({**pkgs, bad: "1"})
                required = ["kmod-usb-net-cdc-mbim", name, "sing-box", FAN]
                if variant == "qmodem-next":
                    required.extend(("ndisc6", "rdisc6"))
                for missing in required:
                    with self.assertRaises(ValueError):
                        verify({k: v for k, v in pkgs.items() if k != missing})
