<picture><source media="(prefers-color-scheme: dark)" srcset="assets/brand/cover-dark.svg"><img src="assets/brand/cover-light.svg" width="100%" alt="HackiOS K90 · Annibale Dual Boot"></picture>

<div align="center">

**简体中文** · [English](README.en.md)

**[适配进度](#1-适配进度)　·　[使用前必读](#2-使用前必读)　·　[开发指南](docs/development.md)　·　[问题反馈](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues/new/choose)　·　[上游与许可](#4-上游与许可)**

</div>

**HackiOS K90** 让 REDMI K90 在保留 HyperOS 的同时，直接在手机硬件上运行 iOS 26。开机时选择系统，iOS 数据保存在独立的 APFS 卷上。

这是 [@LaokeQwQ](https://github.com/LaokeQwQ) 独立维护的社区分支，源自 [@iola1999](https://github.com/iola1999) 的 [REDMI K90 移植项目](https://github.com/iola1999/hackios-redmi-k90-annibale)。

**[当前公开版：v0.3.5-preview.6](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.6)**　[逐项核查](docs/progress/2026-12-28-issue-coverage.md)　[更新日志](CHANGELOG.md)

公开预览版仅含源码和验证记录，不含刷机包。本分支已整合上游 [v0.3.11](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.3.11) 及红魔 `nx789j-hakios-ios26` 移植特性。新代码未发布；[核查记录](docs/progress/2026-12-28-issue-coverage.md)区分上游设备反馈、分支离线回归与实际手机验收。

> [!WARNING]
>
> **首次安装和数据卷兼容性。** 首装会调整分区。请先做[分区备份](docs/backup/README.md)，并单独保存个人数据。上游从 v0.3.6 起支持 APFS 共享块，使用过新写入逻辑的数据卷不能直接交给不支持写时复制的旧内核挂载。切换 Git 分支不等于恢复数据。

## 1. 适配进度

目标是 **REDMI K90**（`annibale`，SM8750），系统基线为 XNU 12377 和 iOS 26.6.2（23G90）。POCO F8 Pro 的机型差异单独跟踪。

| 模块 | 本次源码与离线验证重点 | 仍需单独验收 |
| --- | --- | --- |
| 蜂窝 | 上游 #83 修复等待基带关键服务就绪，补充重启期间旧响应回归 | 不同 SIM、弱网、连续切换系统后的驻网与通话 |
| 显示与视频 | 单通道 10-bit 视频+UI 合成、依据实际可用图层决定遮挡、色彩范围与照明控制 | 短视频浮层、高频闪烁和 #78/#84 实体屏中缝 |
| 相机 | 开停重试、旧帧清理、无效帧过滤、PDAF/方向稳定与手电筒切换 | #81 冷开、热开、切前后摄与拍摄；#88 抖音前摄闪退 |
| 性能与电量 | Wave-50..74 CPU/SSBS2/TLBI、6 级温控、Metal 后台清理、电量计与亮屏统计 | 同温、同亮度下的流畅度、温升、待机与实际续航 |
| 无线与音频 | Wi-Fi 缓存扫描、蓝牙重开、A2DP 断开后外放与音量恢复、麦克风采样 | 首次接入、蓝牙耳机通话和 Siri 输入输出 |
| 引导与文件 | 动态 256G/512G/1T 容量规划、在线 APFS 扩容、FPFS/MTP 协议与根目录校验 | 真实存储介质、DWC3 MTP Bulk 端点联调 |
| 生态与权限 | 上游 v0.3.10/v0.3.11 ACM KofN VPN、RootHide `.jbroot`、Control 双语与零虚拟机 Apple ID/App Store/iCloud/APNs/Self-2FA 移植 | macOS arm64e 整机编译与 K90 真机实测 |

### 电池与亮屏面板

开发内核选择 `fb_overlay=3` 查看用量，`2` 为上游单行紧凑条，`1` 为完整性能卡，`0` 关闭。旧分支使用 `2` 查看用量的用户需要重新选择 `3`。亮屏时长按请求统计，放电量仅累计有效采样区间。下图使用模拟数据，详见[面板说明](docs/analysis/2026-12-19-framebuffer-performance-overlay.md)。

![电池健康度、循环次数、放电量和请求亮屏时长的模拟预览](assets/brand/k90-power-preview.png)

上游的[适配说明](https://github.com/iola1999/hackios-redmi-k90-annibale/blob/5ea6128a560daf151081ebef8d742e2a6dc0c18a/README.md)与[体验及性能清单](docs/backlog/experience-and-performance.md)描述上游测试范围。社区分支以本页和逐项核查记录为准。

## 2. 使用前必读

1. **核对机型和备份。** 上游首装验证使用的是 256 GB 机型。其他容量或屏幕批次不能照搬分区参数。个人文件、应用数据和[原厂分区备份](docs/backup/README.md)需要分别保存。
2. **区分下载内容。** 本仓的源码预览供开发和复测使用，无需刷机。[体验说明](docs/user-guide.md)中的安装步骤适用于对应的[上游发布包](https://github.com/iola1999/hackios-redmi-k90-annibale/releases)。
3. **遇到异常先停。** 屏幕显示异常、槽位不符、分区检查失败或系统提示格式化时，不要继续写入。先查[已知问题](docs/user-guide.md#14-已知问题)和[恢复说明](docs/user-guide.md#13-卸载)。

**数据保护范围：** 这套移植没有 Apple SEP。锁屏密码不能提供与原生 iPhone 相同的文件数据保护，详见[保护范围说明](docs/analysis/2026-12-19-s33-passcode-ratchet.md)。

## 3. 开发与反馈

- [文档索引](docs/README.md) · [架构总览](docs/plan/architecture.md) · [待办与候选](docs/backlog/README.md) · [源码构建](docs/development.md)
- [主机测试与设备协作](docs/plan/debugging-and-collaboration.md) · [真机测试手册](docs/plan/device-test-playbook.md) · [自动化工具](tools/k90auto/README.md) · [K90Remote](tools/k90remote/README.md)

主仓用 Git 子模块固定[内核](https://github.com/LaokeQwQ/hackios-xnu-kernel)和[用户态](https://github.com/LaokeQwQ/hackios-xnu-userland)的具体提交，TrollStore 指针跟随上游 `a9c3daf`。GitHub 自动生成的源码压缩包不含子模块。开发时请用 `git submodule status` 核对三个指针，不要将独立分支的最新提交混合打包。

离线复测可从[本版逐项记录](docs/progress/2026-12-28-issue-coverage.md)选择用例。当前整合没有新的公开标签。

请先搜索[本分支 Issues](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues)，再选择[故障反馈、功能建议或文档勘误](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/issues/new/choose)。上游同类问题可附原链接，两个仓库的编号互相独立。

**反馈时不要上传整份日志或备份。** 提供版本、操作和实际现象即可。请移除序列号、IMEI、网络名称、地址和账号信息；不要为复现问题再次刷写或清空数据。

## 4. 上游与许可

| 组成 | 作者与来源 | 许可 |
| --- | --- | --- |
| K90 移植、文档和工具 | [iola1999 / hackios-redmi-k90-annibale](https://github.com/iola1999/hackios-redmi-k90-annibale) 及贡献者 | [MIT](LICENSE) |
| HackiOS 原始项目 | [OOSEX GANG](https://github.com/oosexgang) 的[内核](https://github.com/oosexgang/hackios-xnu-kernel)与[用户态](https://github.com/oosexgang/hackios-xnu-userland)；发起人 oodze，成员 netusd、wannqn、hxfuxyyXD | 以各组件的许可和版权声明为准 |
| XNU 与驱动 | Apple、OOSEX GANG、[iola1999 / hackios-xnu-kernel](https://github.com/iola1999/hackios-xnu-kernel-redmi-k90-annibale) 及贡献者 | [APSL 2.0](https://github.com/iola1999/hackios-xnu-kernel-redmi-k90-annibale/blob/2e41e14988f7c60a456a567a0230074489e6ae61/LICENSE) · [第三方声明](https://github.com/iola1999/hackios-xnu-kernel-redmi-k90-annibale/blob/2e41e14988f7c60a456a567a0230074489e6ae61/NOTICES.md) |
| 用户态适配 | OOSEX GANG、[iola1999 / hackios-xnu-userland](https://github.com/iola1999/hackios-xnu-userland-redmi-k90-annibale) 及贡献者 | [原创代码 MIT](https://github.com/iola1999/hackios-xnu-userland-redmi-k90-annibale/blob/760a3f55235d6cf60196b2ab2c392d435b7e216b/LICENSE) · [第三方许可](https://github.com/iola1999/hackios-xnu-userland-redmi-k90-annibale/blob/760a3f55235d6cf60196b2ab2c392d435b7e216b/README.md) |
| UEFI | [Project Silicium](https://github.com/Project-Silicium) 的 Mu-Silicium 与 [K90 适配](https://github.com/iola1999/hackios-mu-silicium) | [BSD-2-Clause](https://github.com/iola1999/hackios-mu-silicium/blob/k90-port/LICENSE) |
| TrollStore 子模块 | opa334（Lars Fröder）及贡献者，iola1999 移植 | [MIT 及部分文件 BSD-4-Clause](https://github.com/iola1999/TrollStore-redmi-k90-annibale/blob/a9c3daf68c9b353ed3d8ff08c7750c3d5d431679/LICENSE) |

本分支由 [LaokeQwQ](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale) 维护。顶层原创文档、脚本和本分支新增的[标志 SVG](assets/brand/k90.svg)（[PNG](assets/brand/k90.png)）与封面采用 [MIT 许可证](LICENSE)。分发副本或实质性部分时须保留原版权和许可声明。该许可不替代子模块、第三方代码、系统文件、固件或商标各自的授权。

本项目与 Apple、Xiaomi / REDMI 或 Qualcomm 没有隶属关系，也未获其背书。项目按现状提供，不附带任何担保。
