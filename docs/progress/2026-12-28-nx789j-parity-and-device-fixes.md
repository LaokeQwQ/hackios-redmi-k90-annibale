# nx789j 平台特性移植与 K90 实机问题修复（2026-12-28）

适用平台为 REDMI K90（`annibale`，SM8750，iOS 26.6.2 `23G90`），参考上游为 `GIT-LINCC/nx789j-hakios-ios26`（保留全部原许可头与归属）。本文记录全栈特性移植、实机反馈修复、离线宿主回归范围及真机复测边界，所有真机项均待上机实测闭环。

## 1. 零虚拟机 Apple ID、App Store、iCloud、APNs 与免 SEP 自充 2FA

内核新增 `/dev/hakios_fp` 透明按页 FairPlay 解密引擎（`annibale_fairplay.{c,h}`、`annibale_fairplay_{abi,core}.h`、`annibale_fairplay_{crypto,registry_ext}.inc` 及补丁 `116-osfmk%vm%vm_apple_protect.c.patch`），并与 `kern_minimac_policy.h` / `kern_minimac_parity.inc`、`117`～`120` 号补丁协同实现第三方 App Store 原厂运行环境对齐，同时保留 TrollStore 的 `platform-application` 特权例外与 `/annibale/lib` 注入路径。

用户态完整移植 `apple-auth-store-v1-md.patch`、`build_nacd_deps.sh`、`annibale_anisetted*`（含 Phase A FairPlay 自动注册与免 SEP 自充受信任设备 `GET /login_code`）、`annibale_nacd*`（含 arm64 Unicorn NAC 签名与零虚拟机 APNs P12 签发续期）、`annibale_fpdec*`、`annibale_accountctl.c`，以及拆分为 26 个模块的 `inject_store26*` 与 `inject_fp26*`（覆盖 `akd` 2FA、CoreDAV `userinfo@*.icloud.com`、16 项同步守护进程、干净退出与 `installd` 解密登记）。

## 2. 原生 FPFS、全量 MTP、动态容量无损扩容与外设 DMA 升级

存储侧在 K90 原生 APFS 基础上补齐 `hfs_fpfs_compat.h` 与 `apfs_fpfs_compat.h` 全量 FPFS `ioctl`，在 `mkjobs.py` 放行 `bird` 支持 iCloud 云盘，并新增 `/dev/annibale-mtp` 与 `annibale_mtpd` 暴露完整 `/private/var/mobile`、DCIM、Downloads 与「我的 iPhone」只读/受限写入浏览。UFS 与分区工具补齐 16 槽写公平限流、Wave-71 活跃链路时钟保护、256G/512G/1T 动态几何校验与在线无损 APFS 容器扩容 `apfs_w_expand()`。

外设与体验侧完成 SM8750 `qup1_se2` 20 MHz 触控 GSI DMA 与 `/dev/annibale-thp`、Wave-70 锁屏触控防误触、Wi-Fi 7 Wave-56 扫描卡顿修复与 Wave-60/60b 硬件校验和卸载、DWC3 USB Wave-68/74b 自愈与 `DEVCTRLHLT` 事件排空修复、Wave-62/74 充电上限与旁路供电、Wave-63 音频高通滤波与响度/低延迟回退、Wave-64 PMIH010X 线性马达波形以及 Wave-65 显示动态降频与户外 HBM；`package_hakios.py` 同时为 `backboardd`、`SpringBoard`、`SharingUIService` 写入 `CA_DISABLE_FILTER_MERGING=1` 修复横屏控制中心与通知中心模糊异常。

## 3. 性能温控与实机反馈专项修复

性能与温控侧合入 ARM64 SSBS2、`+tlb-rmi` 与范围 TLBI、禁启 BCM2837 UBSan 最小运行时、Wave-56 后台 CPUMON 两振保护、Wave-59 按进程 `52/1` `mach_timebase_info` 兼容、Wave-66/69 六档平滑温控与 500 ms 斜率滑翔、Wave-67/68 GPU 显存账本与 Jetsam 非阻塞回收、6 GiB 压缩池、V57 Jetsam 内存预算覆写及 Wave-73 游戏帧率余量调度。

针对实机反馈的单项故障，逐项定位并落地修复：

- **关机与切系统**：`inject_sb26.c` 解除关机滑动与 `CBController` / `FBAsynchronousShutdownTask` 30 秒超时回退循环并合入运营商 OTA 弹窗抑制；`xnuloader` 修复 `platform_annibale` 绕过 `EfiResetCold` 与 `ANNIBALE_PON_RST_HARD` 导致切 HyperOS 需重启两次的问题。
- **相机、指纹、电池与字体**：`camera_pdaf.inc`、`camera_device_worker.inc` 与 `input26_pollers.inc` 消除静置误对焦模糊与陈旧方向翻转；`bkdm1_catacomb.inc` 修复空驱动索引下陈旧目录锁存 `ESTALE` 导致添加指纹立即失败的问题；`AnnibaleBattery.cpp` 修复 0% 闪跳与电池健康键缺失；`air_metal_texels.inc` 修复 R8/A8 字形图集局部更新导致输入框字母 `m` 中竖发黑的问题。
- **蓝牙音频与外放**：蓝牙媒体断开后的外放与音量恢复以及 `bluetoothuserd`/`audioaccessoryd` 启动事件已同步核验并保留同仓并发改动。

## 4. 离线宿主验证结果与真机复测边界

在 WSL `K90-Ubuntu-24.04`（`clang` 18 / `gcc` 13，开启 ASan + UBSan，并抽样运行 TSan）完成 31 项宿主回归套件：

- **打包与生态**：`package-hakios`、`package-jetsam`、`package-services`、`package-weatherd`、`native-job-events`、`bt-jobs`、`mkjobs`、`anisette-2fa`、`apns-fpdec`、`store26-fp26`、`hakios-parity-core`。
- **存储、性能与外设**：`annibale-mtp`、`apfs-hfs-fpfs`、`apfs-expand`、`apfs-ioctl`、`ufs-fairness-geom`、`darwin-expand-plan`、`cpufreq`、`touch-gsi-dma`、`wifi-offload-w56`、`dwc3-recover`、`haptic-w64`、`audio-w63`、`charger-w62`。
- **实机反馈专项**：`sb26-shutdown-guard`、`loader-cold-reset`、`camera-pdaf`、`input26-sensor-poll`、`air-surface-alias`、`audio-recovery`、`audio-lock-echo`。全部新增与变更代码文件均通过 1200 行上限、纯 LF 换行、零宿主路径与 `check-docs.py` / `bootargs.py --check` 门禁。

涉及完整 arm64e iOS SDK 编译产物（含 `build_nacd_deps.sh` 生成的 `annibale_anisetted` 与 `annibale_nacd`）、Apple ID 实时交互登录、App Store 下载运行、蓝牙耳机拔插听感、相机实景与屏下指纹录入的端到端行为，均须在 macOS 打包上机后按真机清单复测确认。
