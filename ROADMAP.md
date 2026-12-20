# ROADMAP — easyesp 沉淀进度

> 状态：文档对齐沉淀（未上板实测；API 对齐 ESP-IDF 5.3.x / arduino-esp32 3.x 官方文档；含《ESP32 软件开发避坑手册（量产级）》文档沉淀）**＋** 实战工程沉淀（BLE HID / 实时控制 / IoT 网关 / 语音 AI 助手（xiaozhi） / MAX30102 心率血氧 / 电机控制与 CAN（FOC 轮腿） / Mind+ 教育机器人（瑞龙 ESP32-E） / MicroPython 商用环境控制器（env-controller） / RS-485 Modbus RTU 主机（tiny485-mbrtu） / BLE+微信小程序外设（cw_esp32_ble_weapp） / POV 裸眼 3D 风扇屏（3-d-bare-eye-fan-screen） / ESP32-CAM 双机智能小车（stm32-car-project） / Wi-Fi NAT 中继路由（esp32s3-wifi-relay） / IoT 浇水控制器（esp32-watering） / ESP-IDF 摄像头图传（esp-idf-camera） / 力反馈旋钮（super_knob） / 多 App 模拟器掌机（retro-go on ESP32-S3） / 量产烧录分发包（ESP32-C3 无线音频收发器） / 写字机器人闭环运动平台（3-DIM-Motion-Platform-ESP32）/ LTE 短信寻呼机（EDA-Pager）/ 巴法云智能开关（esp_usb_hub）二十一份文档与坑清单 #36–81、#94–223、#227–256，源自已上板运行的源工程，转写未二次复测；另 SPI 屏驱动配方为库内五工程屏事实聚合（坑 #224–226），以太网 #257–266、USB-OTG/TinyUSB #267–278、ESP-NOW Mesh 组网（FDRS）#279–300、量产安全 #301–320、ADC/传感器文档校准 #321、NimBLE/GATT #322–335、ULP 协处理器 #336–348、经典蓝牙 A2DP #349–357、esp32-camera 驱动 #358–373、Matter/Thread #374–387、Core Dump 取证 #388–397、边缘 AI（ESP-DL）#398–407、ESP_PM + Light Sleep #408–415、esp_console #416–423 为源码精读类（未上板复测）。

## v1.8.0（2026-12-20）：ESP-IDF 6.x 迁移对照 + 新芯片边界（未打 tag、未发 Release）

起因：技能基线是 v5.3.1，但 6.x 已是主流目标之一；坑清单里没有任何一条告诉 agent「升到 6.x 哪些写法会挂」。

| 项 | 内容 |
|---|---|
| 迁移对照 | `references/idf-migration-v6.md`：依据 v6.1.1 源码树 `docs/en/migration-guides` 的 5.4 / 5.5 / 6.0 / 6.1 共 32 份 rst 转写；逐域「旧 → 新」表 + 默认值变化 + 迁移顺序；标「已核」的条目对照 v6.1.1 头文件与 Kconfig |
| 新芯片边界 | `references/chip-boundary-new-chips.md`：能力矩阵取自 v5.3.1 与 v6.1.1 的 `components/soc/<目标>/include/soc/soc_caps.h`，目标归属取自两版 `tools/idf_py_actions/constants.py`；基线仍是 ESP32 / S3 / C3，其余芯片按「可生成 + 降级声明」处理 |
| 检查器 | R16 + `--idf-version`（默认 5.3 口径不报；主版本 ≥ 6 时加查）：已删除 30 条报 VIOLATION、已弃用 5 条报 WARNING；`detect_esp_project.py` 输出 `idf_init_version`（只认 sdkconfig 的 `CONFIG_IDF_INIT_VERSION`）并据此拼 validator 命令 |
| 自检 | `tests/test_r16_against_tree.py --idf <源码树>`：删除项必须在头文件里 0 命中、include 路径不存在、CONFIG_ 名无定义；弃用项必须带 deprecated 属性，或改法里的 CONFIG_ 宏对应头文件级 `#if !宏` + `#warning`。CI 里两处都跑：`build.yml` 的 idf-v6 job 对容器里的完整源码树（只在示例、测试、检查器有改动时触发），`fetch_verify_refs.py --run` 对钉死提交号的 v6.1.1 稀疏树（每次推送都跑） |
| CI | `build.yml` 新增 idf-v6 job：`espressif/idf:v6.1.1` 容器，esp32 目标先跑 R16 树自检，再四目标编译 `blink_uart_demo`；触发路径加 `tests/**` 与 `scripts/validate_esp_generated.py` |
| 坑位 | #424–465（42 条）：构建 / FreeRTOS / libc / 日志 / 睡眠 / legacy 驱动 / 存储 / 配网 / 安全 / 网络 / 无线 / 外移组件 / 默认值 / 补丁线行为 |
| 教训 | ① R16 表初稿有 3 条是错的，人工对照没发现，树自检第一次跑就抓出来：legacy TWAI「已删除」实为弃用、`esp_sleep_enable_ext1_wakeup` 没有弃用属性、`twai_driver_delete` 从来不存在——**「已删除 / 已弃用」这类可机器判定的事实必须对源码树跑，不能凭印象或指南标题**。② 「6.0 起默认警告即错误」有例外：v6.1.1 默认带 `-Wno-error=deprecated-declarations` 等 5 项（`tools/cmake/build.cmake:178-188`），弃用告警不中断编译。③ 文档状态行里「22 份 rst」「`esp_sleep.h:355/406/425` 带 deprecated」「CAN FD 仅 C5、P4、S31」都是没复核就写下的，实际是 32 份、只有 `:465-466` 的旧函数带、P4 应为 H4。④ 迁移对照初稿里 9 个 API 名写错（esp_ds_ctx_t 应为 `esp_ds_context_t`、esp_timer_start() 不存在、ESP_COLOR_FOURCC_RGB565 实为 `ESP_COLOR_FOURCC_RGB16` 等），接入补核树后的第一次全量核对才抓出来；其中 2 处是 6.0 迁移指南原文不准：组件名 esp_usb_cdc_romconsole 少一个下划线、esp_core_dump_partition_and_size_get() 两版公开头文件里都没有——**转写指南也要回到头文件核对** |
| 符号核对 | `verify_symbols.py --idf-also`：v6.1.1 作补核树，基线核不上、这棵树核上算通过并单列「补核」清单（接入时 1481 处通过 / 123 处补核 / 115 处豁免）；新纳入核对的对象有三类——仓库根目录 Kconfig（芯片选择、编译器选项）、组件目录名（`REQUIRES` 里写的）、`components/` 开头的完整头文件路径（按精确位置核）；删 3 条多余豁免，加 13 条写明出处的豁免 |
| 取源码的坑 | MSYS 下 `git sparse-checkout set '/components/**'` 被路径转换改写成 `C:/Program Files/Git/components/**`，工作区缺 2495 个文件且 `reapply` 无效；经 GitHub promisor 远端补取被 `Connection was reset` 打断。改用 release zip：`dl.espressif.cn/github_assets/espressif/esp-idf/releases/download/v6.1.1/esp-idf-v6.1.1.zip` 20 秒下完（GitHub release CDN 约 6KB/s），本机没有 unzip，用 Python `zipfile` 只抽头文件与 Kconfig |
| 没做的 | 修法代码未逐条编译、未上板（只有示例由 CI 在 v6.1.1 下编译）；BLE / LCD / Matter / 各芯片 migration-guide 与 esp-idf-kconfig v3 语法未转写；补核树只核「名字在源码树里存在」，6.x 的参数签名、Kconfig 的依赖与取值范围没有核 |

## v1.7.2（2026-12-16）：文档符号对照固定版本源码（未打 tag、未发 Release）

借鉴 `zizhennini/nextskills` 的 `plugins/dsh-plugin-esp-dev-skill`：它用 `verify_against_idf.py` 让文档里的
符号回头对照 IDF 源码。本实现独立编写，未复制其代码。

