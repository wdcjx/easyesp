# easyesp — ESP32 嵌入式开发辅助技能

[English](README.en.md) | 中文

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/wdcjx/easyesp)](https://github.com/wdcjx/easyesp/releases/latest)
![ESP32](https://img.shields.io/badge/ESP32-S3%20%7C%20C3-blue)
![Tracks](https://img.shields.io/badge/ESP--IDF%20%C3%97%20Arduino-2%20tracks-informational)
[![CI](https://github.com/wdcjx/easyesp/actions/workflows/ci.yml/badge.svg)](https://github.com/wdcjx/easyesp/actions/workflows/ci.yml)
[![clones](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fwdcjx%2Feasyesp%2Fmain%2Fdocs%2Ftraffic.json&query=%24.clones.total&label=total%20clones&color=brightgreen)](https://github.com/wdcjx/easyesp/blob/main/docs/traffic_summary.md)
[![unique cloners](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fwdcjx%2Feasyesp%2Fmain%2Fdocs%2Ftraffic.json&query=%24.clones.uniques&label=unique%20cloners&color=blue)](https://github.com/wdcjx/easyesp/blob/main/docs/traffic_summary.md)

面向 AI agent 的 ESP32 固件开发知识技能：**双轨框架**（ESP-IDF 5.3.x 主轨 + Arduino arduino-esp32 3.x 副轨）、**三芯片覆盖**（经典 ESP32 / ESP32-S3 / ESP32-C3），带工程纪律检查器与沉淀机制；另有 **ESP-IDF 6.x 迁移对照**（v6.1.1 源码）与**新芯片能力边界矩阵**（C2/C5/C6/C61/H2/H21/P4，36 项 × 13 芯片）。
对标同作者的 STM32 技能（[embed](https://github.com/wdcjx/Embedded-programming)），把"能生成代码"升级为"能按老手纪律生成代码并静态自检"。版本化发布：[CHANGELOG](CHANGELOG.md) · [Releases](https://github.com/wdcjx/easyesp/releases)；已安装的技能可让 agent 一句「更新 easyesp 技能」完成升级（见[安装](#安装)节）。

> 状态：文档对齐沉淀（未上板实测；API 对齐 ESP-IDF 5.3.x / arduino-esp32 3.x 官方文档；含《ESP32 软件开发避坑手册（量产级）》文档沉淀）**＋** 实战工程沉淀（BLE HID / 实时控制 / IoT 网关 / 语音 AI 助手（xiaozhi） / MAX30102 心率血氧 / 电机控制与 CAN（FOC 轮腿） / Mind+ 教育机器人（瑞龙 ESP32-E） / MicroPython 商用环境控制器（env-controller） / RS-485 Modbus RTU 主机（tiny485-mbrtu） / BLE+微信小程序外设（cw_esp32_ble_weapp） / POV 裸眼 3D 风扇屏（3-d-bare-eye-fan-screen） / ESP32-CAM 双机智能小车（stm32-car-project） / Wi-Fi NAT 中继路由（esp32s3-wifi-relay） / IoT 浇水控制器（esp32-watering） / ESP-IDF 摄像头图传（esp-idf-camera） / 力反馈旋钮（super_knob） / 多 App 模拟器掌机（retro-go on ESP32-S3） / 量产烧录分发包（ESP32-C3 无线音频收发器） / 写字机器人闭环运动平台（3-DIM-Motion-Platform-ESP32）/ LTE 短信寻呼机（EDA-Pager）/ 巴法云智能开关（esp_usb_hub）二十一份实战文档 + I2S 音频配方聚合档 + 以太网 RMII 转写（pocket-dial）+ USB-OTG/TinyUSB 官方仓库精读（espressif/esp-usb）+ ESP-NOW Mesh 组网精读（timmbogner/Farm-Data-Relay-System）+ 量产安全四件套精读（esp-idf examples/security + esp_secure_cert_mgr）+ Matter/Thread 精读（esp-matter 官方仓库）+ Core Dump 取证精读（IDF v5.3.1 espcoredump 组件源码）+ ESP-DL 边缘 AI 精读（espressif/esp-dl）+ ESP_PM/Light Sleep 精读（esp_pm 组件 + 官方例程）+ esp_console REPL 精读（console 组件 + 官方例程），、ESP-IDF 6.x 迁移对照 + 新芯片能力边界（v6.1.1 源码树与各版本 release notes 精读），共 52 份）与坑清单 #36–81、#94–223、#227–256、#322–465，源自已上板运行的源工程（#322–465 为官方源码精读与迁移指南转写），转写未二次复测；另 SPI 屏驱动配方为库内五工程屏事实聚合（坑 #224–226），以太网 #257–266、USB-OTG/TinyUSB #267–278、ESP-NOW Mesh 组网（FDRS）#279–300 与量产安全 #301–320 与 ADC/传感器文档校准 #321 为源码精读类（未上板复测）。
> 每次生成都应声明"未经编译与上板验证"，并给出验证路径（idf.py build → flash → monitor）。

## 能力列表

**代码生成**

| 能力 | 说明 |
|---|---|
| 完整工程生成 | 按需求（芯片 / 模组 / 外设 / 框架）产出 main + CMakeLists + sdkconfig.defaults + 分区表的完整可编译工程 |
| 双轨框架 | ESP-IDF 5.3.x 主轨（idf.py 闭环 / 组件模型 / menuconfig / 分区表）；Arduino 副轨（库管理与 2.x→3.x 迁移） |
| 三芯片适配 | 经典 ESP32 / ESP32-S3 / ESP32-C3 内核外设差异 + 引脚禁区核对（strapping / input-only / flash 占用 / ADC 通道） |
| 家族边界 | C6/C5/H2/H21/H4/C61/S31/P4：按 v6.1.1 源码逐项给出 36 项外设能力 × 13 芯片矩阵、逐芯片 strapping 表与各框架版本下限；未沉淀的功能如实标注，不假装支持、不臆造差异 |
| IDF 6.x 迁移对照 | `idf-migration-v6.md`：构建 / 系统 / 外设 / 存储 / 配网 / 安全 / 网络 / 无线逐域「旧 → 新」、默认值变化表、迁移顺序、补丁线行为变化（5.4–6.1.1）；坑 #424–465 |

**领域配方**（references 按场景路由）

| 领域 | 覆盖 |
|---|---|
| 外设 | GPIO / UART / I2C（新驱动）/ SPI / LEDC（PWM、舵机）/ ADC（校准）/ gptimer / NVS / WS2812 |
| 网络与云 | STA / AP 事件状态机 / ESP-NOW / MQTT / HTTP / OTA（双分区回滚防变砖） |
| BLE | HID 键盘与媒体键：初始化序列、报告描述符、断连重广播、经典 BLE 与 NimBLE 双库路径 |
| 实时控制 | 节拍源 / IMU 校准 / 互补滤波姿态 / PID / 四旋翼混控 / 解锁与失控安全状态机 |
| IoT 网关 | PubSubClient 生产化 / 多环境配置 / 命令信封分发 / 掉电回放 |
| 语音 AI | xiaozhi 范式：板级抽象工厂 / 设备状态机 / WebSocket 实时音频协议 / 防变砖 OTA |
| 传感器 | MAX30102 心率血氧：寄存器初始化序列 / FIFO 读取 / AMPD 找峰 / R 比值 SpO2 |
| 电机控制 | TWAI（CAN）最小闭环 / 电压环协议 / LQR 增益 / VMC 轮腿 / BLE 遥控载具 |
| 教育机器人 | Mind+ 图形化编程扩展库 / MCPWM 直流电机 H 桥 / PCNT 正交编码器 / FPV 遥控器 UART 协议 / I2C 计分器 |
| MicroPython | asyncio 服务化商用固件范式 / Modbus 主站+从站 / RS485 / MQTT+Home Assistant / 涂鸦 TuyaLink 直连 / 规则引擎与告警 / W5500 双网 / 防变砖 OTA |
| RS-485 / Modbus 主机 | 从零实现 RTU 主机：帧构造 / CRC16 / 异常码 / T3.5 时序 / LUN 多总线 / ESP32 双轨移植（UART 硬件 RS485 模式 vs 手动 DE） |
| BLE + 微信小程序外设 | GATT 单特征命令管道 / 小程序蓝牙 API 链 / touchRead 触摸键 / CW 时序与容错窗判分 / 断连重广播修复 / core 3.x 迁移 |
| POV 裸眼 3D 风扇屏 | 极坐标映射数据模型 / WS2812 四臂 RMT 驱动 / 步进开环同步与软起动斜坡 / tjpgd 流式解码 / 视频离线预解 / 第三方 MQTT 云遥控 |
| ESP32-CAM 双机协处理 | AI-Thinker 引脚预算 / esp_camera 初始化范式 / 伪 MJPEG 网页视频流 / 跨 MCU UART 协议 / SoftAP 现场控制台 / 死代码与协议漂移实证 |
| Wi-Fi NAT 中继路由 | APSTA 双角色 / esp_netif_napt_enable 数据面 / sdkconfig 最小集 / 信道跟随约束 / 无限重连语义 / README↔代码偏差实证 |
| IoT 浇水控制 | 土壤湿度实测标定（电阻式/电容式 ADC 表）/ L9110S 真值表 / 无 NTP 校时四步 / 设备端 MQTT cmd-ack 契约与 LWT 缺口 |
| IDF 轨摄像头图传 | esp32-camera 组件与 Kconfig / camera_config_t 全字段 / esp-wifi-connect 网页配网 / 真 MJPEG 三段式 chunk + 自适应 JPEG 质量 |
| 力反馈旋钮与圆屏 | SimpleFOC 触感算法（卡位/死区/出界/怠速修正/速度守护）/ 5 档触感预设 / LVGL GC9A01 圆屏 + 编码器环形菜单 / BLE 媒体键 |
| 多 App 模拟器掌机 | OTA 分区多应用切换（launcher+模拟器互跳）/ SPI 屏脏行显示管线（DMA 池+checksum+缩放滤波）/ I2S 外部 DAC / I2C 扩展手柄 / SDMMC 1-bit / ST7789V 三层初始化 |
| 量产烧录分发 | 合并全镜像布局与最小分区表 / Flash Download Tool 批烧与日志审计 / C3 GPIO11 VDD_SPI eFuse 解锁 / 产线 SOP 模板 |
| SPI 屏驱动 | ILI9341/ST7789/ST7735/GC9A01 四款对照与初始化骨架 / 小尺寸窗口偏移 / 颜色与字节序排障树 / 脏行高帧率管线 / LVGL 对接 / esp_lcd 组件选型 |
| 写字机器人/闭环运动控制 | L298N+MT6701 磁编码 PID 闭环替代步进 / 丝杆导程 mm↔角度换算 / 多圈 unwrap / 16 字节二进制命令批（GATT）/ 舵机抬笔机构 / 静摩擦 PWM 补偿 |
| LTE 短信收发/寻呼机 | AT 命令集与 URC 事件分离 / SMS PDU 收发完整实现（UCS2/7bit/半字节交换）/ 长短信 UDH 重组（双 IEI 格式+LRU）/ 验证码提取大字显示 / 双通道转发（HTTP 占位符/查询参数转 JSON+短信转发）/ AP+STA 配置页 |
| 巴法云云控/智能开关 | 巴法云 MQTT 接入三件套 / SmartConfig ESPTOUCH 配网闭环 / 单键多路选择状态机 / NVS 掉电记忆 / 云控电源通断（USB 口/继电器） |
| 智能家居 Matter/Thread | esp-matter 官方仓库精读：节点/端点/属性创建流程 / C6 Thread 配网 / BR（S3+H2）组网 / 内存与 flash 预算 |
| 边缘 AI 部署 | ESP-DL `.espdl` 量化模型部署：模型分区/rodata 加载 / 量程与算子约束 / 内部 RAM+PSRAM 预算 / TFLite-Micro 选型 |
| 常联机低功耗 | ESP_PM 动态调频 + auto light sleep：电源锁层级 / 外设约束 / Matter 兼容档（与深睡互补） |
| 调试 REPL | esp_console + linenoise：三传输 / 命令注册 / argtable3 / 历史持久化与生产裁剪 |
| 低功耗 | 深睡三档 / 唤醒源 / RTC 内存 / gpio_hold |

**质量与排障**

| 能力 | 说明 |
|---|---|
| 静态纪律检查 | `validate_esp_generated.py` 16 类规则：IRAM_ATTR / FromISR / 临界区方向 / 栈字节 / NVS-before-WiFi / BLE API 入 ISR / 任务回调阻塞 / Arduino loop / MANIFEST 引脚声明核对 / legacy 驱动 API（坑 #101）/ RS-485 DE 时序（坑 #120） |
| 文档符号核对 | `verify_symbols.py`：52 份领域文档与 SKILL.md 引用的 API 名、Kconfig 名、头文件路径，逐个对照固定提交号的 ESP-IDF v5.3.1 源码树（含 NimBLE / esp-mqtt 子模块和文档引用的托管组件仓库），6.x 迁移对照里的新名字另对 v6.1.1 补核树核对；有未验证名或失效豁免即失败，豁免必须逐条写理由 |
| 真实编译 CI | `build.yml`：`espressif/idf:v5.3.1` 容器对示例做 idf.py build（esp32/S3/C3 三目标）+ arduino-cli 1.5.1（core 3.3.12 锁版本）三块板编译；月度 cron 检测上游漂移；`idf-v6` job 在 `espressif/idf:v6.1.1` 容器编译同一示例（esp32/S3/C3/C6） |
| 供应链钉版 | 三个 workflow 的 actions 全部钉 commit SHA（arduino/setup-arduino-cli 的 `@v2` 实为浮动分支，已钉 v2.1.0 提交）；`.gitattributes` 统一行尾；版本见 `CHANGELOG.md` |
| 引脚声明清单 | 工程主文件头部 `/* === EASYESP MANIFEST V1 === */` 声明块（target/pins），检查器核对声明与代码一致：芯片引脚存在性 / 一脚一功能 / 实际用脚全入表 |
| 465 条坑清单 | 症状→根因→修法 三列表格：供电 / strapping / 并发 / 网络 / 实战项目 / 传感器 / 语音 AI / 电机控制 / 量产手册 / 教育机器人 / MicroPython 商用工程 / Modbus 主机 / BLE 小程序外设 / POV 风扇屏 / ESP32-CAM 双机小车 / Wi-Fi NAT 中继 / IoT 浇水 / 摄像头 IDF 轨 / 力反馈旋钮 / 多 App 模拟器掌机 / 量产烧录分发 / SPI 屏驱动 / 写字机闭环运动控制 / LTE 短信寻呼机 / 消费云控巴法云 / 以太网 / USB-OTG TinyUSB / ESP-NOW Mesh 组网 FDRS / 量产安全 / Matter Thread / core dump 取证 / 边缘 AI ESP-DL / ESP_PM Light Sleep / esp_console REPL / ESP-IDF 6.x 迁移 |
| 症状速查 | Guru Meditation 转储 / 看门狗 / 复位原因 / WiFi 断连码 → 三步定位法 |
| 量产就绪 | 内存泄漏与碎片 / 栈水位 / 弱网限流 / OTA 量产铁律 / 量产前 12 项检查清单 |
| 验证梯度与完成契约 | 文档对齐→静态检查→编译→烧录→启动→功能实测→现场验证七档；交付分项报告改动 / 已跑检查 / 设备动作 / 实测现象 / 假设；烧录 / eFuse 前确认目标并取得授权 |

## 目录结构

| 路径 | 内容 |
|---|---|
| `SKILL.md` | 技能主文件：模式路由、六步工作流、11 条硬约束、自检清单、工程原型表（agent 的入口） |
| `package.json` + `cordis.patch.yml` + `lib/index.js` | DSH 插件包：`dsh.bundle.patch` 注册 skill provider，直接读取根 `SKILL.md`，资源基址为包根（零 npm 依赖、无构建步骤） |
| `references/` | 52 份知识文档（逐份清单见下方） |
| `templates/` | `main_idf.c`（IDF 骨架，含 EASYESP MANIFEST V1 引脚声明块）、`main_arduino.ino`（Arduino 骨架）、`sdkconfig.defaults`（配置基线）、`reference-skeleton.md`（references/ 新文档标准骨架，直接复制起步） |
| `scripts/validate_esp_generated.py` | 纪律检查器：IRAM_ATTR/FromISR/临界区方向/栈字节/NVS-before-WiFi/BLE API 入 ISR/BLE 回调阻塞/Arduino loop/MANIFEST 引脚声明核对等规则，`VIOLATION` 清零才交付；纯 Python 标准库，无第三方依赖 |
| `scripts/detect_esp_project.py` | 工程探测器（只读）：target/Flash/分区表/OTA/组件依赖/IDF·Arduino·MicroPython 轨/编码/冲突 + validator 命令；输出信封与 embed 的 detect_mcu_project.py 共用 |
| `scripts/check_eval_answer.py` | 评测答复机械信号检查（与 embed 逐字节同构）：`answer_signals` 子串/竖线备选、`review_signals` 人工复核、`--self-test` |
| `scripts/verify_symbols.py` | 文档符号核对：references/*.md 与 SKILL.md 的 API 名 / Kconfig 名 / 头文件路径对照 ESP-IDF v5.3.1 源码树（6.x 新名字另对 v6.1.1 补核）；作用域与豁免表在 `scripts/verify_symbols.toml`；exit 0 全通过、1 有未验证名、2 环境问题 |
| `scripts/fetch_verify_refs.py` | 按钉死的提交号取回核对要用的参考源码树（稀疏检出，约 132 MB）；`--run` 取完直接核对；连不上 GitHub 自动重试，连续 3 棵树都连不上就先停 |
| `scripts/ci_check.py` | CI 回归：validator 十二样本 + 跨文件 manifest 三目录基线 + 规则级单测 + evals.json 契约 + 检测器单测/冒烟 + 资源表/坑编号/文档计数 + 版本与技能契约断言 + 符号核对器 / 取回脚本单测 |
| `examples/blink_uart_demo/` | 完整可编译的最小 IDF 工程示例（点灯 + 日志；CI 三目标 idf.py build） |
| `examples/arduino_blink_uart/` | Arduino 轨最小 sketch（blink + 心跳；CI 用 arduino-cli 三块板编译） |
| `tests/bad_sample*.c*` | 故意违规的反例样本（含 BLE、MANIFEST、RS-485 DE 时序、esp_event 阻塞反例），用于检查器自测 |
| `tests/evals.json` | 技能行为契约（与 embed 同 schema）：10 正例 + 6 负例/边界 + 3 danger（擦除/eFuse/Secure Boot）；`check_eval_answer.py` 按用例判答复信号 |
| `tests/test_detect_esp_project.py` | 工程探测器单测：target/Flash/分区越界与重叠/target 冲突/Arduino/MicroPython/编码 |
| `tests/rule_snippets/` + `tests/run_rule_tests.py` | 规则级单测：每条规则一个最小片段，断言命中规则 ID 且无 R0（消息措辞与 RULE_TABLE 失配立即报警）；R16 走 `--idf-version` 6 口径，并带「默认 5.3 口径不报 R16」契约 |
| `tests/test_r16_against_tree.py` | R16 表自检：把检查器里「6.x 已删除 / 已弃用」的旧名逐条对照一份完整 ESP-IDF 源码树（`--idf <源码树>`）——删除项必须 0 命中，弃用项必须带 deprecated 属性或头文件级 `#warning`；CI 的 idf-v6 job 在示例 / 测试 / 检查器有改动时重跑 |
| `tests/manifest_ok/` `tests/project_conflict/` `tests/target_conflict/` | 跨文件聚合样本：多组件引脚冲突（M5）与 target 冲突（M6）的正反例 |
| `.github/` | CI 工作流（ci.yml 静态回归 + 文档符号核对、build.yml 真实编译）、流量记录（traffic-record.yml）、Issue 模板（bug 反馈 / 知识沉淀建议） |
| `ROADMAP.md` | 沉淀进度与下一批主题 |
| `CONTRIBUTING.md` | 贡献指南：文档规范、validator 纪律、沉淀流程 |

<details>
<summary><b>references/ 全部 52 份文档</b>（另有 index.md 全量索引；点开清单）</summary>

| 文档 | 内容 |
|---|---|
| `index.md` | 全量资源索引（52 份文档 + 模板/脚本/样例/测试的「何时读」细索引，v1.4.0 自 SKILL.md 迁出） |
| `esp-idf-basics.md` | IDF 工程闭环：目录/CMake 组件模型/idf.py 命令/menuconfig/分区表/日志 |
| `arduino-track.md` | Arduino 副轨：安装/库管理/与 IDF 的 API 映射/适用边界 |
| `chip-boundary-new-chips.md` | 新芯片能力边界（v6.1.1 源码）：36 项外设能力 × 13 芯片矩阵 / 逐芯片 strapping / 三个框架的版本下限 / 选型规则（源码级，未上板实测） |
| `chip-family-notes.md` | 三芯片差异：内核/外设/内存/USB/选型速查 |
| `gpio-pinout-guide.md` | 引脚分配：strapping 禁区/input-only/flash 占用/ADC 通道对照 |
| `isr-and-concurrency-rules.md` | 中断纪律：IRAM_ATTR/FromISR/临界区方向/volatile/队列 |
| `freertos-on-esp32.md` | FreeRTOS：任务/栈字节语义/优先级/核心绑定/看门狗 |
| `peripheral-recipes.md` | 外设配方：GPIO/UART/I2C/SPI/LEDC/ADC/NVS/gptimer/WS2812 |
| `multibutton-input-fsm.md` | 按键输入状态机（MultiButton v1.1.1）：单击/双击/长按/连击分类、状态机精读、双轨集成、vendor 决策 |
| `wifi-networking.md` | Wi-Fi 全栈：STA/AP/事件机/ESP-NOW/MQTT/HTTP/OTA 回滚 |
| `ble-hid-arduino.md` | BLE HID 键盘：初始化序列/报告描述符/断连重广播/2.x-3.x 迁移 |
| `realtime-control.md` | 实时控制：节拍源/超级循环/IMU 校准/互补滤波/PID/混控/安全状态机 |
| `idf-migration-v6.md` | ESP-IDF 6.x 迁移对照（v6.1.1 源码树内官方迁移指南转写）：构建 / 系统 / 外设 / 存储 / 配网 / 安全 / 网络 / 无线逐域改法 + 默认值变化 + 迁移顺序 + 补丁线行为变化（5.4–6.1.1）；除 CI 编译的示例外未在 6.x 工具链实测 |
| `iot-gateway-patterns.md` | IoT 网关：多环境配置/PubSubClient 生产化/命令分发/掉电回放 |
| `voice-assistant-xiaozhi.md` | 语音 AI 助手（xiaozhi 转写）：安装构建/设备状态机/WebSocket 协议/AFE 音频管线/板级工厂/防变砖 OTA |
| `sensor-max30102.md` | MAX30102 心率血氧：接线/寄存器初始化序列/FIFO/AMPD 心率/R 比值 SpO2 |
| `motor-control-foc.md` | 电机控制与 CAN：TWAI 闭环/电压环协议/LQR 实时 K/VMC 雅可比/BLE 遥控载具 |
| `mindplus-robot-ext.md` | Mind+ 教育机器人扩展：扩展库结构/MCPWM 电机 H 桥/PCNT 编码器/FPV 遥控 UART 协议/I2C 计分器 |
| `micropython-env-controller.md` | MicroPython 商用工程范式（env-controller 转写）：asyncio 服务化/Modbus 主从站/RS485/MQTT+HA/涂鸦 TuyaLink/规则引擎/W5500/防变砖 OTA |
| `modbus-rtu-485.md` | RS-485 与 Modbus RTU 主机从零实现（tiny485-mbrtu 转写）：协议事实速查/CRC16/ESP-IDF 与 Arduino 双轨移植 |
| `ble-weapp-morse-trainer.md` | BLE+微信小程序外设（cw_esp32_ble_weapp 转写）：小程序蓝牙 API 链/GATT 单特征命令管道/断连重广播修复/touchRead 触摸键/CW 时序与容错窗/core 3.x 迁移 |
| `pov-fan-display.md` | POV 裸眼 3D 风扇屏（3-d-bare-eye-fan-screen 转写）：极坐标映射数据模型/步进开环同步与软起动/WS2812 四臂 RMT/tjpgd 流式解码/视频离线预解/第三方 MQTT 云遥控/IDF 4.4→5.3 迁移线 |
| `esp32cam-stm32-bridge.md` | ESP32-CAM 双机协处理（stm32-car-project 转写）：AI-Thinker 引脚预算/摄像头初始化范式/伪 MJPEG 轮询流/跨 MCU UART 协议/死代码与协议漂移实证 |
| `wifi-nat-relay.md` | Wi-Fi NAT 中继路由（esp32s3-wifi-relay 转写）：APSTA+NAT 两调用数据面/sdkconfig 最小集/信道跟随/README↔代码偏差实证 |
| `watering-iot-mqtt.md` | IoT 浇水控制器（esp32-watering 转写）：土壤湿度实测标定表/L9110S 真值表/无 NTP 校时四步/设备端 MQTT 契约与语义漂移 |
| `idf-camera-mjpeg.md` | IDF 轨摄像头图传（esp-idf-camera 转写）：组件与 Kconfig 表/camera_config_t 字段/esp-wifi-connect 配网/MJPEG 自适应质量/启停生命周期 |
| `lvgl-knob-haptics.md` | 力反馈旋钮与 LVGL 圆屏（super_knob 转写）：SimpleFOC 触感算法/5 档预设/任务并发纪律/GC9A01 端口/环形菜单 |
| `retrogo-s3-handheld.md` | 多 App 模拟器掌机（retro-go ESP32-S3 转写）：OTA 分区多 App 切换/SPI 脏行显示管线/I2S 外部 DAC/SDMMC 1-bit/ST7789V 初始化/BBPLL 超频 |
| `production-flash-pack.md` | 量产烧录分发包（ESP32-C3 实例转写）：合并镜像布局/C3 GPIO11 VDD_SPI eFuse 解锁/FDT 批烧与日志审计/产线 SOP |
| `display-recipes.md` | SPI 屏驱动配方（五工程聚合）：四款屏对照表/初始化骨架/脏行高帧率管线/字节序排障树/LVGL/esp_lcd 选型 |
| `writerbot-motion-platform.md` | 写字机/闭环运动平台（3-DIM-Motion-Platform-ESP32 转写）：L298N+MT6701+PID 闭环替代步进/丝杆导程换算/多圈 unwrap/16 字节命令批/NimBLE GATT 三服务/舵机抬笔 |
| `sms-pager-lte.md` | LTE 短信寻呼机（EDA-Pager 转写）：AT 命令集与 URC 处理/SMS PDU 收发完整实现/长短信 UDH 重组/验证码提取大字显示/双通道转发/AT·PDU·Web 安全坑 12 条 |
| `bemfa-usb-switch.md` | 巴法云智能开关（esp_usb_hub 转写）：巴法云 MQTT 接入三件套/SmartConfig 配网闭环/单键多路选择/极简消费 IoT 范本 |
| `i2s-audio-recipes.md` | I2S 音频配方（库内四工程聚合）：硬件形态对照/新旧驱动全对照+完整代码/DMA 水位毫秒预算法/录音配方/语音管线摘要/WAV 三坑 |
| `ethernet-rmii.md` | 以太网双路线（pocket-dial 转写）：RMII 完整初始化+W5500 双板实测对照+GPSPI 分频实证+L2 帧钩子铁律+10 坑 |
| `usb-otg-tinyusb.md` | USB-OTG/TinyUSB 双栈（espressif/esp-usb 精读）：esp_tinyusb v3 安装全字段+descriptor 体系（IAD 复合/PID bitmap/默认覆盖范围）+CDC/MSC 配方+PM 与远程唤醒+主机 class 驱动速查+Type-C+v3 迁移清单+12 坑 |
| `espnow-mesh-fdrs.md` | ESP-NOW Mesh 组网（FDRS v2.0.1 精读）：事件→动作宏路由网关/LoRa+ESP-NOW 双传输/双轨寻址/DataReading 帧/授时链仲裁/MQTT 前端桥接/移植借鉴/22 坑 |
| `secure-boot-flash-encryption.md` | 量产安全四件套（esp-idf examples/security + esp_secure_cert_mgr 精读）：Secure Boot V2 签名链/Flash 加密产线命令/NVS 加密两路线/Key Manager RSA-DS/JTAG 三层禁用与 RMA/出厂预配证书 TLV/20 坑 |
| `production-readiness.md` | 量产工程纪律：内存泄漏与碎片/栈水位/弱网限流/OTA 铁律/低功耗分层/量产前检查清单 |
| `power-and-sleep.md` | 低功耗：深睡范式/唤醒源/RTC 内存/gpio_hold |
| `symptom-quickref.md` | 症状速查：Guru Meditation/WDT/复位原因/连接错误码 → 三步定位；症状→坑编号全量映射 #1–465 |
| `known-pitfalls.md` | 465 条坑清单：IDF 6.x 迁移/供电/strapping/并发/网络/实战项目/传感器/语音 AI/电机控制/量产手册/教育机器人/MicroPython 商用工程/Modbus 主机/BLE 小程序外设/POV 风扇屏/ESP32-CAM 双机小车/Wi-Fi NAT 中继/IoT 浇水/摄像头 IDF 轨/力反馈旋钮/多 App 模拟器掌机/量产烧录分发/SPI 屏驱动/写字机闭环运动控制/LTE 短信寻呼机/消费云控巴法云/以太网/USB-OTG TinyUSB/ESP-NOW Mesh 组网 FDRS/量产安全/Matter Thread/core dump 取证/边缘 AI ESP-DL/ESP_PM Light Sleep/esp_console REPL，症状→根因→修法 |
| `self-update.md` | 自更新操作手册：宿主目录定位/junction 解析/clone·skills CLI·DSH 三形态更新命令/验证与版本汇报/失败处置/边界 |
| `matter-thread.md` | Matter/Thread（esp-matter 精读）：节点/端点/属性创建流程 + C6 Thread 配网 + S3+H2 Bridge 板 + 内存/flash 预算 |
| `core-dump-forensics.md` | Core Dump 远程取证（espcoredump 精读）：crash 配置 + flash 转存 + 解析 + GDB 联调 + 量产回捞链路 |
| `edge-ai-espdl.md` | 边缘 AI 部署（ESP-DL 精读）：ESP-DL 模块 + `.espdl` 量化部署 + 内存预算 + TFLite-Micro 选型 |
| `pm-light-sleep.md` | ESP_PM + Light Sleep（esp_pm 精读）：电源锁层级 + 动态调频 + auto light sleep + 外设约束 + Matter 兼容档 |
| `console-repl.md` | esp_console/linenoise REPL（console 精读）：三传输 + 命令注册 + argtable3 + 历史持久化 + 生产裁剪 |

| `idf-ble-nimble.md` | IDF 轨 NimBLE/GATT：芯片矩阵/集成生命周期/表驱动服务/count-start 资源模型/EXT_ADV/安全绑定/13 条坑（esp-nimble 官方源码精读，未上板实测） |
| `ulp-riscv-coprocessor.md` | ULP-RISC-V（S2/S3）与 LP core（C6）：芯片差异/开发模型/唤醒源矩阵/ULP API/构建 Kconfig/13 条坑（官方源码精读，未上板实测） |
| `classic-bt-a2dp.md` | 经典蓝牙 A2DP Sink（仅 ESP32）：能力矩阵/初始化顺序/事件与数据流/data_cb→ringbuf→I2S/延迟上报/9 条坑（官方源码精读，未上板实测） |
| `idf-camera-driver.md` | esp32-camera 驱动内部：分层/帧缓存 DMA/相机配置矩阵/JPEG 双语义/探测链 PID 竞争/16 条坑（组件源码精读，未上板实测） |
</details>

## 安装

仓库地址：https://github.com/wdcjx/easyesp

**通用一键安装（Claude Code / Codex 等主流 Agent CLI）**：

```bash
npx skills add wdcjx/easyesp
```

该方式在同作者 embed 仓库已实测：自动识别技能名，完整带上 `references/`、`scripts/`（validator）、`templates/` 等子目录，并生成 `skills-lock.json` 便于团队复现。

**DeepSeek Harness (DSH)**：插件形式安装（推荐，自动注册 `easyesp` 技能）：

```bash
dsh plugin --profile web add github:wdcjx/easyesp
```

也可用侧边栏「技能库」→ 粘贴仓库链接 https://github.com/wdcjx/easyesp 安装（自动克隆 + 热加载），或把整个 `easyesp` 文件夹放到 `~/.dsh/skills/easyesp`。

**手动**：`git clone https://github.com/wdcjx/easyesp.git`，把克隆出的文件夹改名为 `easyesp` 放到 `~/.claude/skills/`（或 `~/.dsh/skills/`）。

> 注意：安装时目录名应与 SKILL.md 中的 `name: easyesp` 一致。

**本机开发者（Windows，从本地检出即时生效）**：junction 挂载，仓库改动零拷贝同步：

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.dsh\skills\easyesp" -Target "<仓库检出路径>"
```

装好后在任意会话中提到 ESP32 / ESP-IDF / Arduino / WiFi / 点灯 等关键词即可自动触发，或直接点名 `easyesp`。

**更新**：对 agent 说一句「更新 easyesp 技能」即可自动走对应方式——skills CLI 安装执行 `npx skills update`（原生子命令，读安装时生成的 `skills-lock.json` 定位来源并幂等覆盖）；clone 安装自动 `git pull origin main`（网络抖动自动重试）；DSH 技能库安装重新粘贴一次仓库 URL，插件安装用 `dsh plugin --profile web update`。更新后 agent 汇报版本变化（文档份数 / 坑条数 / 新增实战档）。

## 快速使用

- **生成代码**：描述需求（芯片模组、外设、框架），agent 走六步工作流产出完整工程代码。
- **纪律检查**：`python scripts/validate_esp_generated.py <文件...>` 或 `--dir <目录>`；退出码 0=通过、1=有 VIOLATION、2=用法错误。
- **故障排查**：贴 Guru Meditation / WDT / 复位日志，走 `references/symptom-quickref.md` 三步法。
- **检查器自测**：`python scripts/validate_esp_generated.py tests/bad_sample_isr.c tests/bad_sample_task.c tests/bad_sample_ble.cpp tests/manifest_bad_sample.c tests/bad_sample_rs485.c tests/bad_sample_esp_event.c`（应 FAIL），再对 `templates/main_idf.c tests/good_sample_ble.cpp tests/manifest_good_sample.c examples/blink_uart_demo/main/blink_uart_demo.c examples/arduino_blink_uart/arduino_blink_uart.ino`（应 PASS）；结构化输出用 `--format json`（规则 ID/行号/级别）。
- **改造既有工程**：`python scripts/detect_esp_project.py <目录> --json` 先读出 target / Flash / 分区表 / 组件依赖 / 冲突，再按报告交叉核对。
- **评测契约**：`python scripts/check_eval_answer.py --self-test`；实跑答复按 `evals/README.md` 的 `<eval_id>.md` 约定判信号。
- **规则级单测**：`python tests/run_rule_tests.py`（29 例规则 + 3 契约：每条规则一个最小片段，R16 走 `--idf-version` 6 口径）。
- **R16 表自检**：`python tests/test_r16_against_tree.py --idf <ESP-IDF 源码树>`（要完整检出；CI 的 idf-v6 job 用容器里的 `$IDF_PATH`，仅 esp32 目标跑一次）。
- **CI 全量回归**：`python scripts/ci_check.py`（validator 十二样本 + 跨文件三目录 + 规则单测 + 一致性检查，与 GitHub Actions ci.yml 相同；build.yml 另做真实编译）。
- **文档符号核对**（需联网；CI runner 上约 20 秒，网络差时本机可能要几十分钟）：`python scripts/fetch_verify_refs.py --run`——按钉死的提交号取回 ESP-IDF v5.3.1、v6.1.1 与托管组件源码树，核对文档后用 v6.1.1 树复核检查器的 R16 表；只取不核去掉 `--run`。

## 参与贡献

- 发现 API 写法有误、文档缺配方、新坑：欢迎开 [Issue](https://github.com/wdcjx/easyesp/issues)（模板二选一：bug 反馈 / 知识沉淀建议）或直接 PR，规范见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- 有实测工程（编译→烧录→上板）的结论，尤其欢迎回写：把"未上板实测"状态推进为实测修正。

## 维护

发现 API 写法有误、新配方、新坑、检查规则改进时：**征得用户同意后**更新对应文件并记入 [ROADMAP.md](ROADMAP.md)。首个实测工程（编译→烧录→上板）完成后，把实测修正写回文档、更新状态声明。

## 参考

- ESP-IDF 编程指南：<https://docs.espressif.com/projects/esp-idf/zh_CN/v5.3/esp32/>
- arduino-esp32（3.x）：<https://docs.espressif.com/projects/arduino-esp32/en/latest/>
- ESP32 技术参考手册与 datasheet（芯片差异与引脚事实来源）

## License

MIT，见 [LICENSE](LICENSE)。
