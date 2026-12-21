# SPDX-License-Identifier: MIT
"""验证固件轮换的分组、全局排序、上传状态和删除失败行为。"""

import importlib.util
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("retention", ROOT / ".github/scripts/release-retention.py")
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)
CONFIGS = ["H5000M-" + variant for variant in ("qmodem-next", "modem-pro", "mt5700")]


def release(release_id, config, source="immortalwrt-master", day=1, **extra):
    driver = retention.SOURCE_DRIVERS.get(source, "mt76")
    prefix = f"H5000M-{driver}-{config.removeprefix('H5000M-')}"
    tag = f"{config}-{source}-26.11.{day:02d}-08.00.00"
    name = f"{prefix}-202611{day:02d}-080000-sysupgrade.bin"
    return {
        "id": release_id,
        "tag_name": tag,
        "published_at": f"2026-11-{day:02d}T00:00:00Z",
        "draft": False,
        "body": f"{'a' * 64}  {name}\n",
        "assets": [{"name": name, "size": 80000000, "state": "uploaded", "digest": "sha256:" + "a" * 64,
                    "browser_download_url": f"https://github.com/{retention.OTA_REPO}/releases/download/{tag}/{name}"}],
        **extra,
    }


class RetentionTests(unittest.TestCase):
    def test_all_six_groups_keep_three(self):
        builds = []
        for config in CONFIGS:
            for source in ("immortalwrt-master", "chasey-dev-25.12-dev-wifi7"):
                for day in range(1, 6):
                    builds.append(release(len(builds) + 1, config, source, day))
        keep, delete, ignored = retention.plan_releases(builds, CONFIGS)
        self.assertEqual(len(keep), 18)
        self.assertEqual(len(delete), 12)
        self.assertEqual(ignored, [])
        for driver in ("mt76", "mt_wifi7"):
            for config in CONFIGS:
                retained = [r for group, r in keep if group == (driver, config)]
                self.assertEqual([r["published_at"][8:10] for r in retained], ["05", "04", "03"])

    def test_retired_profiles_and_sources_are_not_rotated(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 5)]
        legacy = [release(10, "H5000M-qmodem"), release(11, "H5000M-mt5700m"),
                  release(12, CONFIGS[1], "VIKINGYFY-owrt"), release(13, CONFIGS[2], "chasey-dev-25.12")]
        keep, delete, ignored = retention.plan_releases(builds + legacy, CONFIGS)
        self.assertEqual([r["id"] for _, r in keep], [4, 3, 2])
        self.assertEqual([r["id"] for _, r in delete], [1])
        self.assertEqual(ignored, legacy)

    def test_parallel_sdk_open_releases_have_independent_cleanup(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 5)]
        builds += [release(10+i, CONFIGS[0], "chasey-dev-25.12-dev-wifi7", i) for i in range(1, 5)]
        for driver, first in [("mt76", 1), ("mt_wifi7", 11)]:
            keep, delete, ignored = retention.plan_releases(builds, CONFIGS, CONFIGS[0], driver)
            self.assertEqual([r["id"] for _, r in delete], [first])
            self.assertEqual((len(keep), len(ignored)), (3, 4))

    def test_pagination_sorted_globally_and_duplicates_ignored(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 5)]
        pages = {1: [builds[0], builds[3]], 2: [builds[2], builds[1], builds[3]], 3: []}
        calls = []

        def api(endpoint):
            calls.append(endpoint)
            return pages[int(endpoint.rsplit("=", 1)[1])]

        fetched = retention.fetch_releases("owner/repo", api)
        keep, delete, _ = retention.plan_releases(fetched, CONFIGS)
        self.assertEqual(len(calls), 3)
        self.assertEqual([r["id"] for _, r in keep], [4, 3, 2])
        self.assertEqual([r["id"] for _, r in delete], [1])

    def test_drafts_incomplete_and_unknown_tags_do_not_evict_good_builds(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 4)]
        skipped = [
            release(4, CONFIGS[0], day=4, draft=True),
            release(5, CONFIGS[0], day=5, assets=[]),
            release(6, CONFIGS[0], day=6, assets=[{"name": f"{CONFIGS[0]}-20261106-sysupgrade.bin", "size": 80000000, "state": "starter"}]),
            release(7, CONFIGS[0], day=7, tag_name="stable-mt76-qmodem-next-v1"),
            release(8, CONFIGS[0], day=8, tag_name="unrecognized-build"),
            release(9, CONFIGS[0], source="unrecognized-source", day=9),
            release(10, CONFIGS[0], day=10, assets=[{"name": "wrong-variant-sysupgrade.bin", "size": 80000000, "state": "uploaded"}]),
            release(11, CONFIGS[0], day=11, assets=[{"name": f"{CONFIGS[0]}-20261111-sysupgrade.bin", "size": 0, "state": "uploaded"}]),
        ]
        keep, delete, ignored = retention.plan_releases(builds + skipped, CONFIGS)
        self.assertEqual(len(keep), 3)
        self.assertEqual(delete, [])
        self.assertEqual(ignored, skipped)

    def test_ineligible_images_cannot_evict_valid_releases(self):
        builds = [release(i, CONFIGS[0], day=i, prerelease=True) for i in range(1, 4)]
        skip = [release(4, CONFIGS[0], day=4, body=""),
                release(5, CONFIGS[0], day=5),
                release(6, CONFIGS[0], day=6, tag_name="stable-mt76-qmodem-next-26.11.06-08.00.00")]
        skip[1]["assets"][0]["size"] = 128
        keep, delete, ignored = retention.plan_releases(builds + skip, CONFIGS)
        self.assertEqual((len(keep), delete, ignored), (3, [], skip))
        builds[0]["assets"][0]["digest"] = "sha256:" + "b" * 64
        with self.assertRaisesRegex(ValueError, "digest"):
            retention.plan_releases(builds, CONFIGS)

    def test_publish_fourth_evicts_only_oldest_in_current_profile(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 5)]
        builds += [release(100 + i, CONFIGS[1], day=i) for i in range(1, 5)]
        keep, delete, ignored = retention.plan_releases(builds, CONFIGS, CONFIGS[0])
        self.assertEqual([r["id"] for _, r in keep], [4, 3, 2])
        self.assertEqual([r["id"] for _, r in delete], [1])
        self.assertEqual(len(ignored), 4)

    def test_live_catalog_must_have_rotated_before_deletion(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 5)]
        keep, delete, _ = retention.plan_releases(builds, CONFIGS)
        entries = [retention.parse_development(retention.OTA_REPO, r) for r in builds]
        catalog = {"device": retention.DEVICE, "schema_version": 1, "entries": entries[:3]}
        with self.assertRaisesRegex(ValueError, "线上目录"):
            retention.check_published(keep, delete, catalog)
        catalog["entries"] = entries[1:]
        retention.check_published(keep, delete, catalog)
        catalog["entries"].append(entries[0])
        with self.assertRaisesRegex(ValueError, "线上目录"):
            retention.check_published(keep, delete, catalog)

    def test_invalid_metadata_aborts_before_any_delete(self):
        builds = [release(i, CONFIGS[0], day=i) for i in range(1, 5)]
        builds[-1]["published_at"] = "invalid-date"
        with self.assertRaisesRegex(ValueError, "元数据无效"):
            retention.plan_releases(builds, CONFIGS)
        with self.assertRaises(ValueError):
            retention.plan_releases([], [])
        with self.assertRaises(ValueError):
            retention.plan_releases([], CONFIGS, "H5000M-unknown")

    def test_release_delete_failure_never_deletes_tag(self):
        calls = []

        def api(endpoint, method):
            calls.append((endpoint, method))
            raise subprocess.CalledProcessError(1, ["gh", "api", endpoint])

        with self.assertRaises(subprocess.CalledProcessError):
            retention.apply_deletions("owner/repo", [(("mt76", CONFIGS[0]), release(1, CONFIGS[0]))], api)
        self.assertEqual(calls, [("repos/owner/repo/releases/1", "DELETE")])

    def test_success_removes_release_then_its_tag(self):
        calls = []

        def api(endpoint, method):
            calls.append((endpoint, method))

        build = release(1, CONFIGS[0])
        retention.apply_deletions("owner/repo", [(("mt76", CONFIGS[0]), build)], api)
        self.assertEqual(calls, [
            ("repos/owner/repo/releases/1", "DELETE"),
            (f"repos/owner/repo/git/refs/tags/{build['tag_name']}", "DELETE"),
        ])

    def test_configs_are_real_board_profiles(self):
        self.assertEqual(set(retention.load_configs(ROOT / "Config")), set(CONFIGS))


if __name__ == "__main__":
    unittest.main()