| 项 | 内容 |
|---|---|
| 核对器 | `scripts/verify_symbols.py` + `verify_symbols.toml`：references/*.md 与 SKILL.md 的 API 名 / Kconfig 名 / 头文件路径对照 ESP-IDF v5.3.1（含 NimBLE、esp-mqtt 子模块）；豁免三级（skip_file / ignore / ignore_prefix）必须写理由，陈旧豁免判失败；exit 0 全通过 / 1 有未验证名 / 2 环境问题 |
| 首轮结果 | 通过 982（626 个不同名字）/ 豁免 97 / 未验证 0；只配 ESP-IDF 树时 88 处核不上，取回托管组件仓库后全部核上 |
| 文档修正 | 17 份 references 47 行：`CONFIG_LWIP_IPV4_NAPT`、`WIFI_PS_MAX_MODEM`、`ESP_COREDUMP_ENABLE_TO_FLASH`、`CONFIG_PM_ENABLE`、`BT_NIMBLE_NVS_PERSIST`、`BT_NIMBLE_MSYS_1_BLOCK_COUNT`、`driver/pulse_cnt.h`、`driver/mcpwm_prelude.h`、`esp_lcd_new_panel_io_spi`、`i2s_channel_init_std_mode`、NimBLE GATT 头文件行号（对照 v5.3.1 子模块）、esp_tinyusb v2→v3 的 MSC / console API 名、esp-usb 主机库与 IDF 内置栈的差异说明 |
| 取回脚本 | `scripts/fetch_verify_refs.py`：REFS 表 10 项钉死提交号（esp-idf v5.3.1 + 2 个子模块 + 6 个托管组件仓库 + Matter SDK 单文件并校验指纹）；稀疏检出只拿头文件与 Kconfig；自己取的目录换基线 / 改检出规则自动重取，外来目录永不删；断连自动重试（取回 / 检出 / 单文件下载各重试两次，5 秒、15 秒后），连续 3 棵树都因断连失败就先停；42 条单测（不联网） |
| CI | `ci.yml` 新增 symbols job（15 分钟超时）；`ci_check` 第 14 项跑两组单测；regression job 超时放到 10 分钟 |
| 没做的 | TinyUSB 内核是组件管理器依赖、不在 esp-usb 仓库里，`tud_*` 弱回调保留豁免；MicroPython 轨没有对应的源码树可核 |

## v1.7.1 发布（2026-12-15）：DSH 插件市场打包

| 项 | 内容 |
|---|---|
| DSH 插件包 | `package.json`（`dsh.bundle.patch`）+ `cordis.patch.yml` + `lib/index.js`：provider 读取根 `SKILL.md`，资源基址为包根，零 npm 依赖、无构建步骤 |
| 本地验证 | `dsh plugin --profile easyesp-local-test add <repo>` 与 tarball 安装均成功；`dsh --dump-config` 出现 `id: easyesp`；`npm pack` 71 文件、无 `__pycache__` |
| 市场投稿 | 仓库添加 `dsh-plugin` topic；向 `awesome-dsh-plugin/awesome-dsh-plugin` 提交 `data/plugins/wdcjx__easyesp.yml`（category: skill） |

## v1.7.0 发布（2026-12-15）：SKILL 瘦身 + evals JSON 化 + 工程探测器

| 项 | 内容 |
|---|---|
| SKILL.md 瘦身 | 19,852 → 12,910 字符（-35%）：工程原型表删「主要坑段」列、27 行合并 16 行；5,568 字符专项文档长清单压缩为 2 句 + index.md 路由 |
| evals 迁移 | 16 份散文任务书 → `tests/evals.json`（19 条：10 正例 + 6 负例/边界 + 3 danger）；`check_eval_answer.py` 与 embed 逐字节同构 |
| 工程探测器 | `detect_esp_project.py`：target/Flash/分区/OTA/组件/编码/冲突 + validator 命令；输出信封对齐 embed；13 条单测 + CI 冒烟（含空偏移顺延、截断编码两处自检修复） |
| CI | ci_check 新增 evals.json 契约、checker 自测、检测器单测与样例冒烟、SKILL 探测器契约断言 |

## v1.6.3 发布（2026-12-14）：整合 v1.4.0 以来更新

| 项 | 内容 |
|---|---|
| 范围 | 整合 1.4.1 / 1.5.0 / 1.5.1 / 1.6.0 / 1.6.1 / 1.6.2：领域文档 40→50 份、坑 321→423 条、正例任务书 4→10 本；交付纪律（完成契约 / 验证梯度 / 授权闸门）、评测与 CI 加固、英文 README 与自更新手册 |
| 发布 | tag v1.6.3 + GitHub Release「v1.6.3 — 整合 v1.4.0 以来更新」；CHANGELOG 顶节为汇总，逐版明细保留 |
| 顺带修正 | SKILL.md 实测状态声明实战文档计数 18→21（清单实为 21 份）；本文档头部状态行补记 #374–423 源码精读类 |

## 第八十三轮：流程约束借鉴（对标 developing-mcu-firmware-skill）。2026-12-10

| 产物 | 内容 |
|---|---|
| SKILL.md 完成契约 | 工作流第 7 步：改动 / 实际跑过的检查 / 产物 / 设备动作 / 实测现象 / 假设与剩余风险六项分项报告；validator 不可用时如实声明、不冒领 |
| 验证梯度 | 实测状态声明新增七档（文档对齐→静态检查→编译→烧录→启动确认→功能实测→现场验证），交付时标明到达档位 |
| 硬件动作授权闸门 | 硬约束新增：烧录 / 擦除 / eFuse / 保护位 / 预配前复述精确目标 + 取得本次授权 + 说明恢复路径；未被要求时不代为烧录 |
| validator 路径修复 | SKILL.md 第 4 步由项目相对路径改为 `<skill-dir>/scripts/…` + 三宿主目录定位（原写法在用户工程为 cwd 时实测 `can't open file`）；evals/README 与 wifi-reconnect-nvs 任务书同步 |
| CI | ci_check 新增技能契约断言：validator 按技能目录调用、任务书无相对路径、完成契约 / 授权闸门 / 验证梯度在位；README.en 速查映射 #1–373→#1–423 |

## 第八十二轮：Matter/Thread、Core Dump 取证、边缘 AI、PM Light Sleep、esp_console（2026-12-09）

| 项 | 文件 | 坑位 | 状态 |
|---|---|---|---|
| Matter/Thread（esp-matter 精读） | `references/matter-thread.md` | #374–387 | 完成 |
| Core Dump 远程取证（espcoredump 精读） | `references/core-dump-forensics.md` | #388–397 | 完成 |
| 边缘 AI 部署（ESP-DL / TFLite-Micro） | `references/edge-ai-espdl.md` | #398–407 | 完成 |
| ESP_PM + Light Sleep 中间档 | `references/pm-light-sleep.md` | #408–415 | 完成 |
| esp_console / linenoise REPL | `references/console-repl.md` | #416–423 | 完成 |
| 家族边界扩表（C6/C5/H2/H21/H4/C61/S31/P4） | `references/chip-family-notes.md` §7 | — | 完成 |

> 本轮为源码精读类（仓库级/API 层）：esp-matter 官方仓库实读；ESP-IDF v5.3.1 espcoredump / esp_pm / console 组件源码与官方例程实读；esp-dl 为 README + API 头文件实读（量化工具与模型动物园细节按官方文档）。未上板复测。

## 已沉淀（本轮，全部文档对齐官方文档、未上板实测）

| 项 | 文件 | 状态 |
|---|---|---|
| 主文件（路由/工作流/硬约束/自检/资源表） | `SKILL.md` | 完成 |
| IDF 工程基础与构建闭环 | `references/esp-idf-basics.md` | 完成 |
| Arduino 轨（arduino-esp32 3.x） | `references/arduino-track.md` | 完成 |
| 芯片差异（esp32/S3/C3） | `references/chip-family-notes.md` | 完成 |
| 引脚禁区与默认脚 | `references/gpio-pinout-guide.md` | 完成 |
| 中断与并发纪律 | `references/isr-and-concurrency-rules.md` | 完成 |
| FreeRTOS 任务/内存/TWDT | `references/freertos-on-esp32.md` | 完成 |
| 外设配方（GPIO/UART/I2C/SPI/LEDC/ADC/NVS/gptimer/WS2812） | `references/peripheral-recipes.md` | 完成 |
| WiFi 全栈（STA/AP/ESP-NOW/MQTT/HTTP/OTA） | `references/wifi-networking.md` | 完成 |
| 低功耗与深睡 | `references/power-and-sleep.md` | 完成 |
| 症状速查（Guru Meditation/addr2line/WDT） | `references/symptom-quickref.md` | 完成 |
| 坑清单 35 条 | `references/known-pitfalls.md` | 完成 |
| 模板 ×3 | `templates/main_idf.c` / `main_arduino.ino` / `sdkconfig.defaults` | 完成 |
| 纪律检查器 | `scripts/validate_esp_generated.py` | 完成（反例 16 VIOLATION / 模板 0 违规自测通过） |
| 示例工程 | `examples/blink_uart_demo/` | 完成（未上板） |
| 反例样本 | `tests/bad_sample_isr.c` / `bad_sample_task.c` | 完成 |

## 已沉淀（第二轮：实战项目提炼，源自三个真实项目源码审计）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| BLE HID 键盘（Arduino 轨） | `references/ble-hid-arduino.md` | 源自 Keybrick（C3 BLE HID 键盘，**已上板量产运行**）；经典 BLE 2.x + NimBLE 双版本标注 |
| 实时控制（飞控/控制环） | `references/realtime-control.md` | 源自 Flix 四旋翼（github.com/okalachev/flix 注释版，**已上板飞行**）；IMU 校准/互补滤波/PID/混控/安全状态机 |
| IoT 网关模式 | `references/iot-gateway-patterns.md` | 源自 yihong-iot GatewayESP32Client（S3/Arduino/PubSubClient，**已上板部署**）；多环境配置/连接编排/发布防御/命令分发 |
| 坑清单实战章 36–53 | `references/known-pitfalls.md` | Keybrick 7 条 + Flix 7 条 + yihong 5 条，编号续接不改号 |
| 检查器 BLE 规则 | `scripts/validate_esp_generated.py` | R4 加 BLE API 入 ISR（VIOL）与 ->notify（WARN）；R13 加 setCallbacks/WiFi.onEvent/onConnect 类回调；REGISTRATION_RES 加 timerAttachInterrupt；FUNC_RE 兼容 C++ 类方法（缩进/override）。自测：新反例 5 VIOL/1 WARN、正例 0、旧基线 16/3 无回归 |
| BLE 测试样本 | `tests/bad_sample_ble.cpp` / `good_sample_ble.cpp` | 反例命中全部新规则；正例干净通过 |

## 已沉淀（第四轮：语音 AI 与传感器实战提炼）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| 语音 AI 助手范式 | `references/voice-assistant-xiaozhi.md` | 源自 xiaozhi-esp32（github.com/78/xiaozhi-esp32，**已上板运行**）：安装构建（IDF 6.x 门槛）/设备状态机/WebSocket+MQTT/UDP 协议/AFE 音频管线/板级工厂/防变砖 OTA |
| MAX30102 心率血氧 | `references/sensor-max30102.md` | 源自 heart-rate-spo2-master（Arduino+MicroPython+PC 三版，**已上板**）：寄存器初始化序列/FIFO 格式/AMPD 心率/R 比值 SpO2/量纲陷阱 |
| 坑清单传感器类 54–61 + 语音 AI 类 62–71 | `references/known-pitfalls.md` | MAX30102 8 条 + xiaozhi 10 条，编号续接不改号 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+2 行、frontmatter 触发词、计数 53→71、README 16 份、环境注记加 xiaozhi 路径与 IDF 6.x 要求 |

## 已沉淀（第五轮：电机控制实战提炼）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| 电机控制与 CAN（FOC 轮腿范式） | `references/motor-control-foc.md` | 源自 Skythinker foc-wheel-legged-robot（GPL-3.0，**已上板运行**）：TWAI 最小闭环+bus-off 补丁/电压环协议/LQR 实时 K 部署流/VMC 雅可比转置/BLE 遥控载具/分级失控保护 |
| 坑清单电机控制类 72–81 | `references/known-pitfalls.md` | CAN bus-off 静默/BLE 断连末指令/零偏硬编码/量程档不符/保护死等/跨任务无锁/低压假值/延迟叠加/调试帧裸写 RAM/上电黑窗，共 10 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（FOC/电机控制/CAN/TWAI/LQR/VMC/平衡车/轮腿/MPU6050）、计数 71→81、README 17 份 |

## 已沉淀（第六轮：量产避坑手册提炼）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| 量产工程纪律 | `references/production-readiness.md` | 源自用户提供的《ESP32 软件开发避坑手册（量产级）》docx 转写提炼（文档沉淀，未上板）：内存泄漏与碎片/栈水位/弱网限流/OTA 量产铁律/低功耗分层/量产前检查清单 12 项 |
| 坑清单量产手册类 82–93 | `references/known-pitfalls.md` | 内存碎片最大块不足/IRAM 塞爆/栈水位无监测/递归爆栈/假连接/弱网猛发/NVS 频写/PHY 校准缺失/RC 漂移/OTA 断点续传/量产日志/OTA 互斥，共 12 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（量产/上线/交付/检查清单/内存泄漏/碎片/断点续传）、计数 81→93、README 18 份；README 标题去「（DSH Skill）」括号（技能可给任意 agent 调用） |

## 已沉淀（第七轮：Mind+ 教育机器人扩展库）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| Mind+ 教育机器人扩展 | `references/mindplus-robot-ext.md` | 源自瑞龙制造 ESP32 物联网机器人 Mind+ 用户扩展库 V0.0.2（已上板，含 fireBeetleEsp32E 编译产物实证；MIT）：Mind+ 扩展库结构（config.json/main.ts 生成器/_menus/.mpext=ZIP/.mp 内嵌库）、MCPWM 电机 H 桥（unit×timer 映射+符号-幅值换向）、PCNT 正交编码器（ESP32Encoder 三模式）、FPV 遥控器 UART 协议（0x66…0x99 帧）、I2C 计分器（0x51/0x20）、RL_PID、legacy→IDF 5.2+ 新 API 迁移注记 |
| 坑清单教育机器人类 94–101 | `references/known-pitfalls.md` | MCPWM 50Hz 频率 bug/零速双高刹车语义/FpvReadByte 越界 UB/校验和优先级/FPV 脉冲窗丢命令/.mp 内嵌旧库版本漂移（V0.0.1 缺 bit4/bit7 实证）/生成器同键覆盖/legacy API 弃用线，共 8 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（Mind+/图形化编程/MCPWM/PCNT/编码器/H 桥/FPV/瑞龙）、计数 93→101、README 19 份、实战文档 6→7 份 |

## 已沉淀（第八轮：MicroPython 商用环境控制器）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| MicroPython 商用工程范式 | `references/micropython-env-controller.md` | 源自 env-controller v1.5.1-beta（已上板商用部署；ESP32-S3 N16R8，自编译 MicroPython v1.28，16MB flash+8MB PSRAM）：asyncio 10 服务化骨架（SERVICES+create_task+done_callback）、main.py 别名技巧、GC threshold 小步策略、IOQueue monkey-patch、配置驱动 Modbus 主站（指令-通道 schema/符号扩展纪律/UART 自愈）、RTU 从站+TCP 防冻（单任务非阻塞 socket）、自写 MQTT 3.1.1（umqtt bug 规避）、HA Discovery 生命周期（ha_disc.json diff+空 retain）、涂鸦 TuyaLink 直连（HMAC 一机一密/物模型缓存）、规则引擎（滞回/边沿/稳定 id）、配置三轨（NVS/flash JSON/engineer 白名单）、防变砖 OTA（tar 校验链+.mpy v6 绑定+回滚）、W5500 全链路 C 下沉（_spi_keep 防 GC）、C_MIGRATION 结论（渐进下沉不全迁） |
| 坑清单 MicroPython 商用类 102–115 | `references/known-pitfalls.md` | microdot body 上限/IOQueue 崩事件循环/大 GC 停顿/SPI 被 GC 析构/RS485 DE 时序/帧空闲判定/写回显误判/Modbus-TCP 连断风暴冻结/u16 符号扩展/asyncio.sleep 单例被吞/import main 重执行/.py 优先 .mpy/MQTT 认证+假死/OTA 变砖链，共 14 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（MicroPython/mpy/Modbus/RS485/Tuya/涂鸦/Home Assistant/规则引擎/asyncio）、计数 101→115、README 20 份、实战文档 7→8 份；双轨之外补 MicroPython 第三轨范式 |

## 已沉淀（第九轮：RS-485 Modbus RTU 主机库）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| RS-485 与 Modbus RTU 主机 | `references/modbus-rtu-485.md` | 源自 tiny485-mbrtu v1.0（ZeroOneLab/MIT，STM32F103ZE+MAX485 已上板；ESP32 移植段为文档新写未编译）：三层架构与 6 函数移植面、RTU 协议事实速查表（帧/CRC16 0xA001 低在前/功能码/异常码/T3.5/T1.5/8E1 规范 vs 8N1 事实）、核心层精读（crc16 位算法/溢出整包丢弃/无符号回绕安全）、ESP-IDF 双方案（UART_MODE_RS485_HALF_DUPLEX 硬件方向 vs 手动 DE+uart_wait_tx_done 铁律）、事件队列任务替代中断回调、wait_data 改造版（字节间隔判帧完+vTaskDelay）、Arduino 轨（flush 语义）、与 env-controller 取舍表、可复用模式 7 条 |
| 坑清单 Modbus 主机类 116–124 | `references/known-pitfalls.md` | 忙等烧满超时+无 yield/64B 缓冲溢出伪装 TIMEOUT（README"≤123"与规范 125 不符）/ERR_PARAM 从不返回/lun 越界写/DE 拉低截尾（write_bytes 仅入队）/溢出后半帧当新帧/广播写误报超时/DE与RE 接法决定回显/DE 建立延时写死 1ms，共 9 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（485/CRC16/变频器）、计数 115→124、README 21 份、实战文档 8→9 份 |

## 已沉淀（第十轮：BLE + 微信小程序外设）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| BLE+小程序外设实战 | `references/ble-weapp-morse-trainer.md` | 源自 cw_esp32_ble_weapp v0.0.3（作者已上板多年，B 站三视频演示；本文为源码转写未二次复测）：瘦设备+胖网关分层（ESP32 零 WiFi/MQTT，小程序持云端）、小程序蓝牙 API 链与 iOS/Android deviceId 差异、GATT 单特征四属性命令管道（含冒号分割器越界写栈实证 bug）、Bluedroid 骨架+断连重广播修复版、CW 时序参数体系与两次空格状态机、地狱模式容错窗公式、touchRead 触摸键（经典专属，S3/C3 无）、EEPROM 定长记录+magic 首启 vs Preferences、core 3.x ledc/NimBLE 迁移线 |
| 坑清单 BLE 小程序外设类 125–138 | `references/known-pitfalls.md` | 断连不重启广播永久失联/onWrite 内阻塞播放卡 BLE 栈/手动键上拉靠自动键副作用/GPIO0 strapping 做按键/touchRead 偶发 0（二次读防御）/共享全局 String 无锁/ble_send 声明定义签名漂移/每参数一次 EEPROM 全量 commit/定长 5 字符截断/play_code 变量错位（s_split_time 失效）/分割器越界写栈/自捶 delay 阻塞无 iambic/setMinPreferred 后者覆盖/String 码表堆碎片，共 14 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（微信小程序/weapp/GATT/CW/莫尔斯/电键/触摸键/蜂鸣器）、计数 124→138、README 22 份、实战文档 9→10 份、symptom-quickref §9.9（125–138） |

## 已沉淀（第十一轮：POV 裸眼 3D 风扇屏）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| POV 风扇屏实战 | `references/pov-fan-display.md` | 源自 3-d-bare-eye-fan-screen v1.0（2023，GPL-3.0，ESP32-S3 N16R8+TMC2209+WS2812×4 臂+MAX98357，作者已上板，B 站 BV1tN411y7ZS；本文为源码转写未二次复测）：POV 极坐标映射数据模型（200 角/圈×80 半径×4 臂 90° 偏移）/步进开环同步（100kHz 定时器 ISR 直写 GPIO 寄存器+num%speed 分频+每 8 脉冲进角）/软起动 0.9^N 斜坡防失步/WS2812 四通道 RMT/vendored led_strip 魔改非阻塞 refresh/tjpgd ROM 流式解码（含整数除法亮度缩放恒 0 实证 bug）/视频 OpenCV 离线预解为极坐标帧文件/MQTT topic 表与**大载荷分块陷阱**（1024B buffer 分块交付被逐块覆盖写）/HTTP 8080 路径穿越+CORS\*/三处明文账密/IDF 4.4.4→5.3 迁移表（legacy i2s/rmt/timer/事件循环） |
| 坑清单 POV 风扇屏类 139–153 | `references/known-pitfalls.md` | C 整数除法亮度缩放恒 0（PC float 语义漂移）/空文件系统裸 fopen 首启崩/feof 先判后读多计一帧/MQTT 分块覆盖写大文件必坏/publish 超 out_buffer 静默丢/路径穿越+CORS\* 无认证/公网明文账密三处泄露/100kHz ISR 非幂二模除/上下拉同开/BGR-RGB 换序/000%d 文件名漂移/固定尺寸缓冲越界/44100+44 头写死/455KB EMBED 死资源/魔改组件全局 tick 共享，共 15 条 |
| 收口更新 | `SKILL.md` / `README.md` / `ROADMAP.md` | 资源表+1 行、frontmatter 触发词（POV/视觉暂留/风扇屏/全息风扇/WS2812/灯带/步进电机/TMC2209）、计数 138→153、README 23 份、实战文档 10→11 份、symptom-quickref §9.10（139–153） |

