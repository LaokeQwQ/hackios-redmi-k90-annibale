# REDMI K90 更新日志

[上游安装包](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/latest) · [首次安装](docs/user-guide.md) · [全部发布包](https://github.com/iola1999/hackios-redmi-k90-annibale/releases)

**社区分支 · [v0.3.5-preview.7](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.7)（2026-12-24）** 本版只发布源码和测试资料。下方正式版安装和升级步骤不适用于本预览。

## 1. 升级说明

### [v0.3.5-preview.7](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.7)（2026-12-24，社区源码预览）

- 复核三个上游仓库的 54 条公开 Issue 和 156 条评论。新增横屏旋转错位 #57，更新关闭状态，逐条列出[本分支证据和剩余验收项](docs/progress/2026-12-24-issue-coverage.md)。支持生成并复查无原始日志的逐项宿主测试报告。
- 音频：修正听筒模式下 USB 抢占输出、切换后残留音量和瞬时错误引起的持续静音；最后一个麦克风客户端关闭时清除活跃状态。尚未验证实机贴耳音量、麦克风录制和 Type-C 音频。
- 图形：合入横屏背景方向修正，修复同一表面多个视图间未及时同步的问题。帧率悬浮窗区分忙碌和空闲时间，同时保留功耗页；不把绘制耗时换算的读数当作面板实测刷新率。
- 储存和设置：合入目录统计和卷标识修订，修正子项读取失败时仍返回完整结果的问题。应用占用列表、电池曲线和屏幕时间均需单独验收。
- 启动和网络：限制固件映射窗口，不把最后一行 GPU 日志当作重启原因。允许使用者明确选择开放网络，不自动降低已保存网络的安全级别。网页认证仍需按正常流程测试。
- 打包：校验内核实际链接的无线驱动与启动卷内的 AIR 图形库，拒绝旧构建产物混入。源码、单个对象文件和完整手机镜像是不同的交付物。

### [v0.3.5-preview.6](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.6)（2026-12-24，社区源码预览）

- 核对三个上游仓库的公开 Issue，按[逐项记录](docs/progress/2026-12-24-issue-coverage.md)区分实现、部分覆盖、待定位与平台限制。通过 `python3 tools/issue-coverage.py --live` 可检查清单是否过时。
- 同步内核、用户态的 `k90-port` 及顶层 K90 相关工具和文档。修正 Linux 7.0.14 的无线驱动补丁上下文，保留本分支的蓝牙队列、休眠和 USB 音频代码。
- 修正蓝牙中断与休眠交接、扬声器启动恢复、触控和接近模式下发。补充时钟、屏幕唤醒、Metal 行距与方向处理的宿主回归。菜单和电脑命令两条返回 HyperOS 的路径都在确认切槽成功后播放过渡。
- 同步上游 #53：修正 Skiko 获取新命令缓冲区时的初始状态、内部错误码、分支采样器和两类 OpenGL 图元。上游在哔哩哔哩 9.25.0 的测试结果不是本分支的真机结果。
- 针对 #55 复现两种整屏视频缓冲超过旧上限的问题，将 Metal 这一路的上限设为 18 MiB，补充完整分辨率、越界与失败回收测试。抖音白闪仍待真机复测。
- 针对 #56，按服务保留屏幕时间所需的七项原始通知，在组合试验中检查电池与储存详情服务。旧卷已有储存服务，应用占用无法载入的根因尚未确定；三个页面均未在真机验收。
- 构建时核验实际内核输入和产物，打包时记录音频、Metal 等组件的来源，并核对最终设备候选和旧镜像。保留旧版本供比较，不将设备镜像、私有日志或固件发布到仓库。
- 未在新内核和新用户态组合下完成手机验收。没有开启新充电协议，也未将板级 USB 主机、耳机电量、原生屏幕使用时间和电池统计列为已解决。

### [v0.3.5-preview.5](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.5)（2026-12-22，社区源码预览）

- 内核常态采样请求 MCA_IBUS，仅在 PMIC 返回本轮实测 VBUS 和 IBUS 后发布适配器电压、电流和瓦数。新增回归覆盖无 IBUS 和实测 1.2 A 输入；PD/MI-PPS 协商仍未实现。
- 蓝牙服务在创建 pump、完成 IRQ 配置后才发布就绪；UART FIFO、波特率切换和启动失败回归已在 Windows 与 WSL ASan/UBSan 通过。
- AirDrop 在没有 `awdl0` 时不再误报可用，新增离线契约测试。
- B 槽 M3E 候选 `d6637d4d…` 已本地完成 96 MiB 容器、753 项 APFS 和 AVB 回读；候选仍保留 v0.3.4 内核二进制，未上传或刷写。
- Windows 和 WSL 各有 15 项电池、蓝牙、USB 音频/xHCI、loader 与用户态宿主测试通过；CoreMotion 测试因需要 Darwin IOKit 在这两种环境跳过。
- 蓝牙耳机类型、左右耳/充电盒电量、A2DP/LE Audio/LDAC、真实 USB 主机控制器、iTunes、CarPlay、原生电池页面、屏幕时间和 TrollStore 分享入口仍需硬件联调。

升级到 `v0.3.x` 前，先备份个人数据。按手机上已安装的版本选择步骤：

| 当前版本 | 升级步骤 |
|---|---|
| `v0.2.3`～`v0.2.8`、`v0.3.0`～`v0.3.3`、`v0.3.4-rpmb.1` | 复用同一台手机的固件和 Wi-Fi 出厂地址，重新[合成](docs/user-guide.md#6-合成引导镜像)并[刷入引导镜像](docs/user-guide.md#10-刷入引导镜像)。保留原分区、系统盘和数据盘。 |
| `v0.2.0`～`v0.2.2` | 先在 Android 下按[第 5 步](docs/user-guide.md#5-读取手机固件)补采 `wifi-mac`，再合成并刷入引导镜像。 |
| `v0.1.2`～`v0.1.4` | 先按[部署手册](docs/plan/dual-boot-setup.md#4-建立数据卷)将 `ANNFS001` 数据盘转为 APFS 并划出 `darwin_nvram`，再补采 Wi-Fi 地址、合成并刷入引导镜像。 |
| `v0.1.0`、`v0.1.1` | 旧数据盘无法转换。备份后按[部署手册](docs/plan/dual-boot-setup.md#4-建立数据卷)重建数据卷，再按[体验说明](docs/user-guide.md)准备固件和引导镜像。重建会清空原 iOS 数据。 |

若升级期间更新过 Android，刷入前先按[槽位轮换说明](docs/plan/dual-boot-setup.md#6-android-系统内更新ota与槽位轮换)确认当前闲置槽位。

## 2. v0.3.x

### [v0.3.5-preview.2](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.2)（2026-12-22，社区源码预览）

- 合并上游 SPU、GNSS、天气、蓝牙传输与 GLD yInvert 更新，同时保留本分支的电量计、屏幕时间、USB 音频和 Windows 文件传输回归。
- 修复打包流程没有检查启动卷根目录权限的问题，APFS 写入后会回读全部路径、权限、所有者和内容摘要。
- 生成 M3E B 槽本地候选并确认 753 个 APFS 项仅有根目录与 AIR 权限变化；候选镜像未上传，也未在手机上刷写。
- 真实 USB 主机控制器、DMA、CarPlay、iTunes 识别、原生电池页面和 TrollStore 分享入口仍需硬件联调。

### [v0.3.5-preview.1](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/releases/tag/v0.3.5-preview.1)（2026-12-21，社区源码预览）

- 电池与亮屏悬浮窗可显示电量计健康度、循环次数、累计放电量、能耗和请求亮屏时长。
- 优化受限状态的 CPU 唤醒、显示重绘、蓝牙收发与重连。修正 Windows 文件传输中断后可能覆盖目标文件的问题。
- 加入 USB 音频播放队列、采样率转换和三组可选的系统服务配置。修正分享服务分类和 APFS 文件复制路径。
- [离线验证记录](docs/progress/2026-12-21-offline-host-fixes.md)列出 54 组检查的范围。真机续航、蓝牙播放、系统设置页面、文件分享、iTunes 和 CarPlay 仍需验证或继续实现。

### [v0.3.4](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.3.4)（2026-12-20）

[构建与真机验证记录](docs/progress/2026-12-20-release-v0.3.4.md) · [主仓 13 个提交](https://github.com/iola1999/hackios-redmi-k90-annibale/compare/v0.3.3...v0.3.4) · [内核 11 个提交](https://github.com/iola1999/hackios-xnu-kernel/compare/v0.3.3...v0.3.4) · [用户态 11 个提交](https://github.com/iola1999/hackios-xnu-userland/compare/v0.3.3...v0.3.4)

沿用 iOS 26.6.2（23G90）。从 v0.3.3 或 v0.3.4-rpmb.1 升级，只需重新合成并刷入引导镜像。其他版本见[升级说明](#1-升级说明)。

#### 锁屏与设置

- [锁屏密码 #30](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/30)：可以打开密码设置、启用和更改密码。修复正确输入后返回设置首页、确认按钮持续转圈，以及按电源键锁屏后再次点亮无需输入密码的问题。系统服务会保存密码状态，并接收锁定和解锁通知。
- 修复手机闲置时后台钥匙串请求反复弹出密码框的问题。首次解锁后，允许后台访问的项目在重新锁屏后仍可使用。要求用户在场的项目和跨重启读取仍待验证。[实测与限制](docs/analysis/2026-12-19-s33-passcode-ratchet.md)
- **安全范围**：锁屏密码只保护系统界面。K90 缺少 Apple SEP 硬件隔离，数据卷也未启用原生文件数据保护。请勿依靠锁屏密码保护离线数据。

#### 蓝牙与蜂窝网络

- 蓝牙控制器在启动期间输出转储时，系统可在加载 Wi-Fi 固件前独立复位蓝牙，清空串口残留数据后重试。初始化失败时，BlueTool 会报告错误并限制重试频率，修复 `bluetoothd` 反复重启的问题。已验证附近设备扫描，耳机配对、重连和音频仍待验收。[启动记录](docs/analysis/2026-12-01-rca-p5-bluetooth-transport.md#26-p6-低速握手失败后的蓝牙服务重启)
- [基带启动 #20](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/20)：合入 `v0.3.4-rpmb.1` 的修复，按存储设备报告的上限读取 RPMB，解决旧的 64 帧限制导致 82 帧请求失败的问题。反馈设备的实际驻网结果仍需确认。
- [双卡 #18](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/18)：分别跟踪两张卡的身份、网络注册状态和网络偏好。拔卡后清除对应缓存，忽略迟到的旧卡读取结果。已通过宿主测试，双卡同时驻网、通话和数据业务仍待真机验收。

#### 录屏与显示

- [控制中心录屏 #29](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/29)：补齐录制和写入进程的编码器注册，修复开始录制即失败、停止时保存失败及成片只有少量视频帧的问题。超出硬件编码尺寸的 SDR 录屏会缩小后使用 H.264，测试机已连续保存 882×1920 视频，实测约 16～18 fps。HDR 和尺寸已符合要求的录制保留原格式。[录屏实测](docs/progress/2026-12-17-issue29-screen-recording.md)
- 新增[屏幕性能面板](docs/analysis/2026-12-19-framebuffer-performance-overlay.md)，可查看实际帧率、近期曲线、CPU、GPU、内存和温度，支持横竖屏。静止画面不再因面板重复刷新，关闭后立即恢复原画面。正式版默认关闭，开发测试轮默认开启。

#### 游戏与图形

- 《原神》默认模式：修复加载后黑屏、白屏、单色场景和着色器编译闪退。修正天空、草地、水面、光照和角色颜色异常，以及人物身上大面积暗色、面部色块和轮廓闪烁。[纹理绑定](docs/analysis/2026-12-17-rca-g44-genshin-texture-type.md) · [编译崩溃](docs/analysis/2026-12-18-rca-g45-genshin-ir3-uclz.md) · [画面复测](docs/analysis/2026-12-18-rca-g46-genshin-residual-rendering.md)
- 图形驱动修正纹理类型不匹配时的采样、压缩纹理创建与复制、立方体纹理分面渲染、分离深度和模板附件的处理。着色器按名称匹配顶点输出与片元输入，并支持动态面剔除、顶点绕序、填充模式和深度偏移。
- 修复比较采样校验过严导致整批绘制失败的问题。已观察到场景持续更新，[兼容模式](docs/analysis/2026-12-18-rca-g47-genshin-compat-shadow.md)开关和阴影画面仍待人工确认。

#### 开发与诊断

- 图形抓取记录顶点布局、着色器、缓冲区、采样器和附件，支持按绘制规模筛选、逐级提取纹理、解码 ASTC 并在主机回放。原始纹理导出需显式开启。
- 日志归档保留较晚到达的事件，新增密码请求摘要和钥匙串回归测试。使用 [ios-state.py 的蓝牙选项](tools/k90auto/README.md)可一次采集进程、启动状态、波特率和接收溢出次数。
- 修复干净构建中方向服务已在基础盘、打包阶段却要求再次新增该文件的问题。打包继续核对可执行文件、作业配置和启动缓存。
- [文档目录](docs/README.md)补充了显示、充电、温控、休眠、USB、蓝牙、蜂窝、定位、传感器、指纹及其他外设方案，并更新天气、推送、游戏渲染和上游 UEFI 调研。这些设计稿不计入已交付功能。

### [v0.3.3](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.3.3)（2026-12-16）

- 修复从桌面打开应用后画面变亮、回到桌面又变暗的问题。HDR 内容暂按普通亮度范围显示。[分析](docs/analysis/2026-12-16-rca-g42-edr-brightness.md)
- 修复 PiliPlus 打开视频即闪退的问题。第三方应用现在可以创建 OpenGL ES 上下文，已验证 PiliPlus 播放、暂停、恢复和退出。[分析](docs/analysis/2026-12-14-rca-g40-opengles-registry.md)
- 修复从「照片」选照片设为墙纸时，编辑界面转圈后墙纸选择器反复重新加载的问题。[分析](docs/analysis/2026-12-15-rca-g41-photo-wallpaper.md)
- CPU 和 GPU 温控按原厂设备树调整：90 °C 开始降频，95 °C 降到最低档，电池到 42 °C 和 45 °C 时分两级限频。CPU 频率上限放开到原厂的中核 3532 MHz、大核 4320 MHz
- 存储空闲 50 ms 后进入低功耗状态（UFS Auto-Hibern8），发布包首次默认开启。日常测试载荷的五组 USB 供电锁屏对照中，开启后整机负载低 0.56～0.98 W。[依据](docs/analysis/2026-12-01-rca-p23-idle-power-gap.md#纳入日常载荷)
- 修复系统普通重启时停在卸载 `/dev` 的问题。USB 临时启动下 loader 已能收到重启请求，从开机菜单启动后能否自动重新进入 iOS 尚未验证。[复测](docs/analysis/2026-12-01-rca-p20-shutdown-restart.md#10-修复后复测2026-12-14)
- 修复连接 Wi-Fi 时设置页排队的扫描请求被丢弃的问题。

### [v0.3.2](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.3.2)（2026-12-14）

- 控制中心的「屏幕镜像」可以直接投到同一局域网内的 Mac。打开 Mac 自带的隔空播放接收器，在手机上选中这台 Mac，然后在 Mac 上接受请求。[使用方法](docs/user-guide.md#11-日常使用与切换)
- H.264 编码改用骁龙 SM8750 的 Iris 视频硬件，优化桌面缩放和色彩转换。用发布包刷入一台 K90 后连续翻页，Mac 在 12.029 秒内显示 684 帧，约 56.9 fps。开始和停止镜像时仍有丢帧。[发布验证记录](docs/progress/2026-12-14-release-v0.3.2.md#3-真机验收)

### [v0.3.1](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.3.1)（2026-12-14）

- 隔空投送默认开启。在「照片」里可以向 Mac 发送图片，Mac 发来的图片会存入图库。已用 PNG 验证双向传输，首次接收偶尔超时，大文件传输较慢。[真机记录](docs/analysis/2026-12-01-rca-p17-airdrop-awdl.md#15-默认配置验收)
- 修复 PiliPlus 只有页面布局、文字和图标空白的问题。已在 2.2.1 上验证首页、搜索页和重新启动后的显示。[Issue #14](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/14)
- 控制中心的「屏幕镜像」可以列出同一局域网内的接收设备。发布包未包含实验性 H.264 编码器，实时画面仅在本地实验包与 Mac 上修改过的 UxPlay 之间验证通过。[接收端测试](docs/analysis/2026-12-01-rca-p17-airdrop-awdl.md#163-接收端结果)
- 恢复无线 CarPlay 所需的配件服务。可在「设置 → 通用 → CarPlay 车载」搜索车辆，尚未连接车机验证。[测试范围](docs/analysis/2026-12-14-p26-carplay.md#7-12-月-14-日无车实测)

测试机首次开机时基带启动失败，重启后恢复。系统报告无 SIM 卡，本轮未复测移动数据、通话和短信。[发布验证记录](docs/progress/2026-12-14-release-v0.3.1.md)

### [v0.3.0](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.3.0)（2026-12-13）

- 实体 SIM 卡支持 5G SA/LTE 双栈移动数据、VoNR 双向通话和原生短信收发。
- 修复基带启动约 217 秒后停机的问题，以及在控制中心快速开关 Wi-Fi 时的连接异常。独立启动容器上限由 55 MiB 提高到 128 MiB。

## 3. v0.2.x

### [v0.2.8](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.8)（2026-12-09）

修复部分设备开机加载固件时因内核映射空间耗尽而崩溃的问题。[Issue #4](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/4)

### [v0.2.7](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.7)（2026-12-09）

支持实体 SIM 卡驻网并显示运营商和信号。改善 120 Hz 桌面滚动和电脑 USB-A 口充电，新增 macOS 远控窗口 K90Remote。

### [v0.2.6](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.6)（2026-11-30）

调整多任务、长按、开关和键盘的触觉反馈。插拔充电线后，电池图标和充电状态会在 1 秒内更新。

### [v0.2.5](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.5)（2026-11-28）

恢复天气城市卡片、预报温标和空气质量地图的显示。改进 Safari 视频播放、后摄自动对焦和媒体音量调节。

### [v0.2.4](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.4)（2026-11-28）

修复锁屏和通知中心黑屏、后摄无法打开及前摄方向问题。蓝牙可以扫描附近设备。

### [v0.2.3](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.3)（2026-11-27）

支持内置麦克风录音，修复图库缩略图空白和桌面翻页冻结。合成引导镜像时开始导入本机 Wi-Fi 出厂地址。

### [v0.2.2](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.2)（2026-11-22）

拍照后可保存到图库。修复后摄条纹和前摄偏色，支持点按对焦与曝光补偿。

### [v0.2.1](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.1)（2026-11-18）

修复蓝牙启动失败导致的设置和控制中心卡死。重启解锁后保留屏幕亮度，内核崩溃日志加入调用栈。

### [v0.2.0](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.2.0)（2026-11-16）

iOS 数据盘改用 APFS，新增独立的 `darwin_nvram` 分区。引导镜像带有自己的 AVB 页脚，修复刷入较大镜像后直接进入 Android 的问题。

## 4. v0.1.x

### [v0.1.4](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.1.4)（2026-11-16）

修复 Safari、短信和相机闪退。扬声器可以播放声音，支持 H.264 硬件解码和通过 TrollStore 从「文件」安装应用。

### [v0.1.3](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.1.3)（2026-11-13）

Wi-Fi 开机后自动连接已保存的网络。修正亮度滑块与屏幕亮度不同步的问题，支持调节手电筒亮度。

### [v0.1.2](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.1.2)（2026-11-10）

引入 `ANNFS001` 数据盘、GPU 按需调频和跨重启着色器缓存。

### [v0.1.1](https://github.com/iola1999/hackios-redmi-k90-annibale/releases/tag/v0.1.1)（2026-11-09）

替代已撤下的 `v0.1.0`。提供预构建内核、引导程序和本地合成工具，支持在 REDMI K90 上启动 iOS 26.6.2。
