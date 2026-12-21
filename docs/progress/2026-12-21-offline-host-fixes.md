# K90 社区源码预览 v0.3.5-preview.1（2026-12-21）

适用于 REDMI K90（annibale、SM8750），基线为 XNU 12377 和 iOS 26.6.2（23G90）。[本版发布页](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.1)提供三个仓库的增量补丁和校验文件。本版没有可刷入的镜像，无需对手机做任何操作。

## 1. 体验改动

| 项目 | 开发机验证结果 | 待验收 |
| --- | --- | --- |
| 性能、功耗与发热 | 无法提频时，100 次模拟音频超时对调频线程的唤醒调用从 100 次降至 0 次。24,576 组双域组合通过。保留原有温控阈值。 | 实际功率、温升与交互延迟 |
| 显示与休眠 | 同一合成负载的重绘行数从 1,546 降至 1,135，双缓冲像素与全量重绘一致。关屏后的延迟亮度检查不再主动唤醒面板。 | 真机帧率、关屏与唤醒 |
| 蓝牙 | 模拟控制器唤醒写入失败时，保留未发数据。重试间隔按 20、40、80、160 毫秒增长，上限 160 毫秒。回调不会重复提交已接受的包。 | 耳机持续播放、暂停后恢复、重连与 Wi-Fi 共存 |
| 文件分享 | 8 MiB 合成文件的 APFS 克隆读取次数从 2,048 次降至 64 次。启动缓存保留原生分享服务类别。 | 从「文件」分享 IPA 后无响应的原因仍未确定，需分别复测小文件和大文件 |
| 图形、相机、Wi-Fi 与关机 | 检查跨 4 GiB 地址对齐、相机停流、Iris 格式和生命周期、信道扫描、关机意图与失败日志保留。 | 真实应用、录像、首次加入和实际关机 |

## 2. 电池与亮屏

在已包含本版内核的开发环境中，`kern.annibale.fb_overlay` 的值为 `2` 时显示[电池与亮屏面板](../../assets/brand/k90-power-preview.png)，`1` 为性能页，`0` 关闭。统计页随已有画面更新，每秒最多取样一次，不额外启动定时器。横竖屏、快速切换和两块缓冲区的恢复均做了像素对照。

- SOH 来自电量计健康度读数，缺失时显示双短线。循环数为零和未知值分开处理。
- `battery_test usage` 读取放电量、能耗与有效采样时长。充电、无效读数和超过 7 秒的间断不参与积分。
- `battery_test display` 按亮屏请求计时。首次请求前及唤醒失败后的未知时段不计入覆盖。两个历史都只保留开机后的当前小时和前 23 个小时，重启清空。
- `battery_test powerlog` 只读检查表计数及时间跨度，单条读数和零跨度不能证明已有有效历史。原生电池健康、按应用耗电和屏幕使用时间入口仍待验证。

## 3. Windows 与外设

Windows 和 WSL 的开发通道已覆盖中文路径、分片、清理失败保护、目录列表截断和下载原子替换。归档内可包含空格和空目录。该通道依赖项目已有的 loader 和 annsh。文件资源管理器与 iTunes 的原生识别还需要 USB 设备控制器、Mux 和系统配对流程。

USB 音频目前提供全速 UAC1、PCM16 双声道的播放组件。优先直通 48 kHz，只有 44.1 kHz 可用时使用 128 抽头定点重采样。模拟测试覆盖 6,000 个混音包和 10,000 次缓冲区复用，包括异步反馈、拒绝提交、乱序完成、尾音排空及重连。队列已交叉编译为 ARM64 独立目标文件。仍需接入主机控制器、DMA、热插拔和系统音频路由。

CarPlay 恢复车载能力变化通知。无线配对、投屏、音频与重连需要接收端确认。有线连接还依赖 USB 角色切换。三个原生服务试验默认关闭，具体参数见[开发工具说明](../../tools/k90auto/README.md)。

## 4. 复测范围

WSL 中 54 组定向检查全部通过，其中包含启动参数检查。Windows 上传测试 41 项通过，依赖 POSIX 解包器的 9 项在 WSL 运行，WSL 上传合计 50 项通过。两端的下载 23 项、临时文件交接 8 项均通过。电池温度与充电 49 项、电量计和历史读取 56 项通过。

只读核对 23G90 的 8 份任务配置和程序路径，核对默认、关闭、单项与组合配置。用参考辅助盘任务重建的缓存与原有 563 项逐一相符，包括 30 个 LaunchAngels。参考盘的分享服务原来已正确分类。此次修复覆盖提前生成缓存的构建路径。

在含两个代码子模块的主仓根目录，使用 Python 3、GCC/G++ 和 Bash 可运行以下离线检查。WSL 还需安装对应编译器的 ASan/UBSan 运行库。完整 XNU 和 Apple 框架构建仍需要相应 SDK，本轮没有连接或枚举手机。

```sh
export CC=gcc CXX=g++
python3 -B hackios-xnu-kernel/tools/tests/test-framebuffer-usage.py
python3 -B hackios-xnu-kernel/tools/tests/test-annibale-battery-power.py
python3 -B hackios-xnu-kernel/tools/tests/test-bt-skywalk.py
python3 -B hackios-xnu-kernel/tools/tests/test-annibale-usb-audio.py
python3 -B hackios-xnu-userland/userland/test_mkjobs.py
python3 -B hackios-xnu-userland/tools/tests/test-battery-gauge.py
python3 -B tools/k90auto/tests/test-package-services.py
python3 -B tools/k90auto/tests/test-push-tree.py
python3 -B tools/k90auto/tests/test-fetch-health.py
python3 -B tools/bootargs.py --check
```
