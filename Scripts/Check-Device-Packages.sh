#!/bin/bash
# SPDX-License-Identifier: MIT
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$SCRIPT_DIR/H5000M-Profiles.sh"
h5000m_profile "${1:?configuration is required}"
BUILD_ROOT="$(cd "${2:?OpenWrt directory is required}" && pwd)"

if [ "${WRT_DRIVER:-}" = mt_wifi7 ]; then
	H5000M_SDK_SOURCE="$BUILD_ROOT" python3 -m unittest discover -s "$SCRIPT_DIR/../tests" -p 'test_mtk_wifi7.py' -v
fi

if [ "$H5000M_RUST_FAN" = 1 ]; then
	(
		cd "$BUILD_ROOT/package/luci-app-h5000m-fancontrol"
		node tests/frontend-smoke.js
		node scripts/i18n-audit.js
		sh tests/test-uci-defaults.sh
		sh tests/test-kernel-safety.sh
		sh tests/test-packaging.sh
	)
fi

case "$WRT_VARIANT" in
	mt5700)
		(
			cd "$BUILD_ROOT/package/luci-app-mt5700"
			node tests/static-check.js
			for test in tests/*-test.js; do node "$test"; done
		)
		;;
esac
