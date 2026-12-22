# 2026-12-22 B 槽候选与天气夹具

本轮只在 Windows 和 WSL 生成离线工件，手机保持 Android A 槽。没有执行 fastboot、adb 写入、重启或槽位切换。

## 1. B 槽候选

本地结构验证镜像保存在私有 B 槽候选目录；它不是当前源码对应的完整刷机包，旧的 transition 镜像只作为输入备份。

镜像文件为 `boot-ios-B-M3E-v3-AITO-ready-20261222.img`。

镜像 SHA256 为 `d6637d4d8fbf784599e4047a0ea0c87da04a635731d1376b8d27b253de4f82e7`。

镜像大小为 `100663296` 字节，仍使用项目的 96 MiB Android handoff 容器格式。

loader 文件为 `loader-phone.efi`，SHA256 为 `3b87693419713936819ce7533ff9fc30cd943bda72b21c8bee35cd43cc70c002`，大小为 `314880` 字节。

loader 的版本字符串为 `M3E-v3-AITO-rc1`，二进制中包含 `ANDROID` 和 `HYPEROS` 桥接画面文本。

loader 的 `oem android` 分支在离线构建检查中包含“更新 Android 槽和 Boot LUN、显示四帧短过渡画面、再重启”的顺序；本轮没有在手机上执行该分支。

过渡画面只填补 loader 到 HyperOS 接管之间的空档，HyperOS 原生动画仍由 Android 自己绘制。

候选根盘 SHA256 为 `1cb7c2579b032d5b199f940934c8d52ebba28934f48957056004af707a3d0dd9`。

APFS 回读包含 753 项；根目录和 `/lib/libannibaleair.dylib` 均为 `0755`，其余内容和元数据保持不变，容器大小为 `36630528` 字节。

根盘通过项目 `apfsck` 校验，校验只涉及根 inode 记录及其 Fletcher checksum。

AVB `verify_image` 通过，`verification.txt` 随候选包保存。

组合脚本对 handoff 容器逐项比较，确认只有 `loader.efi` 和 `ramdisk` 变更，`kernel`、Android ramdisk、identity、memsize、rdimage、cmdline、设备树和 shim 未改变。

候选的 `kernel` 字段仍来自本地 `v0.3.4` 参考 payload，因为当前树没有完整 IPSW 与固件输入来重建整套系统卷。

因此该候选只完成启动卷权限修复和容器级检查；不含本轮源码全部修复，不能用于完整真机验收。

## 2. 天气离线夹具

`tools/k90auto/weather-fixture.py` 生成确定性 JSON，包含当前天气、24 小时预报和 10 天预报。

夹具为 `airQuality`、`weatherAlerts`、`weatherChange` 和 `dataNotice` 写入显式 `unavailable` 状态。

这四个状态对应历史日志里 WeatherWidget 因产品缺口而拒绝完整缓存的场景。

夹具的 provenance 固定为 `offline-fixture`、`network=false`、`fairplay=not-used`。

夹具不包含 FairPlay token、Mescal 签名、entitlement 或网络凭证。

夹具只用于主机侧缓存和 UI 渲染测试，不能写入生产 Weather 共享容器。

它也不能替代真实 WeatherKit 授权、定位、网络 bearer 或 CloudKit 验收。

## 3. 已执行检查

- loader AArch64 编译和 PE/UEFI 链接完成，重复链接可复核。
- loader 的重复链接产物在现有构建流程中保持可复核。
- B 槽 handoff 容器结构读取完成。
- APFS 753 项路径、类型、权限、所有者和内容摘要回读完成。
- AVB image 验证完成。
- 天气夹具生成和产品状态检查完成。

## 4. 后续验收

1. 在 macOS + Xcode 环境取得完整构建输入后，重新生成包含当前 XNU 和用户态提交的完整 B 槽 payload。
2. 重新核对 build-id、根盘树、loader hash、AVB 和 payload cmdline。
3. 用户明确切换到 B 槽后，观察基带 PAS、SMP2P、QMI/WDS、蓝牙 H4 和服务启动日志。
4. 用真实日志分别验收天气、屏幕时间、截图、TrollStore、USB 音频和视频模式。
