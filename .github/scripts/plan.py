# SPDX-License-Identifier: MIT
"""选择定时或手动构建矩阵。使用触发计划区分单双日，避免排队跨日。"""
import json
import os

DRIVERS = ("mt76", "mt_wifi7")
VARIANTS = ("qmodem-next", "modem-pro", "mt5700")
SCHEDULES = {"17 5 1-31/2 * *": "mt_wifi7", "17 5 2-30/2 * *": "mt76"}


def plan(schedule, driver, variant):
    if schedule:
        driver, variant = SCHEDULES[schedule], "all"
    if driver not in (*DRIVERS, "all") or variant not in (*VARIANTS, "all"):
        raise ValueError("不支持的驱动或模组方案")
    return {"driver": list(DRIVERS) if driver == "all" else [driver],
            "variant": list(VARIANTS) if variant == "all" else [variant]}


if __name__ == "__main__":
    matrix = plan(os.environ["SCHEDULE"], os.environ["DRIVER"], os.environ["CONFIG"])
    with open(os.environ["GITHUB_OUTPUT"], "a") as out:
        print("matrix=" + json.dumps(matrix), file=out)
    print(matrix)
