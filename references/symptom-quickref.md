# 症状速查（看到什么报文→先查什么）

> 何时读：拿到错误日志/异常复位现象，先用本文把报文翻译成排查方向，再跳 known-pitfalls.md 对应编号。
> 状态：知识沉淀（未上板实测；API/报文对齐 ESP-IDF 5.3.x / arduino-esp32 3.x 官方文档）。症状→编号映射覆盖 #1–465 全量：基础类见 §8，实战工程类（#36–223，含 MicroPython / Modbus / BLE 小程序外设 / POV 风扇屏 / ESP32-CAM 双机 / Wi-Fi NAT 中继 / IoT 浇水 / IDF 轨摄像头图传 / 力反馈旋钮 / 多 App 模拟器掌机 / 量产烧录分发）见 §9，SPI 屏驱动类（#224–226）见 §9.18，写字机/闭环运动控制类（#227–238）见 §9.19，LTE 短信寻呼机类（#239–250）见 §9.20，消费云控/巴法云类（#251–256）见 §9.21，以太网 RMII/SPI 以太网类（#257–266）见 §9.22，USB-OTG/TinyUSB 类（#267–278）见 §9.23，ESP-NOW Mesh 组网 FDRS 类（#279–300）见 §9.24，量产安全类（#301–320）见 §9.25，ADC/传感器文档校准类（#321）见 §9.26，IDF 轨 NimBLE/GATT 类（#322–335）见 §9.27，ULP 协处理器类（#336–348）见 §9.28，经典蓝牙 A2DP 类（#349–357）见 §9.29，esp32-camera 驱动类（#358–373）见 §9.30

## 1. 排查方法论（三步）

1. 查复位原因：app_main 早段打印 `esp_reset_reason()`，按 §2 表翻译；配合串口首行 ROM 输出如 `rst:0x1 (POWERON_RESET),boot:0x13 (SPI_FAST_FLASH_BOOT)`、`rst:0xc (SW_CPU_RESET)`（码以官方文档为准）。
2. 读日志结构：`E (356742) wifi: xxx` = 级别（启动以来毫秒）TAG: 内容。E>Error W>Warn I>Info，D/V 递减；TAG 指明出错组件栈；时间戳判断周期/风暴/时长。
3. 按 §3–§7 对号定位方向，最终落到 known-pitfalls.md 编号（§8 基础类总表 / §9 实战工程类总表）。

## 2. esp_reset_reason_t 全表（esp_reset_reason.h）

| 枚举 | 中文 | 典型触发 → pitfall |
|---|---|---|
| ESP_RST_POWERON | 上电复位 | 正常上电 |
| ESP_RST_EXT | 外部引脚复位 | EN/RST 键（classic 头文件注明不适用，以注释为准） |
| ESP_RST_SW | 软件复位 | esp_restart()、OTA 激活重启 |
| ESP_RST_PANIC | 异常复位 | Guru Meditation/abort() 后自动重启 → §3 |
| ESP_RST_INT_WDT | 中断看门狗复位 | ISR 过长 → 8 |
| ESP_RST_TASK_WDT | 任务看门狗复位 | 忙循环/饿死 IDLE → 7/9/10 |
| ESP_RST_WDT | 其他看门狗 | RTC WDT 等启动阶段超时；偶发先怀疑供电/启动早期卡死 |
| ESP_RST_DEEPSLEEP | 深睡唤醒 | 正常（非故障）；周期异常/误醒 → 30 |
| ESP_RST_BROWNOUT | 欠压复位 | 供电不足 → 1 |
| ESP_RST_UNKNOWN | 无法判定 | 启动早期掉电/异常，结合串口首行与硬件复查 |

## 3. Guru Meditation Error 解码

### 3.1 报文样例（classic ESP32，Xtensa；地址为示意）

```
Guru Meditation Error: Core  0 panic'ed (LoadProhibited). Exception was unhandled.
Memory contents at 0x3ffb4d24: 00000000 00000000 3ffb8000 3ffb8000

EXCVADDR: 0x00000000

Backtrace: 0x400824e9:0x3ffb4d00 0x400d3c11:0x3ffb4d20 0x400d0f2a:0x3ffb4d90
```

C3（RISC-V）句式相同，如 `Guru Meditation Error: Core  0 panic'ed (StoreProhibited). Exception was unhandled.`；完整异常名集以官方文档为准。

### 3.2 逐段解释

| 片段 | 含义 | 用法 |
|---|---|---|
| `Core  0` | 出错 CPU（双核另一为 Core  1；Core 后两空格为固定格式） | 区分协议栈核/应用核 |
| `panic'ed (Xxx)` | panic 原因（Xtensa 为 EXCCAUSE 译名） | 查 §3.3 表 |
| `Memory contents at 0x...` | 出错栈附近内存 dump | 辅助判断被踩内容 |
| `EXCVADDR: 0x...` | 出错的访问地址 | 0x0/极小值=空/野指针；落在栈区=栈溢出嫌疑 |
| `Backtrace: PC:SP PC:SP ...` | 调用链回溯，成对出现 | 只取每对前一个 PC 去解码 |

### 3.3 panic 原因高频表（EXCCAUSE 常见项）

| 原因串 | 机制 | 最常见根因 → pitfall |
|---|---|---|
| LoadProhibited / StoreProhibited | 非法地址读/写 | 野指针、未初始化句柄、栈溢出踩帧 → 15/22 |
| InstrFetchProhibited（Xtensa 亦作 InstructionFetchError 等，名称随芯片/译码而异，以官方文档为准） | 非法取指 | 坏函数指针、返回地址被踩、cache 禁用窗口 ISR 未入 IRAM → 11 |
| IllegalInstruction | 执行非法指令 | 跳进数据区执行、内存踩踏 → 22 |
| Cache disabled but cached memory region accessed | flash 擦写窗口访问 flash 内代码/常量 | ISR 漏 IRAM_ATTR → 11 |
| Interrupt wdt timeout on CPU0/1 | 中断看门狗 | ISR 太长/临界区过久 → 8 |
| Stack canary watchpoint triggered (xxx)；或 `***ERROR*** A stack overflow in task xxx has been detected.` | 任务栈溢出守卫 | 栈太小或单位当字 → 22 |

### 3.4 backtrace 解码命令

- 首选 `idf.py monitor`：自动把 Backtrace 的 PC 就地解码为 `函数 at 文件:行号`（要求 build 目录 elf 与烧录固件同一次构建）。
- 手动解码（只取每对的 PC，忽略 SP）：
  - esp32 / esp32s3（Xtensa，IDF 5 统一工具链）：`xtensa-esp-elf-addr2line -pf -e build/app.elf 0x400824e9 0x400d3c11`
  - 旧版分离工具链名：`xtensa-esp32-elf-addr2line` / `xtensa-esp32s3-elf-addr2line`
  - esp32c3（RISC-V）：`riscv32-esp-elf-addr2line -pf -e build/app.elf 0x42001234`
- 输出 `??`：地址在 ROM/未链接段或 elf 与固件不匹配。
- 启用 CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH 可离线分析 core dump（esp-coredump/GDB）。

## 4. 看门狗报文逐词解读（IDF 5.x）

```
E (10541) task_wdt: Task watchdog got triggered. The following tasks/users did not reset the watchdog in time:
E (10541) task_wdt:  - IDLE0 (CPU 0)
E (10541) task_wdt: Tasks currently running:
E (10541) task_wdt: CPU 0: busy_task
E (10541) task_wdt: Aborting.
```
（时间戳/任务名为示意；`Aborting.` 后续输出随版本/配置略有差异，以官方文档为准。）

