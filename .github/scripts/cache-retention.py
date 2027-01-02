#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""保守地轮换 Actions 缓存，避免全量清空导致下一轮冷启动。"""

import argparse
import json
import os
import subprocess
from collections import defaultdict


def cache_group(key):
    if key.startswith(("wrt-tc-v2-", "wrt-dl-v2-", "ccache-v2-")):
        return key.rsplit("-", 1)[0]
    if key.startswith("v0-rust-"):
        return "-".join(key.split("-")[:3])
    return None


def retention_plan(caches, keep=2):
    groups = defaultdict(list)
    ignored = []
    for cache in caches:
        group = cache_group(cache.get("key", ""))
        if group is None:
            ignored.append(cache)
        else:
            groups[group].append(cache)
    delete = []
    retain = []
    for group, items in groups.items():
        ordered = sorted(items, key=lambda item: (item.get("last_accessed_at", ""), item.get("created_at", "")), reverse=True)
        retain.extend((group, item) for item in ordered[:keep])
        delete.extend((group, item) for item in ordered[keep:])
    return retain, delete, ignored


def api(repo):
    result = subprocess.run(
        ["gh", "api", "--paginate", "--slurp", f"repos/{repo}/actions/caches?per_page=100"],
        check=True, capture_output=True, text=True,
    )
    pages = json.loads(result.stdout)
    return [cache for page in pages for cache in page.get("actions_caches", [])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"), required=False)
    parser.add_argument("--keep", type=int, default=2)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if not args.repo or args.keep < 1:
        parser.error("需要有效的 --repo 和正数 --keep")
    caches = api(args.repo)
    retain, delete, ignored = retention_plan(caches, args.keep)
    print(f"{'APPLY' if args.apply else 'PREVIEW'}: 保留 {len(retain)}，{'删除' if args.apply else '计划删除'} {len(delete)}，未管理 {len(ignored)}")
    for group, cache in retain:
        print(f"[keep] {group}: {cache['key']} ({cache['size_in_bytes']} bytes)")
    for group, cache in delete:
        print(f"[{'delete' if args.apply else 'would-delete'}] {group}: {cache['key']} ({cache['size_in_bytes']} bytes)")
    if args.apply:
        for _, cache in delete:
            subprocess.run(
                ["gh", "api", "-X", "DELETE", f"repos/{args.repo}/actions/caches/{cache['id']}", "--silent"],
                check=True,
            )


if __name__ == "__main__":
    main()
