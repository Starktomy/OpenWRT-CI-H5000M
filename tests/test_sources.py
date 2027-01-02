from pathlib import Path
import sys
import unittest
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Scripts'))
import sources


class SourcesTests(unittest.TestCase):
    def test_themes_and_exclusive_modems(self):
        for driver in ['mt76', 'mt_wifi7']:
            for variant, required in sources.MODEMS.items():
                chosen = set(sources.selected(driver, variant))
                self.assertLessEqual({'vantage', 'aurora', 'diskmanager',
                                      'easytier', 'partexp', 'viking', sources.FAN}, chosen)
                self.assertEqual(set(sum(sources.MODEMS.values(), ())) & chosen, set(required))
                self.assertFalse(chosen & {'passwall', 'openclash', 'qbittorrent', 'nikki', 'momo'})

    def test_discovery_settings_are_limited_to_next_for_both_drivers(self):
        config = sources.CONFIG
        for key in ('ndisc6', 'rdisc6'):
            symbol = f'CONFIG_PACKAGE_qmodem_INCLUDE_{key}'
            self.assertEqual(sources.parse_config(config / 'QMODEM-NEXT.txt')[symbol], 'y')
            for file in ('mt76.txt', 'mt_wifi7.txt', 'H5000M.txt', 'GENERAL.txt'):
                self.assertNotIn(symbol, sources.parse_config(config / file))

    def test_aurora_uses_one_checkout_without_other_packages(self):
        def fixture(pin, directory):
            for rel in [*sources.AURORA_PATHS, 'themes/luci-theme-shadcn', '.github/fixtures/test']:
                folder = directory / rel
                folder.mkdir(parents=True)
                (folder / 'Makefile').touch()
        with tempfile.TemporaryDirectory() as wd, patch.object(sources, 'checkout', side_effect=fixture) as clone:
            sources.checkout_package('aurora', {}, Path(wd))
            self.assertEqual(clone.call_count, 1)
            self.assertEqual({p.name for p in Path(wd).iterdir()},
                             {'luci-theme-aurora', 'luci-app-aurora-config'})

    def test_manual_requests_and_override(self):
        entries = sources.selected('mt76', 'modem-pro',
            r'CONFIG_PACKAGE_luci-app-passwall2=y\nCONFIG_PACKAGE_qt6base=m\nCONFIG_PACKAGE_luci-app-partexp=n')
        self.assertIn('passwall2', entries)
        self.assertIn('qbittorrent', entries)
        self.assertNotIn('passwall', entries)
        self.assertNotIn('partexp', entries)

    def test_default_and_named_feed(self):
        refs = sources.feeds('src-git luci https://github.com/immortalwrt/luci.git;openwrt-25.12\n'
                             'src-git video https://github.com/openwrt/video.git\n')
        self.assertEqual(refs['feed-luci'], ('immortalwrt/luci', 'openwrt-25.12'))
        self.assertEqual(refs['feed-video'], ('openwrt/video', None))
