#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (C) 2026 VIKINGYFY
"""defconfig 硬断言：阻止 QModem / 前端 / 驱动 / 设备配置被静默丢弃。

用法（CI 与本地均可）：
    python3 Scripts/check_defconfig.py \
        --driver mt76 --config wrt/.config \
        --requested wrt/.config.requested \
        --variant qmodem-next \
        --name H5000M-qmodem-next

检查内容：
1. 合并后、defconfig 前的每个 CONFIG_*=y 必须在 defconfig 后仍为 y；
2. QModem 变体：核心、通用 QMI 驱动、SEAL、短信栈、通用界面必须存在，
   且不得混入厂商 QMI 驱动；
3. 传统 / Next 前端互斥，Next 的 qmodem-smsd / sms-forwarder-next 必须存在；
4. Modem Pro：modem-pro 必须存在，且不得出现任何 QModem 组件；
5. MT5700 仅启用所选插件、翻译与 RPC 依赖；
6. 校验 H5000M 设备符号与专有插件。
"""

import argparse
import re
import sys

SYMBOL_RE = re.compile(r"^(CONFIG_\S+?)=(.*)$")
UNSET_RE = re.compile(r"^# (CONFIG_\S+) is not set$")


def parse_config(path):
    values = {}
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.strip()
            if not line:
                continue
            match = SYMBOL_RE.match(line)
            if match:
                values[match.group(1)] = match.group(2)
                continue
            match = UNSET_RE.match(line)
            if match:
                values[match.group(1)] = "n"
    return values


