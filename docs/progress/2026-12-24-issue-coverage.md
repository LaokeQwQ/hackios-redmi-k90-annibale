# 上游问题逐项核查（2026-12-24）

这是一次源码和主机测试核查，不是手机验收报告。**2026-12-26 UTC 实时快照：上游顶层 63 条 Issue（27 开放、36 关闭）、164 条评论；内核和用户态仓库排除 PR 后各 0 条 Issue。** 同步检查 issue 元数据，并复核本轮新增/变更讨论。上游关闭、上游设备报告和本分支主机测试都不等于本分支手机验收。表内“已接入”只表示有对应代码，不表示原问题已在本 fork 全部消失。

**63 条 Issue（27 开放、36 关闭），164 条评论**


## 1. 范围和读法

- 代码基线：顶层上游最新提交为 `18cfc99`（本地 fork 工作提交仍为 `6683d26`）；内核和用户态远端最新分别为 `bcc3590` 和 `4b1cd7d`，本地工作树分别为 `acda818` 和 `aa98d8a`。本轮只选择性移植可独立验证的修订，不做跨仓库整合。独立安装器子模块未变更，不把其上游变动计入本轮。
- “已接入”只表示相关实现进入本分支；“部分”表示还缺功能、根因证据或独立子场景；“待定位”不等于已修复；“平台限制”不承诺可用。**本轮没有机身上的通过项**。上游实测与本机实测分开记录。
- 测试索引：`K` 为内核 `tools/tests`，`U` 为用户态 `tools/tests`，`A` 为用户态 `tools/mesa/tests`，`T` 为顶层 `tools/k90auto/tests`，`R` 为顶层 `tools/release`。每个索引对应目录下的 `test-名称.py`，只说明测试覆盖面，不暗示整条 Issue 通过。
- 上游状态、评论数与最后更新时间来自同一轮 API 记录。表中链接可回看原讨论；不转载日志、固件、帐号信息和设备标识。核对命令见第 4 节。

## 2. 全量清单