- `Task watchdog got triggered. The following tasks/users did not reset the watchdog in time:`——开场：下列任务/用户超时未喂狗。
- `- IDLE0 (CPU 0)`：受害者是 IDLE0 → 被更高优先级饿死，看下一行抓真凶；若此处是业务任务名 → 它自己在忙循环（→ 7）。
- `Tasks currently running:` / `CPU 0: busy_task`：正在占住 CPU 的任务 → 去它的循环里加 vTaskDelay/yield（→ 7/9/10；Arduino 则是 loopTask，→ 9）。
- `Aborting.`：CONFIG_ESP_TASK_WDT_PANIC=y 时随即 abort() 重启，复位原因 ESP_RST_TASK_WDT。
- 中断看门狗不走上述格式，直接 Guru：`Guru Meditation Error: Core  0 panic'ed (Interrupt wdt timeout on CPU0). Exception was unhandled.`（→ 8）。

## 5. abort() / assert failed 报文

```
abort() was called at PC 0x400d3f52 on core 0
```
PC 直接送 addr2line；来源常见：断言失败、TWDT panic、堆错误 abort（看紧邻 heap 校验行）。

```
assert failed: xQueueSemaphoreTake queue.c:1549 (pxQueue->uxItemSize == 0)
```
- 格式：`函数 文件:行号 (断言表达式)`；翻到组件内该行看前提——多为句柄类型不对、未初始化就调用、ISR 调任务级 API（→ 13）。
- 栈溢出兄弟款：`***ERROR*** A stack overflow in task xxx has been detected.`（→ 22）。

## 6. 烧录失败速查

```
A fatal error occurred: Failed to connect to ESP32: Timed out waiting for packet header
```
```
A fatal error occurred: Failed to connect to ESP32-C3: No serial data received.
```
（第二行多见于 C3/S3 原生 USB；措辞随 esptool 版本略有差异，以官方文档为准。）

处置顺序：
1. 手动进下载模式：按住 BOOT（C3=GPIO9、S3=GPIO0）→ 按一下 EN/RST → 松 BOOT → 重试（→ 4）。
2. 降波特率：`idf.py flash -b 115200`。
3. 线与口：换带数据的 USB 线、直插主板 USB 口、确认驱动（CP210x/CH34x/原生 USB-CDC）。
4. 外围与供电：strapping 被外围拉错（→ 3/4）；供电不稳（→ 1）。
5. 端口占用：PermissionError(13)=monitor/串口助手未关，monitor 内 Ctrl+] 退出（→ 32）。

## 7. 网络日志与 disconnect reason

- `E (356742) wifi: ...`：WiFi 驱动层错误；短时间内连发=重连风暴（→ 27），叠加供电弱会触发 brownout（→ 1）。
- 事件 WIFI_EVENT_STA_DISCONNECTED 携带 `reason`（枚举见 esp_wifi_types.h WIFI_REASON_*），高频 10 码速查：

| reason | 名称 | 含义 → 先查 |
|---|---|---|
| 200 | BEACON_TIMEOUT | 与 AP 失联：距离/天线/干扰/AP 重启 |
| 201 | NO_AP_FOUND | 扫不到目标 AP：SSID 拼写、2.4G/5G 频段、信道与国家码、信号 |
| 15 | 4WAY_HANDSHAKE_TIMEOUT | 四次握手超时：密码错误最常见 |
| 2 | AUTH_EXPIRE | 认证超时：弱信号、AP 拒绝 |
| 202 | AUTH_FAIL | 认证失败：密码错/加密方式不匹配（WPA2/WPA3/混合模式） |
| 203 | ASSOC_FAIL | 关联被拒：AP 满员、MAC 过滤 |
| 204 | HANDSHAKE_TIMEOUT | 握手整体超时（链路质量差） |
| 205 | CONNECTION_FAIL | 连接流程综合失败 |
| 4 | ASSOC_EXPIRE | AP 侧超时/不活跃踢人 |
| 1 | UNSPECIFIED | 未分类：常见 AP 主动踢/漫游 |

- 断连重连范式（DISCONNECTED 里 esp_wifi_connect）见 pitfall 27；MQTT 截断见 28。

## 8. 一页总表·基础类（症状关键词 → 先查 → pitfall 编号，#1–35）

> 实战工程类坑位（#36–124：BLE HID / 飞控 / IoT 网关 / 传感器 / 语音 AI / 电机 / 量产 / 教育机器人 / MicroPython / Modbus 主机）见 §9；#125–138 BLE 小程序外设见 §9.9；#139–153 POV 风扇屏见 §9.10；#154–165 ESP32-CAM 双机小车见 §9.11；#166–173 Wi-Fi NAT 中继见 §9.12；#174–187 IoT 浇水控制器见 §9.13；#188–193 IDF 轨摄像头见 §9.14；#194–203 力反馈旋钮见 §9.15；#204–215 掌机/多 App 模拟器见 §9.16；#216–223 量产烧录/分发见 §9.17；#224–226 SPI 屏驱动见 §9.18；#227–238 写字机/闭环运动控制见 §9.19；#239–250 LTE 短信寻呼机见 §9.20；#251–256 消费云控/巴法云见 §9.21；#257–266 以太网见 §9.22；#267–278 USB-OTG/TinyUSB 见 §9.23；#279–300 ESP-NOW Mesh 组网（FDRS）见 §9.24；#301–320 量产安全见 §9.25；#321 ADC/传感器文档校准见 §9.26；#322–335 IDF 轨 NimBLE/GATT 见 §9.27；#336–348 ULP 协处理器见 §9.28；#349–357 经典蓝牙 A2DP 见 §9.29；#358–373 esp32-camera 驱动见 §9.30。

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| Brownout detector was triggered | 电源功率/线/电容 | 1 |
| 上电不启动＋GPIO12 被拉高 | flash 电压 strapping | 2 |
| 无法启动/意外进下载模式 | strapping 脚外围 | 3/4 |
| 烧录成功但 boot loop | Flash Size/分区表 | 5 |
| 选脚无信号 | 模组引脚图/input-only | 6/20 |
| Task watchdog got triggered | 正在运行任务的循环加 delay | 7/9/10 |
| Interrupt wdt timeout | ISR 瘦身＋IRAM_ATTR | 8 |
| Cache disabled but cached memory | IRAM_ATTR/ESP_INTR_FLAG_IRAM | 11 |
| ISR 内打印后死机 | ISR 禁 printf/ESP_LOG | 12 |
| ISR 调 API 随机崩 | FromISR 系列/漏 yield/volatile | 13/14/15 |
| 开 WiFi 后 ADC 失效 | 换 ADC1 脚 | 16 |
| LEDC 无输出 | 频率×分辨率上限/查返回值 | 17 |
| I2C 超时/SDA 拉死 | 9 脉冲总线恢复 | 18 |
| UART 丢段 | rx buffer/及时读/flush | 19 |
| GPIO34–39 无输出 | input-only | 20 |
| S3/C3 串口/下载消失 | USB-JTAG 脚被占用 | 21 |
| 栈溢出/随机 Prohibited | 栈字节单位/加大栈 | 22 |
| 大缓冲分配 NULL | PSRAM 配置/heap_caps | 23 |
| DMA 数据花 | MALLOC_CAP_DMA/对齐 | 24 |
| 定时器/事件/MQTT 全卡 | 回调里长阻塞 | 25 |
| esp_wifi_init 失败含 0x1101 | nvs_flash_init 先行 | 26 |
| 断网永不重连 | DISCONNECTED 里 connect | 27 |
| MQTT 长消息截断 | buffer.size/out_buffer.size | 28 |
| 深睡后电平漂移 | gpio_hold | 29 |
| 深睡误唤醒 | 唤醒脚外部上下拉 | 30 |
| 换 target 编译乱 | fullclean＋set-target | 31 |
| PermissionError(13) | 关 monitor 再烧 | 32 |
| Windows 构建随机错 | 纯 ASCII 无空格路径 | 33 |
| ledcSetup 未定义 | Arduino 3.x 新 LEDC API | 34 |
| 注释/字符串乱码 | 统一 UTF-8 | 35 |