## 已沉淀（第十二轮：工程化加固，源自 XRobot PkgKit 评估）

| 项 | 文件 | 来源与状态 |
|---|---|---|
| 真实编译 CI | `.github/workflows/build.yml` | IDF job：espressif/idf:v5.3.1 容器 idf.py build（esp32/S3/C3 三目标 × blink_uart_demo）；Arduino job：arduino-cli 1.5.1 + esp32 core 3.3.12 双锁版本三块板编译 arduino_blink_uart；月度 cron 检测上游漂移（XRobot PkgKit 的 CI 手法移植，弃其浮动 tag 反例） |
| MANIFEST 引脚声明核对 | `scripts/validate_esp_generated.py` | 新增 M 系列规则：`/* === EASYESP MANIFEST V1 === */` C 注释声明块（target/pins）→ target 合法性、芯片 GPIO 存在性（esp32 上限 39 且 20/24/28-31 不存在；S3 上限 48、22-25 不引出；C3 上限 21、11-19 受限）、一脚一功能、实际用脚全入表；无声明块的文件跳过（向后兼容）。源自 XRobot manifest-in-header 思想的 C 轨移植 |
| 自测基线 7→10 样本 | `scripts/ci_check.py` + `tests/manifest_good_sample.c` / `tests/manifest_bad_sample.c` + `examples/arduino_blink_uart/` | MANIFEST 正例（C3 声明一致 → PASS V0W0）/反例（同脚双功能+超上限+未声明 → FAIL V2W1）；Arduino 最小 sketch 入正例基线 |
| R12/R13 检查规则 | `scripts/validate_esp_generated.py` + `tests/bad_sample_rs485.c` | R12 legacy 驱动 API 警告（i2c/mcpwm/pcnt/timer/rmt/adc 旧调用与旧 include，坑 #101 家族）；R13 RS-485 手动 DE 时序（uart_write_bytes 后未 uart_wait_tx_done 即拉低 DE → VIOLATION，坑 #120 截尾帧）；基线 10→11 样本（FAIL V1W1 精确命中），旧样本零回归 |
| 单一事实源纪律 | `templates/main_idf.c` + `SKILL.md` | 模板头部带 MANIFEST 声明块；工作流第 2 步明确"分配表落进代码头部声明块，检查器核对声明与代码一致" |

