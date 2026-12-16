#!/bin/bash
# Generate first-boot defaults for both mt76 and the MTK Wi-Fi 7 SDK.
set -euo pipefail
fail() { echo "::error::$*" >&2; exit 1; }
warn() { echo "::warning::$*" >&2; }
WRT_SSID="${WRT_SSID:-OWRT}"
WRT_WORD="${WRT_WORD:-12345678}"
WIFI_ENCRYPTION="${WIFI_ENCRYPTION:-psk-mixed}"
WIFI_COUNTRY="${WIFI_COUNTRY:-CN}"
WIFI_2G_WIDTH="${WIFI_2G_WIDTH:-40}"
WIFI_5G_WIDTH="${WIFI_5G_WIDTH:-160}"
WIFI_ENCRYPTION_UCI="$WIFI_ENCRYPTION"
if [ -f ./package/mtk/drivers/mt_wifi7/Makefile ] || [ -f ./package/mtk/applications/mtwifi-cfg/files/mtwifi.sh ]; then
    case "$WIFI_ENCRYPTION_UCI" in
        psk|psk2|psk-mixed) WIFI_ENCRYPTION_UCI="$WIFI_ENCRYPTION_UCI+ccmp" ;;
    esac
fi

# ===== 出厂无线默认参数（国家 / 频宽 / 加密）=====
# 由 Config/OWRT-DEFAULT.txt 驱动，生成首次启动脚本强制覆盖各驱动栈默认值，
# 保证 2.4G / 5G 频宽、国家码与加密策略出参一致。
# H5000M 使用 WiFi7，2.4G / 5G 的 htmode 均采用 EHT 前缀。
WIFI_2G_HTMODE="EHT${WIFI_2G_WIDTH:-40}"
WIFI_5G_HTMODE="EHT${WIFI_5G_WIDTH:-160}"

# ===== 参数校验：非法值在编译期红掉，而不是产出一台连不上 Wi-Fi 的路由器 =====
# 口径与上游 mac80211.uc 的 preset 校验一致：SSID ≤ 32 字节且无控制字符，
# key 为 8–63 位可打印 ASCII。加密方式此处只校验「裸策略名」，
# +ccmp 后缀由上面的 WIFI_ENCRYPTION_UCI 追加。
validate_wireless() {
	local ssid="$1" key="$2" enc="$3" ctry="$4" w m ssid_bytes key_len
	[ -n "$ssid" ] || fail "Wi-Fi 名称为空：请检查 Config/OWRT-DEFAULT.txt 的 WRT_SSID 或工作流输入 WRT_SSID"

	ssid_bytes="$(printf '%s' "$ssid" | wc -c | tr -d '[:space:]')"
	[ "$ssid_bytes" -le 32 ] ||
		fail "Wi-Fi 名称超过 32 字节（当前 ${ssid_bytes} 字节）：$ssid"
	printf '%s' "$ssid" | LC_ALL=C grep -q '[[:cntrl:]]' &&
		fail "Wi-Fi 名称含控制字符（换行 / 制表符等）：$ssid"

	# uci 配置与生成的 shell 片段都以单引号包裹取值，这两个字符无法安全转义
	case "$ssid" in *\'* | *\\*) fail "Wi-Fi 名称含不支持的字符（' 或 \\）：$ssid" ;; esac
	case "$key" in *\'* | *\\*) fail "Wi-Fi 密码含不支持的字符（' 或 \\）" ;; esac

	if [ "$enc" != "none" ]; then
		key_len="${#key}"
		[ "$key_len" -ge 8 ] && [ "$key_len" -le 63 ] ||
			fail "Wi-Fi 密码长度必须在 8–63 位之间（当前 ${key_len} 位）；仅加密方式为 none 时允许留空"
		printf '%s' "$key" | LC_ALL=C grep -qE '^[ -~]+$' ||
			fail "Wi-Fi 密码含非可打印 ASCII 字符（仅支持 0x20–0x7E）"
	fi

	printf '%s' "$ctry" | grep -qE '^[A-Z]{2}$' ||
		fail "国家 / 地区码必须是 2 位大写字母（当前：$ctry），例如 CN / US / JP"

	case "$enc" in
		none | psk | psk2 | psk-mixed | sae | sae-mixed | \
		psk+ccmp | psk2+ccmp | psk-mixed+ccmp | sae+ccmp | sae-mixed+ccmp | \
		psk+tkip | psk2+tkip | psk-mixed+tkip) ;;
		*) fail "不支持的加密方式：$enc（可选 none / psk / psk2 / psk-mixed / sae / sae-mixed 及其 +ccmp / +tkip 变体）" ;;
	esac

	for w in "$WIFI_2G_WIDTH" "$WIFI_5G_WIDTH"; do
		case "$w" in
			20 | 40 | 80 | 160 | 320) ;;
			*) fail "不支持的频宽：$w（可选 20 / 40 / 80 / 160 / 320，单位 MHz）" ;;
		esac
	done
}