## 9. 一页总表·实战工程类（症状关键词 → 先查 → pitfall 编号，#36–124）

与 known-pitfalls.md 类目一一对应；症状关键词取自各坑首栏，详见对应编号行。

### 9.1 BLE HID / 飞控 / IoT 网关（36–53，源：ble-hid-arduino / realtime-control / iot-gateway-patterns）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| BLE 断连后手机再也搜不到设备 | onDisconnect 重启广播 | 36 |
| HID 报告换台手机失灵 | REPORT_ID 约定两侧统一 | 37 |
| 节拍器/周期任务越跑越偏 | 增量对拍替代 delay | 38 |
| 按键按一下对端连发多次 | 沿检测＋一次性标志 | 39 |
| 媒体键（播放/音量）无效 | 独立 Consumer 报告 | 40 |
| 软 I2C OLED 花屏/半屏 | 硬件 Wire 或开漏+ACK | 41 |
| 切模式后原按键"卡住" | 切换前发全零报告 | 42 |
| 换 IMU/改朝向姿态疯转 | 轴映射行重写+物理验证 | 43 |
| 飞行中调参瞬间抽动掉高 | 飞行态禁写 NVS | 44 |
| 加油门瞬间复位循环 brownout | 电源余量/母线电容 | 45 |
| 单电机测试转时不转 | 改占空前等 PWM 周期 | 46 |
| QGC 连不上飞控 WiFi | 固件定期广播心跳 | 47 |
| 悬停缓慢漂移 | landed 才做加计校正 | 48 |
| PubSubClient 发大 JSON 失败 | setBufferSize ≥消息+512B | 49 |
| publish 返回 1 但服务器没收到 | 发布防御四连 | 50 |
| 连续 49.7 天后 TTL 全错乱 | 无符号差值判周期 | 51 |
| 服务器拒收多空字段 JSON | 空字段发 null/降平面格式 | 52 |
| DNS 正常但 MQTT 连不上 | 预解析+TCP 探活绕域名 | 53 |

### 9.2 传感器 MAX30102（54–61，源：sensor-max30102）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| MPY 固件指位恒 0"未检测到手指" | 读数移位量纲 ÷8 | 54 |
| I2C 无 ACK / Sensor connection failed | scan() 应见 0x57 | 55 |
| 波形断续、脉冲缺拍 | FIFO 批量读+OVF 检查 | 56 |
| BPM 乱跳偶发尖峰 | 滤波后找峰+RR 中值 | 57 |
| SpO2 周期性跳 0 | 有效窗判定+剔野 | 58 |
| 自改采样率后心率血氧全乱 | 锁定 50Hz 有效输出 | 59 |
| SpO2 大幅偏离而心率正常 | Red/IR 字节序 | 60 |
| 噪声大、漂、模块发热 | 降亮度验证/供电去耦 | 61 |

### 9.3 语音 AI xiaozhi（62–71，源：voice-assistant-xiaozhi）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| 编不过/ABI 报错；C3 Wi-Fi init 失败 | IDF 6.x 分支（非 tag） | 62 |
| 4MB flash 收不到 OTA | 4m.csv 无 ota 分区 | 63 |
| 无 PSRAM 唤醒词无效/说话卡死 | AFE 依赖 SPIRAM | 64 |
| 对话中途卡死无声 | 发送失败清空队列 | 65 |
| 烧错板型：无声/引脚错乱 | 板目录逐字核对 | 66 |
| 开着音箱唤醒不了/自打断 | AEC 参考通道硬件 | 67 |
| "No websocket section found" | OTA 接口下发配置链 | 68 |
| device/server AEC 同开编译失败 | 二者互斥只开一 | 69 |
| 4G 板收事件再发数据死机 | Schedule 到主任务发 | 70 |
| MCP 工具调用偶发不响应 | 工具数量+前置排列 | 71 |

### 9.4 电机控制 FOC/CAN（72–81，源：motor-control-foc）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| 总线一次异常后 CAN 永久静默 | BUS_OFF recovery+重启 | 72 |
| 蓝牙断连后沿旧指令行驶 | 指令超时清零 | 73 |
| 每换一块板手改零偏重烧 | 静止自校准+NVS 存储 | 74 |
| 角速度读数整体偏小 8 倍 | 量程档与换算系数一致 | 75 |
| 跌倒保护分支卡死不退出 | 保护等待加超时+WDT 注册 | 76 |
| 控制环偶发半更新数据抖动 | 临界区快照/序列锁 | 77 |
| 电池低压后输出突变 | 低压停机不伪造电压 | 78 |
| 端到端延迟抖动最坏 >6ms | 反馈内联读/提任务优先级 | 79 |
| BLE 调试帧裸读写 RAM | 量产关调试特征+配对加密 | 80 |
| 上电约 5s 无响应像死机 | LED 明示状态+黑窗日志 | 81 |

### 9.5 量产手册（82–93，源：production-readiness）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| 空闲内存够却 malloc 失败 | largest_free_block/静态分配 | 82 |
| 链接错 iram0.text 放不下 | 只给 ISR 加 IRAM_ATTR | 83 |
| 随机重启/数据错乱无规律 | 栈溢出检测+水位 <200 字加栈 | 84 |
| 解深层 JSON/遍历目录崩溃 | 任务内禁递归 | 85 |
| WiFi connected 但 MQTT/云不通 | 双层保活（链路+应用） | 86 |
| 弱网下越忙越连不上雪崩 | 心跳限流+QoS 分级+降频 | 87 |
| NVS 越用越慢/NO_FREE_PAGES | 延迟写+变更才写 | 88 |
| 启动慢；深睡唤醒后 WiFi 不稳 | PHY 校准数据入 NVS | 89 |
| 定时唤醒周期越跑漂移越大 | 外部 32.768kHz 晶振 | 90 |
| 弱网 OTA 反复从头下载 | NVS 记偏移断点续传 | 91 |
| 串口拖慢系统/printf 栈溢出 | 日志分级+Newlib Nano | 92 |
| OTA 途中被配网/复位打断变砖 | 升级互斥锁 | 93 |

### 9.6 教育机器人 Mind+（94–101，源：mindplus-robot-ext）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| 直流电机啸叫/低速抖/H 桥发热 | PWM 频率 10–20kHz（非 50） | 94 |
| 想滑行却猛刹一顿顿走 | 双高=刹车，双低=滑行 | 95 |
| FpvReadByte 偶发随机值 | default 返回 0 封口 | 96 |
| 自写校验和移植后总错 | `&` 高于 `^`，加括号 | 97 |
| 一键起飞/降落偶发丢失 | 命令沿检测，环 <200ms | 98 |
| 旧 .mp 案例没有新功能 | 内嵌旧库，重新拖积木 | 99 |
| 两种模式积木只认一个 | addSetup 键名含模式 | 100 |
| mcpwm_init 找不到/deprecation | IDF 5.2+ 新 MCPWM/PCNT API | 101 |