class Checker:
    def __init__(self, name, variant, actual, requested, driver):
        self.driver = driver
        self.name = name
        self.variant = variant
        self.actual = actual
        self.requested = requested
        self.errors = []

    def require(self, symbol, reason):
        value = self.actual.get(symbol)
        if value != "y":
            self.errors.append(
                f"{symbol} 应为 y，实际为 {value or '<缺失>'}（{reason}）"
            )

    def forbid(self, symbol, reason):
        value = self.actual.get(symbol)
        if value == "y":
            self.errors.append(f"{symbol} 不应编入固件，实际为 y（{reason}）")

    def check_mtk_wifi7(self):
        for name in (
            "kmod-mt_wifi7", "kmod-mt_wifi_osal", "kmod-mt_hwifi", "kmod-mt7992",
            "kmod-mediatek_hnat", "kmod-warp", "kmod-mt798x-2p5g-phy",
            "mtwifi-cfg-ucode", "iwinfo-ucode", "wifi-profile", "hnat-detect",
            "luci-app-mtwifi-cfg", "luci-app-turboacc-mtk", "wpad-openssl",
            "kmod-usb-net-qmi-wwan", "kmod-usb-net-cdc-mbim",
            "kmod-usb-net-cdc-ether", "kmod-usb-net-cdc-ncm", "kmod-usb-net-rndis",
        ):
            self.require(f"CONFIG_PACKAGE_{name}", "H5000M SDK 无线、加速与 USB 5G 配套")
        for name in (
            "kmod-mt76", "kmod-mt76-core", "kmod-mt76-connac", "kmod-mt7996e",
            "kmod-mt7992-23-firmware", "kmod-mt_wifi", "kmod-mt_wifi_cmn",
            "mtwifi-cfg", "iwinfo", "luci-app-turboacc",
        ):
            symbol = f"CONFIG_PACKAGE_{name}"
            if self.actual.get(symbol) in ("y", "m"):
                self.errors.append(f"{symbol} 与所选 SDK 无线/加速栈冲突")
        for symbol, expected in {
            "CONFIG_WARP_CONFIG_MODE": "1",
            "CONFIG_WARP_VERSION": '"3_1"',
            "CONFIG_WARP_CHIPSET": '"mt7987"',
            "CONFIG_MTK_HWIFI_MT7992_RRO_MODE": "5",
            "CONFIG_MTK_WIFI7_SKU_TYPE": '"BE5040"',
            "CONFIG_first_card_name": '"MT7992"',
            "CONFIG_first_card_profile_path": '"/etc/wireless/mediatek/mt7992.5040.1.dat"',
            "CONFIG_first_card_EEPROM_offset": '"0x0"',
            "CONFIG_first_card_EEPROM_size": '"0x1e00"',
            "CONFIG_first_card_EEPROM_def_bin_path": '"/lib/firmware/MT7991_MT7976_EEPROM_BE5040_iPAiLNA.bin"',
        }.items():
            if self.actual.get(symbol) != expected:
                self.errors.append(f"{symbol} 应为 {expected}，实际为 {self.actual.get(symbol, '<缺失>')}")

    def check_requested(self):
        dropped = []
        for symbol, value in self.requested.items():
            if value != "y":
                continue
            if self.actual.get(symbol) != "y":
                dropped.append(
                    f"{symbol}: 请求 y -> 实际 {self.actual.get(symbol, '<缺失>')}"
                )
        for line in sorted(dropped):
            self.errors.append(f"配置被 defconfig 静默丢弃：{line}")

    def check_variant(self):
        variants = ("qmodem-next", "modem-pro", "mt5700")
        if self.variant not in variants:
            self.errors.append(f"不支持的模组方案：{self.variant}")
            return
        if self.name != f"H5000M-{self.variant}":
            self.errors.append("配置名与模组方案不一致")

        for variant, symbol in (
            ("modem-pro", "CONFIG_PACKAGE_modem-pro"),
            ("mt5700", "CONFIG_PACKAGE_luci-app-mt5700"),
        ):
            if self.variant != variant:
                self.forbid(symbol, "不同模组管理方案不能同时占用 AT 串口")

        for package in ("luci-app-mt5700m", "mt5700m-transport", "luci-app-qmodem"):
            self.forbid("CONFIG_PACKAGE_" + package, "已停止构建的模组方案")

        if self.variant == "mt5700":
            self.require(f"CONFIG_PACKAGE_luci-app-{self.variant}", "所选独立模组管理插件")
            self.require(f"CONFIG_PACKAGE_luci-i18n-{self.variant}-zh-cn", "配套中文翻译")
            self.require("CONFIG_PACKAGE_kmod-usb-serial-option", "模组 AT 串口")
            self.require("CONFIG_PACKAGE_kmod-usb-net-cdc-ncm", "蜂窝 NCM 数据接口")
            self.require("CONFIG_PACKAGE_odhcp6c", "蜂窝 IPv6")
            for symbol in (
                "qmodem", "luci-app-qmodem", "luci-app-qmodem-next",
                "luci-app-qmodem-generic", "luci-i18n-qmodem-zh-cn",
                "ubus-at-daemon", "sms-tool", "sms-tool_q", "sms-forwarder-next",
                "qmodem-smsd", "qmodem-sipd", "quectel-CM-5G-M",
            ):
                self.forbid(f"CONFIG_PACKAGE_{symbol}", "独立插件必须与 QModem 隔离")
            self.require("CONFIG_BUSYBOX_CONFIG_NC", "LuCI RPC 到本地 Rust 后端")
            self.require("CONFIG_BUSYBOX_CONFIG_TIMEOUT", "本地 RPC 请求超时")
            return

        if self.variant == "modem-pro":
            self.require("CONFIG_PACKAGE_modem-pro", "Modem Pro 唯一模组管理包")
            self.require("CONFIG_MODEM_PRO_HOST_RUST", "宿主 rustup 直编开关")
            self.require("CONFIG_PACKAGE_kmod-usb-net-qmi-wwan", "Modem Pro QMI 拨号")

            qmodem_symbols = [
                "CONFIG_PACKAGE_qmodem",
                "CONFIG_PACKAGE_luci-app-qmodem",
                "CONFIG_PACKAGE_luci-app-qmodem-next",
                "CONFIG_PACKAGE_luci-app-qmodem-generic",
                "CONFIG_PACKAGE_luci-i18n-qmodem-zh-cn",
                "CONFIG_PACKAGE_sms-forwarder-next",
                "CONFIG_PACKAGE_qmodem-smsd",
                "CONFIG_PACKAGE_qmodem-sipd",
                "CONFIG_PACKAGE_ubus-at-daemon",
                "CONFIG_PACKAGE_sms-tool",
                "CONFIG_PACKAGE_sms-tool_q",
                "CONFIG_PACKAGE_quectel-CM-5G-M",
            ]
            for symbol in qmodem_symbols:
                self.forbid(symbol, "Modem Pro 必须与 QModem 生态隔离")
            return

        common = [
            ("CONFIG_PACKAGE_qmodem", "QModem 核心包"),
            ("CONFIG_PACKAGE_qmodem_INCLUDE_generic-qmi-wwan", "必须选择通用 QMI 驱动"),
            ("CONFIG_PACKAGE_ndisc6", "QModem IPv6 邻居发现"),
            ("CONFIG_PACKAGE_qmodem_INCLUDE_SEAL", "上游默认启用 SEAL，显式固定"),
            ("CONFIG_PACKAGE_qmodem_USE_TOM_CUSTOMIZED_QUECTEL_CM", "拨号 CM 选择"),
            ("CONFIG_PACKAGE_kmod-usb-net-qmi-wwan", "通用 QMI WWAN 驱动"),
            ("CONFIG_PACKAGE_kmod-usb-acm", "QModem 硬依赖"),
            ("CONFIG_PACKAGE_kmod-usb-serial-qualcomm", "QModem 硬依赖"),
            ("CONFIG_PACKAGE_kmod-usb-serial-option", "模组 AT 串口"),
            ("CONFIG_PACKAGE_ubus-at-daemon", "QModem AT ubus 守护进程"),
            ("CONFIG_PACKAGE_sms-tool", "短信工具"),
            ("CONFIG_PACKAGE_sms-tool_q", "QModem 短信工具"),
            ("CONFIG_PACKAGE_quectel-CM-5G-M", "Tom 定制 Quectel CM"),
            ("CONFIG_PACKAGE_luci-app-qmodem-generic", "通用 QModem 管理界面"),
        ]
        if self.driver == "mt76":
            common.insert(2, ("CONFIG_PACKAGE_rdisc6", "开源驱动 QModem IPv6 路由发现"))
        for symbol, reason in common:
            self.require(symbol, reason)

        # 厂商 QMI 驱动与通用驱动提供同名 qmi_wwan.ko，不能同时进固件
        for symbol in (
            "CONFIG_PACKAGE_kmod-qmi_wwan_q",
            "CONFIG_PACKAGE_kmod-qmi_wwan_f",
            "CONFIG_PACKAGE_kmod-qmi_wwan_s",
        ):
            self.forbid(symbol, "已选择通用 QMI，厂商驱动会造成同名模块冲突")

        self.require("CONFIG_PACKAGE_luci-app-qmodem-next", "Next LuCI 前端")
        self.require("CONFIG_PACKAGE_qmodem-smsd", "Next 短信守护进程")
        self.require("CONFIG_PACKAGE_sms-forwarder-next", "Next 短信转发")
        self.forbid("CONFIG_PACKAGE_luci-app-qmodem", "传统 / Next 前端互斥")
        self.forbid("CONFIG_PACKAGE_luci-i18n-qmodem-zh-cn", "传统前端翻译不应编入 Next")
        self.forbid("CONFIG_PACKAGE_qmodem-sipd", "qmodem-sipd 仅为 RECOMMENDS")

    def check_device(self):
        for key, expected in (("CONFIG_TARGET_BOARD", '"mediatek"'), ("CONFIG_TARGET_SUBTARGET", '"filogic"')):
            if self.actual.get(key) != expected:
                self.errors.append(f"{key} 应为 {expected}")
        for symbol, value in self.actual.items():
            if value in ("y", "m") and (
                symbol.startswith("CONFIG_PACKAGE_samba4")
                or symbol == "CONFIG_PACKAGE_luci-app-samba4"
                or symbol.startswith("CONFIG_PACKAGE_luci-i18n-samba4-")
            ):
                self.errors.append(f"{symbol} 不应编入固件：所有方案禁用 Samba4")
        self.require("CONFIG_TARGET_MULTI_PROFILE", "按设备选择 profile 所必需")

        if self.name in ("H5000M-qmodem-next", "H5000M-modem-pro", "H5000M-mt5700"):
            self.require(
                "CONFIG_TARGET_DEVICE_mediatek_filogic_DEVICE_hiveton_h5000m",
                "H5000M 设备 profile",
            )
            self.require("CONFIG_PACKAGE_kmod-cryptodev", "H5000M 内核调整")
            self.require("CONFIG_PACKAGE_kmod-tls", "H5000M 内核调整")
            self.require("CONFIG_PACKAGE_luci-app-h5000m-fancontrol", "H5000M 风扇控制")
            self.require("CONFIG_PACKAGE_luci-app-h5000m-netmode", "H5000M 网络模式")
        else:
            self.errors.append(f"不支持的 H5000M 配置：{self.name}")

    def run(self):
        self.check_requested()
        self.check_variant()
        self.check_device()
        if self.driver == "mt_wifi7":
            self.check_mtk_wifi7()
            self.require("CONFIG_PACKAGE_kmod-input-core", "SDK 输入驱动")
        else:
            self.require("CONFIG_PACKAGE_input-support", "主线输入设备门控")
            self.require("CONFIG_PACKAGE_audio-support", "主线音频门控")
            for package in ("kmod-mt_wifi7", "kmod-mt_hwifi", "kmod-mediatek_hnat", "kmod-warp"):
                self.forbid("CONFIG_PACKAGE_" + package, "开源驱动不能混装 SDK 无线或加速栈")
        return self.errors


def main():
    parser = argparse.ArgumentParser(description="Validate defconfig result for this repository")
    parser.add_argument("--config", required=True, help="defconfig 之后的 .config")
    parser.add_argument("--requested", required=True, help="defconfig 之前合并出的 .config")
    parser.add_argument("--driver", required=True, choices=["mt76", "mt_wifi7"])
    parser.add_argument("--variant", required=True, choices=["qmodem-next", "modem-pro", "mt5700"])
    parser.add_argument("--name", required=True, help="配置名，如 H5000M-qmodem-next")
    args = parser.parse_args()

    actual = parse_config(args.config)
    requested = parse_config(args.requested)

    print(
        f"config={args.name} variant={args.variant} "
        f"requested={sum(1 for v in requested.values() if v == 'y')} y-symbols, "
        f"actual={sum(1 for v in actual.values() if v == 'y')} y-symbols"
    )

    errors = Checker(args.name, args.variant, actual, requested, args.driver).run()
    if errors:
        for message in errors:
            print(f"::error title=Config assertion failed::{args.name}: {message}")
        print(f"FAILED: {len(errors)} assertion(s) for {args.name}")
        return 1

    print(f"OK: all config assertions passed for {args.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
