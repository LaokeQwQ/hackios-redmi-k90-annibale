# 2026-12-22 B 槽候选与天气夹具

本轮只在 Windows 和 WSL 生成离线工件，手机保持 Android A 槽。没有执行 fastboot、adb 写入、重启或槽位切换。

## B 槽候选

候选目录为 `private B-slot candidate directory`。

镜像文件为 `boot-ios-M3E-v3-AITO-b-transition-20261222.img`。

镜像 SHA256 为 `0fbfa336b129b8574e76d6c20d6a17f03d1f8c92e9ff029e9302df5df7914979`。

镜像大小为 `100663296` 字节，仍使用项目的 96 MiB Android handoff 容器格式。

loader 文件为 `loader-phone.efi`，SHA256 为 `57ad771df05460f0bb2205a016f2e59e03e4eb3d99ccffa17df3d2fc06079da0`。

loader 的版本字符串为 `M3E-v3-AITO-dev-20261222`，二进制中包含 `ANDROID` 和 `HYPEROS` 桥接画面文本。

loader 的 `oem android` 分支在离线构建检查中包含“更新 Android 槽和 Boot LUN、显示四帧短过渡画面、再重启”的顺序；本轮没有在手机上执行该分支。

过渡画面只填补 loader 到 HyperOS 接管之间的空档，HyperOS 原生动画仍由 Android 自己绘制。

候选根盘 SHA256 为 `900bad22852c73942267a59be2722bb1a72f5b7a464f3282a3fd3a22532f871c`。

APFS 根 inode 的权限由 `0700` 修正为 `0755`，容器大小保持 `36630528` 字节。

根盘通过项目 `apfsck` 校验，校验只涉及根 inode 记录及其 Fletcher checksum。

AVB `verify_image` 通过，`verification.txt` 随候选包保存。

组合脚本对 handoff 容器逐项比较，确认 `dtb`、Android ramdisk、identity、memsize、rdimage 和 shim 未改变。

候选的 `kernel` 字段仍来自本地 `v0.3.4` 参考 payload，因为当前树没有完整 IPSW 与固件输入来重建整套系统卷。

因此该候选可以用于后续本地结构检查，不能宣称已经包含本轮全部内核、用户态和驱动修复。

## 天气离线夹具

`tools/k90auto/weather-fixture.py` 生成确定性 JSON，包含当前天气、24 小时预报和 10 天预报。

夹具为 `airQuality`、`weatherAlerts`、`weatherChange` 和 `dataNotice` 写入显式 `unavailable` 状态。

这四个状态对应历史日志里 WeatherWidget 因产品缺口而拒绝完整缓存的场景。

夹具的 provenance 固定为 `offline-fixture`、`network=false`、`fairplay=not-used`。

夹具不包含 FairPlay token、Mescal 签名、entitlement 或网络凭证。

夹具只用于主机侧缓存和 UI 渲染测试，不能写入生产 Weather 共享容器。

它也不能替代真实 WeatherKit 授权、定位、网络 bearer 或 CloudKit 验收。

## 已执行检查

- loader AArch64 编译和 PE/UEFI 链接完成。
- loader 的重复链接产物在现有构建流程中保持可复核。
- B 槽 handoff 容器结构读取完成。
- APFS 根 inode 和容器完整性检查完成。
- AVB image 验证完成。
- 天气夹具生成和产品状态检查完成。

## 后续验收

1. 取得完整 IPSW、固件和当前内核构建输入后，重新生成完整 B 槽 payload。
2. 重新核对 build-id、根盘树、loader hash、AVB 和 payload cmdline。
3. 用户明确切换到 B 槽后，观察基带 PAS、SMP2P、QMI/WDS、蓝牙 H4 和服务启动日志。
4. 用真实日志分别验收天气、屏幕时间、截图、TrollStore、USB 音频和视频模式。