### 9.7 MicroPython 商用工程（102–115，源：micropython-env-controller）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| microdot 保存大配置(>16KB)静默失败 | max_content_length 上限 | 102 |
| 整机"卡死"无异常日志、网络全断 | IOQueue OSError 补丁 | 103 |
| Web/控制周期性卡顿数百 ms | gc.threshold 小步+免 SD 落盘 | 104 |
| 首次请求后刷 `spi transmit failed` | 底层对象被 GC 析构，钉引用 | 105 |
| RS485 快速响应整帧被吞/死锁 | DE 时序下沉 C | 106 |
| 9600 长帧 CRC 失败只收 20B | 帧空闲阈值提到 30ms | 107 |
| 写已执行但主机报"无响应" | 回显判定四层匹配 | 108 |
| Modbus-TCP 连断风暴压测冻结 | 单任务非阻塞+连接上限 | 109 |
| u16 寄存器 40000 显示 -25536 | 仅 s16/s32 符号扩展 | 110 |
| asyncio.sleep 后动作偶发不执行 | 自写 _sleep_ms 硬超时 | 111 |
| 服务读不到板载输入/状态时有时无 | import main 重执行，模块别名 | 112 |
| OTA"成功"但行为没变 | .py 优先于 .mpy，同步 .bak | 113 |
| MQTT 带 auth 被 RST；断线永不重连 | umqtt 编码 bug，自写客户端 | 114 |
| OTA 升级包损坏直接变砖 | tar 校验链+.mpy 绑定+回滚 | 115 |

### 9.8 Modbus / RS-485 主机（116–124，源：modbus-rtu-485）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| 每次事务耗满超时、CPU 空转 | 字节间隔判帧完+yield | 116 |
| 读 >29 寄存器必报 TIMEOUT | 缓冲 ≥5+2N+2 | 117 |
| slave=0/quantity=0 照发不误 | 调用前自校验参数 | 118 |
| lun 传大后内存静默写坏 | 入口边界检查 | 119 |
| 从机收到截尾请求帧/CRC 错 | wait_tx_done 再拉低 DE | 120 |
| 干扰后连续多轮 CRC 错又自愈 | 溢出进丢弃模式待静默 | 121 |
| 广播写单寄存器误报超时 | slave==0 跳过等待 | 122 |
| 发送期间收到"幻影数据" | DE+/RE 接法+发前清缓冲 | 123 |
| 高频轮询吞吐折损 10%+ | DE 延时 µs 级/硬件 RS485 | 124 |

### 9.9 BLE / 微信小程序外设（125–138，源：ble-weapp-morse-trainer）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| 手机断开后再也搜不到设备 | onDisconnect 重启广播 | 125 |
| 下发长文本后蓝牙卡死数秒 | onWrite 内不做长活 | 126 |
| 电键未按乱触发/换脚后失效 | 每脚显式 pinMode | 127 |
| 按住按键上电进下载模式 | GPIO0 strapping 冲突 | 128 |
| 未触摸偶发误判按下 | touchRead==0 二次读 | 129 |
| 快速连发 BLE 消息内容错乱 | 共享 String 无锁 | 130 |
| 调用改参后 undefined reference | 声明/定义签名漂移 | 131 |
| 设置面板连点 NVS 写入暴涨 | Preferences 键值级 | 132 |
| 参数 >99999 截断/float 失真 | 定长文本落盘宽度 | 133 |
| "字母间隔"设置改了没反应 | 条件/延时变量错位 | 134 |
| 写入异常帧后死机/复位 | 冒号分割越界写栈 | 135 |
| 自动键无 iambic 交替节奏 | 自捶 delay 阻塞采集 | 136 |
| 连接间隔只生效一个设置 | setMinPreferred 后者覆盖 | 137 |
| 长时间运行 BLE 变慢/堆碎片 | String 码表+拼接分配 | 138 |

### 9.10 POV 风扇屏 / WS2812 阵列（139–153，源：pov-fan-display）

| 症状 | 先查 | 编号 |
|---|---|---|
| 上传 JPEG 显示全黑、视频正常 | C 整数除法亮度缩放恒 0 | 139 |
| 全新 flash 首启即崩 | 空 FS 裸 fopen NULL | 140 |
| 帧数多计一/尾部花屏 | feof 先判后读+魔法 -2 | 141 |
| MQTT 收到的文件只剩一小段 | 分块事件被逐个覆盖写 | 142 |
| 设备回发大图 APP 收不到 | publish 超 out_buffer 静默丢 | 143 |
| 任意人能读/删设备文件 | 路径穿越+CORS\*无认证 | 144 |
| 公网陌生人可遥控电机 | 账密三处明文泄露 | 145 |
| 100kHz ISR CPU 占用高 | ISR 非幂二模除+参数名义不符 | 146 |
| 输出脚电平中间态抖动 | 上下拉同时使能打架 | 147 |
| 多灯带改分频后时序全乱 | 组件全局 tick 被共享 | 148 |
| POV 红蓝与原图对调 | BGR/RGB 换序差异 | 149 |
| 第 10 页图调不出来 | 000%d 与 0010 文件名漂移 | 150 |
| 大图/非 160×160 花屏堆损 | 截断+固定尺寸缓冲越界 | 151 |
| wav 快放变声/头杂音 | 44100+44 字节头写死 | 152 |
| app 分区莫名紧张 | 455KB 死资源 EMBED | 153 |

### 9.11 ESP32-CAM / 双机协处理（154–165，源：esp32cam-stm32-bridge）

| 症状 | 先查 | 编号 |
|---|---|---|
| 对端发半行数据网页卡 1 秒 | readStringUntil 默认 1000ms 超时饿死 loop | 154 |
| 换一份 uart 实现后读数全 0 | CSV 与 JSON 双实现协议漂移 | 155 |
| 按文档接新对端命令失灵 | 单字符下行无换行、靠立即执行语义 | 156 |
| 松开却回 ACK:AUTO_TRACK | 复制粘贴旧版 ACK 文案 | 157 |
| 147KB camera_index.h 拖累编译 | 未调用的官方示例死代码 | 158 |
| 改 partitions.csv 无效果 | Arduino 不读 sketch 目录分区表 | 159 |
| 摄像头工程加 PWM 后画面异常 | XCLK 占 LEDC ch0/timer0+宏撞名 | 160 |
| AP 失败后设备消失无指示 | while(1) 静默停机 | 161 |
| SD 卡怎么初始化都失败 | SD 引脚组被 UART2/闪光灯瓜分 | 162 |
| 交叉接线共 3.3V 仍乱码 | 跨板没共地 | 163 |
| STM32 侧某轮方向失控 | PB3/PB4 未 SWJ remap | 164 |
| 双标签看视频控制变卡 | 单线程 send_P 整帧阻塞 /control | 165 |

### 9.12 Wi-Fi NAT 中继路由（166–173，源：wifi-nat-relay）

| 症状 | 先查 | 编号 |
|---|---|---|
| README 写的 Web 控制台/mDNS/串口命令全没有 | 特性清单来自上游固件、代码无实现 | 166 |
| 仓库公开后家里 Wi-Fi 被蹭 | README 提交真实 SSID+密码 | 167 |
| napt_enable 链接失败或客户端不通 | `CONFIG_LWIP_IPV4_NAPT` 未开 | 168 |
| NAPT 开了但 AP 侧流量不出 | 未 set_default_netif(STA) | 169 |
| 上级换信道热点集体瞬断 | APSTA 射频共享信道跟随 | 170 |
| 照抄到电池设备永不休眠 | 路由器式无限重连无配网回退 | 171 |
| 想配 WPA2 却成开放热点 | 空密码静默 fallback OPEN | 172 |
| 上级断网热点能连网页全打不开 | AP 先活+无 captive portal 提示 | 173 |

