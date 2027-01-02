# SPDX-License-Identifier: MIT
import importlib.util
from pathlib import Path
import unittest


path = Path(__file__).parents[1] / ".github/scripts/cache-retention.py"
spec = importlib.util.spec_from_file_location("cache_retention", path)
cache_retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cache_retention)


class CacheRetentionTests(unittest.TestCase):
    def cache(self, key, accessed):
        return {"id": len(key), "key": key, "size_in_bytes": 1, "last_accessed_at": accessed, "created_at": accessed}

    def test_keeps_two_per_managed_family_and_ignores_unknown(self):
        caches = [
            self.cache("wrt-tc-v2-mediatek-immortalwrt-master-a", "2027-01-01"),
            self.cache("wrt-tc-v2-mediatek-immortalwrt-master-b", "2027-01-02"),
            self.cache("wrt-tc-v2-mediatek-immortalwrt-master-c", "2027-01-03"),
            self.cache("other-cache", "2027-01-04"),
        ]
        keep, delete, ignored = cache_retention.retention_plan(caches)
        self.assertEqual([item[1]["key"] for item in keep], [caches[2]["key"], caches[1]["key"]])
        self.assertEqual([item[1]["key"] for item in delete], [caches[0]["key"]])
        self.assertEqual([item["key"] for item in ignored], ["other-cache"])

    def test_groups_rust_caches_by_component(self):
        keys = [
            "v0-rust-online-upgrade-Linux-x64-a",
            "v0-rust-online-upgrade-Linux-x64-b",
            "v0-rust-mt5700-Linux-x64-a",
        ]
        self.assertEqual(cache_retention.cache_group(keys[0]), "v0-rust-online")
        self.assertNotEqual(cache_retention.cache_group(keys[0]), cache_retention.cache_group(keys[2]))


if __name__ == "__main__":
    unittest.main()
