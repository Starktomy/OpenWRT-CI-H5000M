# H5000M 固件

[选择固件与下载](https://starktomy.github.io/OpenWRT-CI-H5000M/) · [构建固件](https://github.com/Starktomy/OpenWRT-CI-H5000M/actions/workflows/MTK-AUTO.yml) · [全部 Releases](https://github.com/Starktomy/OpenWRT-CI-H5000M/releases) · [OTA 客户端与升级规则](ota/README.md)

本仓库为 Hiveton H5000M（MT7987A + MT7992）构建开源和厂商 SDK 两类完整镜像。两者共用设备配置、USB 支持、模组方案和出厂设置，分别编译内核、网口和无线驱动。

## 选择驱动与模组方案

| 驱动 | 唯一底层源码 | 内核 | 北京时间自动构建 |
| --- | --- | --- | --- |
| `mt76` 开源 | [ImmortalWrt master](https://github.com/immortalwrt/immortalwrt/tree/master) | 6.18.x | 双数日 05:17 |
| `mt_wifi7` 厂商 SDK | [chasey-dev 25.12-dev-wifi7](https://github.com/chasey-dev/immortalwrt-mt798x-rebase/tree/25.12-dev-wifi7) | 6.12.x | 单数日 05:17 |

日期按上海时区每月的日历计算，31 日和次月 1 日均构建 SDK。时间错开整点调度高峰，GitHub 排队仍可能导致实际开工时间延后。上游内核主次版本变化时构建会暂停，需先复核设备适配。

| 方案 | 模组管理 | 风扇 |
| --- | --- | --- |
| `qmodem-next` | [QModem Next](https://github.com/FUjr/QModem)，含短信和通用模组界面 | LianXia233 Rust，读取 QModem 温度缓存 |
| `modem-pro` | [Modem Pro](https://github.com/LianXia233/modem-pro-unified)，使用 modemd | FAN789 原版 |
| `mt5700` | [MT5700](https://github.com/LianXia233/luci-app-mt5700)，使用 mt5700d | LianXia233 Rust，保留模组 RPC |

每份镜像启用一个管理后端。停建经典 QModem 和原 MT5700M 管理方案，原 MT5700M 模组仍可选用 MT5700。全部方案禁用 Samba4，保留 USB 串口、ECM、NCM、RNDIS、QMI WWAN 和 MBIM 驱动。具体模组能否拨号、断线重连、命中硬件加速需要实测。

## 下载与升级

文件名包含设备、驱动、模组方案和北京时间，精确到秒。同一天的开源与 SDK 构建可以保存在同一个目录。

```text
H5000M-mt76-qmodem-next-20261216-050000-sysupgrade.bin
H5000M-mt_wifi7-modem-pro-20261217-050000-sysupgrade.bin
```

开发版按驱动和方案分别保留最近 3 个完整发布，共六组、最多 18 个新格式日常版本。固件历史从 2026 年 12 月 31 日修复 HomeProxy 后的首批六份镜像开始。新日常版标为 Pre-release。实机验收后可运行 [Promote Stable Firmware](https://github.com/Starktomy/OpenWRT-CI-H5000M/actions/workflows/Promote-Stable.yml) 生成长期保留的独立稳定副本。发布说明会记录实际拉取的插件源码提交。

构建结束、稳定版发布和清理旧版后自动刷新 [OTA 目录](https://raw.githubusercontent.com/Starktomy/OpenWRT-CI-H5000M/ota-data/catalog.json)。设备读取 `ota-data` 分支，下载页同步发布相同的目录。请按驱动和方案选版本，GitHub Latest 无法代表六组固件。

还在使用已归档的 H5000M-OTA 目录时，请从下载页手动下载对应的 sysupgrade 镜像，核对 SHA256 后取消保留配置刷入。升级后在设备 OTA 页面选择驱动、方案、发布通道和版本。仅同驱动同方案允许主动勾选保留配置，跨组或身份未知必须清空。切换驱动需要刷写完整固件。

## 使用 CI

打开 [H5000M-BUILD](https://github.com/Starktomy/OpenWRT-CI-H5000M/actions/workflows/MTK-AUTO.yml)，点击 **Run workflow**。手动和定时构建共用这一入口。

| 输入 | 含义 |
| --- | --- |
| `DRIVER` | 选 `mt76`、`mt_wifi7` 或 `all` |
| `CONFIG` | 选一个模组方案或 `all` |
| `PACKAGE` | 额外包配置，每行一项，可留空 |
| `TEST` | 勾选后只验证插件与配置并保存配置文件。取消勾选后编译并发布 |

`DRIVER` 和 `CONFIG` 都选 `all` 时构建六份固件。相同驱动和方案的构建串行执行。构建矩阵结束，目录和网页发布成功后才轮换本次构建涉及的分组。若线上目录仍引用旧版本，将中止删除。独立的 Auto-Clean 每天 03:00 处理超额版本和旧运行记录。手动清理可选预览。

Actions 的 `Cache-Clean` 默认只预览缓存保留计划。正式矩阵成功后自动轮换 main 分支的构建缓存，每种源码分别保留最新一份工具链、ccache 和下载缓存。旧合并缓存仅在两类新缓存都出现后回收。其他分支、Rust 和未知缓存不处理。手动执行时，取消勾选 `dry_run` 才会清理。任务摘要显示恢复键、命中率和各阶段用时。

## 维护和验证

- [设备](Config/H5000M.txt)、[公共软件包](Config/GENERAL.txt) 和[出厂参数](Config/OWRT-DEFAULT.txt)共用。无线参数、地址和时区可在出厂参数文件修改。
- [开源配置](Config/mt76.txt) 由主线板型定义选择 mt7996e 和 MT7992 固件。[SDK 配置](Config/mt_wifi7.txt) 选择 mt_wifi7、mt_hwifi、WARP 和 HNAT。SDK 使用独立的无线 ucode 配置、串口和 BE5040 EEPROM 回退逻辑。有效的本机校准优先，不修改 factory 分区。
- [驱动和方案映射](Scripts/H5000M-Profiles.sh)确定源码、内核、风扇和配置片段。构建前校验 defconfig、包互斥及无线设置。发布前检查两种驱动的 FIT、eMMC 参数、USB、实际软件包、OTA 及 HomeProxy。SDK 另外检查串口、EEPROM 和启动顺序。
- 每次构建先按源、驱动、模组、主题和 `PACKAGE` 输入生成依赖清单，矩阵共用解析得到的提交。`/usr/share/h5000m/package-sources.json` 记录源码、feeds 和所选 Git 仓库的完整提交。Release 和下载页显示主要插件的镜像版本及对应源码。
- 设备运行时身份在 `/usr/share/h5000m/firmware.json`。构建通过后仍需实机确认冷启动、双频无线、USB 上网、有线和无线吞吐、模组温度与风扇行为。

使用已登录的 GitHub CLI 下载 SDK 测试所需的五个上游文件后运行本地回归。

```bash
sdk_test_dir="$(mktemp -d)"
python3 Scripts/fetch_sdk_test_sources.py --output "$sdk_test_dir"
H5000M_SDK_SOURCE="$sdk_test_dir" python3 -m unittest discover -s tests -v
```

构建框架参考 [VIKINGYFY/OpenWRT-CI](https://github.com/VIKINGYFY/OpenWRT-CI) 和 [CloseWRT-CI](https://github.com/VIKINGYFY/CloseWRT-CI)。风扇插件分别来自 [LianXia233](https://github.com/LianXia233/luci-app-h5000m-fancontrol) 和 [FAN789](https://github.com/FAN789/luci-app-h5000m-fancontrol)。参阅[上游同步记录](UPSTREAM.md)与 [CI 许可](LICENSE)。OTA 组件遵循 [GPL](ota/LICENSE)，来源见 [NOTICE](ota/NOTICE)。外部组件保留各自的许可。