### 9.13 IoT 浇水控制器（174–187，源：watering-iot-mqtt）

| 症状 | 先查 | # |
|---|---|---|
| MQTT 一直连不上、串口无线索 | 默认 broker 仍是 127.0.0.1 | 174 |
| 公开仓库固件里有真实 WiFi 密码 | 配置写死且调试值被提交 | 175 |
| 浇水实际时长比设定长 | 阻塞网络调用拖住计时 | 176 |
| 浇水偶尔提前停/超时停、时间跳变 | 拉配置时重写 RTC | 177 |
| 设备拔电后台仍显示在线 | 无 LWT，靠 120s 心跳超时 | 178 |
| 后台显示浇水完成但实际刚开始 | 两固件 ACK 语义相反 | 179 |
| 远程改浇水时长无效 | 指令只有 "1"，时长写死固件 | 180 |
| ESP-01 上电不启动/继电器瞬吸合 | GPIO0/2 strapping + 低电平触发 | 181 |
| time() 与服务器时间戳差 30 年 | ESP 端口 epoch=2000 | 182 |
| 1MB 固件 import umqtt 报错 | FLASH_1M 固件不预装 umqtt | 183 |
| 按文档调阈值方向完全反了 | 文档正文与实测表相反 | 184 |
| 探头几个月后漂移/锈断 | 电阻式探头长期带电电解腐蚀 | 185 |
| 网络异常后任务永久停摆 | 无看门狗，阻塞卡死 | 186 |
| 换板/换探头后阈值全部失效 | ADC 板间离散，原始值当百分比 | 187 |

### 9.14 ESP32-S3 摄像头 IDF 轨（188–193，源：idf-camera-mjpeg）

| 症状 | 先查 | # |
|---|---|---|
| 摄像头探测失败/黑屏 | SCCB 端口与 Kconfig 不一致 | 188 |
| 上电黑屏串口一行就停 | 初始化失败即 return 无重试 | 189 |
| 有 PSRAM 但高分辨率崩/花屏 | fb 落 DRAM 的降级路径未处理 | 190 |
| 弱网画面越来越糊不恢复 | 自适应质量无下限回退 | 191 |
| 浏览器看着看着黑屏需刷新 | 取帧失败直接退出流循环 | 192 |
| RAM 紧张查不到原因 | 单 URI 占 32 个 handler+死代码 | 193 |

### 9.15 力反馈旋钮 / LVGL 圆屏（194–203，源：lvgl-knob-haptics）

| 症状 | 先查 | # |
|---|---|---|
| 换新版 core 编译报错/FOC 失灵 | SimpleFOC 与 core 4.1.0 硬绑定 | 194 |
| 偶发页面错乱/配置串台 | 队列传指针+全局消息体复用 | 195 |
| loop() 里的逻辑不执行 | 主任务 delay(10000) 空转 | 196 |
| 触摸迟钝/旋转误触发 | touchRead 在 encoder_read 里 | 197 |
| C3 板上电机没力/错脚 | EN=GPIO21 写死未区分目标 | 198 |
| 灯效时手感顿/力矩抖动 | 阻塞灯效与 FOC 同核高优先级 | 199 |
| 换人 clone 后屏幕不亮 | User_Setup.h 手工补丁不入库 | 200 |
| 开 LVGL 后堆不够 | 双缓冲 57.6KB 内部 RAM | 201 |
| 快速甩旋钮手感断崖 | 60 rad/s 速度守护硬切 | 202 |
| 触感档位与页面绑定错乱 | 魔法数字 update_motor_config | 203 |

### 9.16 掌机/多 App 模拟器（204–215，源：retrogo-s3-handheld）

| 症状 | 先查 | # |
|---|---|---|
| 按 ILI9341 时序调 ST7789 参数全错 | 驱动宏名与实屏不符 | 204 |
| 改旋转设置不生效/缩放被重置 | set_rotation 写错 NVS 键 | 205 |
| R 键偶发触发 OPTION | 两键共 GPIO41 | 206 |
| I2C 手柄失灵整机无反应 | 读失败静默返回无键 | 207 |
| S3 SDMMC 起不来/神秘固定脚 | GPIO 矩阵引脚未显式配 | 208 |
| SD 挂载偶发失败不重试 | 降速重试错误码白名单 | 209 |
| 无 PSRAM 弹窗后照崩 | lowMemoryMode 仍继续跑 | 210 |
| 超频后随机死机/USB 掉线 | BBPLL 裸寄存器未文档化 | 211 |
| 更新器可被投恶意固件 | TLS 跳过证书校验+WebUI 无认证 | 212 |
| 崩溃后重启卡死坏 app | OTA 切换无回退计数 | 213 |
| 组件搬进 IDF 5.3 编不过 | i2s/i2c/dac 全家 legacy | 214 |
| 调 dma_buf_len 越调杂音越规律 | 单位是样本不是字节 | 215 |

### 9.17 量产烧录/分发（216–223，源：production-flash-pack）

| 症状 | 先查 | # |
|---|---|---|
| C3 GPIO11 输出恒 3.3V 当不了 IO | 默认 VDD_SPI 电源脚须烧 efuse | 216 |
| 不敢烧/烧错 efuse 想恢复 | 一次性熔丝不可逆 | 217 |
| FDT 选 QIO 与镜像头 DIO 不一致 | keep 语义与工具层覆盖 | 218 |
| 照教程接 DTR/DTS 复位不管用 | 笔误应为 RTS | 219 |
| 量产镜像无升级通道 | 出厂最小分区无 OTA | 220 |
| 产线烧了什么片事后说不清 | FDT 日志=MAC+JEDEC 审计 | 221 |
| 电池设备烧到一半断电 | 未短接供电保持排针 | 222 |
| 提波特率后批量失败率上升 | 115200 产线稳定优先 | 223 |

### 9.18 SPI 屏驱动（224–226，源：display-recipes）

| 症状 | 先查 | # |
|---|---|---|
| 小尺寸 ST7789 画面偏移一块/右侧彩条 | 模组窗口固定偏移未加 | 224 |
| 红蓝对调改字节序又斑驳 | BGR 位与字节序两件事 | 225 |
| 80MHz 花屏 40MHz 正常 | 走线质量上限（跳线必降） | 226 |

### 9.19 写字机/闭环运动控制（227–238，源：writerbot-motion-platform）

| 症状 | 先查 | # |
|---|---|---|
| I2C 从机失联读到垃圾值、毫无报错 | 超时写 `1/portTICK_PERIOD_MS`=0 tick | 227 |
| 挂多从机后总线偶发卡死 | 读取末字节 ACK 未 LAST_NACK | 228 |
| 上位机一次写 256B 批量收不到 | 超 MTU 上限（MTU−3） | 229 |
| 发现列表一堆重名设备认不出 | GAP 名/型号模板残留 | 230 |
| 改 GATT 服务不生效 | .c/.cpp 双实现漂移（构建只编一个） | 231 |
| 第 5 个 PWM 对象永远没输出 | 构造器超限 return 半初始化 | 232 |
| LEDC 代码搬 S3/C3 编译失败 | 高速档仅经典 ESP32 | 233 |
| 连发命令后半段莫名消失 | 队满超时 0 静默丢 | 234 |
| 快速转动后位置错一圈 | unwrap 25° 阈值窗口漏圈 | 235 |
| printf 偶发乱码/死机 | vsprintf 64B 栈缓冲+格式串注入 | 236 |
| 角度运算偶发返回垃圾 | operator- 无返回路径 UB | 237 |
| BLE 改参数时控制环抖动 | 回调直驱执行器跨任务写 | 238 |