validate_wireless "${WRT_SSID:-OWRT}" "${WRT_WORD:-12345678}" "${WIFI_ENCRYPTION:-psk-mixed}" "${WIFI_COUNTRY:-CN}"

# ===== 上游原生 build-time preset（若上游提供）=====
# 上游读取 preset = cfg.get_all('/etc/config/router-tool')?.defaults，
# 要求 section 名 defaults、类型 wireless，且同时给出 ssid 与 key，
# 否则整份 preset 被判为 null。该接口不覆盖 country / encryption，
# 且 SSID 会被追加 "-2.4G" / "-5.2G" 后缀 —— 真正的一致性由下面的
# uci-defaults 保证，这里只是把上游默认值也拉齐。
WIFI_UC_FOR_PRESET="./package/network/config/wifi-scripts/files/lib/wifi/mac80211.uc"
if [ -f "$WIFI_UC_FOR_PRESET" ] && grep -q "router-tool" "$WIFI_UC_FOR_PRESET"; then
	if [ "${WIFI_ENCRYPTION:-psk-mixed}" = "none" ]; then
		warn "加密方式为 none：上游 preset 要求必须提供 key，已跳过 router-tool（由 uci-defaults 处理）"
	else
		mkdir -p ./files/etc/config
		{
			echo "# 由 Scripts/Seed-Factory-Defaults.sh 构建期生成，勿手改"
			echo "# 上游 mac80211.uc 通过 cfg.get_all('/etc/config/router-tool').defaults 读取"
			echo "config wireless 'defaults'"
			printf "\toption ssid '%s'\n" "${WRT_SSID:-OWRT}"
			printf "\toption key '%s'\n" "${WRT_WORD:-12345678}"
		} > ./files/etc/config/router-tool
		echo "router-tool preset written: ssid=${WRT_SSID:-OWRT}"
	fi
fi

# ===== 权威注入：首启 uci-defaults =====
# 99zz- 排在目标板的其他无线初始化脚本之后。
# 另外原来固定遍历 radio0/radio1、default_radio0/default_radio1：
#   - 机型的 section 名不是这四种时（radio2 / default_radio2）注入会漏；
#   - /etc/config/wireless 存在但没有 radio 时，uci set 会凭空造出
#     幽灵 wifi-device section。
# 改为按实际存在的 section 遍历，两类问题一并解决。
WIFI_DEFAULTS_DIR="./files/etc/uci-defaults"
mkdir -p "$WIFI_DEFAULTS_DIR"
WIFI_SEED="$WIFI_DEFAULTS_DIR/99zz-wifi-defaults"
cat > "$WIFI_SEED" <<EOF
#!/bin/sh
# SPDX-License-Identifier: MIT
# 出厂默认无线参数：构建时由 Scripts/Seed-Factory-Defaults.sh 依据 Config/OWRT-DEFAULT.txt 生成
WIFI_SSID='${WRT_SSID:-OWRT}'
WIFI_KEY='${WRT_WORD:-12345678}'
WIFI_ENCRYPTION='$WIFI_ENCRYPTION_UCI'
WIFI_2G_WIDTH='$WIFI_2G_HTMODE'
WIFI_5G_WIDTH='$WIFI_5G_HTMODE'
WIFI_COUNTRY='${WIFI_COUNTRY:-CN}'
SIGNATURE="\$WIFI_SSID|\$WIFI_KEY|\$WIFI_ENCRYPTION|\$WIFI_2G_WIDTH|\$WIFI_5G_WIDTH|\$WIFI_COUNTRY"
MARKER='/etc/wireless-factory-defaults'

# 不再检查 /etc/config/wireless 是否存在：uci show 本身就能判定，
# 多一条硬路径判断只会多一个静默退出的分支（uci-defaults 之间按文件名字典序
# 执行，配置是否已生成取决于目标板的 wifi-detect 脚本，不该在这里赌）。
command -v uci >/dev/null 2>&1 || exit 0
uci -q show wireless 2>/dev/null | grep -q '=wifi-device\$' || exit 1

# 旧客户端没有种子标记，但保留配置刷写会恢复 keep_config=1。
# 这条升级路径沿用用户配置；全新刷写的固件预设始终为 0。
if [ "\$(uci -q get online-upgrade.settings.keep_config)" = '1' ]; then
	printf '%s' "\$SIGNATURE" > "\$MARKER"
	exit 0
fi

