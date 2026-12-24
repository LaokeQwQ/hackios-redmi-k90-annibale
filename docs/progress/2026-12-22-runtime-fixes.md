# 2026-12-22 runtime fixes

本轮工作保持 K90 在 Android A 槽，所有改动先在 Windows/WSL 离线树验证。没有把本轮源码写入手机，也没有把设备专属镜像、日志或 MAC 地址放入仓库。

> 这是 12 月 22 日的历史记录。12 月 24 日已切到上游等待队列处理；没有唤醒时不得重复发起操作，原有重试夹具不再代表当前实现。最新状态见[逐项核查](2026-12-24-issue-coverage.md)。

## 1. 已落地

### 基带 PAS 重试

现场日志显示 `PAS_AUTH_AND_RESET(modem_dtb, pas=38)` 首次返回 `rc=2`，随后基带阶段停止，CommCenter 没有进入 QMI/WDS 工作状态。这会同时表现为蜂窝无限搜索和热点不可用。

内核现在只对 `SCM_PAS_AUTH_AND_RESET` 的 tracked 调用把 `rc=2` 当作临时 WAITQ 结果重试。INIT、MEM_SETUP 和 SHUTDOWN 的 `rc=2` 仍保持终止语义，避免把真实错误变成无界重试。

回归夹具覆盖首次 `rc=2`、第二次成功、PAS ownership 和 quiesce 释放。

### 蓝牙会话和固件下载

蓝牙关闭时，旧 H4 帧的 type、header position、remaining length、length low byte 和 discard 状态现在全部清零。UART 中在回调关闭后到达的尾字节也会丢弃，避免下一次打开蓝牙时把新命令接在旧帧后面。

固件下载每 5 秒检查一次是否有进度。没有进度时记录原因并结束 bring-up，让 BlueTool 获得失败回调，不再无限等待。动态波特率切换成功后会记录旧速率、新速率和 ROM 确认结果，便于判断运行镜像是否包含新代码。

这些改动只修复 HCI transport 的状态和失败收口。当前音频 HAL 仍只有本地扬声器、Codec、Hawking 和 Actuator，没有可证明工作的 Bluetooth A2DP/LE Audio PCM sink，所以本轮没有宣称蓝牙音乐已经完成。

### Android hand-off 过渡画面

loader 的 `oem android` 成功更新 Android 槽和 UFS Boot LUN 后，会在重启前绘制四帧短暂的 `ANDROID / HYPEROS` 进度桥接画面。随后由 HyperOS 自己接管屏幕并显示其原生开机动画。该画面只覆盖 loader 到 Android 的空档，不能替代 HyperOS 的动画资源。

### Screen Time、PowerLog 和 USBHost

正式 `tools/release/build-all.sh` 默认向 userland 和 package 阶段传入 `SCREEN_TIME_EVENTS=1`、`USB_DEVICE_EVENTS=1`、`REST=1` 和 `POWERLOG_TRIAL=1`。环境变量可显式设为 `0` 做对照构建。直接调用 `package.py` 的基线行为保持不变。

这让正式根盘包含 Screen Time、PerfPowerServices 和 USBHost 事件所需的 launch jobs。它不能伪造历史数据；首次启动后仍需在设备上观察事件是否持续产生，以及 PowerLog 是否引入额外待机功耗。

## 2. 现场证据与边界

- 旧 B 槽镜像运行的是 dirty 的旧内核 build-id，因此旧日志不能证明本轮源码已经在设备上。
- 旧日志没有出现蓝牙波特率切换、HCI reset、serving 或 A2DP stream，只有上层 profile 注册；不能把配对记录当成蓝牙控制器已工作。
- Screen Time 与 PowerLog 服务在旧包中没有完整启用；本轮只修发布配置和打包检查，未声称真机页面已验收。
- WeatherWidget 的网络请求在旧日志中没有得到 HTTP 状态，且基带没有完成 PAS；天气不可用更可能是网络 bearer 问题。没有加入伪造天气或定位数据。
- 现场没有 TouchID、2D FaceID 或可工作的 BiometricKit endpoint 证据；没有伪造生物识别服务。
- Siri、Apple 登录、LDAC、CarPlay、真实 USB 音频、截屏按键和视频模式仍需各自的真机日志与硬件路径，不能用宿主测试冒充完成。

## 3. 离线验证

已通过：

- `test-annibale-modem-ssr.py`（WSL，ASan/UBSan）
- `test-bt-hci-event.py`（WSL，ASan/UBSan）
- `test-bt-download-rate.py`
- loader AArch64 `clang -fsyntax-only`
- `test-package-services.py`
- `test-package-weatherd-urlsession.py`
- `test-package-native-containers.py`
- `test-weather-timing.py`
- battery gauge 离线夹具

未通过或未运行的项目是宿主环境缺少 Darwin CoreFoundation/IOKit、Windows 缺少编译器的既有限制，不代表本轮代码已经在真机通过。

## 4. 下一步

1. 以本轮内核和 userland 重新生成完整 B 槽候选镜像，并核对 payload build-id、root APFS 753 项、AVB 和 loader hash。
2. 在用户明确切到 B 槽后观察基带 `PAS_AUTH... rc=0`、SMP2P READY、GLINK、QMI/WDS，以及蓝牙 baud switch、taken、reset、serving 四组日志。
3. 先确认 HCI transport 稳定，再实现真实 Bluetooth audio sink、耳机左右耳/盒电量和设备类型弹窗。
4. 继续按周期 fetch 三个 upstream remote；新提交先做共同祖先三方审阅，再合并到开发分支。
