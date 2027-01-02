import importlib.util
from pathlib import Path
import unittest

path = Path(__file__).parents[1] / ".github/scripts/cache-retention.py"
spec = importlib.util.spec_from_file_location("cache_retention", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def cache(name, i=1, ref='refs/heads/main'):
    n = 64 if name.startswith('wrt-tc-v2-') else 40
    return dict(key=f'{name}-immortalwrt-master-{str(i)*n}', id=i,
                created_at=f'2027-01-0{i}T00:00:00Z', size_in_bytes=500, ref=ref)


class CacheRetentionTests(unittest.TestCase):
    def test_only_replaced_downloads(self):
        items = [cache('wrt-dl'), cache('wrt-dl', 2), cache('wrt-dl', 3, 'refs/heads/dev'),
                 cache('v0-rust-tests'), cache('unknown')]
        keep, delete, ignored = module.retention_plan(items)
        self.assertEqual(delete, items[:1])
        self.assertEqual(keep, items[1:2])
        self.assertEqual(ignored, items[2:])

    def test_legacy_cache_requires_both_new_caches(self):
        old = cache('wrt-tc-mediatek')
        new = cache('wrt-tc-v2-mediatek', 2)
        objects = cache('ccache-v2-mediatek', 3)
        for only in (objects, new):
            self.assertFalse(module.retention_plan([old, only])[1])
        self.assertEqual(module.retention_plan([old, new, objects])[1], [old])