### 9.20 LTE 短信寻呼机（239–250，源：sms-pager-lte）

| 症状 | 先查 | # |
|---|---|---|
| 手机发短信设备没反应，重启发现在 | AT 响应等待吞掉 +CMTI URC | 239 |
| 模组随机收到乱码指令/烧录后 AT 失联 | AT 与调试共用 Serial | 240 |
| 含中文的短信 HTTP 转发偶发乱码/崩溃 | isalnum 负值 char UB | 241 |
| 点「测试HTTP」整个网页冻结 10 秒 | 异步回调里跑阻塞 HTTPClient | 242 |
| 连设备 AP 就能读走家 WiFi 密码 | /config 明文回显+弱 AP 密码 | 243 |
| 收到含 <script> 的短信打开收件箱即执行 | innerHTML 插短信原文 XSS | 244 |
| 模态界面期间来的短信丢失 | 主 loop 模态阻塞丢 URC | 245 |
| 显示时间快 8 小时/跨天日期错 | 硬编码 (hour+8) 双倍校正 | 246 |
| 长短信被拆两条/内容重复 | UDH 路径与 3s 合并窗口打架 | 247 |
| 长短信分段被当普通短信弹出 | content 字段当带外标记 | 248 |
| 配置页 AP 名与实际热点不符 | 显示文案硬编码复制粘贴化石 | 249 |
| 蜂鸣器变调卡顿/编译警告 legacy | 每次发声 ledcSetup 重配通道 | 250 |

### 9.21 消费云控/巴法云（251–256，源：bemfa-usb-switch）

| 症状 | 先查 | 坑号 |
|---|---|---|
| 杂散主题/空消息随机开关端口 | MQTT 下行 strncmp 前缀匹配+空载荷恒 0 | 251 |
| 固件镜像泄露即设备被控 | 私钥 Kconfig 编译期烘焙 | 252 |
| 云链路嗅探即私钥暴露 | 9501 明文 MQTT，私钥即 client_id | 253 |
| 指示灯错闪/选中态残留 | 按键回调与灯任务共享状态无锁 | 254 |
| 串口日志直接看到 WiFi 密码 | SmartConfig 凭据明文 LOGI | 255 |
| ESPTOUCH 配不上/V2 分支死 | set_type V1 却写 V2 处理 | 256 |

### 9.22 以太网 RMII/SPI 以太网（257–266，源：ethernet-rmii.md）

| 症状 | 先查 | 坑号 |
|---|---|---|
| RMII 板烧录偶发失灵 | GPIO0 时钟/strapping 双身份 | 257 |
| MDIO 全 0xFF PHY 无应答 | PHY 电源未先拉高 | 258 |
| PHY 复位动了别的器件 | NRST 脚其实是 4G modem | 259 |
| driver install 后 rst:0xc 复位循环 | 引脚图错→TIMEOUT→abort | 260 |
| SPI 要 60MHz 实测 40 | GPSPI 整数分频 | 261 |
| 事件回调双发 | 弃用 register 无句柄 | 262 |
| 驱动好了 DHCP 永远不来 | glue/attach 静默失败 | 263 |
| 257 | 【以太网】RMII 板烧录失灵 | GPIO0 双身份 | 257 |
| 258 | 【以太网】MDIO 读全 0xFF | PHY 电源未先稳定 | 258 |
| 259 | 【以太网】PHY 复位行为诡异 | reset 脚实为 modem 复位 | 259 |
| 260 | 【以太网】eth install 后复位循环 | 引脚错+ESP_ERROR_CHECK abort | 260 |
| 261 | 【以太网】SPI 60MHz 实测 40MHz | GPSPI 整数分频 | 261 |
| 262 | 【以太网】事件回调双份分发 | 弃用 register 堆叠 handler | 262 |
| 263 | 【以太网】驱动装好等不到 DHCP | glue/attach 失败被吞 | 263 |
| 264 | 【以太网】保存 UDP 主机后 boot loop | socket 早于 netif_init | 264 |
| 265 | 【以太网】纯有线固件随机数弱 | 熵源与 ADC/I2S 冲突 | 265 |
| 266 | 【以太网】自写 RX 钩子随机崩 | IRAM/所有权/L2 TAP | 266 |

### 9.23 USB-OTG / TinyUSB（267–278，源：usb-otg-tinyusb.md）

| 症状 | 先查 | 坑号 |
|---|---|---|
| 【USB】复合设备 Windows 枚举失败/叹号 | device descriptor 缺 IAD 三元组 | 267 |
| 【USB】CDC 回调里 flush 后卡死 | TinyUSB 推迟 endpoint 冲刷到回调返回 | 268 |
| 【USB】开 HID/MIDI 后 install 报 INVALID_ARG | 无默认 config descriptor，须自写 | 269 |
| 【USB】产品字符串被截断 | MAX_DESC_BUF_SIZE=32 静默截断 | 270 |
| 【USB】CDC 能发不能收 | EP_BUFSIZE > RX_BUFSIZE 仅警告 | 271 |
| 【USB】v3 升级后 suspend 回调冲突/丢失 | 组件已实现 tud_suspend_cb | 272 |
| 【USB】改 class 组合后主机识别错乱 | VID/PID 缓存驱动 | 273 |
| 【USB】双 CDC 第二口不通 | 接口/EP enum 顺序错位 | 274 |
| 【USB】自供电反复掉线 | vbus_monitor_io 缺失/错误 | 275 |
| 【USB】S2/S3 用 HS 宏编译失败 | FS-only 防呆设计 | 276 |
| 【USB】U 盘模式文件系统损坏 | 介质双面同时访问 | 277 |
| 【USB】主机 ALL_CLIENTS 模式 CDC 卡死 | install/handle/uninstall 不同任务 | 278 |

### 9.24 ESP-NOW Mesh 组网 / FDRS（279–300，源：espnow-mesh-fdrs.md）

| 症状关键词 | 先查 | pitfall |
|---|---|---|
| ESP-NOW 网关开 WiFi 全网丢包 | 信道互斥 | 279 |
| Controller 只收到单条数据/批量帧整帧被丢 | 接收 len 判定 | 280 |
| 网关分包发数据尾部乱码 | VLA 部分填充 | 281 |
| 第 17 个 Controller 注册后网关崩溃 | peer_list[-1] 越界 | 282 |
| ESP-NOW 节点只有注册瞬间拿到时间 | sendESPNow(nullptr) | 283 |
| 两网关连同一 broker 互踢 | 固定 clientId | 284 |
| MQTT 30+ 条 DR 静默丢失 | 1024 字节缓冲 | 285 |
| 节点发送失败数据即丢 | fire-and-forget 语义 | 286 |
| RadioLib 失败后挂死不重启 | while(true) 错误处理 | 287 |
| 定时任务越跑越慢 | start=millis() 重置 | 288 |
| LoRa 节点重启换地址 | randomByte 身份 | 289 |
| 节点 sendFDRS 偶发死等 | 自旋无超时 | 290 |
| DEBUG_CONFIG 密码乱码/UNKNOWN 分支编译失败 | VLA 未初始化/DGB 拼写 | 291 |
| 第 256 项订阅永不生效 | j<255 off-by-one | 292 |
| 无 DEEP_SLEEP 时 sleepFDRS 卡几十秒/8266 睡死 | delay 降级/16→RST | 293 |
| 只改 globals 编译报 STD_OFFSET 未定义 | 宏引用短名 | 294 |
| 2035-06 后时间功能静默失效 | VALID_TS 硬窗口 | 295 |
| SF12 ACK 永远超时重传风暴 | 1000ms < ToA | 296 |
| 网关改 MAC 后 ESP-NOW 全断 | set_mac 调用序 | 297 |
| ESP8266+GPS 编译 #error | 单 UART | 298 |
| 串口桥接时调试口被灌数据 | sendSerial 双写 | 299 |
| 局域网任意主机可 OTA 刷网关 | OTA 无认证 | 300 |

