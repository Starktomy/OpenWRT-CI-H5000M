#!/usr/bin/env python3
"""Load build defaults without evaluating shell code; explicit inputs take precedence."""
import os
from pathlib import Path
import re
import shlex

KEYS = (
    "WRT_IP WRT_PW WRT_SSID WRT_WORD WRT_NAME WRT_THEME WRT_TIMEZONE "
    "WRT_ZONENAME WIFI_ENCRYPTION WIFI_2G_WIDTH WIFI_5G_WIDTH WIFI_COUNTRY NTP_SERVERS"
).split()


def load(path, environ):
    values = {}
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([A-Z][A-Z0-9_]*)=(.*)", line.strip())
        if not match or match[1] not in KEYS:
            raise ValueError(f"{path}:{number}: invalid default setting")
        values[match[1]] = " ".join(shlex.split(match[2], comments=True))
    for key in KEYS:
        if environ.get(key):
            values[key] = environ[key]
    values.setdefault("NTP_SERVERS", "ntp.tencent.com ntp.aliyun.com time.cloudflare.com")
    missing = [key for key in KEYS if key not in values]
    if missing:
        raise ValueError(f"Missing defaults: {', '.join(missing)}")
    if any("\n" in value or "\r" in value or "\x00" in value for value in values.values()):
        raise ValueError("Default settings must use single-line values")
    return values


if __name__ == "__main__":
    values = load(Path(os.environ["GITHUB_WORKSPACE"]) / "Config/OWRT-DEFAULT.txt", os.environ)
    with open(os.environ["GITHUB_ENV"], "a") as output:
        output.writelines(f"{key}={values[key]}\n" for key in KEYS)
    print(f"Loaded build defaults: name={values['WRT_NAME']} theme={values['WRT_THEME']}")
