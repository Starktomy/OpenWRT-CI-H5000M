#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check imports between HomeProxy ucode scripts before spending time on a build."""
from pathlib import Path
import re
import sys

IMPORT = re.compile(r"""^\s*import\s*\{([^{}]+)\}\s*from\s*['"]([^'"]+)['"]""", re.M)
EXPORT = re.compile(r"^\s*export\s+(?:function|const|let)\s+(\w+)", re.M)


def check(directory):
    modules = {p.stem: p.read_text() for p in directory.glob("*.uc")}
    required = {"homeproxy", "protocol", "generate_client", "generate_server",
                "subscription_parser", "update_subscriptions"}
    missing = sorted(required - modules.keys())
    if missing:
        raise ValueError(f"{directory} 缺少模块 {missing}")
    exports = {name: set(EXPORT.findall(body)) for name, body in modules.items()}
    for name, body in modules.items():
        for names, source in IMPORT.findall(body):
            module = Path(source).stem
            if module not in modules and not source.startswith("/etc/homeproxy/scripts/"):
                continue  # Other system modules are supplied by the firmware.
            imported = {item.strip().split()[0] for item in names.split(",") if item.strip()}
            missing = sorted(imported - exports.get(module, set()))
            if missing:
                raise ValueError(f"{name}.uc 从 {source} 导入了未导出的符号 {missing}")
    # The init script validates a temporary file before applying it. Old generators
    # wrote a fixed destination even if their missing imports were patched by hand.
    for name in ("generate_client", "generate_server"):
        if "ARGV[0]" not in modules[name]:
            raise ValueError(f"{name}.uc 不支持候选配置路径")
    print(f"HomeProxy 检查通过，共 {len(modules)} 个 ucode 模块")


if __name__ == "__main__":
    check(Path(sys.argv[1]))
