#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# 计算可复用的 OpenWrt 工具链、ccache 和下载缓存键。
# 工具链键只绑定真正影响宿主工具链的源码内容、目标和配置，不让无关的
# 上游提交制造一份新缓存。ccache 单独滚动，避免编译对象和工具链互相污染。
set -euo pipefail

ROOT="${GITHUB_WORKSPACE:?GITHUB_WORKSPACE is required}"
WRT_ROOT="$ROOT/wrt"

hash_inputs() {
	local path
	(
		cd "$WRT_ROOT"
		for path in "$@"; do
			[ -e "$path" ] || continue
			printf 'PATH:%s\n' "$path"
			tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
				-cf - -- "$path"
		done
	) | sha256sum | cut -d' ' -f1
}

host_fingerprint="$({
		uname -sm
		cat /etc/os-release 2>/dev/null || true
		gcc -dumpfullversion 2>/dev/null || true
		ldd --version 2>&1 | head -n1 || true
		llvm-config --version 2>/dev/null || true
	} | sha256sum | cut -d' ' -f1)"

source_digest="$({
		echo "$host_fingerprint"
		hash_inputs Makefile rules.mk Config.in config include tools toolchain \
			target/linux/generic "target/linux/$WRT_TARGET"
		for file in \
			"$ROOT/Config/GENERAL.txt" \
			"$ROOT/Config/H5000M.txt" \
			"$ROOT/Config/${WRT_DRIVER}.txt" \
			"$ROOT/Config/${WRT_VARIANT_CONFIG}"; do
			[ -f "$file" ] && sha256sum "$file"
		done
	} | sha256sum | cut -d' ' -f1)"

scope="${WRT_TARGET}-${WRT_INFO}-${WRT_BRANCH}"
toolchain_key="wrt-tc-v2-${scope}-${source_digest}"
ccache_key="ccache-v2-${scope}-${WRT_HASH}"
download_key="wrt-dl-v2-${WRT_INFO}-${WRT_BRANCH}-${WRT_HASH}"

if [ -n "${GITHUB_ENV:-}" ]; then
	{
		echo "WRT_TOOLCHAIN_CACHE_KEY=$toolchain_key"
		echo "WRT_CCACHE_CACHE_KEY=$ccache_key"
		echo "WRT_DOWNLOAD_CACHE_KEY=$download_key"
	} >> "$GITHUB_ENV"
fi
printf 'toolchain=%s\nccache=%s\ndownload=%s\n' "$toolchain_key" "$ccache_key" "$download_key"