# 幂等：默认值未变则不覆盖，保留用户在 LuCI 里的修改；
# 改了 Config/OWRT-DEFAULT.txt（签名变化）才重新种子。
if [ -f "\$MARKER" ] && [ "\$(cat "\$MARKER" 2>/dev/null)" = "\$SIGNATURE" ]; then
	exit 0
fi

# radio 级：国家码 + 频宽（只改真实存在的 wifi-device，避免造出幽灵 section）。
# 6GHz 跳过：地区管制与 320MHz 需单独规划，强行覆盖可能让 6G 射频起不来。
for radio in \$(uci -q show wireless 2>/dev/null | sed -n 's/^wireless\.\([^.=]*\)=wifi-device\$/\1/p'); do
	case "\$(uci -q get wireless.\$radio.band 2>/dev/null)" in
		2g) uci -q set wireless.\$radio.htmode="\$WIFI_2G_WIDTH" ;;
		5g) uci -q set wireless.\$radio.htmode="\$WIFI_5G_WIDTH" ;;
		*) continue ;;
	esac
	uci -q set wireless.\$radio.country="\$WIFI_COUNTRY"
done

# iface 级：SSID / 加密 / 密码（仅 AP 模式，STA / mesh 不动）
for def in \$(uci -q show wireless 2>/dev/null | sed -n 's/^wireless\.\([^.=]*\)=wifi-iface\$/\1/p'); do
	[ "\$(uci -q get wireless.\$def.mode 2>/dev/null)" = "ap" ] || continue
	uci -q set wireless.\$def.ssid="\$WIFI_SSID"
	uci -q set wireless.\$def.encryption="\$WIFI_ENCRYPTION"
	if [ "\$WIFI_ENCRYPTION" = "none" ]; then
		uci -q delete wireless.\$def.key
	else
		uci -q set wireless.\$def.key="\$WIFI_KEY"
	fi
	uci -q set wireless.\$def.disabled=0
done

uci -q commit wireless || exit 1
printf '%s' "\$SIGNATURE" > "\$MARKER"
exit 0
EOF
chmod +x "$WIFI_SEED"
echo "wifi defaults injected: 2G=${WIFI_2G_HTMODE} 5G=${WIFI_5G_HTMODE} country=${WIFI_COUNTRY:-CN} encryption=${WIFI_ENCRYPTION_UCI}"

# 首启种子标记需要随配置备份，否则下一次保留配置升级会重置 Wi-Fi。
mkdir -p ./files/lib/upgrade/keep.d
printf '%s\n' /etc/wireless-factory-defaults /etc/ntp-factory-defaults \
	> ./files/lib/upgrade/keep.d/h5000m-defaults

NTP_SERVERS="${NTP_SERVERS:-ntp.tencent.com ntp.aliyun.com time.cloudflare.com}"
for server in $NTP_SERVERS; do
	[[ "$server" =~ ^[A-Za-z0-9][A-Za-z0-9.-]*$ ]] || fail "非法 NTP 服务器：$server"
done
[[ "${WRT_TIMEZONE:-CST-8}" =~ ^[A-Za-z0-9:+-]+$ ]] || fail '非法 POSIX 时区'
[[ "${WRT_ZONENAME:-Asia/Shanghai}" =~ ^[A-Za-z0-9/_+-]+$ ]] || fail '非法时区名称'
cat > "$WIFI_DEFAULTS_DIR/99zz-ntp-defaults" <<EOF
#!/bin/sh
NTP_SERVERS='$NTP_SERVERS'
TIMEZONE='${WRT_TIMEZONE:-CST-8}'
ZONENAME='${WRT_ZONENAME:-Asia/Shanghai}'
MARKER='/etc/ntp-factory-defaults'
SIGNATURE="\$NTP_SERVERS|\$TIMEZONE|\$ZONENAME"
if [ "\$(uci -q get online-upgrade.settings.keep_config)" = '1' ]; then
	printf '%s' "\$SIGNATURE" > "\$MARKER"
	exit 0
fi
[ ! -f "\$MARKER" ] || [ "\$(cat "\$MARKER")" != "\$SIGNATURE" ] || exit 0
uci -q show system >/dev/null 2>&1 || exit 1
uci -q get system.ntp >/dev/null 2>&1 || uci set system.ntp=timeserver
uci -q delete system.ntp.server
uci -q delete system.ntp.use_dhcp
for server in \$NTP_SERVERS; do
	uci add_list "system.ntp.server=\$server" || exit 1
done
uci set system.ntp.enabled=1
uci set system.ntp.enable_server=0
uci set "system.@system[0].timezone=\$TIMEZONE"
uci set "system.@system[0].zonename=\$ZONENAME"
uci commit system || exit 1
printf '%s' "\$SIGNATURE" > "\$MARKER"
exit 0
EOF
chmod +x "$WIFI_DEFAULTS_DIR/99zz-ntp-defaults"
