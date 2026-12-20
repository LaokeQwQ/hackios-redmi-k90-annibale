<picture><source media="(prefers-color-scheme: dark)" srcset="assets/brand/cover-dark.svg"><img src="assets/brand/cover-light.svg" width="100%" alt="HackiOS K90 · Annibale Dual Boot"></picture>

<div align="center">

**[适配进度](#1-适配进度)　·　[使用前必读](#2-使用前必读)　·　[开发指南](docs/development.md)　·　[问题反馈](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues/new/choose)　·　[上游与许可](#4-上游与许可)**

</div>

**HackiOS K90** 让 REDMI K90 在保留 HyperOS 的同时，直接在手机硬件上运行 iOS 26。开机时选择系统，iOS 数据保存在独立的 APFS 卷上。

这是 [@LaokeQwQ](https://github.com/LaokeQwQ) 独立维护的社区分支，源自 [@iola1999](https://github.com/iola1999) 的 [REDMI K90 移植项目](https://github.com/iola1999/hackios-redmi-k90-annibale)。本分支优先处理关机后进入 Fastboot、Wi‑Fi 连接、截图和相机稳定性问题。

> [!WARNING]
>
> **仍在实验阶段。** 首次安装需要调整分区，存在数据丢失和无法启动的风险。请先做[分区备份](docs/backup/README.md)并另存个人数据，确认能恢复后再继续。本分支尚未发布独立刷机包。

## 1. 适配进度

目标设备是 **REDMI K90**（`annibale`，骁龙 8 至尊版 / SM8750）。起点为上游 [`99bee48b`](https://github.com/iola1999/hackios-redmi-k90-annibale/tree/99bee48b661d5257f7e4afe9b74c2a8a39234b16)，系统基线为 XNU 12377 和 iOS 26.6.2（23G90）。

| 模块 | 已有能力或现象 | 本分支的验收目标 |
| --- | --- | --- |
| 启动与关机 | 上游支持双系统切换；滑动关机后可能进入 Fastboot | 分别验证连接电脑和未接线时的关机行为，并核对下次开机的系统选择 |
| 图形与相机 | 可进入桌面，部分场景掉帧；切到录像模式可能导致界面重启 | 连续切换镜头和拍摄模式，确认界面稳定、录像可保存和回放 |
| Wi‑Fi | 已保存网络的重连与首次加入表现不同 | 分别验证 2.4 GHz 和 5 GHz 的扫描、加入、重连和实际联网 |
| 截图 | 侧键有动画时，照片中仍可能没有截图 | 分开验证按键识别、截图请求和相册保存，再评估电源键＋音量下 |
| 外设与续航 | 蓝牙音频、自动旋转、自动亮度和定位仍需验证 | 逐项记录可用条件，比较相同网络和亮度下的亮屏与锁屏耗电 |

这些是排查和验收目标，不代表修复已经合入。上游的测试结果见[原版支持表](https://github.com/iola1999/hackios-redmi-k90-annibale/blob/99bee48b661d5257f7e4afe9b74c2a8a39234b16/README.md#2-支持状态)和[体验与性能清单](docs/backlog/experience-and-performance.md)。

## 2. 使用前必读

1. **核对机型和备份。** 上游首装验证使用的是 256 GB 机型。其他容量或屏幕批次不能照搬分区参数。个人文件、应用数据和[原厂分区备份](docs/backup/README.md)需要分别保存。
2. **选对文档。** [体验说明](docs/user-guide.md)和[更新日志](CHANGELOG.md)沿用上游版本。文档中的下载入口指向[上游发布页](https://github.com/iola1999/hackios-redmi-k90-annibale/releases)，不包含本分支正在测试的改动。
3. **遇到异常先停。** 屏幕显示异常、槽位不符、分区检查失败或系统提示格式化时，不要继续写入。先查[已知问题](docs/user-guide.md#14-已知问题)和[恢复说明](docs/user-guide.md#13-卸载)。

**数据保护范围：** 这套移植没有 Apple SEP。锁屏密码不能提供与原生 iPhone 相同的文件数据保护，详见[保护范围说明](docs/analysis/2026-12-19-s33-passcode-ratchet.md)。

## 3. 开发与反馈

- [文档索引](docs/README.md) · [架构总览](docs/plan/architecture.md) · [待办与候选](docs/backlog/README.md) · [源码构建](docs/development.md)
- [主机测试与设备协作](docs/plan/debugging-and-collaboration.md) · [真机测试手册](docs/plan/device-test-playbook.md) · [自动化工具](tools/k90auto/README.md) · [K90Remote](tools/k90remote/README.md)

本仓维护文档、主机工具和子模块版本。内核和用户态仍引用上游固定提交，具体版本以当前提交的 Git 子模块指针为准。克隆主仓并查看它引用的子模块版本，不需要连接手机：

```sh
git clone https://github.com/LaokeQwQ/hackios-redmi-k90-annibale.git
cd hackios-redmi-k90-annibale
git submodule status
```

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
