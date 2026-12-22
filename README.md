<picture><source media="(prefers-color-scheme: dark)" srcset="assets/brand/cover-dark.svg"><img src="assets/brand/cover-light.svg" width="100%" alt="HackiOS K90 · Annibale Dual Boot"></picture>

<div align="center">

**[适配进度](#1-适配进度)　·　[使用前必读](#2-使用前必读)　·　[开发指南](docs/development.md)　·　[问题反馈](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues/new/choose)　·　[上游与许可](#4-上游与许可)**

</div>

**HackiOS K90** 让 REDMI K90 在保留 HyperOS 的同时，直接在手机硬件上运行 iOS 26。开机时选择系统，iOS 数据保存在独立的 APFS 卷上。

这是 [@LaokeQwQ](https://github.com/LaokeQwQ) 独立维护的社区分支，源自 [@iola1999](https://github.com/iola1999) 的 [REDMI K90 移植项目](https://github.com/iola1999/hackios-redmi-k90-annibale)。

**[v0.3.5-preview.5 · 源码预览](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.5)**　[测试结果与限制](docs/progress/2026-12-21-offline-host-fixes.md)　[更新日志](CHANGELOG.md)

本次提供源码补丁、校验文件和离线回归结果。电池适配器读数只报告本轮实测 VBUS/IBUS，蓝牙启动时序和 UART FIFO 回归已在 Windows 与 WSL ASan/UBSan 通过，AirDrop 在缺少 AWDL 时不再误报可用。B 槽 M3E 候选已完成 753 项 APFS 回读和 AVB 验证，仍保留 v0.3.4 内核二进制，未上传设备镜像，也未在 K90 上验证本轮改动。详见 [M3E 黑屏修复记录](docs/progress/2026-12-22-m3e-black-screen-permissions.md) 和 [B 槽候选记录](docs/progress/2026-12-22-b-candidate.md)。

当前开发分支还包含基带 PAS_AUTH_WAITQ 重试、蓝牙 H4 会话清理与下载停滞超时，以及从 loader 切回 Android 时的短暂 HyperOS 过渡画面。`tools/release/build-all.sh` 的正式构建默认启用 Screen Time、PowerLog 和 USBHost 事件；直接运行 `package.py` 仍可用环境变量关闭这些试验项。以上改动已通过离线主机测试，尚未刷入设备。

> [!WARNING]
>
> **仍在实验阶段。** 首次安装需要调整分区，存在数据丢失和无法启动的风险。请先做[分区备份](docs/backup/README.md)并另存个人数据，确认能恢复后再继续。本分支尚未发布独立刷机包。

## 1. 适配进度

目标设备是 **REDMI K90**（`annibale`，骁龙 8 至尊版 / SM8750）。起点为上游 [`99bee48b`](https://github.com/iola1999/hackios-redmi-k90-annibale/tree/99bee48b661d5257f7e4afe9b74c2a8a39234b16)，系统基线为 XNU 12377 和 iOS 26.6.2（23G90）。

| 模块 | 已在开发机验证 | 仍需验证或实现 |
| --- | --- | --- |
| 性能与温控 | 调频受限时减少无效唤醒，缩小双线性缩放的重绘范围 | 同亮度、同网络下的帧率、耗电与温升 |
| 电池与亮屏 | 电量计健康度、循环次数、累计放电和亮屏请求时长可在悬浮窗查看；适配器功率只使用 PMIC 实测 VBUS/IBUS | 原生电池健康页面、按应用耗电和屏幕使用时间入口；PD/MI-PPS 协商 |
| 蓝牙音频 | H4 会话清理、下载停滞超时和波特率切换日志通过主机检查 | HCI 固件交接、耳机类型、左右耳与充电盒电量、A2DP/LE Audio/LDAC、真耳机播放与通话 |
| Windows 传输 | 改进开发工具的中文路径、分块读写和失败保护 | 资源管理器及 iTunes 原生识别仍缺 USB 设备栈 |
| USB 音频与 CarPlay | UAC1 播放队列、采样率转换和部分离线契约测试 | 实际 USB 主机控制器/DMA、iTunes、CarPlay、系统音频路由、Type-C 耳机和小尾巴 |
| 文件分享 | 修复分享服务缓存分类，优化 APFS 大文件克隆 | 从「文件」分享 IPA 给 TrollStore 后无响应仍待原场景复测 |
| 启动、相机与 Wi-Fi | 修正关机意图传递、停流时序及扫描状态；启动卷根目录权限校验已加入打包流程 | B 槽 M3E 候选仍需真机验证；相机、视频模式及 Wi-Fi 首次加入重连 |
| 蜂窝网络与热点 | 基带 PAS_AUTH_WAITQ 重试和 GNSS 上游更新已合入，离线契约测试通过 | SIM 连续驻网、无限搜索、移动数据和热点均待真机复测 |
| 天气与系统统计 | 确定性天气 fixture 可验证主机缓存和 UI 渲染；电量计与亮屏统计有宿主测试 | 真实 WeatherKit 授权、桌面天气、屏幕时间入口、原生电池健康与按应用耗电 |
| 系统功能与音频输入 | 音频插件保留系统播放和麦克风接口 | 截图、Apple 登录、Siri、麦克风、StandBy、视频模式和地图授权弹窗仍待真机复测 |
| 耳机与生物识别 | 暂无可宣称的 K90 原生适配 | 小米/Redmi 耳机弹窗与盒/左右耳电量、LDAC/LE Audio、Touch ID；2D 相机识别不等同 Face ID，均未实现 |

当前主机验证只覆盖源码契约和状态机，不代表这些系统功能已在手机上工作。USB xHCI/UAC1 路由代码已有离线测试，但板级 DWC3 角色切换与控制器 lease 尚未接通；PD/MI-PPS 协商也没有 charger trace 支持。

### 电池与亮屏面板

开发内核可用 `fb_overlay=2` 显示统计页，`1` 为原性能页，`0` 关闭。面板只在画面更新时读取已有统计。亮屏时长按系统请求计算，放电量只累计有效采样区间。下图使用模拟数据。

![电池健康度、循环次数、放电量和请求亮屏时长的模拟预览](assets/brand/k90-power-preview.png)

上游的测试结果见[原版支持表](https://github.com/iola1999/hackios-redmi-k90-annibale/blob/99bee48b661d5257f7e4afe9b74c2a8a39234b16/README.md#2-支持状态)和[体验与性能清单](docs/backlog/experience-and-performance.md)。

## 2. 使用前必读

1. **核对机型和备份。** 上游首装验证使用的是 256 GB 机型。其他容量或屏幕批次不能照搬分区参数。个人文件、应用数据和[原厂分区备份](docs/backup/README.md)需要分别保存。
2. **区分下载内容。** 本仓的源码预览供开发和复测使用，无需刷机。[体验说明](docs/user-guide.md)中的安装步骤适用于对应的[上游发布包](https://github.com/iola1999/hackios-redmi-k90-annibale/releases)。
3. **遇到异常先停。** 屏幕显示异常、槽位不符、分区检查失败或系统提示格式化时，不要继续写入。先查[已知问题](docs/user-guide.md#14-已知问题)和[恢复说明](docs/user-guide.md#13-卸载)。

**数据保护范围：** 这套移植没有 Apple SEP。锁屏密码不能提供与原生 iPhone 相同的文件数据保护，详见[保护范围说明](docs/analysis/2026-12-19-s33-passcode-ratchet.md)。

## 3. 开发与反馈

- [文档索引](docs/README.md) · [架构总览](docs/plan/architecture.md) · [待办与候选](docs/backlog/README.md) · [源码构建](docs/development.md)
- [主机测试与设备协作](docs/plan/debugging-and-collaboration.md) · [真机测试手册](docs/plan/device-test-playbook.md) · [自动化工具](tools/k90auto/README.md) · [K90Remote](tools/k90remote/README.md)

本仓固定引用本分支的[内核](https://github.com/LaokeQwQ/hackios-xnu-kernel/tree/main)和[用户态](https://github.com/LaokeQwQ/hackios-xnu-userland/tree/main)。TrollStore 子模块沿用原版本。使用 Git 获取这三个子模块，GitHub 自动生成的源码压缩包不含子模块内容。

```sh
git clone --branch v0.3.5-preview.4 --recurse-submodules https://github.com/LaokeQwQ/hackios-redmi-k90-annibale.git
cd hackios-redmi-k90-annibale
git submodule status
```

仅做离线复测可从[本版记录](docs/progress/2026-12-21-offline-host-fixes.md)挑选测试。使用原有克隆的开发者请先保存本地改动，并核对两个子模块的远端地址是否已切换到本分支。

请先搜索[本分支 Issues](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues)，再选择[故障反馈、功能建议或文档勘误](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues/new/choose)。上游同类问题可附原链接，两个仓库的编号互相独立。

**反馈时不要上传整份日志或备份。** 提供版本、操作和实际现象即可。请移除序列号、IMEI、网络名称、地址和账号信息；不要为复现问题再次刷写或清空数据。

## 4. 上游与许可

| 组成 | 作者与来源 | 许可 |
| --- | --- | --- |
| K90 移植、文档和工具 | [iola1999 / hackios-redmi-k90-annibale](https://github.com/iola1999/hackios-redmi-k90-annibale) 及贡献者 | [MIT](LICENSE) |
| HackiOS 原始项目 | [OOSEX GANG](https://github.com/oosexgang) 的[内核](https://github.com/oosexgang/hackios-xnu-kernel)与[用户态](https://github.com/oosexgang/hackios-xnu-userland)；发起人 oodze，成员 netusd、wannqn、hxfuxyyXD | 以各组件的许可和版权声明为准 |
| XNU 与驱动 | Apple、OOSEX GANG、[iola1999 / hackios-xnu-kernel](https://github.com/iola1999/hackios-xnu-kernel) 及贡献者 | [APSL 2.0](https://github.com/iola1999/hackios-xnu-kernel/blob/4224b13452edb84f67385246377afb2eed39fffc/LICENSE) · [第三方声明](https://github.com/iola1999/hackios-xnu-kernel/blob/4224b13452edb84f67385246377afb2eed39fffc/NOTICES.md) |
| 用户态适配 | OOSEX GANG、[iola1999 / hackios-xnu-userland](https://github.com/iola1999/hackios-xnu-userland) 及贡献者 | [原创代码 MIT](https://github.com/iola1999/hackios-xnu-userland/blob/e7ff60d76d153ba756780c225d0e89a61a535e0c/LICENSE) · [第三方许可](https://github.com/iola1999/hackios-xnu-userland/blob/e7ff60d76d153ba756780c225d0e89a61a535e0c/README.md) |
| UEFI | [Project Silicium](https://github.com/Project-Silicium) 的 Mu-Silicium 与 [K90 适配](https://github.com/iola1999/hackios-mu-silicium) | [BSD-2-Clause](https://github.com/iola1999/hackios-mu-silicium/blob/k90-port/LICENSE) |
| TrollStore 子模块 | opa334（Lars Fröder）及贡献者，iola1999 移植 | [MIT 及部分文件 BSD-4-Clause](https://github.com/iola1999/TrollStore/blob/0aa937c4a0cf3a0cf043f099f7bb5c2c67dae964/LICENSE) |

本分支由 [LaokeQwQ](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale) 维护。顶层原创文档、脚本和本分支新增的[标志 SVG](assets/brand/k90.svg)（[PNG](assets/brand/k90.png)）与封面采用 [MIT 许可证](LICENSE)。分发副本或实质性部分时须保留原版权和许可声明。该许可不替代子模块、第三方代码、系统文件、固件或商标各自的授权。

本项目与 Apple、Xiaomi / REDMI 或 Qualcomm 没有隶属关系，也未获其背书。项目按现状提供，不附带任何担保。