## 待验证（首个实测工程时逐项确认并回写）

- [x] `idf.py build` 编译通过（示例）：build.yml 首跑（commit 181be9a，2026-11-07）esp32/S3/C3 三目标全绿，Arduino 三板（core 3.3.12）全绿；模板暂不在 CI 编译范围，保留待验证
- [ ] IRAM_ATTR ISR 与 flash 写（NVS）交叉运行不 crash
- [ ] I2C 新驱动（`i2c_master.h`）在目标芯片上的实际行为与超时参数
- [ ] ADC oneshot + 校准（line fitting）实测值
- [ ] gptimer on_alarm 回调上下文（默认中断上下文 vs dispatch 方法）验证
- [ ] ESP-NOW 对端兼容（经典 vs S3 vs C3 混连）
- [ ] 深睡电流与唤醒源实测（timer/EXT0/EXT1/touch/gpio）
- [ ] Arduino 3.x LEDC/analogWrite 实际行为实测（3.3.12 已由 build.yml CI 编译验证示例级代码，运行行为未实测；本机 Arduino15 实装 2.0.11）
- [ ] validator 规则在真实工程上的误报率评估
- [ ] BLE HID：经典 BLE 2.x（本机 core 2.0.11）在 C3 上对 iOS/Android/Windows 三平台发报告实测；onDisconnect 重广播实测（源工程已上板验证核心行为，本条为跨平台复现）
- [ ] 实时控制：互补滤波/混控在真实 IMU（如 MPU6050）上的姿态收敛与电机响应实测（源工程已上板飞行验证，本条为跨 IMU 复现）
- [ ] IoT 网关：PubSubClient setBufferSize 与服务器真实吞吐实测；ArduinoJson v6→v7 迁移后编译验证（源工程已上板部署验证 2.x 路径，本条为吞吐复现与 v7 编译）
- [ ] 语音 AI：xiaozhi 构建命令（scripts/build.py）在 IDF release/v6.1 下本机复现编译（本机仅 5.3.1，源工程已上板运行，本条为跨 SDK 复现）
- [ ] MAX30102：MPY（÷8 量纲）与 SparkFun（18bit 原值）两固件阈值衔接实测（源工程已上板，本条为跨固件复现）
- [ ] 电机控制：TWAI bus-off 恢复补丁（recovery+start）在真实总线上验证；MPU6050 量程显式设置后 DMP 输出一致性（源工程已上板运行，本条为修复项复现）