### 9.25 量产安全（301–320，源：secure-boot-flash-encryption.md）

| 症状关键词 | 先查 | 坑号 |
|---|---|---|
| 签名+加密后 boot loop / invalid header 0xffffffff | 分区表偏移重叠 | 301 |
| ESP_ERR_NVS_CORRUPT_KEY_PART | nvs_keys 脏数据 | 302 |
| RELEASE 模式 idf.py flash 烧不进 | 明文路径被禁 | 303 |
| 想验证加密但读回明文 | esp_partition_read 透明解密 | 304 |
| 离线加密结果与芯片不一致 | XTS 对称密钥 | 305 |
| 烧 JTAG 等级变砖 | HARD/PAD/SOFT 三层 | 306 |
| JTAG 状态判定不符 | SOFT_DIS 奇偶计数 | 307 |
| enable_jtag 重启后失效 | token 会话级 | 308 |
| RMA token 永远无效 | 消息须 32×0x00 | 309 |
| 多 purpose 块第二块结果被吞 | esp_err_t 布尔短路 | 310 |
| 倒计时日志瞬间刷完 | vTaskDelay 整除 0 | 311 |
| 签名私钥丢失变砖 | DIGEST 自动 revoke | 312 |
| 首启报 SB/FE 模式不匹配 | 过渡态预期日志 | 313 |
| 自定义 NVS 拿不到派生密钥 | 只读不生成 | 314 |
| HMAC 派生解密失败 | KEY_ID 块号错位 | 315 |
| Key Manager 编译失败/签名溢出 | 芯片门槛/RSA 位宽 | 316 |
| psa_destroy_key 后泄漏 | opaque 载体是堆内存 | 317 |
| esp_secure_cert 叠加加密误区 | DS 预配本身安全 | 318 |
| certmgr 写 API 编译报错 | IDF≥5.3 硬门槛 | 319 |
| 拉取 certmgr 404 | 默认分支 main | 320 |

### 9.26 ADC/传感器文档校准（321，源：peripheral-recipes.md §7 修正 + IDF v5.3.1 头文件核对）

| 症状关键词 | 先查 | 坑号 |
|---|---|---|
| 照抄文档示例编译报 undefined reference：`adc_oneshot_new_adc_unit` | 5.3 实名是 `adc_oneshot_new_unit`（`esp_adc/adc_oneshot.h` 声明） | 321 |
| C3 锂电分压读数近满量程饱和/跳变 | C3 在 12dB 衰减下推荐量程约 0–2.5V（S3 才是 0–3.1V），4.2V 锂电需 ≥2:1 分压留裕量 | 321 |
| 校准后 mV 恒 0 或校准创建返回错误 | eFuse 无校准数据时 line-fitting 失败属正常，回退 `raw × 满量程 / 4095` 粗算并按芯片取 ≥2.5V 上限 | 321 |
| `adc_oneshot_read` 在 Wi-Fi 运行时偶发失败 | 用了 ADC2：与 Wi-Fi 射频互斥，共存模拟量一律接 ADC1 | 321 |

> 另：v5.3 新增 `adc_continuous` 回调注册结构 `adc_continuous_callback_t`（on_conv_done / on_pool_ovf 等），旧版只有事件任务轮询；迁移时以 `esp_adc/adc_continuous.h` 为准。

### 9.27 IDF 轨 NimBLE / GATT（322–335，源：idf-ble-nimble.md）

| 现象 | 先查 |
|---|---|
| gatts_start 报 NO_MEM / 启动断言 | 322 资源计数与 start 分配两个阶段 |
| 服务表遍历越界崩溃 | 323 服务表哨兵 `{0}` |
| 句柄乱码/写坏 | 324 句柄变量生命周期 |
| notify 对端收不到 | 325 CCCD 订阅状态 |
| 单包 >20B 截断 | 326 MTU 交换 |
| 断开后 handle 复用异常 | 327 断开事件清状态 |
| host 任务栈溢出 | 328 任务栈 Size |
| 广播 UUID 端序错 | 329 UUID16 宏 |
| EXT_ADV 后广播 ENOTSUP | 330 扩展广播全量迁移 |
| 手动 controller init 报 INVALID_STATE | 331 nimble_port_init 已拉起 controller |
| deinit 后重启断言 | 332 deinit 顺序 |
| 绑定掉电丢失 | 335 NVS_PERSIST |

### 9.28 ULP 协处理器（336–348，源：ulp-riscv-coprocessor.md）

| 现象 | 先查 |
|---|---|
| 主核读 ULP 变量恒 0 | 336 volatile |
| load_binary INVALID_SIZE | 337 保留区上限（S2/S3 8176B） |
| 改 ULP 代码不生效 | 338 必须全量重烧主固件 |
| 深睡中 ULP 访问外设挂死 | 339 只有 RTC 域 |
| ULP printf 链接失败 | 340 无 newlib，用 print_* |
| GPIO 唤醒重复触发 | 341 每轮 wakeup_clear |
| ULP 栈被踩 | 342 栈=保留区剩余 |
| 触摸唤醒无效 | 343 用 SW 中断 |
| S3 首次 run 挂死 | 344 用 config_and_run |
| 深睡电流不降 | 345 ULP 没停机 |
| C6 编译失败 | 346 LP core API |
| ULP 中断不触发 | 347 INTERRUPT_ENABLE |
| RTC ADC 恒 0 | 348 ulp_adc_init + ADC1 |

### 9.29 经典蓝牙 A2DP（349–357，源：classic-bt-a2dp.md）

| 现象 | 先查 |
|---|---|
| enable 报 ESP_ERR_NOT_SUPPORTED | 349 芯片无 Classic BT（S3/C3/C6） |
| 爆音卡顿 | 350 data_cb 干重活 |
| 周期断流 | 351 ringbuf 水位 |
| 漏 PROF_STATE_EVT | 352 回调注册顺序 |
| 音调/声道错、首包咔哒 | 353 忽略 AUDIO_CFG_EVT |
| 断开后搜不到 | 354 不可发现状态未恢复 |
| 重连失败 | 355 未先 disconnect |
| 内存不足 | 356 BLE 内存未释放 |
| Wi-Fi 大流量卡顿 | 357 共存未开 |

### 9.30 esp32-camera 驱动（358–373，源：idf-camera-driver.md）

| 现象 | 先查 |
|---|---|
| frame buffer malloc failed | 358 PSRAM 未开/太小 |
| fb_count=2 只见 1 帧 | 359 LATEST 队列压缩 |
| fb_get 卡 4s 返 NULL | 360 无 VSYNC/PCLK |
| quality 调反 | 361 0-63 与 0-100 语义相反 |
| RGB565 偏色 | 362 大端解释 |
| RGB 慢/丢行 | 363 每帧 memcpy |
| PSRAM DMA 花屏 | 364 cache 一致性 |
| 20MHz 丢帧 | 365 高速采样时序 |
| 黑屏探测失败 | 366 PWDN 极性 |
| sccb_i2c_port 无效 | 367 仅 sda=-1 生效 |
| SCCB 400k 不生效 | 368 默认 100k 非上限 |
| 多任务抢帧 | 369 单队列 |
| 丢帧 OVF | 370 消费慢 |
| S3 找硬件编码器 | 371 不存在 |
| GC 设 JPEG 无效 | 372 support_jpeg=false |
| 归还后再读花屏 | 373 DMA 覆写 |

