#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# 只推进 ota-data，保持 main 和工作树不变。并发写入由非强制 push 检出。
set -euo pipefail
output="${1:?请指定站点目录}/catalog.json"
ref=refs/heads/ota-data
mkdir -p "$(dirname "$output")"
remote="$(git ls-remote --heads origin "$ref")"
parent=()
old_blob=''
if [[ -n "$remote" ]]; then
    git fetch --no-tags --depth=1 origin "$ref"
    head="$(git rev-parse FETCH_HEAD)"
    parent=(-p "$head")
    old_blob="$(git rev-parse "$head:catalog.json")"
    git show "$head:catalog.json" > "$output"
fi

python3 ota/scripts/catalog.py --output "$output"
blob="$(git hash-object -w "$output")"
if [[ "$blob" == "$old_blob" ]]; then
    echo "目录没有变化，跳过提交"
    exit 0
fi
tree="$(printf '100644 blob %s\tcatalog.json\n' "$blob" | git mktree)"
commit="$(git -c user.name='github-actions[bot]' \
    -c user.email='41898282+github-actions[bot]@users.noreply.github.com' \
    commit-tree "$tree" "${parent[@]}" -m 'chore: refresh H5000M firmware catalog')"
git push origin "$commit:$ref"