## 已沉淀（第十三轮：ESP32-CAM 双机智能小车）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| references/esp32cam-stm32-bridge.md | stm32-car-project 转写（第 24 份）：双机架构/AI-Thinker 引脚预算/esp_camera 初始化/伪 MJPEG/跨 MCU 协议/死代码实证 | 源工程已上板，转写未二次复测 |
| 坑清单 #154–165 | ESP32-CAM/双机协处理类 12 条（readStringUntil 超时/协议漂移/引脚互斥/共地/PB3 PB4 remap 等） | 源自已上板工程静态审查 |
| SKILL/README/quickref 收口 | 触发词+路由+能力边界（Arduino 轨摄像头已沉淀、IDF 轨深度定制仍缺）+全量映射 #1–165 | ci_check 全绿 |

## 已沉淀（第十四轮：MultiButton 按键输入状态机）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| references/multibutton-input-fsm.md | MultiButton v1.1.1 库研读（第 25 份）：5 状态 8 事件精读/时序参数耦合/IDF+Arduino 集成配方/vendor vs 自写决策/注意事项 | 源码逐行精读，未上板；MIT 可直接 vendor |
| SKILL/README 收口 | 触发词（按键/单击/双击/长按/连击/状态机/MultiButton/防抖）+导航表+资源表+25 份计数 | ci_check 全绿 |

同轮评估舍弃：Awesome-Embedded（纯链接目录，无 ESP32 特异性、非 agent 可直接执行的知识，链接时效差）。

## 已沉淀（第十五轮：Wi-Fi NAT 中继路由 + 补挖指令）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| references/wifi-nat-relay.md | esp32s3-wifi-relay 转写（第 26 份）：APSTA+NAT 两调用/sdkconfig 最小集/信道跟随/README↔代码偏差实证（特性清单来自 martin-ger 上游） | 源工程已上板，转写未二次复测 |
| 坑清单 #166–173 | Wi-Fi NAT 中继类 8 条（证据链污染/真实密码入库/NAPT 漏配/默认接口/信道跟随/无限重连/空密码 OPEN/无 captive portal） | 源自已上板工程静态审查 |
| SKILL/README/quickref 收口 | 触发词（NAT/路由器/中继/APSTA/旅行路由）+路由+导航+资源表+全量映射 #1–173 | ci_check 全绿 |

同轮评估舍弃：esplay-retro-emulation（空 Gitee 模板仓库，仅脚手架 README 零代码）。
本轮起沉淀粒度升级：用户要求「补挖当时按模式压缩掉的具体细节」=转写保持细节级保真（帧协议/寄存器/时序具体事实，非模式级摘要）。

## 已沉淀（第十六轮：自更新指令）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| SKILL.md「自更新」节 | 用户说「更新 easyesp」→ agent 定位技能目录（.claude/.dsh 依次探测）→ 三层更新：clone 形态 `git pull --ff-only` 带重试 / skills CLI 形态 `npx skills update`（原生，读 skills-lock.json）/ DSH 形态重新粘贴安装 → 读 ROADMAP 头部报告版本变化 | 纯指令文档，无代码 |
| README 安装节「更新」段 + 触发词 | 更新技能/自更新/检查更新/更新 easyesp | ci_check 全绿 |

## 已沉淀（第十七轮：IoT 浇水控制器）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| references/watering-iot-mqtt.md | esp32-watering 转写（第 27 份）：双设备形态（ESP32 传感器端 + ESP-01 继电器端）/土壤湿度实测标定表/L9110S 真值表/无 NTP 校时四步/设备端 MQTT 契约与语义漂移 | 源工程已上板（服务端已部署），转写未二次复测 |
| 坑清单 #174–187 | IoT 浇水/设备端 MQTT 类 14 条（明文凭证/网络阻塞拖长浇水/RTC 跳变/ACK 语义相反/文档方向写反/ADC 当百分比等） | 源自已上板工程静态审查 |
| SKILL/README/quickref 收口 | 触发词（浇水/灌溉/土壤湿度/水泵/继电器/L9110S/LWT）+路由+导航+资源表+全量映射 #1–187 | ci_check 全绿 |

## 已沉淀（第十八轮：IDF 轨摄像头图传 + 力反馈旋钮）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| references/idf-camera-mjpeg.md | esp-idf-camera 转写（第 28 份）：esp32-camera 组件/Kconfig 表/初始化序列/配网托管/真 MJPEG 三段式+自适应质量 | 源工程已上板，转写未二次复测 |
| references/lvgl-knob-haptics.md | super_knob 转写（第 29 份）：SimpleFOC 触感算法五机制/5 档预设/LVGL 圆屏端口/任务并发纪律/BLE 媒体键 | 源工程已上板；SimpleFOC 与 core 4.1.0 绑定需注意 |
| 坑清单 #188–203 | 摄像头 IDF 轨 6 条 + 力反馈旋钮 10 条 | 源自已上板工程源码审查 |
| SKILL/README/quickref 收口 | 触发词（摄像头图传/MJPEG/力反馈/旋钮/LVGL/圆屏等）+路由两行+导航表两行+映射 #1–203 | ci_check 全绿 |

补记：本轮曾怀疑 esp-idf-camera 的 `\r\n` 双重转义是 MJPEG 分帧 bug，经 xxd 验证为检查器显示假象，**非 bug**，已从候选坑中剔除。

