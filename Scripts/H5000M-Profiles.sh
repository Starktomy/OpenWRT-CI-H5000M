#!/bin/bash
# SPDX-License-Identifier: MIT
# H5000M 构建方案的唯一映射；供工作流、包选择与验证共用。

h5000m_profile() {
	case "${1:-}" in
		H5000M-qmodem-next)
			WRT_VARIANT=qmodem-next
			WRT_VARIANT_CONFIG=QMODEM-NEXT.txt
			H5000M_FANCONTROL_REPO=LianXia233/luci-app-h5000m-fancontrol
			;;
		H5000M-modem-pro)
			WRT_VARIANT=modem-pro
			WRT_VARIANT_CONFIG=MODEM-PRO.txt
			H5000M_FANCONTROL_REPO=FAN789/luci-app-h5000m-fancontrol
			;;
		H5000M-mt5700)
			WRT_VARIANT=mt5700
			WRT_VARIANT_CONFIG=MT5700.txt
			H5000M_FANCONTROL_REPO=LianXia233/luci-app-h5000m-fancontrol
			;;
		*)
			echo "::error::不支持的 H5000M 配置 '${1:-}'" >&2
			return 1
			;;
	esac
	H5000M_RUST_FAN=0
	if [ "$H5000M_FANCONTROL_REPO" = LianXia233/luci-app-h5000m-fancontrol ]; then
		H5000M_RUST_FAN=1
	fi
	export WRT_VARIANT WRT_VARIANT_CONFIG H5000M_FANCONTROL_REPO H5000M_RUST_FAN
}

h5000m_driver() {
	case "${1:-}" in
		mt76)
			WRT_SOURCE=immortalwrt/immortalwrt
			WRT_BRANCH=master
			WRT_KERNEL=6.18
			;;
		mt_wifi7)
			WRT_SOURCE=chasey-dev/immortalwrt-mt798x-rebase
			WRT_BRANCH=25.12-dev-wifi7
			WRT_KERNEL=6.12
			;;
		*)
			echo "::error::不支持的无线驱动 '${1:-}'" >&2
			return 1
			;;
	esac
	WRT_REPO="https://github.com/$WRT_SOURCE.git"
	export WRT_SOURCE WRT_BRANCH WRT_KERNEL WRT_REPO
}
