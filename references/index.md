# easyesp 资源全量索引

> 由 SKILL.md 资源表迁出（v1.4.0 渐进披露）：SKILL.md 的工程原型表做粗路由，本表做细索引。
> 行内仍是「何时读」信号；细节在各文档内，按需打开。

| 文件 | 何时读 |
|---|---|
| `references/esp-idf-basics.md` | **IDF 轨每次生成前**：工程解剖/构建闭环/错误处理范式/组件模型/分区表/menuconfig |
| `references/chip-boundary-new-chips.md` | **目标不是老三件时先读**：36 项外设能力 × 13 芯片矩阵 / 逐芯片 strapping / 三个框架的版本下限 / 选型规则（v6.1.1 源码级，未上板实测） |
| `references/chip-family-notes.md` | **确认芯片先读**：三芯片内核与外设对照/工具链前缀/模组命名 |
| `references/gpio-pinout-guide.md` | **分配任何引脚先读**：禁区总表/默认脚表/ADC 映射/安全引脚推荐 |
| `references/isr-and-concurrency-rules.md` | 写中断/共享数据时：上下文分类/IRAM_ATTR/临界区/ISR 模板 |
| `references/freertos-on-esp32.md` | 用任务/队列/定时器时：与 STM32 差异/栈字节/TWDT/esp_timer/内存 |
| `references/peripheral-recipes.md` | 外设配方：GPIO/UART/I2C/SPI/LEDC/ADC/NVS/gptimer/WS2812 |
| `references/multibutton-input-fsm.md` | 按键输入状态机（MultiButton v1.1.1 模式）：单击/双击/长按/连击事件分类、5 状态机精读、IDF/Arduino 集成配方、vendor 决策 |
| `references/wifi-networking.md` | 联网场景：STA 序列/事件状态机/ESP-NOW/MQTT/HTTP/OTA |
| `references/arduino-track.md` | **Arduino 轨每次生成前**：轨道选择/loopTask/2.x→3.x 迁移/映射表 |
| `references/ble-hid-arduino.md` | BLE HID 键盘/外设（Arduino 轨）：初始化铁律序列/报告描述符/断连重广播/2.x→3.x 迁移 |
| `references/realtime-control.md` | 高频控制环（飞控/平衡/节拍器）：节拍源/超级循环/IMU 校准/互补滤波/PID/混控/安全状态机 |
| `references/idf-migration-v6.md` | **目标是 ESP-IDF 6.x、或要把 5.3.1 工程升上去时先读**：逐域「旧 → 新」改法 / 默认值变化 / 迁移顺序 / 补丁线行为变化（5.4–6.1.1）；坑 #424–465 |
| `references/iot-gateway-patterns.md` | MQTT 生产化网关：多环境配置/连接编排/发布防御/millis 回绕/命令分发/掉电回放 |
| `references/voice-assistant-xiaozhi.md` | 语音 AI 助手（xiaozhi 转写）：安装构建/设备状态机/WebSocket+MQTT/UDP 协议/AFE 音频管线/板级工厂/防变砖 OTA |
| `references/sensor-max30102.md` | MAX30102 心率血氧：接线/寄存器初始化序列/FIFO 格式/AMPD 心率/R 比值 SpO2/量纲陷阱 |
| `references/motor-control-foc.md` | 电机控制与 CAN：TWAI 最小闭环/电压环协议/LQR 实时 K/VMC 雅可比/BLE 遥控载具/分级失控保护 |
| `references/production-readiness.md` | 量产工程纪律：内存泄漏与碎片/栈水位/弱网限流/OTA 量产铁律/低功耗分层/量产前检查清单 |
| `references/mindplus-robot-ext.md` | Mind+ 教育机器人扩展：扩展库结构/MCPWM 电机 H 桥/PCNT 编码器/FPV 遥控协议/I2C 计分器/PID |
| `references/micropython-env-controller.md` | MicroPython 商用工程范式（env-controller 转写）：asyncio 服务化/Modbus 主从站/RS485/MQTT+Home Assistant/涂鸦 TuyaLink/规则引擎/W5500/防变砖 OTA |
| `references/modbus-rtu-485.md` | RS-485 与 Modbus RTU 主机从零实现（tiny485-mbrtu 转写）：协议事实速查/CRC16/ESP-IDF 与 Arduino 双轨移植（硬件 RS485 模式 vs 手动 DE） |
| `references/ble-weapp-morse-trainer.md` | BLE+微信小程序外设（cw_esp32_ble_weapp 转写）：小程序蓝牙 API 链/GATT 单特征命令管道/断连重广播修复/touchRead 触摸键/CW 时序与容错窗/EEPROM 定长记录对照/core 3.x 迁移 |
| `references/pov-fan-display.md` | POV 裸眼 3D 风扇屏（3-d-bare-eye-fan-screen 转写）：极坐标映射数据模型/步进开环同步与软起动/WS2812 四臂 RMT/tjpgd 流式解码/视频离线预解/第三方 MQTT 云遥控/IDF 4.4→5.3 迁移线 |
| `references/esp32cam-stm32-bridge.md` | ESP32-CAM 双机协处理（stm32-car-project 转写）：AI-Thinker 引脚预算/摄像头初始化范式/伪 MJPEG 轮询流/跨 MCU UART 协议/死代码与协议漂移实证 |
| `references/wifi-nat-relay.md` | Wi-Fi NAT 中继路由（esp32s3-wifi-relay 转写）：APSTA+NAT 两调用数据面/sdkconfig 最小集/信道跟随/无限重连语义/README↔代码偏差实证 |
| `references/watering-iot-mqtt.md` | IoT 浇水控制器（esp32-watering 转写）：土壤湿度实测标定表/L9110S 真值表/无 NTP 校时四步/设备端 MQTT 契约与语义漂移 |
| `references/idf-camera-mjpeg.md` | IDF 轨摄像头图传（esp-idf-camera 转写）：esp32-camera 组件与 Kconfig/camera_config_t 字段表/esp-wifi-connect 配网/MJPEG 三段式 chunk 与自适应质量/启停生命周期 |
| `references/lvgl-knob-haptics.md` | 力反馈旋钮与 LVGL 圆屏（super_knob 转写）：SimpleFOC 触感算法（卡位/死区/出界/怠速/速度守护）/5 档预设/任务并发纪律/GC9A01 端口/环形菜单 |
| `references/retrogo-s3-handheld.md` | 多 App 模拟器掌机（retro-go ESP32-S3 转写）：OTA 分区多 App 切换/SPI 脏行显示管线（DMA 池+checksum+缩放滤波）/I2S 外部 DAC 与差分单声道/SDMMC 1-bit GPIO 矩阵/ST7789V 三层初始化/BBPLL 裸寄存器超频 |
| `references/production-flash-pack.md` | 量产烧录分发包（ESP32-C3 无线音频收发器实例转写）：合并镜像布局/量产最小分区表/Flash Download Tool 3.9.3 量产事实/C3 GPIO11 VDD_SPI_AS_GPIO eFuse 解锁/烧录日志审计/产线 SOP 模板 |
| `references/display-recipes.md` | SPI 屏驱动配方（库内五工程屏事实聚合）：ILI9341/ST7789/ST7735/GC9A01 对照表/通用初始化完整代码/三层初始化方法论/脏行高帧率管线/颜色与字节序排障树/LVGL 对接/esp_lcd 组件选型 |
| `references/i2s-audio-recipes.md` | I2S 音频配方（库内四工程音频事实聚合）：硬件形态对照（内部 DAC/外部 DAC/编解码芯片/PDM）/新旧驱动全对照表+新驱动完整代码/DMA 水位毫秒预算法/录音配方/语音 AI 管线摘要/WAV 三坑 |
| `references/ethernet-rmii.md` | 以太网双路线（pocket-dial 转写）：RMII 完整初始化（PHY 先上电/GPIO0 时钟 strapping）+ W5500 双板实测（GPSPI 分频实证）+ 事件流 instance 纪律 + L2 入口钩子四铁律 + 熵源互斥 |
| `references/writerbot-motion-platform.md` | 写字机/闭环运动平台（3-DIM-Motion-Platform-ESP32）：L298N+MT6701+PID 闭环替代步进（取舍表）/丝杆导程换算/多圈 unwrap/16 字节二进制命令批/NimBLE GATT 三服务表/舵机抬笔/IDF 5.3 迁移对照 |
| `references/power-and-sleep.md` | 低功耗场景：深睡范式/唤醒源/RTC_DATA_ATTR/收尾清单 |
| `references/sms-pager-lte.md` | LTE 短信寻呼机（EDA-Pager）：AT 命令集与 URC 处理/SMS PDU 收发完整实现/长短信 UDH 重组（5×10 槽 LRU）/验证码提取大字显示/双通道转发（HTTP 占位符/查询参数转 JSON+短信转发）/AP+STA 配置页安全坑 |
| `references/bemfa-usb-switch.md` | 巴法云智能开关（esp_usb_hub）：巴法云 MQTT 接入三件套/SmartConfig 配网闭环/单键多路选择状态机/NVS 掉电记忆/MQTT 下行前缀误匹配实锤 |
| `references/usb-otg-tinyusb.md` | USB-OTG/TinyUSB 双栈（espressif/esp-usb 精读）：esp_tinyusb v3 安装全字段 + descriptor 体系（IAD 复合/PID bitmap/默认覆盖范围/32 字截断）+ CDC/MSC 配方 + PM 与远程唤醒 + 主机 class 驱动速查 + Type-C + v2→v3 迁移清单 |
| `references/espnow-mesh-fdrs.md` | ESP-NOW Mesh 组网（FDRS v2.0.1 精读）：架构与事件→动作宏路由 + 双轨寻址（自造 MAC/16 位 LoRa）+ DataReading 帧格式 + 节点/网关全 API + LoRa 发送管线（环缓冲/同址聚合/包间抖动/ACK 重试）+ 授时链（优先级仲裁/单向延迟校正/有效窗）+ MQTT/以太网/OLED + 移植借鉴 9 条 + 22 坑 |
| `references/secure-boot-flash-encryption.md` | 量产安全四件套（esp-idf examples/security + esp_secure_cert_mgr 官方精读）：攻击者模型 + Secure Boot V2（密钥层级/多密钥 revoke/固件自烧）+ Flash 加密（eFuse 表/产线命令族/XTS 对称限制）+ NVS 加密两路线（HMAC 离线/读时派生）+ Key Manager RSA-DS PSA 范式 + JTAG 三层禁用与 RMA + 产线全流程（QEMU 演练/首启自检表）+ 出厂预配证书（TLV 读写 API/错误码表）+ 20 坑 |
| `references/idf-ble-nimble.md` | **IDF 轨 BLE/NimBLE/GATT 自定义服务**：芯片矩阵/集成生命周期/表驱动服务/count-start 资源模型/notify 正确姿势/EXT_ADV/MTU/安全绑定/NVS 持久化/14 坑 |
| `references/ulp-riscv-coprocessor.md` | **ULP 协处理器/深睡采样/触摸唤醒/C6 LP core**：芯片差异矩阵/开发模型/唤醒源矩阵/ULP 侧 API/主核 API/构建 Kconfig/C6 迁移/13 坑 |
| `references/classic-bt-a2dp.md` | **经典蓝牙/蓝牙音箱/A2DP Sink**（仅 ESP32）：能力矩阵/初始化顺序/事件与数据流/data_cb→ringbuf→I2S 解耦/采样率重配/发现配对/9 坑 |
| `references/idf-camera-driver.md` | **IDF 轨 esp32-camera 驱动内部/帧池 DMA/PSRAM 矩阵**：分层/初始化序/config 全字段/帧缓存与丢帧/JPEG 双语义/探测链 PID/16 坑 |
| `references/symptom-quickref.md` | 故障排查：Guru Meditation 解码/addr2line/WDT 报文/复位原因 + 症状→编号全量映射（§8 基础类 1–35 / §9 实战工程类 36–223 / §9.18 SPI 屏类 224–226 / §9.19 写字机类 227–238 / §9.20 LTE 短信寻呼机类 239–250 / §9.21 消费云控类 251–256 / §9.22 以太网类 257–266 / §9.23 USB-OTG/TinyUSB 类 267–278 / §9.24 ESP-NOW Mesh 组网类 279–300 / §9.25 量产安全类 301–320 / §9.26 ADC/传感器文档校准类 321 / §9.27 IDF 轨 NimBLE/GATT 类 322–335 / §9.28 ULP 协处理器类 336–348 / §9.29 经典蓝牙 A2DP 类 349–357 / §9.30 esp32-camera 驱动类 358–373、Matter/Thread 类 374–387、Core Dump 取证类 388–397、边缘 AI/ESP-DL 类 398–407、ESP_PM/Light Sleep 类 408–415、esp_console REPL 类 416–423、ESP-IDF 6.x 迁移类 424–465） |
| `references/self-update.md` | 自更新操作手册：宿主目录（codex/claude/dsh）定位、三种安装形态更新命令（git pull / npx skills update / DSH 重装）、验证与版本汇报、失败处置 |
| `references/known-pitfalls.md` | 纪律模式坑位申报：465 条 症状/根因/修法（含实战项目类 36–53、传感器类 54–61、语音 AI 类 62–71、电机控制类 72–81、量产手册类 82–93、教育机器人类 94–101、MicroPython 商用类 102–115、Modbus 主机类 116–124、BLE 小程序外设类 125–138、POV 风扇屏类 139–153、ESP32-CAM 双机类 154–165、Wi-Fi NAT 中继类 166–173、IoT 浇水类 174–187、摄像头 IDF 轨类 188–193、力反馈旋钮类 194–203、掌机/多 App 模拟器类 204–215、量产烧录/分发类 216–223、SPI 屏驱动类 224–226、写字机/闭环运动控制类 227–238、LTE 短信寻呼机类 239–250、消费云控/巴法云类 251–256、以太网类 257–266、USB-OTG/TinyUSB 类 267–278、ESP-NOW Mesh 组网（FDRS）类 279–300、量产安全类 301–320、ADC/传感器文档校准类 321、NimBLE/GATT 类 322–335、ULP 协处理器类 336–348、经典蓝牙 A2DP 类 349–357、esp32-camera 驱动类 358–373、Matter/Thread 类 374–387、Core Dump 取证类 388–397、边缘 AI/ESP-DL 类 398–407、ESP_PM/Light Sleep 类 408–415、esp_console REPL 类 416–423、ESP-IDF 6.x 迁移类 424–465） |
| `references/matter-thread.md` | 何时读：Matter/Thread、智能家居生态接入、ESP32-C6；esp-matter 节点/端点/属性/BR 组网精读 |
| `references/core-dump-forensics.md` | 何时读：crash 后回捞、core dump、espcoredump、量产故障取证；flash 转存与解析精读 |
| `references/edge-ai-espdl.md` | 何时读：边缘 AI、ESP-DL、模型量化部署、TFLite-Micro；`.espdl` 部署与内存预算精读 |
| `references/pm-light-sleep.md` | 何时读：常联机低功耗、PM、动态调频、auto light sleep；ESP_PM 电源锁层级精读 |
| `references/console-repl.md` | 何时读：调试命令行、esp_console、linenoise；三传输与命令注册精读 |
| `templates/main_idf.c` | IDF 裸机骨架（app_main+NVS+日志+非阻塞主循环） |
| `templates/sdkconfig.defaults` | sdkconfig 基线（日志级别/采样率/看门狗等约定项） |
| `templates/main_arduino.ino` | Arduino 副轨骨架（setup/loop+FreeRTOS 任务示例） |
| `scripts/validate_esp_generated.py` | 静态纪律检查（VIOLATION 清零才交付；含 EASYESP MANIFEST V1 引脚声明核对、legacy 驱动 API 警告、RS-485 DE 时序；厂商目录自动跳过；MicroPython 轨无静态检查，人工按 references/micropython-env-controller.md §2 纪律核对） |
| `scripts/detect_esp_project.py` | **改造既有工程先跑**：target/Flash/分区表/OTA/组件依赖/IDF·Arduino·MicroPython 轨/编码/冲突 + validator 命令；输出信封与 embed 的 detect_mcu_project.py 共用 |
| `scripts/check_eval_answer.py` | 评测答复机械信号检查（与 embed 同构）：`answer_signals` 子串/竖线备选、`review_signals` 人工复核、`--self-test` |
| `examples/blink_uart_demo/` | 完整可编译 IDF 试例：点灯+日志（未上板） |
| `tests/bad_sample*.c*` | 故意违规样本（含 BLE 反例/正例 .cpp），自测检查脚本用 |