### 9.31 Matter / Thread（374–387，源：matter-thread.md）
| 症状 | 编号 |
|---|---|
| 配网成功但重启失忆 | 374 先 init NVS 再 start |
| 组件冲突/找不到 chip | 375 分支↔IDF 5.3.x |
| ESP_MATTER_PATH 未设置 | 376 |
| 编译错/子模块陈旧 | 377 |
| 生态拒配 | 378 测试凭据未换 |
| BR 起不来 | 379 RCP 固件不对 |
| 高频属性写死 NVS | 380 deferred persistence |
| C6 RAM 紧张 | 381 关 Wi-Fi station |
| 终端出不去 | 382 IPv6 路由钩子 |
| 4MB 装不下 | 383 8MB 起步 |
| console 无 matter 命令 | 384 启动后再 init |
| 配网瞬间崩溃 | 385 任务栈太小 |
| 控制器发现不了 | 386 mDNS 未开 |
| 移除 fabric 后不可再配 | 387 重开配网窗口 |

### 9.32 Core Dump / 故障取证（388–397，源：core-dump-forensics.md）
| 症状 | 编号 |
|---|---|
| 无 core 可看 | 388 默认 None |
| No core dump partition | 389 分区表缺 |
| 写 core 二次崩溃 | 390 分区太小 |
| SHA256 mismatch | 391 ELF 不配套 |
| 加密下明文 core | 392 分区加密 |
| 旧 core 解析失败 | 393 config CRC |
| 栈大量丢失 | 394 MAX_TASKS_NUM |
| 现场被覆盖 | 395 NO_OVERWRITE |
| CAPTURE_DRAM 卡死 | 396 分区容量 |
| UART core 被截断 | 397 起止标记解析 |

### 9.33 ESP-DL / 边缘 AI（398–407，源：edge-ai-espdl.md）
| 症状 | 编号 |
|---|---|
| C3 跑 YOLO OOM | 398 S3/P4 起步 |
| 算子不支持 | 399 先查算子表 |
| 实机精度暴跌 | 400 校准集偏差 |
| 推理断 Wi-Fi | 401 内部 RAM 封顶 |
| 每帧 300ms | 402 模型重复初始化 |
| 结果全错 | 403 前处理不一致 |
| espdl 加载失败 | 404 版本不兼容 |
| rodata 内存爆 | 405 SPIRAM_RODATA |
| 固件装不下 | 406 模型外挂 |
| float 极慢 | 407 必须量化 |

### 9.34 ESP_PM / Light Sleep（408–415，源：pm-light-sleep.md）
| 症状 | 编号 |
|---|---|
| 返回 NOT_SUPPORTED | 408 CONFIG_PM_ENABLE |
| 返回 INVALID_ARG | 409 频率档位 |
| 电流降不下 | 410 电源锁泄漏 |
| 从不睡 | 411 忙等轮询 |
| 唤醒死循环 | 412 等电平恢复 |
| 睡醒丢串口 | 413 等待发完 |
| I2C 超时 | 414 NO_LIGHT_SLEEP 锁 |
| Matter 失联 | 415 只能 light sleep |

### 9.35 esp_console REPL（416–423，源：console-repl.md）
| 症状 | 编号 |
|---|---|
| 输入乱码 | 416 二级 console |
| 命令与日志互扰 | 417 双驱动 |
| 命令段错误 | 418 argtable 缺 arg_end |
| 栈溢出 | 419 大缓冲 |
| 历史泄密 | 420 敏感命令不入历史 |
| 量产后门 | 421 编译开关剔除 |
| USB-JTAG 无输入 | 422 关二级口 |
| monitor 冲突 | 423 串口归属 |


### 9.36 ESP-IDF 6.x 迁移（424–465，源：idf-migration-v6.md）
只在目标版本是 6.x（或从 5.3.1 升上去）时查本节；同样的症状出现在 5.3.x 上先查 §8 与前面各节。
| 症状 | 编号 |
|---|---|
| 旧驱动头文件找不到 | 424 驱动头迁移 |
| REQUIRES driver 仍缺 gpio.h | 425 组件拆分 |
| I2C 探测一直在线 | 426 NACK 返回码 |
| 唤醒原因判断错 | 427 单唤醒源 |
| GPIO 唤醒 API 未声明 | 428 改名 esp_sleep |
| VFS 满屏弃用告警 | 429 ctx 回调 |
| tcgetattr 未定义 | 430 TERMIOS 默认关 |
| 擦写期间变慢 | 431 IRAM 默认 |
| SPI IN_IRAM 不生效 | 432 依赖 FREERTOS_IN_IRAM |
| stdin 重定向失效 | 433 Picolibc 全局流 |
| assert 副作用消失 | 434 ASSERT_NDEBUG_EVALUATE |
| 全局构造顺序反了 | 435 init_array |
| NVS 加密未生效 | 436 HMAC + FLASH_ENCRYPTION |
| mbedtls_sha256 链接失败 | 437 Mbed TLS 4.0 |
| ESP-ECDSA 旧函数（ecdsa_alt.h）未定义 | 438 硬件加密走 PSA |
| esp_eth_mac_new_w5500 未声明 | 439 以太网组件外移 |
| 二次 esp_wifi_init 失败 | 440 行为变更 |
| ESP-NOW 回调签名不匹配 | 441 send_info |
| esp_wifi_config_espnow_rate 未声明 | 442 API 删除 |
| cJSON.h / mqtt_client.h 找不到 | 443 组件外移 |
| xTaskGetAffinity / xQueueGenericReceive 未定义 | 444 FreeRTOS 兼容函数删除 |
| flash 后新片运行异常 | 445 快速重烧 |
| efuse 命令要端口 | 446 --port |
| 编码器乱跳 | 447 PCNT 上下拉 |
| 连接中改配置失败 | 448 ESP_ERR_WIFI_STATE |
| 串口读到半帧 | 449 VFS read |
| esp_timer_restart 失败 | 450 未运行 |
| AP_STAIPASSIGNED 弃用 | 451 事件改名 |
| WIFI_BAND_2G_5G 未定义 | 452 频段枚举 |
| 看门狗 0.8 s 才报 | 453 IWDT 800 ms |
| http OTA 失败 | 454 明文 URL |
| 旧 P4 启动异常 | 455 芯片版本 |
| SD 热插拔逻辑错乱 | 456 sdmmc 返回码 |
| SPI 初始化失败 | 457 共享中断标志 |
| 只读 NVS 挂载失败 | 458 readonly 标记 |
| TLS 证书校验失败 | 459 set_hostname |
| 读不到 PSA 密钥 | 460 持久格式 |
| link_estab 未定义 | 461 NimBLE |
| 蓝牙改名编译不过 | 462 设备名 API |
| key_mgr 找不到 | 463 Key Manager |
| ESP-NOW 长帧收不到 | 464 1470 上限 |
| 以为 legacy TWAI 被删而重写；C5 / H4 / S31 链接报 `twai_driver_install` 未定义 | 465 旧驱动只是弃用 |