## 已沉淀（第十九轮：validator 审查修复——esp_event 检测空转等 3 项）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| validator 三项修复 | ①铁律 B 对 esp_event 处理器漏检（正则抓到事件 ID 而非第 3/4 实参 handler，改 split_top_args 取参）；②打错的文件名静默跳过（改为显式 WARNING）；③读失败警告被单变量覆盖丢失（改逐文件累积） | 新样本 tests/bad_sample_esp_event.c FAIL V=1 精确命中；十二样本基线全绿 |
| 卫生清理 | vTaskDelete 的 `if False` 遗留三元式删除；main_idf.c 的 button_isr_init 整体移入 `#ifdef USE_BUTTON_ISR`（消除未启用时的空 static 函数） | ci_check 全绿（18 项） |

来源：外部审查报告（m03209）实证发现——同款阻塞代码走 esp_timer `.callback=` 正确 FAIL、走 esp_event 注册则 PASS，证明检测路径空转。

## 下一批候选主题

- IDF 轨 BLE（NimBLE-IDF：GATT 自定义服务/主机扫描）——Arduino 轨 HID 已沉淀，本条只剩 IDF 轨
- 经典蓝牙 SPP 串口透传（Arduino）
- 以太网（LAN8720/IP101 RMII PHY）与 Wi-Fi 共存——W5500 SPI 以太网已由 micropython-env-controller §12 覆盖（商用上板），剩余 RMII PHY 与共存调度
- USB Host / USB Serial JTAG 进阶
- esp32-camera 图像采集（Arduino 轨 ESP32-CAM 已由 esp32cam-stm32-bridge 覆盖；剩余 IDF 轨驱动深度定制/多传感器）
- ULP RISC-V 协处理器
- ESP32-C6 / H2 / P4（Wi-Fi 6 / 双模）扩展
- ESP-IDF 6.x 迁移指南（如发布）
- OTA 双分区进阶（回滚/差分）与安全启动
- Zigbee / Thread（802.15.4 芯片）
- 量产测试（RF 校准、efuse）

## 沉淀机制

1. 使用中发现新坑/新配方 → 征得用户同意后写回对应 `references/` 文档（保持"何时读/状态"头部两行）。
2. 改进检查规则 → 更新 `validate_esp_generated.py` 并跑反例自测（`tests/`）确认无回归。
3. 实测完成 → 更新 `SKILL.md` 头部实测状态声明与本表"待验证"清单，记录芯片型号与工程类型。

## 已沉淀（第二十轮：工程化加固——规则 ID/跨文件聚合/规则单测/供应链钉版）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| validator v1.1.0 | 规则稳定 ID（R1–R15 纪律类/M1–M6 MANIFEST 类/R99 输入类）+ `--format json` 结构化输出；消息措辞与 RULE_TABLE 失配返回 R0 由单测报警 | JSON 冒烟：bad_sample_isr 命中 R1/R11/R2/R3/R4/R5/R6 |
| 跨文件聚合 | cross_check()：M5 同一 GPIO 被多文件声明、M6 target 冲突（≥2 manifest 触发，"PROJECT(聚合)" 记账） | tests/manifest_ok PASS / project_conflict FAIL V1 / target_conflict FAIL V1 |
| 规则级单测 | tests/run_rule_tests.py 21 例（每规则最小片段，断言命中 ID+无 R0+result 符合）；教训：M4 消息实际为「但未在 MANIFEST pins 声明」，RULE_TABLE 按实测措辞定稿 | 21/21 PASS |
| ci_check 扩容 | 目录条目 glob 支持（三目录基线）+ 第 7 项规则级单测，15 validator 条目 + 一致性 + 单测 | 全绿 |
| 供应链钉版 | 三 workflow 六处 uses 全钉 commit SHA（**arduino/setup-arduino-cli 的 @v2 实为浮动分支**，API 实证 refs/heads/v2；已钉 v2.1.0 提交 b3cda96）；.gitattributes 统一行尾（CRLF rebase 冲突根治） | 待 CI 首跑验证（本提交） |
| evals 静态测试 | 四份任务书（Wi-Fi 重连+NVS / BLE HID / 低功耗传感器 / RS-485 主机轮询）+ README 运行说明；不引在线服务 | 静态交付，首次评测后回写结果 |
| 版本化 | SKILL.md frontmatter `version: 1.1.0`；CHANGELOG.md（1.0.0=2026-11-11 发行 / 1.1.0=本轮） | README 供应链行同步 |

## 已沉淀（第二十一轮：多 App 模拟器掌机 retro-go on ESP32-S3）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| retrogo-s3-handheld.md（第 30 份） | retro-go 1.41 ESP32-S3 双目标转写：OTA 分区多 App 切换/RG_BOOT_ONCE 回 launcher；SPI 脏行显示管线（DMA 池+逐行 checksum+缩放查表+双轴 blend 滤波）；ST7789V 三层初始化（通用序列+目标板调谐宏）；I2S 外部 DAC（use_apll 仅经典）与内部 DAC 差分单声道；I2C 0x20 扩展手柄；S3 SDMMC 1-bit GPIO 矩阵；rg_alloc 内存分区；BBPLL ROM 寄存器超频实证 | 源码逐行精读（上游已上板），转写未二次复测 |
| 坑 204–215（掌机/多 App 模拟器类） | 12 条：驱动宏名与实屏不符/set_rotation 写错 NVS 键/OPTION 与 R 共脚/I2C 手柄静默失败/S3 SDMMC 引脚矩阵/重试错误码白名单/无 PSRAM 强行跑/BBPLL 裸寄存器/TLS 跳校验/OTA 无回退计数/legacy 驱动全家/dma_buf_len 单位 | 源码证据齐全，未复测 |
| 收口 | SKILL（描述+路由+导航表+实测声明 17 份+#94–215+资源表+触发词 掌机/模拟器/ST7789 等）/README（十七份/215 条/30 份/能力行/details）/quickref §9.16（12 行）/ROADMAP 本表 | ci_check 全绿 |

## 已沉淀（第二十二轮：量产烧录分发包——C3 无线音频收发器）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| production-flash-pack.md（第 31 份） | 量产烧录分发包解剖（二进制验尸+教程转写+FDT 配置实证）：合并全镜像布局（0x0 bootloader/0x8000 分区表/0xe000 otadata/0x10000 app+esp_app_desc 读出版本链 v4.4.2-dirty）；量产最小分区表（nvs+phy_init+factory 1MB 无 OTA）；**C3 GPIO11=VDD_SPI 的 eFuse 解锁**（VDD_SPI_AS_GPIO 1，不可逆，功放 LDO 场景）；FDT 3.9.3 量产事实（8 串口批烧/EFUSE CHECK 停线/keep 语义/JEDEC id 对号 W25Q32=W25Q64）；产线 SOP 模板（DTR+RTS 笔误实证/电池板保持供电排针/负极排针接地）；三份真实烧录日志（两 MAC 两片型） | bin 逐字节验尸+docx 转写，未上板复测 |
| 坑 216–223（量产烧录/分发类） | 8 条：GPIO11 VDD_SPI 职责/efuse 不可逆三查/合并镜像与 FDT keep 语义/DTR-DTS 笔误/最小分区无升级通道/FDT 日志审计/电池设备供电保持/波特率产线取舍 | 源包证据齐全，未复测 |
| 收口 | SKILL（描述+量产烧录分发域+31 份/223 条+触发词 烧录工具/FDT/efuse/VDD_SPI/GPIO11+路由+导航表+资源表）/README（十八份/223 条/31 份/能力行/details）/quickref §9.17（8 行）/ROADMAP 本表 | ci_check 全绿 |

## 已沉淀（第二十三轮：SPI 屏驱动配方——五工程屏事实聚合）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| display-recipes.md（第 32 份） | 聚合档：四款屏对照表（ILI9341/ST7789/ST7735S/GC9A01）；通用初始化完整代码（IDF 新驱动，含背光 LEDC fade 防白闪）；三层初始化方法论（retro-go）；命令差异表（反色/偏移/gamma 厂家定制）；高帧率三件套（事务队列+DMA 池+脏行 checksum+单帧队列背压）；颜色与字节序四步排障树；驱动路线选择（手写/esp_lcd/TFT_eSPI/LovyanGFX）；LVGL 对接（引用 lvgl-knob） | 文档对齐（库内 5 工程事实聚合+官方文档），未逐款复测 |
| 坑 224–226（SPI 屏驱动类） | 3 条：224 ST7789 小尺寸窗口固定偏移/225 BGR 位与字节序双重换位排障树/226 80MHz 走线质量上限（esplay-s3 80M vs devkit-c 40M 实证） | 文档对齐级，未复测 |
| 收口 | SKILL（描述+SPI 屏配方域+32 份/226 条+触发词 ST7735/点屏/花屏/esp_lcd 等+路由+导航表+实测声明 13 份文档对齐+资源表）/README（32 份/226 条/能力行/details）/quickref §9.18（3 行）+指针行/ROADMAP 本表 | ci_check 全绿 |

