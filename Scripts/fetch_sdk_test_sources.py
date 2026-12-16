#!/usr/bin/env python3
"""Fetch only the SDK files needed by the configuration regression tests."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
from urllib.request import urlopen

FILES = (
    "package/mtk/applications/mtwifi-cfg-ucode/files/lib/wifi/mtwifi.uc",
    "package/mtk/drivers/mt_wifi7/Makefile",
    "package/mtk/drivers/mt_hwifi/Makefile",
    "package/mtk/applications/hnat-detect/Makefile",
    "target/linux/mediatek/dts/mt7987a-hiveton-h5000m.dts",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    sha = subprocess.check_output([
        "gh", "api", "repos/chasey-dev/immortalwrt-mt798x-rebase/commits/25.12-dev-wifi7",
        "--jq", ".sha",
    ], text=True).strip()
    if len(sha) != 40 or any(c not in "0123456789abcdef" for c in sha):
        raise ValueError("Invalid SDK source commit")

    def fetch(relative):
        url = f"https://raw.githubusercontent.com/chasey-dev/immortalwrt-mt798x-rebase/{sha}/{relative}"
        with urlopen(url, timeout=45) as response:
            data = response.read(2 * 1024 * 1024)
        if not data or len(data) >= 2 * 1024 * 1024:
            raise ValueError(f"Unexpected SDK test source size: {relative}")
        target = args.output / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(fetch, FILES))
    print(f"SDK regression sources: {sha} ({len(FILES)} files)")


if __name__ == "__main__":
    main()