| 上游 | 状态 | 评论 | 场景 | 分支 | 代码与证据 | 仍需验收 | 上游更新 UTC |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| [#2](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/2) | 关闭 | 1 | 默认 Wi-Fi 参数 | 部分 | `boot_profile.py` 与 `mkstandalone.py` 默认参数均补入 `wifi=1`；`T:make-payload`（12/12）及 standalone packager 单测核对生成 payload cmdline exactly-once。 | 仍需从最终 `boot-ios.img`/启动槽读回哈希及 cmdline，并在目标机冷启扫描和关联 Wi-Fi；不能用 `wifi_station=1` 或旧包代替。 | 2026-12-02T17:51:26Z |
| [#3](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/3) | 关闭 | 3 | 新 HyperOS 版本支持 | 平台限制 | 安装前置条件和固件适配不是同一问题 | 记录具体 SKU、系统构建号和支持矩阵，不对未知组合承诺可用 | 2026-12-06T14:31:35Z |
| [#4](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/4) | 关闭 | 5 | 12 GiB 机型启动分配失败 | 部分 | `K:annibale-ipa-map` 复现未对齐映射多出 16 KiB 并限制为含页对齐不超过 4 MiB。ARM64 用户态模拟覆盖 16,384 个页内偏移，不能证明与原帖同因 | 同容量机型连续冷启，记录最早的分配失败位置 | 2026-12-09T08:16:07Z |
| [#5](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/5) | 关闭 | 2 | 无 SIM 持续搜索 | 已接入 | UIM 状态与等待队列改动，`K:annibale-modem-uim` | 空卡槽冷启观察状态栏和功耗；有卡搜索另测 #7 | 2026-12-24T03:11:53Z |
| [#6](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/6) | 开放 | 2 | Apple 账户与商店 | 平台限制 | 无原生账户服务可用性证据 | 仅以官方支持的登录结果为准，不模拟身份或签名 | 2026-12-24T02:35:51Z |
| [#7](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/7) | 开放 | 2 | 蜂窝注册、制式、复位 | 部分 | `K:annibale-modem-nas` 和 `K:annibale-modem-wds` 覆盖消息与数据会话 | 双卡、4G 偏好、信号格、承载切换、复位恢复各自验收，不能用无卡结果替代 | 2026-12-24T02:35:49Z |
| [#8](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/8) | 开放 | 1 | 天气组件、锁屏耗电、计时器 | 部分 | `T:weather-timing` 只覆盖计时；Mescal/weather signer 出现在上游最新代码，但当前 fork 的用户态与打包集成未含该实现。 | 上游评论称天气请求成功，但锁屏功耗和 EL0 计时仍未解决；本 fork 没有天气真机验收，不合成或伪造 FairPlay 数据 | 2026-12-25T11:03:57Z |
| [#9](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/9) | 开放 | 17 | 扬声器无声与音量失效 | 部分 | `U:audio-recovery` 覆盖会话重开、按路由恢复音量与静音、拒绝切换失败后的音频块；听筒另见 #51 | 分别核查媒体和通话的 PCM、音量零、放大器状态和多客户切换，不清数据 | 2026-12-24T02:35:33Z |
| [#10](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/10) | 开放 | 25 | 特定固件 Wi-Fi、SIM 与零音量 | 部分 | `K:annibale-wifi-scan-state`、`K:annibale-modem-uim`、`U:audio-recovery` | 同版本固件分测扫描、注册和各路静音；不概括为全系列已适配 | 2026-12-24T02:36:25Z |
| [#11](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/11) | 关闭 | 0 | 16 GiB 可用内存窗口 | 平台限制 | 保留内核和加载器已有内存边界；不等于可用全部物理内存 | 先核对保留区和内核堆布局，再做内存压力回归 | 2026-12-10T13:38:32Z |
| [#12](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/12) | 关闭 | 1 | CarPlay 前置条件 | 平台限制 | USB 设备模式、车机配对和无线发现是独立链路；`K:loader-usb-rest` 只测加载器 | 不能把启动菜单 USB 或 UAC 播放算成 CarPlay；缺实际连接证据 | 2026-12-24T02:35:25Z |
| [#13](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/13) | 关闭 | 6 | 启动黑屏与目录权限 | 已接入 | `R:boot-volume` 和 `U:mkapfs-root-mode` 覆盖严格 umask 与卷根权限 | 回读最终 APFS，逐项对照服务，冷启到桌面；其他黑屏需独立日志 | 2026-12-24T02:38:21Z |
| [#14](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/14) | 关闭 | 8 | Flutter 应用文字缺失 | 部分 | 字体和图形后端需独立复现；`A:air-texture-usage` 仅覆盖纹理用途 | 在原应用逐页对照，不把视频软解判成文字修复 | 2026-12-15T15:17:43Z |
| [#15](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/15) | 关闭 | 2 | 首次 Wi-Fi 搜索耗时 | 部分 | 扫描队列改动保证被连接请求取消的扫描继续排队，`K:annibale-wifi-scan-queue`/`K:annibale-wifi-channels` 覆盖队列和信道；不解释上游仍报告的首次加网耗时。 | 区分开机、首次扫描、认证/关联、DHCP 阶段并记录各自时长，不能把队列修复当成初次搜索完成。 | 2026-12-24T03:11:51Z |
| [#16](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/16) | 开放 | 1 | 还原设置后卡进度条 | 部分 | 上游普通重启时的设备引用释放已在分支中，`K:apfs-device-lifetime` 覆盖多挂载共用设备；不是还原设置成功的证明 | 不要重做还原。仅用已有记录区分重启前等待、设备卸载、再次挂载和用户态启动 | 2026-12-24T02:35:37Z |
| [#17](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/17) | 关闭 | 1 | 有密码的网络无法加入 | 已接入 | `K:annibale-wifi-join-retry` 与 `K:annibale-wifi-disconnect` | 已知热点与常用路由器重连；网页认证另见 #28 | 2026-12-24T03:11:56Z |
| [#18](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/18) | 关闭 | 3 | 双卡第二张卡异常 | 部分 | 副卡激活与 UIM 相关修订；`K:annibale-modem-uim` | 双卡交换位置，验证两路来电、短信和默认数据卡 | 2026-12-24T03:11:46Z |
| [#19](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/19) | 关闭 | 1 | 注册后短时无服务 | 部分 | `K:annibale-modem-nas` 和 `K:annibale-modem-ssr` 仅测状态流转 | 按运营商记录首次注册和失联时点，不能以号码栏推断 | 2026-12-20T00:28:12Z |
| [#20](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/20) | 关闭 | 14 | 基带启动阶段大块读取 | 已接入 | `K:annibale-qtee` 覆盖 RPMB 读取到 248 帧的边界修复（Issue #20）；原有 `K:annibale-bb-activation` 只查激活字段，不证明 CPFM/双卡驻网整链。 | 仍需在原双卡 K90 冷启复核大读取、CPFM 与注册稳定性；读请求成功不等于数据业务正常。 | 2026-12-24T03:11:49Z |
| [#21](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/21) | 关闭 | 3 | 选 iOS 后进度条循环 | 待定位 | `K:adreno8-smmu` 覆盖有无 ATOS 两种分支。当前源码在提示硬件地址转换不可用后继续校验映射；单凭这行日志不能确认重启原因 | 核对设备本地固件版本和停顿阶段，不跨机混用固件 | 2026-12-16T09:52:41Z |
| [#22](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/22) | 关闭 | 1 | 截屏与 HDR 开关 | 部分 | 截屏行对齐见 #52 的 `K:iosurface-row-policy`；HDR 开关受显示能力和亮度同步限制 | 分开验收相册截图与 HDR，不能强行显示不支持的选项 | 2026-12-24T02:35:10Z |
| [#23](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/23) | 关闭 | 2 | 下拉等场景 panic | 待定位 | 原帖后续未复现，不代表此分支已修复 | 重复下拉、前后台与息屏唤醒，按首个崩溃栈分类 | 2026-12-24T04:02:32Z |
| [#24](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/24) | 关闭 | 4 | 已注册但移动数据失败 | 部分 | `K:annibale-modem-wds` 验证数据会话；原帖用户另已反馈新版电信 5G 可上网、通话 | 本机关闭 Wi-Fi 后分别验证地址、路由、数据可达性和通话 | 2026-12-24T10:08:33Z |
| [#25](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/25) | 关闭 | 2 | 数据尾部仍占用时缩容 | 已接入 | `K:userdata-dual-carve` 检查诊断与停止路径 | 只做合成介质回归；有有效段时必须拒绝，不能跳过保护 | 2026-12-24T02:38:18Z |
| [#26](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/26) | 开放 | 1 | 亮度长按后切深色卡死 | 待定位 | 现有屏幕电源测试未覆盖此 UI 交互 | 多次切换后校验触控和画面是否同时停顿，保留脱敏栈 | 2026-12-24T02:36:18Z |
| [#27](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/27) | 关闭 | 0 | 校园网无登录入口（重复） | 部分 | `K:annibale-wifi-open` 覆盖同类开放网络选择。原帖没有 #28 的关联日志，未确认相同根因 | 同 #28，不能因重复关闭就报已解决 | 2026-12-16T14:08:00Z |
| [#28](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/28) | 开放 | 1 | 网页认证网络登录页 | 部分 | 关联在 DHCP 前被拒。`K:annibale-wifi-open` 和 `K:annibale-wifi-channel` 测明确选择与请求内容；`K:ath12k-build-id`、`R:b-candidate` 只核对构建来源 | 先验证明确选择开放网络时能正常关联，再分别验收获址、门户提示与用户正常登录。不可把缺密码的受保护网络当成开放网络 | 2026-12-24T02:35:45Z |
| [#29](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/29) | 关闭 | 2 | 停止录屏后无法保存 | 部分 | fork 中有 ReplayKit/VideoToolbox 保存与编码适配源码；现有 `K:iris-safety` 只测编解码边界，不覆盖录屏停止、文件落盘和相册回读。 | 目标机连续录制/停止/重开相册并核对时长音画；当前没有 fork 端到端验收。 | 2026-12-24T02:35:18Z |
| [#30](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/30) | 关闭 | 1 | 设置锁屏密码无响应 | 部分 | 已包含上游密码设置页面相关修订，不声明 SEP 能力 | 在独立测试设备验证设置、重启与解锁，不修改现有手机密码 | 2026-12-20T02:34:57Z |
| [#31](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/31) | 开放 | 1 | Type-C 插拔后无声 | 部分 | `K:annibale-usb-host`、`K:annibale-usb-xhci`、`K:annibale-usb-route` 覆盖热插拔、错误恢复与通话隔离。已修复 USB 抢占听筒路由和沿用旧增益的问题 | 须验证真实角色切换、DMA、等时传输及拔出后外放；未宣称支持具体耳机 | 2026-12-24T02:35:43Z |
| [#32](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/32) | 关闭 | 5 | 双重灵动岛 | 已接入 | `K:fb-island`：仅同步上游 `bcc3590` 两文件几何修正：`364x98@421,48`→`376x107@415,44`。Clang 18 ASan/UBSan header/driver、3 个 mutation 与 ARM64 freestanding C/C++ 编译均通过。 | K90 仍需实看动态活动、来电及锁屏唤醒，确认无双边/漏洞。 | 2026-12-24T02:38:11Z |
| [#33](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/33) | 关闭 | 2 | 蓝牙音乐断续、长播卡死 | 部分 | 已补 WCN7850 UART/HCI/Skywalk 传输重试与休眠保护；`K:bt-skywalk`、`K:bt-pump` 只验证传输层，未覆盖 A2DP/AVDTP 耳机播放、设备类型/电量或 LDAC 协商 | 耳机连续播放至少 30 分钟，关开与重连后复查；系统输出枚举、设备类型、左右耳/盒电量及高码率编解码均未实现或未验收 | 2026-12-24T02:35:12Z |
| [#34](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/34) | 开放 | 0 | 相机录像不可用 | 部分 | `U:camera-graph`、`U:camera-switch-teardown` 与 #39 防崩溃修订 | 录像取景、开始、停止、保存并回放有声 MOV 缺一不可 | 2026-12-24T02:35:53Z |
| [#35](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/35) | 开放 | 1 | 深色图标条纹 | 部分 | `A:air-surface-alias` 复现并修订视图与多个读者看到旧像素、映射失败后仍使用旧数据三种情况。行对齐与别名同步不等于图标根因 | 切换深浅图标，对照天气、浏览器、信息图标的屏幕和原始渲染结果 | 2026-12-24T02:36:15Z |
| [#36](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/36) | 关闭 | 2 | 间歇性失声（重复） | 部分 | 与 #9 交叉跟进，`U:audio-recovery` 不复播失败的音频块 | 不抹数据，验证长播和重新开启输出后音量控制 | 2026-12-24T02:35:23Z |
| [#37](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/37) | 开放 | 2 | 夜间待机掉电 | 部分 | 芯片休眠、传感器按需读取与面板休眠；`K:annibale-chip-sleep`、`U:input26-sensor-poll`、`T:idle-sample` | 同信号、温度和唤醒条件下测整夜电量、平均电流和首次唤醒 | 2026-12-24T02:36:28Z |
| [#38](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/38) | 关闭 | 7 | OpenGL ES 画面翻转 | 已接入 | 内核与用户态均保留 yInvert 修订；`A:air-clear-plan` 覆盖方向标志 | 复核颜色附件、离屏渲染、旋转和原游戏方向 | 2026-12-24T02:35:15Z |
| [#39](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/39) | 开放 | 1 | 视频模式触发用户态重启 | 部分 | 已合入 IOSurface ABI 与 AudioRemix 资源修订；`K:iosurface-abi`、`U:mkcameraresources` | 上游反馈崩溃消失但取景仍黑且无 MOV；本机还要核查三个进程是否重启 | 2026-12-24T02:36:43Z |
| [#40](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/40) | 开放 | 6 | 综合反馈十项 | 部分 | 见下方十项。`U:audio-codec-input`、`K:annibale-mic`、`K:annibale-mic-transport` 测输入、最后一次关闭及旧数据隔离；`U:audio-recovery`、`K:annibale-wifi-scan-state` 测外放恢复及扫描状态 | 分别记录可复现条件和结果 | 2026-12-24T02:36:47Z |
| [#41](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/41) | 开放 | 3 | 深色图标、外放、应用闪退与整机卡住 | 部分 | 上游最新评论报告 TrollStore 安装路径可用，但深色图标仍异常；音频插件 host 测试不验证 CoreAudio 系统输出端点。 | Siri 开启与失声有关的上游线索尚未在 fork 上复测；分别验证分享安装、图标及 Siri 开关前后的 route/实际播放 | 2026-12-25T07:36:35Z |
| [#42](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/42) | 关闭 | 3 | 文档类应用无法新建工程 | 已接入 | 合入目录统计、可清理空间查询和正数 FSID 查找。上游已验证库乐队 2.3.11；本分支 `K:apfs-ioctl`、`K:fsid-lookup`、`K:apfs-contracts`、`K:apfs-enospc-rollback`、`K:apfs-fsync` 检查接口与失败恢复 | 本机用正常安装的应用新建、修改、保存、重开工程，核对缩略图和文件大小 | 2026-12-24T08:58:05Z |
| [#43](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/43) | 关闭 | 1 | GNSS 分包、退避及传感器 | 已接入 | `K:annibale-bb-pds-measurement` 和 `K:annibale-spu` | 真实定位、乱序后恢复及唤醒复测 | 2026-12-24T02:38:09Z |
| [#44](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/44) | 关闭 | 1 | 长启动参数截断 | 已接入 | `K:sysctl-bootargs`、`K:loader-boot-line`、`U:annibale-boot-args` 覆盖多层长度 | 成品对照尾部非敏感标记，不公开完整启动参数 | 2026-12-24T02:38:07Z |
| [#45](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/45) | 关闭 | 1 | 天气计时和主机测试工具 | 已接入 | `T:weather-timing` 及顶层测试运行器修订；只修测量和工具 | 不同帧间隔、行窗重复回归；不是天气服务已可用 | 2026-12-24T02:38:04Z |
| [#46](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/46) | 开放 | 2 | 外部商店登录和离线解密 | 平台限制 | 非官方账户与解密请求不属于此分支的驱动修复 | 不纳入可用性承诺，不提供认证或解密绕过 | 2026-12-24T02:35:41Z |
| [#48](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/48) | 关闭 | 2 | 唤醒时 SpringBoard 崩溃 | 已接入 | `K:annibale-spu` 验证时间同步字段及分配失败时保留完整旧值 | 连续息屏唤醒，核对 SpringBoard 进程、触摸及时间连续性 | 2026-12-24T00:40:33Z |
| [#50](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/50) | 关闭 | 0 | 拨号页条码空白 | 已接入 | `K:iosurface-row-policy` 覆盖 1248 字节条码行，同 #52 | 本机只记录条码是否出现，不保存或上传设备标识 | 2026-12-24T02:14:01Z |
| [#51](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/51) | 关闭 | 1 | 通话缺听筒路由 | 已接入 | 已合入独立听筒、放大器切换和 HAL 路由。`K:annibale-receiver-route` 测切换失败重试；`U:audio-recovery` 测增益、静音与错误隔离 | 用真实来电验证听筒、外放、耳机切换及通话结束恢复。未验证贴耳音量和声学限幅 | 2026-12-24T08:54:25Z |
| [#52](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/52) | 关闭 | 1 | 截屏有快门声但没有图片 | 已接入 | `K:iosurface-row-policy` 覆盖 4832 字节行走拷贝，`K:iosurface-abi` 覆盖内核布局 | 实体按键后验证动画、相册 PNG、分辨率与重开；主机截帧不能替代 | 2026-12-24T02:35:05Z |
| [#53](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/53) | 关闭 | 4 | Skiko 字形绘制崩溃、视频黑屏 | 部分 | 最新 macOS CI `51581787157` 的唯一失败为 Metal completion/TSan 负例没有触发竞态；本地已同步负例 fixture 并通过 20 轮 phase fixture，但真实 TSan/Metal 尚未重跑。 | 先在 macOS CI 通过确定性 TSan 负例，再验证首页、字体、弹幕和视频；不要用上游应用实测代替本 fork。 | 2026-12-24T05:56:21Z |
| [#54](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/54) | 开放 | 0 | 性能与功耗优化 | 部分 | 本地 host tests 覆盖帧耗时/功耗采样与 idle 逻辑。上游 Issue 报告其设备约 120 fps、翻页约 3.1–3.3 W、息屏均值约 0.29 W，但同时明确未达到 <0.2 W 且仍有 #60/后台唤醒/休眠/GPU TODO；这些不是本 fork 的测量。 | 本 fork 同机复测滑动、静置、息屏功耗、温升、唤醒及上游 TODO 场景，形成同一构建的功耗/温度记录。 | 2026-12-24T16:28:32Z |
| [#55](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/55) | 开放 | 0 | 抖音仅视频层偶发白闪 | 部分 | `K:metal-nocopy-video` 重现并修正两种整屏分配被 16 MiB 上限拒绝；`A:air-memory-buffer` 和 `A:air-surface-alias` 检查导入、边界、清理和别名同步；`K:air-writeback-posix` 单独检查无写入时的快速路径与回写后的引用计数 | 连续滑动切换视频并对照静态图文，确认空缓冲与白闪是否同步消失，观察内存峰值和掉帧 | 2026-12-24T06:38:14Z |
| [#56](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/56) | 关闭 | 1 | 电池用量加载、存储占用列表、屏幕时间 | 部分 | `5a25fe2` 含上游 `3c7f135` SMC/APFS/IOKit 合同；本分支补 mobileassetd/spaceattributiond `--rest` 规则。`test_mkjobs.py` 13/13；`T:package-services` 有重复 endpoint 和旧 DeviceTree 负例。原生构建、合同和 K90 未验收。 | 主机 fixture 的 argv 来自同一 mobileassetd 路径常量，23G90 原始 plist/最终包读回未验证。须在最终包确认服务实参，原生回归后再测 K90 电池、存储占用和屏幕时间；mobileassetd 与 #61 一起回归。 | 2026-12-24T13:12:02Z |
| [#57](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/57) | 关闭 | 1 | 横屏液态玻璃背景旋转、错位和拉伸 | 已接入 | 已合入上游 `01232055`。着色器读取与显式复制使用物理存储，渲染与解析保留逻辑坐标。`K:metal-rotation-storage` 交叉测试源和目标旋转组合 | 上游横屏控制中心、库乐队已验证；本机仍需对照同一位置的文字、缩略图与背景边缘 | 2026-12-24T09:52:13Z |

| [#58](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/58) | 开放 | 0 | 1 TB K90 分区布局与启动容量失败 | 待定位 | 现有描述指出多种布局/容量试验均失败，但没有足够证据证明根因是 1 TB 容量或 APFS。未在 fork 复现；不要求上传完整分区镜像。 | 记录具体系统/引导构建、启动阶段和脱敏错误；需要同机可比布局及安全的冷启动证据后再归因。 | 2026-12-24T13:27:33Z |
| [#59](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/59) | 开放 | 0 | 手电筒超时熄灭但界面仍显示开启 | 部分 | `K:torch-cutoff` 覆盖当前驱动的时长限制和热保护路径；上游报告约 30 秒熄灭、iOS 状态未同步。该测试不是状态栏/控制中心端到端测试。 | 保留硬件热安全限制；让内核关灯状态与系统 UI 同步，需目标机持续点亮、超时/温度回落及取消时序验收。 | 2026-12-24T13:45:04Z |
| [#60](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/60) | 开放 | 0 | 大文件复制期间写入阻塞与蓝牙服务重启 | 部分 | 本地 APFS extent-offset/锁与失败回滚融合未 cherry-pick `7e4c7dc`；10 项宿主回归通过。`K:apfs-extent-seek` 覆盖单叶查找，新增 `K:apfs-extent-tree-seek` 对生产 seek/cursor 做 root→internal→leaf、跨叶空洞和异常元数据测试。 | 新树测试是无哈希模型，不覆盖真实 block parser/封密树校验；仍需 K90 大文件复制时并发小写、蓝牙服务稳定性及锁等待/XPC 超时实测。 | 2026-12-24T16:16:13Z |
| [#61](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/61) | 开放 | 0 | libimage4 初始化时 mobileassetd/cryptexd 中止 | 待定位 | 上游报告服务在 libimage4 初始化阶段 abort，接口/触发条件尚未定位。解除 mobileassetd deny 只能让服务启动，不是崩溃修复；未屏蔽签名或加密初始化。 | 修复真实兼容根因后冷启并运行至少 30 分钟，保留脱敏 crash 证据且回归屏幕时间分类。 | 2026-12-24T16:16:13Z |
| [#62](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/62) | 开放 | 1 | 拔线后黑屏或卡死的报告 | 待定位 | 新评论所述现象缺少可复核的设备版本、稳定步骤和日志；现有源码/宿主显示测试不能区分挂起、重启或显示断帧。 | 同一构建下复现拔线、记录脱敏 panic/重启/显示状态；不把传闻当作已复现根因或修复证据。 | 2026-12-25T15:14:05Z |
| [#63](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/63) | 开放 | 1 | 显示停止送帧但触摸和音频仍正常 | 待定位 | 上游描述为帧输出停止且下一次提交可恢复，未报告重启；这是 scanout/fence/刷新时序问题的待查线索，不能与 #62 合并为同一根因。 | 取得可复核的帧提交/显示事件与脱敏日志，验证恢复触发和连续显示；目前没有针对设备的通过记录。 | 2026-12-26T06:29:21Z |
| [#64](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/64) | 开放 | 0 | 系统音频 route 没有输出端点 | 部分 | 用户态插件与内核设备写入夹具可测 PCM/route ioctl，但插件文档仍标注 session route 未确定；上游报告系统 route 为 0 outputs，而直接写设备可听。 | 补系统级输出注册/选路诊断；在 K90 实测普通音频、Siri 开关前后、耳机插拔和输出枚举，不能把设备直写声称为系统路由已修。 | 2026-12-25T09:08:36Z |
| [#65](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/65) | 开放 | 0 | 预览 App 扫描文稿闪退 | 待定位 | 原反馈同时提到反复黑屏；黑屏另由 #63 跟踪，但同根因未证实。缺设备/版本、复现步骤和脱敏 crash；扫描入口是否走 AIR/相机也未知。 | 补设备与构建版本、复现频率和脱敏 Preview crash；独立核对扫描闪退与 #63 黑屏关系后再归因。 | 2026-12-26T06:29:24Z |
| [#66](https://github.com/iola1999/hackios-redmi-k90-annibale/issues/66) | 开放 | 2 | 来电后 iOS 无响应、通话 App 无法打开 | 待定位 | 两条上游评论称 v0.3.4 和 v0.3.5 均有故障；单/双卡、广电/电信均试过，换单卡仍复现。反馈者称重复来电 100% 复现、接过一次电话后或锁屏时更常见，并认为与功耗无关；均非本 fork 复现/根因证据。无脱敏日志、基带或服务状态。 | 核对构建、SIM/运营商、基带和通话前后服务日志；分别测锁屏来电、接通后再来电及通话 App 启动。区分蜂窝/语音注册、CommCenter 与通话 UI；不把 #7/#51 当作端到端通过。 | 2026-12-26T10:42:59Z |
## 3. 综合反馈和本机优先级

#40 分为十个可独立复测的场景，不能合并为一次“开机成功”：

1. 设置项与 Siri：修复关闭后输入仍被判为活跃、以及控制锁占用时等待的问题。未证明机身实际有声。需在用户同意麦克风授权后验证录音和服务启动；助手能否唤出单独记录。
2. 扬声器：见 #9、#36，验证不接耳机的首次播放及静音。
3. 录屏卡顿与截图：#29 保存、#52 截图、录屏帧率分三次验收。
4. 掉电与充电：#37、#54。新悬浮窗显示的是帧制作能力估计，不能把静止画面的读数当成实际每秒刷新次数；上游九段待机记录不是本机成绩。只报告实际测到的输入电压和电流，未增加 PD、PPS 或 MI-PPS 协商。
5. 关蓝牙与 Wi-Fi 慢：#33 长播不能代表开关成功；单独测重新上电与无线吞吐。
6. 操作卡顿：按具体页面记录主线程和渲染进度，屏幕使用时间入口也单独验收。
7. Wi-Fi 连上无网、重开不可见：分开验证扫描、关联、获址、解析、联网和开关恢复，门户网络另见 #28。
8. 关机：正常关机和长按强制重启分别检查，不用模拟器的退出替代真机断电。
9. 侧边键：核对短按、长按和组合键事件，不能只看按键动画。
10. 媒体应用：区分联网、页面绘制、音频和解码，分应用记录实际结果，见 #9、#53。

本地安装需要单独核验最终内核、启动卷内服务及 Metal 插件的摘要。只更新加载器或修正卷权限不会带入新驱动。当前的验证优先级是冷启与唤醒、截图、视频模式不重启、蜂窝和耳机、长时间待机，再看录制保存与应用级问题。旧候选不是本轮二进制；手机测试不使用清除数据作为修复。

### 3.1 视频换帧的缓冲区上限（#55）

上游记录中的行距为 5760 字节。分别乘以 3170 和 3122 行，再以 16 KiB 向上对齐，得到 18,268,160 和 17,989,632 字节。两者都超过旧上限 16,777,216 字节。用驱动原有的 `newBufferWithBytesNoCopy` 判断逻辑在宿主上重现了两次拒绝，发生在尝试导入或拷贝之前。本分支将这一路的上限限定在 18 MiB，不扩大内核分配上限，不移除长度和空指针检查。

回归还覆盖 1440 × 3200、超过上限一字节、长度溢出边界、最后一个有效像素、页尾填充和导入失败后的重试。主机的 AIR 测试使用真实大小的内存和模拟资源导入，不能证明手机每次都能成功映射，也没有证据将白闪归因于超分或硬件解码。

### 3.2 设置中的三个统计页面（#56）

对照本地旧启动卷与 23G90 系统输入，旧卷有 `PerfPowerServicesExtended`，没有主服务 `PerfPowerServices`，也没有完整保留屏幕时间相关事件。`storagedatad`、`storagekitd` 和 `cache_delete` 在旧卷里已经存在，所以不能用“少了服务”解释应用占用列表不加载。

本版在启用 `SCREEN_TIME_EVENTS` 时按服务保留七项原始通知，包括首次解锁、应用注册、预算和类别变更。不模拟解锁、不合成活动数据，不添加常驻任务。与 `POWERLOG_TRIAL` 同时启用时，打包和回读还检查四个详情服务。用 23G90 的十二份原始服务声明测试组合开关，核实程序路径存在，并运行 26 个反例；这不证明运行时的服务有响应。

验收时分别记录首次解锁与下一次冷启动的表现：一是正常放电后电池页面是否能结束加载并出现真实用量；二是储存空间能否列出应用、使用已有应用增加本地数据后占用是否变化；三是屏幕使用时间能否打开、返回并累计一段前台使用。不要用电池百分比、总容量、设置入口替代这些结果。

### 3.3 开放校园网与门户（#27、#28）

#28 的日志显示系统请求的是开放式关联，驱动此前只接收受保护的连接请求，因此在获取地址以前就已经失败。现在仅对用户明确选择、扫描结果完整且为开放式的 2.4 或 5 GHz 基础网络走这一流程。不会保存开放式自动重连配置；受保护的同名网络、认证类型不明、缺少密码或不完整的扫描信息不能触发降级。旧启动卷内已有 `captiveagent` 和系统门户端点，不能据此判断运行时会弹出登录页。

真机应使用允许测试的网络，依次核查关联状态、DHCP 地址与默认路由、系统是否提示网页登录、按页面正常登录后的连接及断开后重新选择。受保护的网络另验正确密码连接以及缺少密码时拒绝连接。这里没有企业网络认证、增强开放网络或 6 GHz 开放网络支持。

### 3.4 启动时的固件映射（#4、#21）

原来的 4 MiB 上限限制了复制的字节数，没有计入起始地址所在页的偏移。在 16 KiB 页的夹具中，旧实现在起点未对齐时请求了 4,210,688 字节。现在先扣除首页偏移，后续窗口按页对齐，复制、清零和流式写入都以实际映射量为准。验证覆盖全部 16,384 种页内偏移的首段边界、五组跨窗口读写顺序、分配失败后重试和 48,660,480 字节的大段分块。没有拿 12 GiB 真机冷启，不能把所有启动循环归因于这个差额。

## 4. 如何复核是否漏单

检出两个源码子模块后，在顶层运行 `python3 tools/issue-coverage.py` 检查编号、链接、状态、字段、实现分类总数和测试路径。安装并配置 GitHub CLI 后运行 `python3 tools/issue-coverage.py --live`，按创建时间分页读取三个仓库的全部公开 Issue 元数据，排除 PR；新增、状态变化、评论数变化或更新时间变化会报错，需人工重读并修订。检查器不读取评论正文、不代替人工核对，也不会自动关闭 Issue。

离线可用 `python3 tools/issue-coverage.py --snapshot 本地文件.json`。输入为顶层 REST Issue 数组，或以三个仓库名为键的数组字典；单仓输入只核对顶层。源记录和日志仅保留在本地。

### 4.1 逐项导出和复核

在干净检出中使用一个尚不存在的文件路径。即使有测试失败或跳过，只要完整运行并成功清理临时目录，仍会保存当轮结果；不会覆盖已有文件。

```sh
python3 tools/run-host-tests.py --issue-matrix --issue-report /tmp/k90-issue-host.json
python3 tools/issue-coverage.py --report /tmp/k90-issue-host.json
```

报告只含相对测试名、清单行和脚本的摘要、逐脚本结果及逐问题归类，不含日志、标题、文件系统绝对路径或手机标识。核对器会重新解析清单，拒绝漏项、重复字段、错误归类、陈旧脚本和前后不一致的清单，失败或跳过仍返回非零值。可同时加 `--live` 比对线上元数据。该文件用于核对一致性，不证明来源，不涵盖所有编译输入，也不能证明测试已在手机上运行。分享结果时还须附上相应的源码修订和环境。

## 5. 各版本离线结果

`python3 tools/run-host-tests.py --issue-matrix` 只运行表格引用且已由宿主测试入口登记的脚本，按精确路径去重。不接受子串筛选。脚本会分别打印测试未通过、未完整运行、已通过、无对应脚本的编号；发生失败返回 1，只有跳过而无其他失败时返回 2。没有测试的条目单列为 `NO-TEST`，不充当通过数。即使全部引用测试都通过，也不能据此关闭 Issue。

2026-12-26 快照共列出 63 条 Issue，按当前 fork 的代码证据分为 **16 条已接入、33 条部分覆盖、9 条待定位、5 条平台限制**。此分类不是“修复通过”计数；开放/关闭也只是上游状态。测试与实现范围是两种统计：例如 #40 只验证了部分音频路径和 Wi-Fi 扫描状态，绝不能作为十个场景全部通过的证据。

### 5.1 v0.3.5-preview.6 留档

- 在 Linux 兼容编译环境上实际运行该版表格引用的 53 个测试脚本：51 个通过，2 个因没有 macOS 的 `xcrun` 而失败，0 个跳过。按编号归并，38 条的全部引用脚本通过，#53 有两项失败，14 条无专门引用脚本。
- #53 的 AIR 采样器、图元、纹理使用和可移植 Metal 状态测试通过；`metal-completion` 和 `metal-shared-event` 仍需在装有 Xcode 的 Mac 上运行。可移植测试不加载 Metal 框架。
- 更大范围的 214 个宿主脚本中，187 个返回成功，21 个非零退出，6 个明确跳过。包括上面的 53 个，不能相加。非零项集中在 Darwin 框架、ARM 指令集和 Mesa 构建依赖。相机自动曝光、去马赛克和相位对焦三个夹具另在 AArch64 QEMU 上通过，其中去马赛克比较了 2352 行；不改写原始失败数。
- Windows 另测镜像候选、发布来源及清单工具。独立检查已拒绝旧候选内核和陈旧蓝牙覆盖文件。标准与本地 M3E 引导器各运行 14 项启动安全测试；二者都不是完整的 K90 系统镜像。

关联测试首次复跑时，`mkapfs-root-mode` 因下载外部检查器超时。改为按项目锁定的源码树构建 `apfsck`，应用仓库自带的宿主补丁后重新运行完整关联集。上述关联统计采用复跑结果。扩大范围的独立运行中，该脚本的可选检查器未能下载，脚本自身的两项根目录断言通过；两组明细分别列出。

发布附件仅提供去除日志正文的逐项结果、源码修订和校验值。Linux 运行使用了本机编译兼容头；原生框架测试、完整内核与用户态链接、产物在机身上的回读仍需各自验收。

### 5.2 v0.3.5-preview.7 的 2026-12-24 历史快照（已过期）

当时的核对范围是 54 条（19 开放、35 关闭、156 评论）并新增 #57。以下 72 个脚本、Linux 扩展回归和旧 macOS Actions 数字只对应当时的旧清单，**不能作为本次 63 条 Issue 的验收结果**。

- Linux 兼容环境：逐项执行清单引用的 72 个脚本，70 个通过，2 个因环境内没有 `xcrun` 失败，0 个跳过。按编号归并，46 条的所有引用脚本通过，#53 有两项失败，#3、#6、#11、#23、#26、#30、#46 七条没有引用脚本。
- Linux 扩展回归：另一次 227 个脚本的运行中，200 个返回成功、21 个非零退出、6 个明确跳过。其中 71 个与清单引用的脚本重叠。单独的 POSIX 回写脚本仅计入前一组。两个结果集不能直接相加。
- 首轮 macOS 26 补测（[构建记录](https://github.com/LaokeQwQ/hackios-redmi-k90-annibale/actions/runs/51575482270)）：57 项脚本实际运行，53 项成功。音频、相机、传感器及场景组 23 项全部通过；其余四项失败分别为 Metal 并发反例未报警、两个纹理夹具与源码不同步、ARM64 链接测试未使用系统库。此外软件回放在链接时引用了硬件驱动的两个符号，导致后续三个测试未启动。这不是最终版的通过记录。
- 本轮修订将无设备的软件绘制路径与硬件提示分开，保留一次真实绘制调用。Linux 和 Windows 各通过 8 个回放来源测试，Linux 另通过 AIR 别名、纹理回写、ARM64 图形库标记和 11 个候选核对用例。设备的内核、用户态与系统镜像未由这些测试生成。

上游将性能页改为每 125 ms 统计一格后，本分支如果继续用原来的四倍周期，就会每 500 ms 取样一次电池。已在同一宿主夹具复现提前取样；现在功耗页独立保持至少 1 秒间隔。开关页面时旧柱图不再残留，覆盖了 48 格绕回、空区间、60/120 Hz 封顶及不同耗时帧的汇总。详见[悬浮窗说明](../analysis/2026-12-19-framebuffer-performance-overlay.md)。

本次 Linux 输出已由独立的报告读取流程重新核对，保留缺少原生框架的失败记录。#53 需要结合原生验收记录阅读，不能据此判断终端应用的实际画面。

### 5.3 2026-12-26 全量刷新后的待验收

本次实时元数据显示 63 条 Issue、27 开放、36 关闭、164 条评论。新增 #65、#66；#63 有 1 条评论（2026-12-26T06:29:21Z），#66 有 2 条（2026-12-26T10:42:59Z）。旧的 72 项清单没有覆盖 #58–66 和本次 #56 用户态改动，不能复用为本次报告。

当前 fork 尚无 K90 设备验收项：#56 设置统计、#60 并发写入/锁与蓝牙稳定性、#59 UI 状态、#61 libimage4 崩溃、#62/#63 显示停帧、#64 系统音频路由及 #66 来电无响应，不能仅凭主机夹具标为已解决。新上游 Mescal signer 未集成；不通过合成签名或跳过初始化宣称天气可用。

WSL 以临时 Git 路径兼容 wrapper 执行 issue matrix（[脱日志报告](issue-matrix-2026-12-26.json)）：56 项通过、2 项跳过、7 项失败；Issue 归并为 HOST-PASS 38、HOST-INCOMPLETE 1、HOST-FAIL 7、NO-TEST 17。七项失败涉及缺少 Darwin/XNU 头或类型（mach、`caddr_t`、`user_addr_t`、`sys/ioccom.h`）、APFS Darwin libc 接口和 SPU FourCC 的 `-Werror=multichar`；这些是未通过的宿主结果，不能一概判成源码缺陷，也不能当成通过。

APFS 宿主回归 11/11 通过：9 项无 shim（clone-data、device-lifetime、drain-retry、ENOSPC rollback、单叶 extent seek、跨层 extent tree seek、flush-errors、fsync、wresize-cprotect）；`apfs-contracts` 与 `apfs-ioctl` 另用外置 WSL Darwin 兼容 shim 通过。新树测试执行生产 seek/cursor，但不模拟真实磁盘 block parser、object map、checksum 或 sealed/NOHEADER 节点哈希验证。