## 已沉淀（第二十四轮：写字机/闭环运动平台——3-DIM-Motion-Platform-ESP32）

| 产物 | 说明 | 验证状态 |
|---|---|---|
| writerbot-motion-platform.md（第 33 份，实战档） | L298N+MT6701 磁编码+PID 闭环替代步进（与真步进取舍表）/丝杆导程 mm↔角度换算（31.5mm/圈）/多圈 unwrap 25° 窗口/16 字节二进制命令批协议（opcode/指令号/3×float）/NimBLE GATT 三服务表（FFE0 HM-10 惯例/FFE3 256B 批量写）/MG995 抬笔 0.5–2.5ms 映射/PID 参数表（死区+静摩擦 PWM base8 补偿）/IDF 5.3 迁移对照/MANIFEST 示范 | 源工程已上板（经典 ESP32 + IDF 5.2.0 + NimBLE，HZ=100），转写未二次复测 |
| 坑 227–238（写字机/闭环运动控制类） | 12 条：227 I2C 超时 `1/portTICK_PERIOD_MS`=0 tick（HZ=100 整数除法实证）/228 末字节 ACK 未 NACK/229 256B 批量写超 MTU/230 GAP 名模板残留/231 .c/.cpp 双实现漂移/232 PWM 第 5 对象半初始化/233 LEDC 高速档仅经典/234 队满静默丢命令/235 unwrap 25° 漏圈/236 vsprintf 64B+格式串注入/237 operator- 无返回 UB/238 BLE 回调直驱执行器 | 实战级（源码实证），未复测 |
| 收口 | SKILL（描述+写字机域+33 份/238 条+触发词 写字机/G代码/MT6701/L298N/闭环步进 等+路由+导航表+排障行+实测声明 19 份+资源表）/README（状态行/能力行/238 条/33 份两处/details/quickref/known-pitfalls）/known-pitfalls 头部+新类/quickref §9.19（12 行）+指针行+头部 #1–238/ROADMAP 本表 | ci_check 全绿 |

## 已沉淀（第二十五轮：LTE 短信寻呼机——EDA-Pager）

| 产物 | 内容 |
|---|---|
| references/sms-pager-lte.md（第 34 份） | AT 命令集与 URC 处理 / SMS PDU 收发完整实现（半字节交换/DCS 分支/UDH 双 IEI）/ 长短信重组容器 / 验证码大字提取 / 双通道转发 / Web 配置页安全 |
| 坑 239–250（LTE 短信寻呼机类） | URC 吞失 / 单串口共用 / isalnum UB / 异步回调阻塞 / 密码回显+弱 AP / 短信 XSS / 模态阻塞 / 硬编码时区 / 双合并机制打架 / content 当标记 / 文案化石 / LEDC 重配 |
| symptom-quickref §9.20 | 12 行症状→编号映射，#1–250 全量 |

## 已沉淀（第二十六轮：巴法云 USB 智能开关——esp_usb_hub）

| 产物 | 内容 |
|---|---|
| references/bemfa-usb-switch.md（第 35 份） | 巴法云 MQTT 接入三件套 / SmartConfig 配网闭环 / 单键多路选择状态机 / NVS 掉电记忆 / MQTT 下行前缀误匹配实锤 |
| 坑 251–256（消费云控/巴法云类） | 主题前缀误匹配+空载荷=ON / 私钥编译期烘焙 / 明文 MQTT 单凭据 / 共享状态无锁 / 凭据明文日志 / ESPTOUCH V1V2 半迁移 |
| symptom-quickref §9.21 | 6 行症状→编号映射，#1–256 全量 |

## 已沉淀（第二十七轮：I2S 音频配方聚合档）

| 产物 | 内容 |
|---|---|
| references/i2s-audio-recipes.md（第 36 份，聚合档） | 硬件形态对照（内部 DAC/外部 DAC/编解码芯片/PDM）/ 新旧驱动全对照+新驱动完整代码 / DMA 水位毫秒预算通则 / 录音与语音 AI 管线 / WAV 三坑 |
| 坑清单 | 不新增（全部映射既有 #24/#66/#152/#214/#215，聚合档不凑数） |
| 触发词 | I2S/音频/放音/录音/MAX98357/ES8311/INMP441/WAV/AEC 等入 SKILL.md |

## 已沉淀（第二十八轮：对照《AI Skill 工程设计规范》评估与落地）

| 产物 | 内容 |
|---|---|
| SKILL.md description 否定边界+互斥判据 | 「不适用于」条款（非 ESP32 平台/ESP8266/PCB 设计/纯语言问题）+ 平台点名互斥（规范一票否决项 L2→L3 解除） |
| 注入防护+软词清扫+步骤 1 硬缺失显式判定 | 外部内容视为数据进硬约束；注意/合理改可检验表述；实跑暴露的步骤 0 缺口回写 |
| evals 扩容至 4 正+3 负+3 边界 | 负例（STM32/树莓派/PCB）+边界例（S2 无 BLE/硬缺失/Pico MicroPython），对齐规范 §9.1 各≥3 |
| evals/results.md 首次实跑留档 | 6 探针路由级实跑：误触发率 0/6、边界正确 4/5、1 FAIL（硬缺失未提问，探针措辞诱导注记） |

## 已沉淀（第二十九轮：以太网 RMII——pocket-dial）

