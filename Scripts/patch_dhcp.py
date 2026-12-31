#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Adapt the LAN probe fix from LianXia233/H5000M-CI-Qmodem (def623a7f)."""
from pathlib import Path
import re
import sys


def patch(directory):
    init = directory / "dnsmasq.init"
    script = init.read_text()
    if "dhcp_probe_running()" not in script:
        print("dnsmasq 无后台探测，保留原始 DHCP 配置")
        return
    check = re.search(r"^dhcp_check\(\) \{.*?^\}", script, re.S | re.M)
    marker = 'dhcp_probe_running "$ifname" && return 2'
    if not check or marker not in check[0]:
        raise ValueError("dnsmasq 后台探测逻辑变化，需复核 DHCP 补丁")
    cleanup = 'rm -f "$DHCPPROBEDIR/$ifname.probing"'
    if cleanup not in check[0]:
        updated = check[0].replace(marker, marker + "\n\t" + cleanup)
        init.write_text(script[:check.start()] + updated + script[check.end():])

    # Change only the packaged LAN pool. Preserve relay, disabled DHCP and
    # user settings on a sysupgrade that restores /etc/config/dhcp.
    conf = directory / "dhcp.conf"
    original = conf.read_text()
    lan = re.search(r"^config dhcp lan[ \t]*\n.*?(?=^config |\Z)", original, re.M | re.S)
    if not lan or not re.search(r"^\s*option\s+interface\s+lan\s*$", lan[0], re.M):
        raise ValueError("未找到默认 LAN DHCP 地址池")
    if re.search(r"^\s*option\s+(?:force|ignore)\s+", lan[0], re.M):
        return
    if not re.search(r"^\s*option\s+dhcpv4\s+server\s*$", lan[0], re.M):
        return
    conf.write_text(original[:lan.start()] + lan[0].rstrip() + "\n\toption force\t1\n\n" + original[lan.end():])
    print("默认 LAN DHCP 已绕过异步探测，保留升级时的已有设置")


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
