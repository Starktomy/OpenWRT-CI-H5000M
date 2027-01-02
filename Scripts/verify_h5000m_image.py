#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""在发布前检查两种无线驱动的实际 H5000M sysupgrade 镜像。"""

import argparse
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

from check_homeproxy import check as check_homeproxy


def package_versions(root):
    installed = root / "lib/apk/db/installed"
    if not installed.is_file():
        raise ValueError("镜像缺少 apk 软件包数据库")
    return dict(re.findall(r"^P:(.*)\nV:(.*)$", installed.read_text(), re.M))


def extract_root(image, directory):
    with tarfile.open(image, "r:") as archive:
        controls = [item for item in archive.getmembers() if item.isfile() and item.name.endswith("/CONTROL")]
        if len(controls) != 1:
            raise ValueError("sysupgrade 包缺少唯一 CONTROL 文件")
        with archive.extractfile(controls[0]) as source:
            (directory / "CONTROL").write_bytes(source.read())
        roots = [item for item in archive.getmembers() if item.isfile() and item.name.endswith("/root")]
        if len(roots) != 1:
            raise ValueError("sysupgrade 包缺少唯一 root 文件")
        with archive.extractfile(roots[0]) as source:
            root_image = directory / "root.squashfs"
            root_image.write_bytes(source.read())
    unsquashfs = shutil.which("unsquashfs")
    if not unsquashfs:
        candidates = list(Path("staging_dir").glob("host*/bin/unsquashfs*"))
        if candidates:
            unsquashfs = str(candidates[0])
    if not unsquashfs:
        raise RuntimeError("未找到 unsquashfs，拒绝发布未检查镜像")
    root = directory / "root"
    subprocess.run([unsquashfs, "-no-xattrs", "-no-progress", "-d", root, root_image], check=True, stdout=subprocess.DEVNULL)
    return root


def verify(image, driver, variant, expected_prefix):
    image = Path(image)
    if image.name != expected_prefix + "-sysupgrade.bin":
        raise ValueError(f"固件文件名不匹配：{image.name}")
    with tempfile.TemporaryDirectory(prefix="h5000m-image-check-") as temporary:
        root = extract_root(image, Path(temporary))
        control = root.parent / "CONTROL"
        if control.read_text().strip() != "BOARD=hiveton_h5000m":
            raise ValueError("固件 CONTROL 机型不匹配")
        identity = root / "usr/share/h5000m/firmware.json"
        data = identity.read_text()
        if '"device": "hiveton,h5000m"' not in data or f'"driver": "{driver}"' not in data or f'"variant": "{variant}"' not in data:
            raise ValueError("固件身份与当前构建方案不一致")
        packages = package_versions(root)
        if any(name.startswith("samba4") or name.startswith("luci-app-samba4") for name in packages):
            raise ValueError("镜像意外包含 Samba4")
        required = {
            "kmod-usb-net-cdc-ether", "kmod-usb-net-cdc-mbim", "kmod-usb-net-cdc-ncm",
            "kmod-usb-net-qmi-wwan", "kmod-usb-net-rndis", "kmod-usb-serial-option",
            "luci-app-h5000m-fancontrol", "luci-app-online-upgrade",
        }
        missing = sorted(required - packages.keys())
        if missing:
            raise ValueError(f"镜像缺少硬件或 OTA 包：{missing}")
        expected_modem = {"qmodem-next": "luci-app-qmodem-next", "modem-pro": "modem-pro", "mt5700": "luci-app-mt5700"}[variant]
        if expected_modem not in packages:
            raise ValueError(f"镜像缺少模组方案包：{expected_modem}")
        if packages["luci-app-online-upgrade"] != "2.7.8-r104":
            raise ValueError("镜像未包含统一 OTA 2.7.8-r104")
        wireless_package = "kmod-mt7996e" if driver == "mt76" else "kmod-mt_wifi7"
        if wireless_package not in packages:
            raise ValueError(f"镜像缺少无线驱动包：{wireless_package}")
        check_homeproxy(root / "etc/homeproxy/scripts")
        source_manifest = root / "usr/share/h5000m/package-sources.json"
        if not source_manifest.is_file():
            raise ValueError("镜像缺少第三方插件源码提交清单")
        sources = json.loads(source_manifest.read_text())
        if not isinstance(sources, dict) or not all(
            isinstance(value, dict) and re.fullmatch(r"[0-9a-f]{40}", value.get("commit", ""))
            for value in sources.values()
        ):
            raise ValueError("插件源码提交清单格式无效")
        print(f"H5000M 镜像检查通过：{image.name}，{driver}/{variant}，{len(packages)} 个包")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--driver", required=True)
    parser.add_argument("--variant", required=True)
    parser.add_argument("--prefix", required=True)
    args = parser.parse_args()
    verify(args.image, args.driver, args.variant, args.prefix)


if __name__ == "__main__":
    main()