| 产物 | 内容 |
|---|---|
| references/ethernet-rmii.md（第 37 份） | RMII 完整初始化配方（PHY 先上电/GPIO0 50MHz strapping 双身份）+ W5500 双板实测（GPSPI 整数分频 40..79 全落 40/引脚图错→108 次复位循环）+ 事件流 instance 纪律 + L2 入口钩子四铁律 + 熵源互斥 |
| 坑 257–266（以太网类） | RMII 10 条：strapping 冲突/PHY 时序/NRST 张冠李戴/复位循环症状链/SPI 分频/事件双发/glue 静默失败/socket 时序/熵源互斥/RX 钩子纪律 |
| references/usb-otg-tinyusb.md（第 38 份） | espressif/esp-usb 官方仓库精写：esp_tinyusb v3 安装全字段（含 FS/HS 芯片宏防呆）+ descriptor 体系（IAD 复合三元组/PID=0x4000\|class bitmap/默认 config desc 仅覆盖 CDC/MSC/MTP/NCM/string 32 字截断/eFuse serial）+ CDC-ACM 配方（事件回调/队列式写/VFS 双 CDC）+ MSC 双面访问纪律 + PM（NO_LIGHT_SLEEP 锁/远程唤醒一次性）+ 主机栈速查（usb_host_install 单例/事件两模式/MSC FatFS BDL 分层/setvbuf 16KB）+ Type-C FUSB302 + v2→v3 迁移清单 |
| references/espnow-mesh-fdrs.md（第 39 份） | timmbogner/Farm-Data-Relay-System v2.0.1 精读：事件→动作宏路由（编译期路由表）+ 双轨寻址（MAC_PREFIX 自造 MAC/16 位 LoRa 地址）+ DataReading 7B 帧与 38 类型码 + 节点 API（load/send/sleep/订阅注册）+ LoRa 发送管线（环形缓冲/同址聚合/INTERMSGDELAY+random 抖动/ACK 重试 0-3）+ 授时链（TmNetIf 优先级仲裁/单向延迟校正/VALID_TS 窗口/DST 双规则）+ MQTT clientId 实锤 + 坑 279–300（22 条：批量帧被丢/sendESPNow(nullptr) 失效/peer_list[-1] 越界/clientId 互踢/RadioLib 挂死/SF12 ACK 风暴等） |
| 坑 267–278（USB-OTG/TinyUSB 类） | USB 12 条：复合设备缺 IAD 枚举失败/回调内 flush 自锁/HID 无默认 descriptor/32 字截断/EP>RX 仅编译警告/v3 suspend_cb 冲突/同 VID-PID 换组合 Windows 缓存驱动/双 CDC enum 错位/self_powered 无 vbus_monitor/FS 芯片用 HS 宏编译错/MSC mount_to_app 期间主机访问/ALL_CLIENTS 模式同任务约束 |
| 来源方式更新 | 首次由 agent 自主下载（zip 通道）+沉淀+删源工作流（用户 m04425 指令） |
| references/secure-boot-flash-encryption.md（第 40 份） | esp-idf examples/security + esp_secure_cert_mgr 官方仓库精读：攻击者模型四件套 + Secure Boot V2（密钥层级/多密钥 revoke/固件自烧 eFuse）+ Flash 加密（eFuse 表/产线命令族 encrypted-app-flash+--no-stub/XTS 对称密钥限制/esp_flash_read 验证）+ NVS 加密两路线（HMAC 离线烧录/读时派生）+ Key Manager RSA-DS PSA opaque key 范式（C5=3072/P4=4096）+ JTAG 三层禁用与 RMA token（HMAC-SHA256(key, 32×0x00)）+ 产线全流程（QEMU 演练/首启自检表）+ 出厂预配证书（TLV 读写 API/HMAC-ECDSA 派生/错误码表/IDF≥5.3 门槛）+ 坑 301–320（20 条） |
| 坑 301–320（量产安全类） | 20 条：分区表偏移随密文膨胀/nvs_keys 脏数据先 erase/encrypted-flash 配 --no-stub/esp_flash_read 读到明文即未加密/XTS 对称密钥限制/JTAG 三层（DIS_PAD/HARD_DIS/SOFT_DIS 奇偶）/token 会话级/消息为 32 字节 0x00/esp_err_t 布尔 && 短路/vTaskDelay 整除 0 tick/DIGEST efuse 自动 revoke/首启过渡态/release 校验不生成只读/KEY_ID 与 HMAC 块对应/Key Manager 门槛 CMake FATAL_ERROR/PSA opaque 手动 free/DS 分区勿再叠加密/esp_secure_cert 写 API IDF≥5.3/main 分支默认 |
| 收口更新 | SKILL/README/ROADMAP 状态行 40 份/320 条 + SKILL 触发词（Secure Boot/安全启动/Flash 加密/闪存加密/NVS 加密/XTS/签名固件/安全固件/密钥管理/Key Manager/eFuse 烧录/SPI_BOOT_CRYPT_CNT/JTAG 禁用/RMA/返厂维修/esp_secure_cert/预配证书/TLS 证书/产线安全）+ 工程原型表 2 行（ESP-NOW Mesh + 量产安全）+ symptom-quickref §9.25 + 实测状态声明「文档对齐/官方源码精读沉淀」19 份口径 |
| v1.4.0 审计修复轮 | 用户 m08963 提供 Codex 深度审计报告（easyesp-skill-audit.md）：validator 7 缺陷（V1 跨文件非 volatile+ISR 漏检、V2 char '"' 吞噬 R3/R4 静默、V3 宏封装、V4 漏 .h、V5 白名单窄、V6 JSON 碎文本、V7 const 误判）+ 栈宏/ISR 调用形态 + 5 结构项（S1 description 3112 字符、S2 资源表 42KB 膨胀、S3 自更新缺 codex、S4 正例未跑、S5 文案滞后）。全部修复：validator 1.2.0 + 新测试 8 文件（28+2 单测全绿）+ description ~400 字符 + 资源表迁 references/index.md + ci_check 加 3 断言 + 正例 4 任务书首次实跑（evals/results.md） |
| v1.4.0 发布 | tag v1.4.0 @ 8f5bfc1（Git Data API 推送，github.com 传输间歇 reset 时兜底）+ GitHub Release「v1.4.0 — 外部审计修复与评测闭环」+ About 同步（40 份/321 条/212 规则）+ 坑 321（ADC 文档校准）+ symptom-quickref §9.26 |
| 评测扩展轮 | evals 新域 6 本任务书（eth-w5500/usb-cdc-hid/fdrs-mesh/secure-production/audio-pdm/lcd-spi-ili9341）由独立探针实跑：6/6 PASS、validator 全 0/0；任务书 2 处引用错误（USB v3 API 写反、音频文档/坑号错位）修正；ci_check 新增 evals 任务书完整性检查 |

## 第八十轮：四域官方源码精读（NimBLE / ULP / A2DP / esp32-camera）。2026-12-09

| 产物 | 内容 |
|---|---|
| references/idf-ble-nimble.md（第 41 份） | esp-nimble 官方源码精读：芯片矩阵/集成生命周期/表驱动服务（svc_attr flags）/count-start 资源模型/notify 正确姿势（自定义 notify 不查 CCCD）/legacy 与 EXT_ADV 矩阵/MTU/安全与 NVS 绑定/14 坑 |
| references/ulp-riscv-coprocessor.md（第 42 份） | 官方源码精读：S2/S3 ULP-RISC-V 与 C6 LP core 差异矩阵（C6 无 ulp_riscv）/开发模型（无 ulp_main_entry、栈=保留区剩余）/唤醒源全表（TIMER/GPIO 两源+SW 中断）/ULP 侧 API 全表/构建 Kconfig 数值（S2/S3 8176B、C6 16352B）/13 坑 |
| references/classic-bt-a2dp.md（第 43 份） | 官方源码精读：仅 ESP32 支持 Classic BT（S3/C3/C6 不可用）/初始化全链顺序/事件机/数据流 data_cb→32KB ringbuf→I2S/参数协商与重配/发现配对 CoD/延迟上报/9 坑 |
| references/idf-camera-driver.md（第 44 份） | 组件源码精读：分层/初始化序/camera_config_t 全字段/帧池与 DMA（fb_count+LATEST 队列压缩/RGB 强制行宽整除/PSRAM DMA cache）/JPEG 双语义/探测链 PID 竞争/16 坑；修正 idf-camera-mjpeg.md #188 副因 |
| 坑 322–373（52 条） | NimBLE 14（322–335）+ ULP 13（336–348）+ A2DP 9（349–357）+ camera 16（358–373） |
| symptom-quickref | §9.27 NimBLE / §9.28 ULP / §9.29 A2DP / §9.30 camera 映射 + 头部覆盖范围 373 |
| 收口更新 | SKILL/README/ROADMAP 状态行 44 份/373 条 + SKILL 触发词（NimBLE、BLE、经典蓝牙、A2DP、ULP、摄像头）+ 能力边界四项从「未沉淀」移入「已沉淀」+ 实测状态声明 23 份源码精读口径 + references/index.md 4 行 |

## 第八十一轮：英文 README + 自更新文档。2026-12-09

| 产物 | 内容 |
|---|---|
| README.en.md | 全量英文 README（与中文版同结构）：能力表/目录/references 清单/安装/快速使用/贡献/维护；两版顶部语言互链 |
| references/self-update.md（第 45 份） | 自更新操作手册：「更新技能/自更新」触发词的落地页——三宿主目录优先级 + 三种安装形态更新命令（git pull / npx skills update / DSH 重装）+ 验证与版本汇报 + 失败处置 + 边界 |
| 触发词补洞 | SKILL.md 自更新节改指 references/self-update.md；触发词补「自更新」；README 计数 45 份 |
| 顺手修正 | README 速查行 #1–300 → #1–373（与 quickref 实际覆盖一致） |
| 文档骨架显式化 | templates/reference-skeleton.md（可复制起步的标准骨架：四段头 → 0 一页速查 → 事实/配方 → 纪律对照 → 坑索引 → 配方入口）+ CONTRIBUTING「文档标准骨架」节（四种状态口径表 + 收口顺序六步） |
