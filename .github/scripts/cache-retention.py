"""Rotate only known H5000M main-branch caches that have replacements."""
from collections import defaultdict
from datetime import datetime
import argparse
import json
import os
import re
import subprocess

SCOPE = r'(immortalwrt-master|chasey-dev-25\.12-dev-wifi7)'
MANAGED = re.compile(r'(wrt-dl|wrt-tc-v2-mediatek|ccache-v2-mediatek|wrt-tc-mediatek)-'
                     + SCOPE + r'-([0-9a-f]+)')


def cache_group(key):
    match = MANAGED.fullmatch(key)
    if not match:
        return None
    family, source, digest = match.groups()
    if len(digest) != (64 if family == 'wrt-tc-v2-mediatek' else 40):
        return None
    return family, source


def retention_plan(caches):
    groups = defaultdict(list)
    ignored = []
    for c in caches:
        group = cache_group(c['key'])
        if (not group or c['ref'] != 'refs/heads/main' or c['size_in_bytes'] <= 0
                or type(c['id']) is not int or c['id'] <= 0):
            ignored.append(c)
            continue
        groups[group].append(c)
    keep, delete = [], []
    for (family, source), items in groups.items():
        if family == 'wrt-tc-mediatek':
            # Retire the old combined cache only after both replacements exist.
            if all((f, source) in groups for f in ('wrt-tc-v2-mediatek', 'ccache-v2-mediatek')):
                delete.extend(items)
            else:
                keep.extend(items)
            continue
        # Access time can be bumped by fallback restores of superseded keys.
        ordered = sorted(items, key=lambda c: (datetime.fromisoformat(c['created_at']), c['id']), reverse=True)
        keep.append(ordered[0])
        delete.extend(ordered[1:])
    return keep, delete, ignored


def api(repo):
    pages = subprocess.check_output(['gh', 'api', '--paginate', '--jq', '.actions_caches[] | @json',
                                     f'repos/{repo}/actions/caches?per_page=100'], text=True)
    return [json.loads(line) for line in pages.splitlines() if line]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', default=os.environ.get('GITHUB_REPOSITORY'))
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    if not args.repo or not re.fullmatch(r'[\w.-]+/[\w.-]+', args.repo):
        parser.error('需要有效的 --repo')
    keep, delete, ignored = retention_plan(api(args.repo))
    summary = [f'保留 {len(keep)}，待清理 {len(delete)}，未管理 {len(ignored)}']
    for item in keep + delete:
        action = '保留' if item in keep else '删除' if args.apply else '预览删除'
        summary.append(f"- {action} `{item['key']}` ({item['size_in_bytes'] / 2**20:.1f} MiB)")
    if args.apply:
        for item in delete:
            subprocess.run(['gh', 'api', '-X', 'DELETE', '--silent',
                            f"repos/{args.repo}/actions/caches/{item['id']}"], check=True)
    print(*summary, sep='\n')
    if os.getenv('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as out:
            print(*summary, sep='\n', file=out)


if __name__ == '__main__':
    main()
