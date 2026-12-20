# 已知坑清单（种子版，按使用逐步实测补充）

> 何时读：编译/烧录/运行出现任何异常症状，按关键词先来本表对号入座；报文→编号映射见 symptom-quickref.md。
> 状态：知识沉淀（#1–35 对齐官方文档、#82–93 源自用户提供的《ESP32 软件开发避坑手册（量产级）》文档，均未上板实测；**#36–81、#94–223、#227–250 源自已上板工程**（用户提供的真实硬件运行项目，含 MicroPython 商用工程、Modbus 主机库、BLE 小程序外设、POV 风扇屏、ESP32-CAM 双机小车、Wi-Fi NAT 中继路由、IoT 浇水控制器、ESP-IDF 摄像头图传、力反馈旋钮、多 App 模拟器掌机、量产烧录分发包、写字机闭环运动平台与 LTE 短信寻呼机）；#224–226 为 SPI 屏驱动类（文档对齐+库内工程聚合，未逐款复测）；#251–256 消费云控/巴法云源自用户提供的工程（上板状态未核实，坑为源码转写）；#257–266 以太网 RMII/SPI 与 #267–278 USB-OTG/TinyUSB 为 espressif 官方仓库源码精读，#279–300 ESP-NOW Mesh 组网（FDRS）为社区仓库源码精读，#301–320 量产安全类（Secure Boot V2 / Flash Encryption / NVS 加密 / eFuse / RMA）为 esp-idf examples/security 与 esp_secure_cert_mgr 官方源码精读，#322–335 IDF 轨 NimBLE/GATT 为 esp-nimble 官方源码精读，#336–348 ULP 协处理器与 #349–357 经典蓝牙 A2DP 与 #358–373 esp32-camera 驱动为 espressif 官方/组件源码精读，均未上板复测；#424–465 ESP-IDF 6.x 迁移类转写自 v6.1.1 源码树内的官方迁移指南与各版本 release notes（5.4–6.1.1），关键条目已对 v6.1.1 头文件与 Kconfig 复核，未在 6.x 工具链下编译实测。API/报文对齐 ESP-IDF 5.3.x / arduino-esp32 3.x 官方文档）

条目格式：`编号. 症状 | 根因 | 修法`（表格呈现）。编号稳定，实测补充只追加不改号。

## 启动类（1–6）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 1 | 反复重启，日志含 `Brownout detector was triggered`，多发生在 WiFi TX / 上电瞬间 | 供电不足：TX 峰值电流 200mA 级（手册典型值）令电压跌破 brownout 阈值 | 5V≥2A 电源；短粗 USB 线；模块 VCC 近端加 ≥470µF＋0.1µF 电容；不经长排线/面包板弱轨供电 |
| 2 | classic esp32 上电不启动或复位循环；GPIO12(MTDI) 外围被拉高而模组 flash 为 3.3V | GPIO12 是 strapping 脚：启动采到高电平 → VDD_SDIO=1.8V，3.3V flash 读失败 | 硬件保证上电时 GPIO12 为低；根治可烧 eFuse：`espefuse.py --port COMx set_flash_voltage 3.3V`（不可逆）；排查时先断开该脚外设 |
| 3 | strapping 脚当普通 IO 用后无法启动 / 进不了应用 / 下载模式行为怪 | 启动时刻采样：classic=GPIO0/2/4/5/12/15；S3=GPIO0/3/45/46；C3=GPIO2/8/9 | 对照 datasheet strapping 节；外围默认电平须兼容启动需求；能不用就不用；GPIO0/BOOT 复用保留按键 |
| 4 | C3/S3 无法烧录或偶发进下载模式 | 下载模式靠 strapping：C3=GPIO9（BOOT 键）、S3=GPIO0，复位时保持低 | 烧录时按住 BOOT 再按 EN；外围勿拉低 GPIO9(C3)/GPIO0(S3)；C3 的 GPIO8、S3 的 GPIO46 影响 ROM 日志/JTAG 选择，保持默认电平 |
| 5 | 烧录成功但 boot loop / 分区相关报错 / 应用起不来 | menuconfig Flash Size 与实片不符，分区表超容量或偏移越界 | `idf.py menuconfig` → Serial flasher config → Flash Size 对齐实片（4/8/16MB）；自定义分区表核对总大小；换板必查 |
| 6 | 按 datasheet 选的脚在板上无信号 | 模组只引出部分 GPIO；flash/PSRAM 专用脚不可用（classic GPIO6–11；S3 GPIO26–37 视模组；C3 GPIO11–17） | 一切以模组/开发板手册为准选脚，不按裸芯手册；先确认引出与默认上下拉 |

## 看门狗类（7–10）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 7 | 运行数秒后 `Task watchdog got triggered...`（TAG task_wdt），点名业务任务 | 长忙循环不让出 CPU；任务 WDT 默认 5s（CONFIG_ESP_TASK_WDT_TIMEOUT_S） | 循环内 `vTaskDelay(pdMS_TO_TICKS(10))` 或拆片处理；无须监视的任务不要 esp_task_wdt_add |
| 8 | `Guru Meditation Error: Core  0 panic'ed (Interrupt wdt timeout on CPU0)` | ISR 执行过长（默认约 300ms，CONFIG_ESP_INT_WDT_TIMEOUT_MS）或关中断太久 | ISR 只置标志/发队列，处理移到任务；ISR 及其常量加 IRAM_ATTR；缩短临界区 |
| 9 | Arduino loop() 长忙等后 TWDT 报 IDLE0，正在运行任务是 loopTask | loop() 不返回也不 delay，IDLE0 被饿死（task WDT 检查 IDLE 任务） | loop() 内加 delay(0)/yield()；重活移独立任务 |
| 10 | 高优先级任务常驻后 TWDT 报 IDLE0/IDLE1 | 优先级高于 0 的任务不让出，IDLE 饿死 | 同 7；勿用关 CONFIG_ESP_TASK_WDT_CHECK_IDLE_TASK_CPU0/1 掩盖 |

## 中断类（11–15）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 11 | NVS/flash 写入（nvs_commit、分区擦写）瞬间偶发 `panic'ed (Cache disabled but cached memory region accessed)` | flash 擦写时 cache 禁用，ISR 代码/常量在 flash 中被取指 | ISR 及其调用的全部函数加 `IRAM_ATTR`；注册中断用 `ESP_INTR_FLAG_IRAM`；ISR 内不碰任何驻 flash 的 API |
| 12 | ISR 里 printf/ESP_LOG 后死机、丢日志或时序乱 | 日志走 UART 驱动＋flash 内字符串，非 ISR 安全且阻塞 | ISR 只记码值/写环形缓冲，由任务打印；必须现场输出用 ESP_DRAM_LOGE（仍阻塞，慎用） |
| 13 | ISR 里调 FreeRTOS/驱动 API 随机崩溃或断言 | 用了任务级 API（xQueueSend/vTaskDelay 等） | 全换 FromISR 版（xQueueSendFromISR…）；ISR 禁止任何阻塞调用 |
| 14 | ISR 触发后任务迟迟不执行、唤醒延迟不稳 | 漏 portYIELD_FROM_ISR，唤醒要等下个调度点 | 传 pxHigherPriorityTaskWoken，ISR 末尾 `if (woken) portYIELD_FROM_ISR();` |
| 15 | ISR 修改的标志任务里读不到/读到旧值 | 共享全局非 volatile，被编译器缓存进寄存器 | 标志声明 volatile；读改写/多字节共享量用 portENTER_CRITICAL 或原子操作；复杂数据走队列 |

## 外设类（16–21）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 16 | 开 WiFi 后 ADC2 通道读失败，关 WiFi 恢复 | classic/S3 的 ADC2 与 WiFi 射频共用，WiFi 启用期间被占 | 模拟采集一律用 ADC1：classic GPIO32–39、S3 GPIO1–10；C3 基本无此冲突（以 datasheet 为准） |
| 17 | LEDC 无输出或频率不对，代码看似没错 | freq × 2^duty_resolution > LEDC 时钟（APB 80MHz）时 ledc_timer_config 返回 ESP_ERR_INVALID_ARG，未检查则无声失败 | 检查返回值；上限速记：8bit→312.5kHz、10bit→78.1kHz、16bit→1.22kHz；降分辨率或降频 |
| 18 | I2C hang：调用超时/一直 BUSY，SDA 被从机拉低不放 | 主控复位时从机停在传输中途，等时钟继续输出 | 9 个时钟脉冲恢复＋手工 STOP（下方代码）；预防：4.7k 上拉、上电时序、驱动层超时自动恢复 |
| 19 | UART 收长数据偶发丢段/粘包 | rx ring buffer 太小或读不及时，溢出丢字节 | uart_driver_install 加大 rx_buffer（如 2048）；事件驱动及时 uart_read_bytes；会话切换前 uart_flush_input |
| 20 | classic GPIO34–39 当输出无电平，也配不了上下拉 | input-only 引脚，无内部上下拉（datasheet） | 只做输入；需要偏置用外部电阻；输出需求换脚 |
| 21 | S3/C3 程序复用 GPIO19/20（S3）、GPIO18/19（C3）后下载与串口日志消失 | 这四脚是 USB-JTAG/USB-Serial 默认功能脚 | 不要占用；确要复用需改外置 USB-UART 或 OTG，并记录恢复手段（按 BOOT 进下载模式） |

18 的总线恢复代码（两脚须先脱离 I2C 外设，总线有上拉）：

```c
void i2c_bus_recover(gpio_num_t scl, gpio_num_t sda) {
    gpio_set_direction(scl, GPIO_MODE_OUTPUT_OD);
    gpio_set_direction(sda, GPIO_MODE_INPUT);            // 释放 SDA 观察从机
    gpio_set_level(scl, 1);
    for (int i = 0; i < 9 && !gpio_get_level(sda); i++) {
        gpio_set_level(scl, 0); esp_rom_delay_us(5);     // 打时钟直至 SDA 释放
        gpio_set_level(scl, 1); esp_rom_delay_us(5);
    }
    gpio_set_direction(sda, GPIO_MODE_OUTPUT_OD);        // 手工 STOP：SCL 高时 SDA 拉低再释放
    gpio_set_level(sda, 0); esp_rom_delay_us(5);
    gpio_set_level(sda, 1);
}
```

## 内存类（22–25）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 22 | 任务跑一段后随机 Guru(Load/StoreProhibited) 或 `***ERROR*** A stack overflow in task xxx has been detected.`，STM32 迁移代码高发 | xTaskCreate 栈参数在 ESP-IDF 单位=字节；STM32 习惯按字（×4），实际只给了 1/4 | 直接写字节数（常规任务 4096 起）；uxTaskGetStackHighWaterMark 调优；勿关栈溢出检测 |
| 23 | 大缓冲 malloc/ps_malloc 返回 NULL，模组明明带 PSRAM | menuconfig 未启用 PSRAM 或未选 SPIRAM_USE_MALLOC | Component config → ESP PSRAM 启用并选用途；代码用 heap_caps_malloc(size, MALLOC_CAP_SPIRAM)（ps_malloc 为兼容别名）；启动日志确认 esp_psram: Found…MB 字样 |
| 24 | SPI/I2S/摄像头等 DMA 传输失败或数据花 | DMA 缓冲放 PSRAM（默认不可 DMA）或地址/大小不对齐 | heap_caps_malloc(size, MALLOC_CAP_DMA)；按外设要求对齐（常 4 字节倍数）；S3 个别外设经 EDMA 可入 PSRAM 但有约束，以官方文档为准 |
| 25 | esp_timer/esp_event/MQTT 事件回调里做耗时 IO 后：定时漂移、事件不派发、MQTT 假死 | 回调运行在 esp_timer 任务/事件循环/MQTT 客户端任务上下文，一阻全链卡死 | 回调只置标志/入队，业务放专用任务；回调保持 µs~ms 级 |

## 网络类（26–28）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 26 | esp_wifi_init 失败，日志/返回值含 0x1101（ESP_ERR_NVS_NOT_INITIALIZED） | 未先 nvs_flash_init，或自定义分区表缺 nvs 分区 | app_main 先 `nvs_flash_init()`；遇 NO_FREE_PAGES/NEW_VERSION_FOUND 则 nvs_flash_erase 后重试；分区表保留 data/nvs；esp_wifi_init 亦可能报 ESP_ERR_WIFI_NVS（0x3001），以 esp_err.h 为准 |
| 27 | 路由器断电/重启后设备永不重连，重启才恢复 | 未在 WIFI_EVENT_STA_DISCONNECTED 中重新连接 | 回调里 esp_wifi_connect()＋退避（重试上限后 stop、定时重启连接）；WIFI_EVENT_STA_START 里首次 connect；回调内不阻塞 |
| 28 | MQTT 长 payload 截断/收不到大消息 | esp-mqtt 默认 buffer_size 约 1024 字节，超长即截断/失败 | esp_mqtt_client_config_t 设 buffer.size / out_buffer.size ≥ 最大消息＋协议头余量 |

## 低功耗类（29–30）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 29 | 深睡醒来输出电平漂移、外设误动作（如继电器抖） | 深睡掉电后 IO 保持失效，未做 hold | 睡前 gpio_hold_en()；非 RTC 脚（S3/C3）再 gpio_deep_sleep_hold_en()；唤醒后 gpio_hold_dis() 再操作。详见 power-and-sleep.md |
| 30 | 深睡被随机唤醒/唤醒统计异常 | 唤醒脚悬空受干扰；深睡下内部上下拉不可靠 | 唤醒脚加外部 10k 级上/下拉；核对是否 RTC GPIO；用 esp_sleep_get_wakeup_cause() 统计验证 |

## 工具链类（31–35）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 31 | 换 target（esp32↔esp32s3↔esp32c3）后大量诡异编译/配置错误 | sdkconfig/build 残留旧 target 配置 | `idf.py fullclean` 后 `idf.py set-target <target>` 重新生成；勿跨 target 复制 sdkconfig |
| 32 | 烧录报串口打不开 / PermissionError(13, 拒绝访问) | idf.py monitor 或串口助手占用 COM 口 | monitor 内 Ctrl+] 退出再 flash；或 `idf.py flash monitor` 一条龙；排查占用进程 |
| 33 | Windows 构建随机失败/工具链报路径错 | 工程或 IDF 路径含中文/空格（用户名含中文同理） | 全链路径纯 ASCII 无空格（如 C:\esp\…）；用户名含中文时工程移出用户目录 |
| 34 | arduino-esp32 2.x→3.x 升级后 ledcSetup/ledcAttachPin「未定义」编译失败 | 3.x 重写 LEDC API，channel 概念隐藏 | `ledcAttach(pin, freq, res)` 替代 ledcSetup＋ledcAttachPin；`ledcWrite(pin, duty)`；`ledcDetach(pin)`；其余差异对照 3.x API 手册 |
| 35 | Keil/MDK 迁来源码注释乱码、字符串长度异常 | 文件编码 GBK，工具链按 UTF-8 | 全部转 UTF-8；新文件统一 UTF-8；中文字面量按 3 字节/字参与 sizeof |

## 实战项目类（36–53）

源自三个**已上板工程**的源码审计（症状标签：【BLE HID】=Keybrick C3 BLE 键盘；【飞控】=Flix 四旋翼；【IoT 网关】=yihong-iot MQTT 网关），模式详解分别见 ble-hid-arduino.md / realtime-control.md / iot-gateway-patterns.md。条目来自已运行项目的真实故障记录；未经本机复现，跨平台/跨版本表现仍需按条目内建议实测。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 36 | 【BLE HID】BLE 键盘断连（手机切走/超时）后手机再也搜不到设备 | onDisconnect 回调里没重启广播，从机只广播一次 | onDisconnect 里 `BLEDevice::getAdvertising()->start();`（经典库与 NimBLE 同理）；断连事件是常态不是异常，必须处理 |
| 37 | 【BLE HID】HID 报告在这台手机生效、换一台失灵 | 报告描述符 REPORT_ID 约定与系统栈实现不一致 | 描述符/发送两侧统一"键值不带 REPORT_ID 前缀"（keyArray[0]=modifier 起）；跨 iOS/Android/Windows 实测后再定稿 |
| 38 | 【BLE HID】电子节拍器/周期任务越跑越偏，BPM 实测偏低 | 每拍用 `delay(beatMs)` 对齐：执行耗时叠加进周期 | 增量法：`nextBeat += beatMs;` 循环条件 `while (millis() - lastBeat < beatMs) yield();` 或到点即发，误差不累积 |
| 39 | 【BLE HID】按键按一下、对端连发多次 | 双读去抖只判电平稳定，没判状态沿（按下→抬起各触发一次逻辑） | shouldSend 一次性标志：按下沿置位、发送后清；isReleased 检测抬起沿才允许下次 |
| 40 | 【BLE HID】普通键正常、媒体键（播放/音量）无效 | Consumer Control 用法被塞进键盘报告数组 | 媒体键走独立 Consumer 报告（独立 REPORT_ID 的 16bit 位图描述符），与键盘报告分开发送 |
| 41 | 【BLE HID】GPIO 模拟 I2C 驱动 OLED 花屏/半屏 | 软 I2C 无 ACK 检查、无开漏配置，时序错也当成功 | 换硬件 Wire（C3: GPIO8=SDA/GPIO9=SCL 默认），或软 I2C 开漏+每字节查 ACK，失败重试 |
| 42 | 【BLE HID】长按切换输入模式后，原模式按键持续"卡住" | 切走时没发全零报告，对端仍持有旧按下状态 | 任何模式切换/休眠前先发全零空报告（release all），再停发送 |
| 43 | 【飞控】换 IMU 芯片或改安装朝向后，姿态疯转/一发油门就翻 | 机体坐标系映射 rotateIMU 是单行硬编码，换硬件后轴/符号全错 | 按新 IMU 的轴映射改那一行；物理验证：平放 z≈+1g、机头抬起 pitch 符合定义，再上桨 |
| 44 | 【飞控】飞行中调参（写 NVS/Preferences）瞬间姿态抽动、掉高 | NVS 写是毫秒级阻塞 flash 操作，卡进 1kHz 控制环丢拍 | 飞行状态（motorsActive()）禁写 NVS，参数落地统一 disarm 后或地面保存；脏标志 1Hz 批量化 |
| 45 | 【飞控】电机启动/加油门瞬间整机复位循环，日志报 brownout | MOSFET 浪涌拉垮电源触发欠压复位 | 硬件优先：电源余量、加粗地线、母线电容；软件最后手段 `REG_CLR_BIT(RTC_CNTL_BROWN_OUT_REG, RTC_CNTL_BROWN_OUT_ENA)` 关欠压复位（掩盖不解决，仅隔离测试用） |
| 46 | 【飞控】testMotor/单电机测试时转时不转 | LEDC 改占空撞上当前周期未结束，占空丢失（arduino-esp32 #5306） | 改写占空前 `delay(50)` 等当前 PWM 周期走完；或用 ESP32 LEDC 硬件的 duty 更新语义（见 #34 的 3.x API） |
| 47 | 【飞控】地面站（QGC）连不上飞控 WiFi | AP+UDP 14550 用广播包，部分 GCS 不发首包触发不了下行 | 连 Drone_WiFi 后在 QCG 手动指定/触发通信（先发包改单播对端 IP），或固件侧定期广播心跳 |
| 48 | 【飞控】悬停缓慢漂移，越飞越歪 | 空中仍在用加计校正姿态：加计含运动加速度，偏置被错误吸收 | landed 判定（!motorsActive() 且 \|accNorm−1g\|<10%）才校正；起飞前静止 ≥2s 完成陀螺 bias 校准 |
| 49 | 【IoT 网关】PubSubClient 发大 JSON（>256B）总失败，publish 返回 0 | PubSubClient 默认缓冲 256B，超长 MQTT 包被静默截断/拒发 | `setBufferSize(≥最大消息+512B)`；发送前长度预检，超限拒发并记录，勿截断硬发 |
| 50 | 【IoT 网关】MQTT connected()==true 但服务器没收到（publish 假成功） | TCP 半开（服务器重启/NAT 超时无 RST），QoS0 无确认 | 发布防御四连：发前查连接+就地重连、长度预检、失败重连重发一次、置脏标志下轮复查；不丢数据靠应用层 guid 回执 |
| 51 | 【IoT 网关】设备连续运行 49.7 天后心跳/TTL 全错乱 | millis() 回绕；绝对值比较或 millis()/1000 存的 TTL 跨回绕点全错 | 周期判断一律无符号差值 `(now - last) >= period`；持久化 TTL 用 esp_timer_get_time()/RTC，不用 millis |
| 52 | 【IoT 网关】服务器拒收深嵌套多空字段 JSON，纯文本却能发 | 对端模型校验严格：空字符串字段解析失败、嵌套层级超出模型 | 上行降级平面格式；空字段发 `null` 不发 `""`（时间戳类尤其）；发出前 deserializeJson 回读自验 |
| 53 | 【IoT 网关】域名解析正常、浏览器能开，MQTT 就是连不上 | DNS 缓存陈旧/解析超时指向错误 IP | WiFi.hostByName 预解析→WiFiClient TCP 探活→探活成功即 `setServer(IP, port)` 绕过域名，故障段定位进日志 |

## 传感器类（54–61）

源自 heart-rate-spo2-master（MAX30102，已上板工程；寄存器语义以 MAX30102 datasheet 为准）。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 54 | 【MAX30102】MicroPython 固件 + PC 算法，指位 Fin 恒 0、永远"未检测到手指" | init.py:581-583 读数 `>>pulse_width`（411µs 时=3）使数值÷8，低于 PC 端 ir>150000 阈值（该阈值基于 SparkFun 18bit 不移位量纲） | 删移位保持 18bit 原始量纲，或按固件区分阈值；跨固件对接先对同一手指采一组数对量纲 |
| 55 | 【MAX30102】I2C 无 ACK / Arduino 循环打印 "Sensor connection failed!" | 接线错（README 两套 ESP32 引脚：Arduino=C3 的 IO8/IO9，MPY=IO10/IO6）/无上拉/地址非 0x57；且代码不自检：check_part_id 无人调用、scan() 结果被丢弃（init.py:526-529） | 初始化前 `scan()` 应见 87(0x57) 再继续；核对上拉（以模块原理图为准）；失败即停并报错，勿带病运行 |
| 56 | 【MAX30102】波形断续、脉冲"缺拍" | MPY check() 每次只读 1 样本 + OVF(0x05) 从不读 + rollover 覆盖 + 软件队列仅 4 深（init.py:156,684），主循环稍慢即溢出丢样 | 批量读完 WR−RD 全部样本、每轮检查 OVF 计数、加大软件队列；50Hz 有效率下主循环节拍必须 <20ms |
| 57 | 【MAX30102】BPM 数值乱跳、偶发尖峰 | AMPD 找峰作用于未滤波 red 序列（运动伪影直接成峰），BPM 用单个 RR 间期折算（Max_30102.py:72-82），10 点均值压不住野值 | 滤波后找峰（或 AMPD 后加间期合理性窗），BPM 用最近 N 个 RR 中值而非单个；显示层再做平滑 |
| 58 | 【MAX30102】SpO2 周期性跳 0 | AC/DC 取窗口 max/min 对窗长和伪影敏感，出界(>100/<0)整体置 0（Max_30102.py:58-65） | 仅 Fin=1 且 data_valid 才计算；逐样本剔野（与中值偏离>阈值丢帧）；窗长覆盖 ≥2 个完整搏动 |
| 59 | 【MAX30102】自改采样率/平均后心率血氧全乱 | PC 端窗口固定 120 样本、滤波 Wn=0.1/0.3 是相对 Nyquist 的归一化频率，隐含"有效 50Hz"假设 | 固件保持 50Hz 有效输出（sps/avg 不变），或 PC 按 time 戳重采样并同步改 Wn 与窗口 |
| 60 | 【MAX30102】SpO2 大幅偏离而心率正常 | 样本字节序 LED1(Red)3B+LED2(IR)3B 接反使 R2 分子分母互换（Max_30102.py:62）；init.py:42-43 注释把 0x0C/0x0D 红外标反更易误导 | 以 datasheet 核对 0x0C=Red、0x0D=IR；实测区分：红光手指吸收随搏动更明显/遮挡单 LED 验证通道 |
| 61 | 【MAX30102】噪声大、数据漂、模块发热 | 亮度 150≈29mA/通道、双 LED 峰值叠加，供电与去耦不足（仓库未写供电规范） | 3.3V 稳压+去耦以模块原理图为准；先降亮度（如 60）验证噪声是否随电流下降；连续应用加采集间隔降功耗 |

## 语音 AI 类（62–71）

源自 xiaozhi-esp32（已上板工程；上游 github.com/78/xiaozhi-esp32）。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 62 | 【语音 AI】xiaozhi-esp32 编不过 / 组件 ABI 报错，或 C3 上 v6.1 tag 固件 Wi-Fi 初始化失败 | 项目强制 IDF≥6.0.1（推荐 release/v6.1 分支，不支持 5.x）；v6.1 发布标签在 C3 有 Wi-Fi init 失败（官方 #2344） | 装 IDF 6.x 用分支不用 tag；切 SDK 后 `git submodule update --init --recursive` + 重新 export + `idf.py fullclean`（README_zh.md:17,121） |
| 63 | 【语音 AI】4MB flash 设备永远收不到 OTA 更新 | partitions/v2/4m.csv 只有 factory 无 ota_0/1；MarkCurrentVersionValid 跳过 factory 分区 | 换 ≥8MB flash 或 v1 分区表；或引导手动烧录（partitions/v2/4m.csv:6；ota.cc:260-265） |
| 64 | 【语音 AI】无 PSRAM 板唤醒词无效 / 说话卡死 | USE_AUDIO_PROCESSOR depends SPIRAM；AFE 内存/任务栈/唤醒 64KB 环缓全放 PSRAM | 确认板型带 PSRAM（S3/P4/S31 走 AFE）；ESP32/C3 走 LiteAudioEngine 独立 WakeNet（Kconfig.projbuild:1059-1066） |
| 65 | 【语音 AI】对话中途卡死无声，重启才恢复 | 音频发送失败未清空剩余队列，Opus 任务阻塞等满队列→整条输入管线死锁 | 发送路径失败必须清队列（上游 application.cc:253-258 已修）；自定义发送路径同样处理 |
| 66 | 【语音 AI】烧错板型：无声 / 引脚错乱 / OTA 身份混乱 | 每板 config.h 硬编码 I2S/PA 引脚；改已有板引脚破坏 OTA 板身份 | 板目录逐字核对再烧；新硬件复制新板目录+DECLARE_BOARD，勿改已有板（AGENTS.md:29） |
| 67 | 【语音 AI】开着音箱说话唤醒不了 / 自打断 | 无 AEC 硬件时唤醒词被自家喇叭淹没；device AEC 仅白名单板可选；R 通道必须是播放参考而非第二麦 | 用 BOX 系列等带参考通道硬件（AUDIO_INPUT_REFERENCE）；或关播放再唤醒；AEC 关时用 AutoStop 听音模式（Kconfig.projbuild:1068-1081） |
| 68 | 【语音 AI】WebSocket 一直连不上，日志 "No websocket section found" | ws/mqtt 配置由 OTA 接口 HTTP 响应下发并写 NVS；CONFIG_OTA_URL 错或网络不通→无配置→回退默认 MQTT | 核对 ota_url 与 Device-Id/Token；抓 OTA 响应确认 websocket 节点存在（ota.cc:56-63,180-199） |
| 69 | 【语音 AI】device AEC 与 server AEC 同开直接编译失败 | 二者互斥，`#error` 显式拦截 | 只开一个；AEC 能力在 hello 的 features.aec 里协商（application.cc:28-36） |
| 70 | 【语音 AI】4G 板（ML307）收事件再发数据死机/无响应 | 模组 AT 事件任务上下文内禁止再发起发送 | 回调一律 Schedule() 到主任务再发送；心跳靠 MQTT keepalive 不自造（websocket_protocol.cc:161-170） |
| 71 | 【语音 AI】MCP 工具调用偶发不响应 | 工具数量超限/未按服务端 prompt cache 建议前置排列，被服务器静默丢弃 | 控制工具数量、常用工具前置；注册工具与 GetDeviceStatusJson 状态对齐（mcp_server.cc:29-31） |

## 电机控制类（72–81）

源自 Skythinker foc-wheel-legged-robot（已上板工程；上游 gitee.com/skythinker/foc-wheel-legged-robot；证据为 esp32-controller\software\src\main.cpp 行号）。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 72 | 【电机】总线一次异常（短路/强干扰）后 CAN 节点永久静默，重启才恢复 | `alerts_enabled=TWAI_ALERT_NONE` 且从不检查 bus_off，无 `twai_initiate_recovery()` | 启用 TWAI_ALERT_BUS_OFF 告警，触发后 recovery+`twai_start()`；周期查 `twai_get_status_info().state`（main.cpp:280-286,301） |
| 73 | 【电机】蓝牙遥控断连后机器人沿最后指令继续行驶 | onDisconnect 只重启广播，无指令超时；speedCmd/yawSpeedCmd 保持旧值 | 断连回调或 >500ms 无 0xAA 帧即清零速度/偏航指令（main.cpp:764-768） |
| 74 | 【电机】每换一块板都要手改源码重烧 | IMU 零偏 6 个 int 硬编码（accel −668/−1632/998，gyro 283/80/42），标定函数被注释 | 上电静止自校准（均值法）+ NVS 存储零偏（main.cpp:392-400） |
| 75 | 【电机】角速度读数整体偏小约 8 倍/姿态发散 | 按 16.4 LSB/(°/s)（±2000dps）换算但未调 `setFullScaleGyroRange`，库默认可能是 ±250dps | 初始化显式设 `MPU6050_GYRO_FS_2000`；换算系数必须与实际量程档一致（main.cpp:346-348） |
| 76 | 【电机】跌倒后保护分支卡死不退出、也不复位 | `while(PROTECT_CONDITION)` 无超时，IMU/CAN 停更则条件永真；esp_task_wdt 只 include 从未注册 | 保护等待加超时与退出路径；电机类任务显式 `esp_task_wdt_add()`（main.cpp:671-676,18） |
| 77 | 【电机】控制环偶发用到半更新的传感器数据，抖动无规律 | motor.angle/speed、imuData 由 CAN/IMU 任务写、Ctrl_Task 读，无临界区/锁 | portENTER_CRITICAL 快照或序列锁；多字节共享量禁止裸读写（main.cpp:195-196 vs 553-556） |
| 78 | 【电机】电池低压后输出突然变弱/行为突变 | `sourceVoltage<8V` 判无效后置假值 12 → motorOutRatio 按满电算偏小 | 低压直接停机报警，不伪造电压值（main.cpp:858-860） |
| 79 | 【电机】端到端控制延迟抖动大，最坏 >6ms | 指令 2ms 任务 + 反馈 2ms 轮询 + 250Hz 控制环三级串行叠加 | 反馈进控制环内联读取，或提 CAN 接收任务优先级（main.cpp:239,286,699） |
| 80 | 【电机】BLE 调试帧可任意读写设备 RAM，量产有安全隐患 | 0xDB Linkscope 帧仅地址段限制无鉴权；GATT 无加密未配对（SMP 使能但没用） | 量产关闭调试特征；或白名单地址段+强制配对加密（main.cpp:800-803；debug.c:11） |
| 81 | 【电机】上电后约 5s 无响应，用户误以为已就绪 | setup() 先 `vTaskDelay(5000)` 黑窗，期间无 CAN 输出 | 上电用 LED 明示状态；延时期间打日志（main.cpp:878-880） |

## 量产手册类（82–93）

源自用户提供的《ESP32 软件开发避坑手册（量产级）》文档（文档沉淀，未上板实测；详见 [production-readiness.md](production-readiness.md)）。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 82 | 【量产】总空闲内存够却 malloc 失败（如空闲 120KB 申请 32KB 失败）；运行越久越容易失败 | 内存碎片：最大连续块不足（largest_free_block 仅 8KB 级）；频繁 JSON/分包/OTA 缓冲反复申请释放 | 固定缓冲静态分配/内存池；减少运行时创建任务与队列；定时打印 heap_caps_get_info() 盯 largest_free_block |
| 83 | 链接错误 `section '.iram0.text' will not fit in region 'iram0_0_seg'` | 滥加 IRAM_ATTR，IRAM 容量有限 | 只给 ISR 与 flash 写期间运行的代码加；其余靠 cache 命中 |
| 84 | 随机重启/无关任务挂掉/业务数据错乱，找不到原因 | 栈溢出静默踩相邻任务栈/全局/队列；未开检测未测水位 | configCHECK_FOR_STACK_OVERFLOW=2；定期 uxTaskGetStackHighWaterMark，水位 <200 字即加栈 |
| 85 | 解析深层 JSON/遍历目录时崩溃 | 任务栈仅几 KB，递归吃光 | 改迭代或队列化，任务内禁止递归 |
| 86 | WiFi 显示 connected 但 MQTT/云端不通 | 假连接：AP 断流/路由器死机/DNS 失败/服务器不可达 | 双层保活：WiFi 事件+RSSI+重传率 + MQTT keepalive(≈30s)/TCP 心跳 |
| 87 | 弱网下越忙越连不上，最终雪崩 | 无限流：心跳堆积、高频数据猛发 | 心跳未应答不发下一个；数据 QoS0/控制 QoS1；RSSI<−85dBm 降频；OTA 期间限业务报文 |
| 88 | 写 NVS 越用越慢/报 ESP_ERR_NVS_NO_FREE_PAGES | 每次变化即写：磨损+页耗尽 | 变更后延迟写入；写前校验；重要参数加 CRC16 |
| 89 | 启动慢；深睡唤醒后 WiFi 连不上/不稳 | PHY 校准数据未存 NVS，每次启动完整校准 | menuconfig 开启 PHY 校准数据存储到 NVS |
| 90 | 定时唤醒周期越跑漂移越大（可达 ±10%） | 用内部 RC 振荡器做低速时钟 | 电池节点加外部 32.768kHz 晶振 |
| 91 | 弱网 OTA 反复从头下载，永远升不完 | 无断点续传 | 已下载偏移量存 NVS，重连后续传 |
| 92 | 量产设备串口拖慢系统/时序异常；printf 栈溢出 | Debug 日志全开；printf/sprintf 吃栈 | 量产只留 W/E 级，调试日志用 #if CONFIG_LOG_DEFAULT_LEVEL 包裹；启用 Newlib Nano formatting |
| 93 | OTA 途中被配网/重连/复位打断变砖 | 无升级互斥锁 | OTA 中禁配网/频繁重连/系统复位；配网重连期间也禁启动 OTA |

## 教育机器人 / Mind+ 类（94–101）

源自用户提供的已上板工程（瑞龙 ESP32 物联网机器人 Mind+ 扩展库 V0.0.2，含编译产物实证；详见 [mindplus-robot-ext.md](mindplus-robot-ext.md)）。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 94 | 【电机】直流电机啸叫、低速扭矩抖动、H 桥发热大 | MCPWM 初始化 `frequency = 50`（源码注释写 500Hz 也不对）——50Hz 是舵机频率；直流电机 H 桥应 10–20kHz | 频率改 10k–20kHz（超声频段）；50Hz 只留给舵机；代码注释与实现矛盾时以示波器/实测为准 |
| 95 | 【电机】期望「停转滑行」却猛刹一顿顿走，或反之 | `Motor_Speed(0)` 双输出恒高——多数 H 桥双输入同电平=刹车（brake），不是滑行（coast） | 按驱动芯片手册确认双高语义；要滑行用双低（`mcpwm_set_signal_low` 双侧）或 A 路 PWM 归零 |
| 96 | 【FPV】`FpvReadByte()` 偶发返回随机值 | 传入 index>8 时函数无默认返回值（C++ UB）；图形块枚举掩盖了非法值可能 | 补 `default: return 0;`；调用侧对枚举值域封口 |
| 97 | 【FPV】自写校验和照抄 `a^b^c^d^e&0xff` 移植到 uint16 后校验总错 | 运算符优先级：`&` 高于 `^`，只有最后一项被掩码（字节场景碰巧无害） | 加括号写成 `(a^b^c^d^e)&0xff`；位运算混合必加括号 |
| 98 | 【FPV】一键起飞/降落命令偶尔丢失 | 命令为脉冲语义：遥控器先置 1 约 1 秒后自动置 0；轮询环阻塞（delay/长任务）超过脉冲窗即错过 | 控制环单圈耗时 <200ms；命令沿检测（1→0/0→1）而不是电平轮询；严禁在 forever/loop 里长 delay |
| 99 | 【Mind+】旧案例 .mp 打开编译后新功能（无头模式/陀螺仪校正）读不到 | .mp 案例文件内嵌**当时版本**的扩展库副本（实测：综合测试.mp 内嵌 V0.0.1 旧库，V0.0.2 才补齐 bit4/bit7 分支）；升级已装扩展不回填旧案例 | 新建案例重新拖积木（引用最新库）；或解包 .mp 替换内嵌扩展目录；发版时在发布日志写明 API 变更 |
| 100 | 【Mind+】同一编码器拖了两个不同模式积木（如单边沿读数+全周期清零），行为只按其中一个走 | 生成器 `addSetup` 按固定键去重：键名硬编码 `attachSingleEdge` 不含实际模式，后注册的 setup 行覆盖先注册的 | 同一对象只用一种模式积木；写扩展时把模式编进键名（`encoder_${pin}_${mode}`）；生成后核对 .ino 的 setup() |
| 101 | 【电机/编码器】Arduino core 3.x 或升 IDF 5.2+ 后编译出 deprecation 警告，或新工程找不到 `mcpwm_init` | legacy 驱动（`driver/mcpwm.h` 的 `mcpwm_init/mcpwm_set_duty` 系、`driver/pcnt.h`）在 IDF 5.2+ 标记弃用，新 API 是 `driver/mcpwm_prelude.h`（mcpwm_new_timer/operator/comparator）与 `driver/pulse_cnt.h`（pcnt_new_unit/channel） | 存量库锁版本继续用 legacy（IDF 5.x 仍可编译，IDF 6.0 起移除）；新写代码按官方迁移指南用新 API；以官方文档为准 |

## MicroPython 商用工程类（102–115）

源自用户提供的已上板商用工程（env-controller v1.5.1-beta，ESP32-S3 N16R8 自编译 MicroPython v1.28；详见 [micropython-env-controller.md](micropython-env-controller.md)）。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 102 | 【MP/Web】microdot 保存大配置（>16KB）静默失败，小配置正常 | microdot 默认 `Request.max_content_length=16*1024`，超限直接拒收 body 无业务报错 | 启动时设 `Request.max_content_length = 4*1024*1024`；上传接口自检 content-length 并显式报错 |
| 103 | 【MP/固件】整机"卡死"无任何异常日志，网络全断 | MicroPython v1.28 `IOQueue.wait_io_event` 对失效 socket 抛 OSError(EIO) 未捕获，崩溃整个 asyncio 事件循环 | 启动期 monkey-patch IOQueue：重建 poll、只剔失效 fd（app_main.py:32-100 打法）；升级固件关注官方修复 |
| 104 | 【MP/GC】Web/控制周期性卡顿数百 ms | 堆耗尽才触发一次大 GC（曾一次释放 7MB）；SD 同步写阻塞 100ms+；`gc.mem_free/alloc` 单次约 15ms 频繁调用 | `gc.threshold(4*1024*1024)` 小步 GC；心跳/请求路径不落 SD、不 `gc.collect`；内存统计 30s 采一次 |
| 105 | 【MP/W5500】首次 web 请求后串口刷 `spi transmit failed`，以太网断 | SPI 的 Python 包装对象被 GC 析构，把已交 esp_eth 接管的外设 deinit 了 | 模块级引用（如 `_spi_keep`）钉住底层对象；外设移交 C/底层后 Python 句柄只增引用不析构 |
| 106 | 【MP/RS485】快速从站响应整帧被吞/总线偶死锁 | DE 方向保持用 Python 粗估 +10ms 过长；asyncio 短睡眠被事件循环吞掉，DE 卡高占线 | 时序敏感路径下沉 C 扩展（`de_write` 硬件判定发完立即释放）；Python 路径用同步 `sleep_ms` 不进事件循环 |
| 107 | 【MP/RS485】9600 波特长帧 CRC 失败，只收到 20–21 字节 | 帧空闲判定 10ms < 29 字节帧传约 30ms，且 asyncio 事件循环在字节间插空，提前判帧结束 | FRAME_IDLE_MS 提到 30；按波特率×最长帧算空闲阈值；收完再校验长度+CRC |
| 108 | 【MP/Modbus】写已执行但主机报"从站无响应" | 总线残留污染回显/从站无回显，把回显帧或静默当响应判定 | 写响应窗口 0.8s + 无回显判成功 + 四层回显匹配（modbus.py:150-215 打法） |
| 109 | 【MP/Modbus-TCP】压测（~25 连接/s 连断风暴）整机冻结 | `asyncio.start_server` 每连接一任务，任务创建/销毁风暴冻结事件循环 | 单任务轮询非阻塞 socket；连接数上限（6）+ 空闲超时（15s）+ 缓冲上限（2KB）防恶意 length |
| 110 | 【MP/Modbus】u16 寄存器读数 40000 显示成 -25536 | 解析层对所有 datatype 统一做符号扩展 | datatype 区分：仅 s16/s32/int 符号扩展，u16/u32 不动（sensor_service.py:113-122） |
| 111 | 【MP/asyncio】联动规则里 `await asyncio.sleep(0.01)` 后的动作偶发永不执行 | MicroPython asyncio.sleep 小数秒内部共享单例生成器，并发等待被吞 | 自写 `_sleep_ms`：`ticks_ms` 硬超时 + `sleep(0)` 纯 yield（全项目统一用法） |
| 112 | 【MP/架构】服务读不到板载输入、latest_data 时有时无 | 其他模块 `import main` 重执行 main.py，状态被重置 | main.py 仅 import app_main 并注册 `_sys.modules['main']` 别名；共享态走中间件模块 latest_data |
| 113 | 【MP/OTA】升级"成功"但行为没变，且源码泄露在 flash | import 优先 `.py`：新 `.mpy` 落地后旧 `.py` 仍被加载 | .mpy 覆盖时把同名 .py 同步改 `.upg.bak`；升级校验拒绝明文 .py 入包 |
| 114 | 【MP/MQTT】带用户名密码连 broker 被 RST；断线后永不重连 | umqtt.simple 的 user/password CONNECT 编码 bug；`is_connected()` 曾恒 True 假死 | 自写极简 3.1.1 客户端（分片≤128B）；主循环 0.5s 检测 + 30s 静默重连重订阅 |
| 115 | 【MP/OTA】升级包损坏/被篡改/版本不符直接变砖 | 无校验链：垃圾 tar、明文 .py、.mpy 字节码版本与固件不符都能落盘 | tar 头 checksum + 截断检测 + 路径白名单 + 拒明文 .py + .mpy 头 0x4D 且版本绑定固件 + 旧文件 .bak + 失败自动回滚 |

## Modbus / RS-485 主机类（116–124）

源自用户提供的已上板工程（tiny485-mbrtu v1.0 / ZeroOneLab / MIT，STM32F103ZE+MAX485 已上板运行；ESP32 移植建议为文档新写、未经编译验证；详见 [modbus-rtu-485.md](modbus-rtu-485.md)）。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 116 | 【Modbus】主机每次事务都耗满整个超时（响应 10ms 到也等满 1000ms），CPU 空转；RTOS 下饿死同核低优先级任务甚至触发 TWDT | `mbrtu_wait_data` 定长忙等：`while (now-start < timeout);` 烧满才查一次接收计数，且循环无 yield | 等待循环内轮询 recv_cnt 增长并重置起点（字节间隔判帧完），配合 `vTaskDelay(1)` 让出（见 modbus-rtu-485.md §4.4 改造版） |
| 117 | 【Modbus】读 >29 个寄存器必失败，报 TIMEOUT 而非长度错误 | 0x03 响应=5+2N 字节；64B 缓冲在 `(cnt+len)>=SIZE` 即整包丢弃清零 → cnt==0 → 误判超时；64B 上限仅对应 29 寄存器（库 README 写"≤123"与规范值 125、缓冲上限均不符） | 缓冲按最大响应预算：`SIZE ≥ 5+2N+2`；读数量与 MBRTU_RECV_BUF_SIZE 一起定 |
| 118 | 【Modbus】slave=0 / quantity=0 / 超范围参数照发不误，直到从机回异常帧才暴露 | 错误码枚举定义了 MBRTU_ERR_PARAM，但核心层从不校验入参、从不返回它（文档承诺≠实现） | 调用前自校验：1≤slave≤247（0 仅广播写）、1≤quantity≤125（0x03/04）或 ≤123（0x10） |
| 119 | 【Modbus】传入 lun≥MBRTU_NUM 后内存被静默写坏、随机崩溃 | `mbrtu_recv_handler`/build 系列对 lun 无边界检查，直接索引静态数组越界 | 端口层 switch-default 拦截非法 LUN；或核心层入口加 `lun < MBRTU_NUM` 检查 |
| 120 | 【RS485】IDF 移植后从机偶发收到被截尾的请求帧（末 1–2 字节丢/CRC 错） | `uart_write_bytes` 写入 TX 缓冲即返回，紧跟的 `gpio_set_level(DE,0)` 把尚未上线的帧掐断（STM32 `HAL_UART_Transmit` 阻塞语义掩盖了此问题） | 拉低 DE 前必须 `uart_wait_tx_done`（Arduino 轨用 `MB.flush()`，arduino-esp32 语义为等发送完成）；或改 `UART_MODE_RS485_HALF_DUPLEX` 硬件方向控制 |
| 121 | 【Modbus】长帧/强干扰后连续多轮 CRC 错，之后又自愈 | 接收溢出处理仅清 cnt=0，后续字节照常追加——把当前帧后半段当成新帧起点，重组出错位帧 | 溢出后进丢弃模式：记时间戳，总线静默 >帧间隔（9600 下 ≥30ms）才恢复接收 |
| 122 | 【Modbus】用地址 0 广播写单寄存器（合法用法）却等满超时后报错 | 从机对广播不回响应，主机 wait_data 必超时 | `slave==0` 时跳过等待直接返回；或协议层明确禁用广播 |
| 123 | 【RS485】发送期间自己的接收缓冲出现"幻影数据"，解析永远失败 | DE 与 /RE 分开接（/RE 常使能）时收发器回显自身发送；DE+/RE 绑一起接法则无回显——同一库不同接线行为不同 | 接线统一由一脚控制 DE+/RE；软件侧发送前清接收缓冲（源工程"发送前清缓冲"正是此意）；IDF 硬件 RS485 模式的回显行为以官方文档与实测为准 |
| 124 | 【RS485】每次发送前固定延时 1ms，高频轮询吞吐折损 10%+ | 端口函数 DE 建立延时写死 `HAL_Delay(1)`：收发器建立只需 µs 级；8B 帧@9600 共 8.3ms，1ms 占比约 12% | 改 `delayMicroseconds(10)` 量级；根治用 UART 硬件 RS485 模式（零软件延时、零手动切换） |

## BLE/微信小程序外设类（125–138）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 125 | 【BLE】手机断开（超距/小程序杀后台）后再也搜不到设备，只能断电重启 | GATT 服务端未注册 `BLEServerCallbacks::onDisconnect`，断连后不重启广播，设备永久不可发现 | onDisconnect 内 `BLEDevice::startAdvertising()`（见 ble-weapp-morse-trainer.md §4 修复版） |
| 126 | 【BLE】下发播放长文本后数秒内蓝牙完全无响应，期间命令全部丢失 | `ply:` 命令在 onWrite 回调里直接调阻塞版 `play_code`（逐字符 delay），把 Bluedroid 回调任务卡死 | 回调内只置标志/入队，播放交给独立任务（源工程后来的 `plc:` 另核播放即此意图，旧 `ply:` 未删） |
| 127 | 【GPIO】手动电键未按下却乱触发；把手动键改到别的引脚后完全失效 | `pinMode(pin_key, INPUT_PULLUP)` 被注释掉，GPIO4 的上拉是自动键 `pin_key_da` 初始化的副作用，换引脚后悬空 | 每个用到的输入脚显式初始化自己的 pinMode；不依赖其他模块的初始化顺序 |
| 128 | 【GPIO】按住自动键 di 桩再上电/复位，设备进下载模式、烧录失败 | di 桩接 GPIO0（BOOT strapping）：低电平启动进 bootloader；按键是"拉低"器件，天然冲突 | 按键避开 GPIO0/2/12/15（strapping）；已占用的须保证上电瞬间不被按住并在文档标注 |
| 129 | 【触摸】未触摸时偶发误判按下（读值突降为 0）；换 S3/C3 后 touchRead 编译报错或恒 0 | 经典 ESP32 touchRead 偶发返回 0（源码注释"原因待查"）；S3/C3 无触摸外设；core 2.x 起返回值改经校准、阈值跨版本不可比 | 读值为 0 时二次读防御；跨芯片改 GPIO 按键或 TTP223 类电容芯片；阈值按所用 core 版本实测标定 |
| 130 | 【并发】快速连发 BLE 消息时内容错乱、播放任务串码 | `var_ble_msg`/`var_code_list` 全局 String 无锁：新一次 ble_send_core/新 plc 命令在旧任务读取前覆盖共享缓冲 | 共享消息改队列（StreamSend/FreertosQueue）或局部拷贝后传参；至少加"上一任务未完成不再创建"哨兵 |
| 131 | 【C++】把某处调用改成一参 `ble_send(msg)` 后链接报 undefined reference | 头部声明 `void ble_send(String)` 与定义 `void ble_send(String,String)` 签名漂移，单参版从未定义，长期靠"恰好无人调用"侥幸 | 删未用声明或补定义；同名不同参的重载靠调用点兜底不是设计（见 ble-weapp-morse-trainer.md §3） |
| 132 | 【NVS】设置面板连点几轮后 NVS 写入次数暴涨、寿命无谓消耗 | Arduino EEPROM 模拟层每次 `commit()` 都是整块擦写 NVS 分区；源工程每改一项参数就 write×5+commit 一次，14 项全存=14 次全量 | 改 `Preferences` 键值级 NVS（磨损均衡、按需写入）；或攒批后一次 commit |
| 133 | 【存储】参数 >99999 被静默截断；float 参数存取精度全靠运气 | 定长 5 字符右对齐零填充落盘：`String(1800)` 恰 4 位安全，`String(3.0)="3.00"` 两位小数恰好装下纯属范围运气 | 存储层用二进制定宽（int32/float 原生 4B）或 JSON；文本定长必须先验宽度再落盘 |
| 134 | 【CW】改"字母间隔时长"设置对播放毫无作用 | `play_code` 空格分支 `if(s_split_time*3<80) delay(80); else delay(sp_time*3);`——条件用 s_split_time、延时却用 sp_time（=s_play_u_time），变量错位使 s_split_time 在播放路径失效 | 条件与延时应同源；此类"可配置不生效"靠最小可复现播放用例自测（见 ble-weapp-morse-trainer.md §5） |
| 135 | 【协议】向特征写入含 ≥3 个冒号的异常帧后设备死机/复位 | `ble_op_msg` 冒号分割器 `p++` 无上限、`info[p] += msg[i]` 对 3 元素数组越界写栈 | 解析器对 p 加上界（p >= 3 丢弃或并段）；外设协议必须假定对端可被伪造（异常帧即攻击面） |
| 136 | 【CW】自动键无法实现 iambic（交替补码）节奏，双桨同按只出机械交替 | 自捶用阻塞 `delay(s_u_time)`：按住期间 loop 停转，读不到另一桩状态变化，无从记忆 | 按键采集事件化（轮询+沿检测或中断置标志），时序用 esp_timer/gptimer 周期回调驱动蜂鸣 |
| 137 | 【BLE】想缩短连接间隔降低延迟，写了两个 setMinPreferred 却只生效一个 | `setMinPreferred(0x06)` 后紧跟 `setMinPreferred(0x12)`，后者覆盖前者；两行均出自官方示例的复制粘贴（单位 1.25ms） | 只保留一个目标值；连接参数协商最终以从机（手机 OS）策略为准，设置仅是建议 |
| 138 | 【内存】长时间键入练习后 BLE 发送变慢/偶丢，堆碎片化 | 39 元素 String 码表常驻堆 + `info[p] += msg[i]` 类逐字符 String 拼接高频分配释放；经典 128KB 板不致命，小 RAM/OTA 场景放大 | 码表改 `const char*` 数组；协议解析用定长 char 缓冲；BLE 热路径避免 String（本 skill 纪律 §内存） |

## POV 风扇屏/WS2812 阵列类（139–153）

| 139 | 【显示】POV 屏上传 JPEG 后画面全黑，视频模式却正常 | 亮度缩放 `outData[p]*（j+3)/300` 在 C 里是整数除法，j≤79 时恒为 0；PC 原型 Python 同公式是 float 除法——跨语言移植语义漂移 | 缩放系数先算成 float 再取整，或把除数改成位移/查表；移植数值公式时逐条核对除法语义（见 pov-fan-display.md §5） |
| 140 | 【启动】全新 flash 首次开机直接 Guru/复位，再烧一次同样崩 | littlefs `format_if_mount_failed=true` 格出空文件系统，`fopen("/littlefs/imgarrays")` 返回 NULL 未检查，`fread(NULL)` 崩在 app_main | 所有 fopen 必查返回值；首次启动检测关键文件缺失时进安全模式（黑屏+默认图案）而非裸崩 |
| 141 | 【视频】帧数统计总比实际多一，播放尾部多一帧黑屏/花屏 | `while(!feof(f))` 先判后读：EOF 要在读失败后才置位，末尾空读也 `video_page++`；`video_task` 的 `for(i<video_page-2)` 魔法 -2 就是补偿产物 | 循环条件用 `fread(...) == 48000` 的返回值；删除一切「魔法偏移」补偿，计数与真实读数对齐 |
| 142 | 【MQTT】>1KB 的 MQTT 消息收到的文件永远只有最后一小段/损坏 | esp-mqtt 默认 buffer 1024，大消息分多个 MQTT_EVENT_DATA 事件（current_data_offset/total_data_len）；代码忽略分块字段且每事件 `fopen("w")` 覆盖写，最后分块覆盖前面全部 | 按 `current_data_offset==0` 开文件、追加写、`offset+len==total` 才关；或 `mqtt_cfg.buffer.size` 调大到消息上限（见 pov-fan-display.md §7） |
| 143 | 【MQTT】设备回发大 JPEG 给 APP，APP 收到截断或直接收不到 | `esp_mqtt_client_publish` 单次发 20000B 超出默认 out_buffer，返回 -1 静默丢弃；代码不查返回值 | publish 检查返回值；大文件分片（topic 带序号）或改 HTTP 下发；esp-mqtt 不保证应用层分片 |
| 144 | 【Web】任意人访问 `/readfile?name=../../x` 能读设备任意文件、/delfile 删任意文件 | `name` 查询参数 sprintf 直拼路径零过滤 + 所有 handler CORS `*` 无认证 | 文件名白名单正则（如 `^[0-9]{4}\.jpeg$`）；跨网服务加 token；绝不对外暴露任意路径读写 |
| 145 | 【安全】公网任何人都能遥控你的设备（电机启停/文件增删） | broker 地址+账号密码硬编码在固件源码，同一账密还预填在 APP HTML input value 里；topic 无设备级隔离 | 一机一密+设备随机 ID 进 topic（参考 micropython-env-controller.md §7）；账密绝不进 HTML/源码明文 |
| 146 | 【ISR】高速定时器 ISR（100kHz）CPU 占用异常高；照示例把"秒"传给初始化函数却得到 µs 级中断 | ISR 内 `num % speed` 非幂二模除每 tick 一次；`timer_interval_sec` 形参名与实义（原始 alarm tick）不符，示例注释系统性撒谎 | 模除改递减计数器（`if(--cnt==0){cnt=speed;…}`）；读 API 先看参数换算代码而非参数名 |
| 147 | 【GPIO】输出脚电平抖动/驱动无力，万用表量到中间电平 | `gpio_config_t` 同时 `pull_down_en=1` 且 `pull_up_en=1`，上下拉打架（源工程原样复制） | 输出脚两个都关；输入脚按实际需要开且只开一个 |
| 148 | 【LED】多条 WS2812 灯带用不同 RMT 分频后时序全乱/带间闪烁 | vendored led_strip 组件把 t0h/t1l tick 存全局变量，4 条带共享；同 clk_div 侥幸无害，一旦某条改分频即互相覆盖 | 每条带独立配置实例；IDF 5.x 用官方 led_strip 组件 per-device 配置；魔改第三方组件前先审全局态 |
| 149 | 【显示】POV 显示的红蓝与原图对调（视频/图片均如此，未上板复测，以实物为准） | OpenCV `frame.tobytes()` 是 BGR 序，固件按 (R,G,B) 参数序喂 `set_pixel`，组件再按 GRB 排线——两次换序疑似差一次 | 离线导出前 `cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)`；固件端统一约定并写进数据格式文档 |
| 150 | 【文件】图片存到第 10 页后再也调不出来 | 上传端 `sprintf("000%d.jpeg", page)`：第 10 页存成 `00010.jpeg`；解码端 switch case 10 硬编码打开 `0010.jpeg`——同一编号两套文件名 | 文件名统一 `sprintf("%04d.jpeg", n)` 生成与解析；禁止 switch 硬编码路径与生成式并存 |
| 151 | 【解码】上传 336×256 或 >20KB 的 JPEG 后花屏/堆损坏 | `image_data[20000]` 固定读 20000B 截断大图；`outData=malloc(160*160*3)`、outW/outH 写死 160，非 160×160 图的 rect 增量写出界 | 上传前限制尺寸与体积（PC 端缩放）；或按 tjpgd_prepare 返回的实际宽高分配 outData |
| 152 | 【音频】播放 8kHz/22.05kHz 的 wav 变声快放；某些 wav 头几毫秒杂音 | I2S 速率写死 44100、`data+44` 假定 44 字节标准头，都不解析 wav fmt chunk | 解析 wav 头取真实 sample_rate/data 偏移；或统一离线转码 44100/16bit/mono 再上传 |
| 153 | 【构建】app 分区莫名紧张，1600K 放不下固件 | `EMBED_FILES "123.wav"` 把 455KB 音频链进 app 镜像，而运行时只用 littlefs 里的 music.wav（嵌入版只活在注释代码） | 用户可换资源放文件系统；EMBED 只留 bootloader 必需资产；定期 `idf.py size` 审计各段 |

## ESP32-CAM/双机协处理类（154–165）

| 编号 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 154 | 【双机】STM32 发半行数据（无 `\n`）时网页卡死约 1 秒、控制命令无响应 | ESP32 `while(SerialSTM32.available()) readStringUntil('\n')` 默认 1000ms 流超时：半行数据把整个 loop 拖住，WebServer.handleClient 饿死 | 循环内改逐字节非阻塞读自行拼行；或 `SerialSTM32.setTimeout(10)` 收紧；行协议定长/带超时帧界 |
| 155 | 【双机】换用另一份 uart_comm.c 后 ESP32 网页传感器读数全变 0 | 同仓库两套实现协议漂移：活代码 main.c 轮询+CSV（`SENSOR:25,50,85,100.0`），死代码 uart_comm.c 中断行协议+JSON（`SENSOR:{"temp":25,...}`）；JSON 行的 `{"temp":25`.toInt() 解析为 0 | 单一事实源：删掉死代码或统一一种格式；跨文件协议以实际被调用链为准，写进一份协议文档 |
| 156 | 【双机】按"单字符+换行"协议文档接新对端后命令全部失灵 | ESP32 `SerialSTM32.write(cmd[0])` 只发单字符**不带换行**；能工作纯靠 STM32 轮询版"任何字符立即执行"的语义；行协议端收不到 `\n` 永远不触发 | 协议两端口径写死（帧界定符、是否即时执行）；调试期两端各自 echo 原始字节对账 |
| 157 | 【双机】网页按"松开"返回 ACK:AUTO_TRACK，行为却对 | main.c 的 `A` 分支调 `Servo_Release()`，ACK 文案从旧版 uart_comm.c（CMD_AUTO_TRACK='A'）复制粘贴未改——语义漂移的活化石 | ACK 与动作同源生成（查表驱动）；review 时 ACK 文案与 case 语义对不上即复制粘贴信号 |
| 158 | 【构建】sketch 目录拖着 147KB camera_index.h，编译慢且偶发 UI 相关编译错误 | 官方示例的 app_httpd.cpp+camera_index.h 原样留在工程，但 `startCameraServer()` 从未被调用；Arduino IDE 会编译目录内全部 .cpp | 从示例起步后删净未引用文件；"参考物"要么删、要么进独立库目录，别与活代码同层 |
| 159 | 【烧录】改了 sketch 里的 partitions.csv 无任何效果/仍提示 app 过大 | Arduino 构建不读 sketch 目录的分区表文件，分区由 IDE 菜单选择（本板须 Huge APP 3MB No OTA）；csv 是示例装饰文件 | 删除误导性 csv；文档写明"分区在 IDE 菜单选 Huge APP"；CI 用 fqbn 参数 PartitionScheme=custom 指向仓库级 csv |
| 160 | 【外设】摄像头工程再加 analogWrite/LEDC 后画面撕裂或 PWM 失常 | esp32-camera 的 20MHz XCLK 由 LEDC_CHANNEL_0/LEDC_TIMER_0 合成，被摄像头独占；且 camera_pins.h 的 `LED_GPIO_NUM`(=4) 与用户灯光宏撞名需 `#undef` | 其余 PWM 一律避开 ch0/timer0（LEDC 有 8 通道 4 定时器）；include pins 后按需 undef 撞名宏 |
| 161 | 【启动】热点启动失败后设备"消失"，无任何指示 | `while(1) delay(1000)` 静默停机：无 LED 指示、无重试、无看门狗（Arduino 默认无 TWDT） | 失败路径闪烁板载灯/重启计数（ESP.restart() 退避）；至少 Serial 打印错误码 |
| 162 | 【硬件】想加 SD 卡记录却怎么初始化都失败 | UART2 占 GPIO14/15、闪光灯占 GPIO4——AI-Thinker 的 SD_MMC 引脚组（2/4/14/15）已被瓜分；GPIO15 还是 strapping（boot 输出日志毛刺） | 引脚预算先行：camera(17 脚)+UART2(14/15)+LED(4) 后 SD 已无脚；要 SD 就放弃闪光灯+换 UART 脚或上 S3 板 |
| 163 | 【双机】TX/RX 交叉接好、双方共 3.3V，串口仍全收乱码或不通 | 没共地：UART 电平参考 GND，两板各自供电时 GND 不连则电平无参考（源 README 只提示了 RX/TX 交叉） | 任何跨板数字通信必连 GND（UART/I2C/SPI 通则）；接线表把 GND 列为第 0 线 |
| 164 | 【双机】STM32 侧右后轮方向失控或不受控（跨 MCU 审查发现，以实测为准） | 方向脚选了 PB3/PB4（JTDO/NJTRST），复位后默认 JTAG 功能，代码未做 `GPIO_PinRemapConfig(GPIO_Remap_SWJ_JTAGDisable)` | 用 PB3/PB4 前先 SWJ remap 关 JTAG 留 SWD；或改选普通 IO；STM32 选脚先查默认复用 |
| 165 | 【视频】开两个浏览器标签看画面后，小车控制明显变卡 | 伪 MJPEG 轮询在单 loop 线程同步 `send_P` 整帧 JPEG：多客户端争抢 fb_count=2 帧池，大响应阻塞同线程的 /control 命令 | 单客户端约定（UI 提示）；或切 esp_http_server multipart 流（独立任务/分块发送）；控制与视频分端点优先级化 |

## Wi-Fi NAT 中继类（166–173）

源自 esp32s3-wifi-relay（ESP32-S3 APSTA+NAT 路由器，ESP-IDF 5.5.5）源码精读；README 附实测清单，转写未二次复测。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 166 | 按 README 用 `http://esp32-nat-router.local`、串口输 `help`、80 端口网页配置——全部没有 | README 特性清单与日志 transcript（console/Web/mDNS/ACL/PCAP）来自 martin-ger/esp32_nat_router 固件，仓库自身 main.c（586 行）无一行实现——文档证据链被上游污染 | 读代码定能力边界：本仓=最小 IDF5 NAT 骨架；要 Web 控制台直接用 martin-ger 上游 |
| 167 | 公开仓库 README 里出现上级 Wi-Fi 真实 SSID+密码 | 「当前测试配置」整段提交了真实家庭网络凭证（作者自知并写了警示但没删） | 凭证走 NVS/配置文件+.gitignore；模板占位符；已泄露即改密码 |
| 168 | `esp_netif_napt_enable` 链接报 undefined / 开了 NAPT 客户端仍不能上网 | sdkconfig 漏 `CONFIG_LWIP_IPV4_NAPT=y`（NAPT 是 lwIP 可裁剪功能，默认关） | sdkconfig.defaults 固化 5 行最小集（NAPT/SOFTAP_SUPPORT/TCPIP_RECVMBOX_SIZE 等）；menuconfig 搜 NAPT 复核 |
| 169 | NAPT 已 enable，AP 客户端流量却不出 STA | 未先 `esp_netif_set_default_netif(s_sta_netif)`：AP 侧包没有默认出口 | 顺序铁律：set_default_netif(STA) → napt_enable(AP netif) |
| 170 | 上级路由器换信道后热点全体客户端掉线一阵；上级是 5 GHz 时完全中继不了 | APSTA 共用射频：SoftAP 信道被驱动强制跟随 STA 信道（`ap.channel` 只是初始值；实测日志 `new:<11,2> ap:<11,2> sta:<11,2>`） | 接受物理约束：只中继 2.4 GHz 上级；信道跟随的瞬断写进预期；勿试图锁 AP 信道 |
| 171 | 照抄路由器重连逻辑到电池设备，永不休眠 | 事件层 ≤10 次重试→清零→睡 2s→再连=无限重连（常电场景正确，无配网回退） | 电池设备：重试 N 次进深睡/配网模式；常电路由器：本写法可抄 |
| 172 | 想配 WPA2 热点，结果变成开放网络任何人可连 | `strlen(password)==0` 分支静默 fallback 到 `WIFI_AUTH_OPEN`——空密码编译期不报错 | 热点密码非空断言；开放热点是显式需求才走 fallback 分支 |
| 173 | 上级断网时手机连热点「已连接」但所有网页打不开，也无提示 | STA 无 IP 时 AP 照常工作且 NAPT 照开（设计使然）：无 captive portal、无状态页 | AP 侧挂轻量状态页/LED 指示 STA 上联状态；或 captive portal DNS 劫持提示「等待上联」 |

## IoT 浇水 / 设备端 MQTT 类（174–187）

源自 esp32-watering（ESP32 + ESP-01 双设备 MicroPython 固件 + 自建 MQTT 服务端，已运行）；固件逐行核对，转写未二次复测。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 174 | 固件刷进去一直「MQTT 连接失败」，串口无其它线索 | 模板残留 `MQTT_BROKER = "127.0.0.1"`——在设备上指向自己 | 模板置空、首启必填；部署清单逐项核对 broker/端口 |
| 175 | 公开仓库 main.py 里出现真实 WiFi SSID+密码、生产 API 域名 | 配置区写死且调试值被提交（ESP-01 固件含家宽 SSID/密码与 `https://watering.zhux3.top:81`） | 占位符+配网流程；已泄露即改密码；凭证不随固件入库 |
| 176 | 设 10s 浇水实际出水 15s+；或停泵指令后泵仍在转 | 主循环用 `utime.time()` 差值计时，而每 10s 的 `ensure_mqtt()`/`ping()` 与 HTTP 拉配置是阻塞调用（socket 无超时或 8s 超时），卡住期间停泵判定被推迟 | 泵控计时改用 `ticks_ms/ticks_diff` 单调时钟；socket 一律设 timeout；浇水期间收敛网络调用 |
| 177 | ESP-01 浇水偶尔提前停或超时停，日志时间先跳后回 | 每 300s 拉配置都顺带 `set_rtc_from_server` 重写 RTC：回跳→`now < stop_time` 延长浇水；前跳→立即停 | 浇水进行中跳过校时；执行器计时与 wall clock 解耦 |
| 178 | 设备拔电 2 分钟内后台仍显示「在线」 | 无 MQTT 遗嘱（LWT），只能等 30s×4=120s 心跳超时 | `will_set(status, "offline", retain)`（umqtt 支持情况以固件版本为准）；或缩短超时 |
| 179 | 后台记「浇水完成」但实际刚开始（另一固件则相反） | ACK 语义两固件相反：ESP32 在**停止时**发 ack，ESP-01 收到指令**立刻**发 ack | 载荷带状态 `{"event":"start\|done"}`；先定契约再写固件 |
| 180 | 想远程浇 5 秒，改后台配置无效 | cmd 载荷只有 `"1"`，时长写死在固件（ESP32 10s / ESP-01 30s） | 载荷改 JSON 带 duration，服务端校验上限（防「一直浇」） |
| 181 | ESP-01 偶发上电不启动；或上电瞬间继电器啪一下吸合 | GPIO0/GPIO2 都是 ESP8266 strapping 脚且模块低电平触发：代码加载前引脚浮空，GPIO0 被拉低即进下载模式 | 外部上拉电阻；优先选高电平触发继电器；GPIO0 做输出必须评估启动时序 |
| 182 | 用 `time()` 与服务器 Unix 时间戳算差值，差约 30 年 | MicroPython ESP8266/ESP32 端口 epoch 是 2000-01-01，不是 Unix epoch（以官方文档为准） | 只做差值不做绝对比较；跨设备对齐走 UTC 字符串或 `mktime` 换算 |
| 183 | 1MB ESP-01 上 `from umqtt.simple import MQTTClient` 报 ImportError | FLASH_1M 固件为省空间不预装 umqtt | `ampy` 先 `mkdir('umqtt')` 再上传 simple.py；TLS 轮询设 8s 超时并降频（300s）防内存崩 |
| 184 | 按文档「越湿 ADC 越高」调阈值，触发逻辑完全反了 | hardware-guide 正文写反了方向（表格与实测标定文档都是越湿 ADC 越低） | 以 `docs/soil-moisture-calibration.md` 实测表为准；正文结论必须与数据表互证 |
| 185 | 土壤探头用几个月后读数漂移、探头锈断 | 电阻式探头长期带电插在土里电解腐蚀 | 选镀金/镀镍腐蚀抑制探头；只在采样瞬间给探头供电；定期清水校准 |
| 186 | 网络异常后浇水任务永久停摆，LED 也不再闪 | 无看门狗，阻塞 socket/HTTP 卡死后主循环不再前进 | `machine.WDT(timeout=…)` + 主循环喂狗；关键路径超时；复位后恢复状态 |
| 187 | 换一块 ESP32 或换一根探头，原阈值全部失效 | ADC 板间离散+非线性，固件把原始值直接当百分比/固定阈值 | 每块板按干土/湿土/水三点实测后再定阈值；上报原始值由云端映射百分比 |

## ESP32-S3 摄像头 IDF 轨类（188–193）

源自 esp-idf-camera（ESP-IDF 5.5.1 + ESP32-S3 + OV2640，已上板；IDF 轨与 Arduino 轨的差异见 `idf-camera-mjpeg.md`）。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 188 | 摄像头探测失败，或换了传感器配置就黑屏 | `camera_config_t.sccb_i2c_port = 0` 与 Kconfig `CONFIG_SCCB_HARDWARE_I2C_PORT1=y` 不一致——SCCB 与实际控制器错配 | 两处统一；改 Kconfig 时同步结构体字段，反之亦然 |
| 189 | 上电黑屏、串口只有一行日志就停 | `cameraInit()` 失败直接 `return`，`app_main` 不再建任务、无重试与用户提示 | 失败点亮红灯/打印具体错误码；可重试 2–3 次（DMA/电源瞬态可恢复） |
| 190 | 板子有 PSRAM，但分辨率一开高就崩或花屏 | 只查 `heap_caps_get_total_size(MALLOC_CAP_SPIRAM)`，未处理「有 PSRAM 但 fb 仍落 DRAM」的降级路径 | 启动时打印 `fb_location` 实际值；无 PSRAM/降级时主动降分辨率并改 `CAMERA_FB_IN_DRAM` |
| 191 | 弱网时画面越来越糊且不恢复 | 自适应质量只降不升的边界处理不当（q 下限 30 后再无回退），帧时波动时画质塌陷 | 质量加滞后区间（升阈值高于降阈值）；低于下限时改为降分辨率/降帧率而非继续压质量 |
| 192 | 手机浏览器看着看着黑屏，必须刷新页面 | 流循环里 `esp_camera_fb_get()` 返回 NULL 即 `break`，连接被关 | 取帧失败先重试 N 次并 `vTaskDelay`，连续失败才退出；客户端做自动重连 |
| 193 | 单路摄像头却占着 32 个 URI handler 槽位 | 抄示例的 `max_uri_handlers = 32`，实际只注册 `/`；`ra_filter` 为残留死代码 | 按实际注册数取 2–4；删死代码，省 RAM |

## 力反馈旋钮 / LVGL 圆屏类（194–203）

源自 super_knob（SmartKnob 复刻：ESP32 + AS5600 + SimpleFOC + GC9A01 240×240，已上板）；源码逐行核对，转写未二次复测。

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 194 | 换新版 arduino-esp32 编译报错或 FOC 校准失灵 | SimpleFOC 2.2.1 与 arduino-esp32 **4.1.0** 硬绑定（库 README 明示），新版 core 的 LEDC/API 变了 | 平台版本钉死 `espressif32@~4.1.0`；或用新版 SimpleFOC 并重测整定 |
| 195 | 偶发页面错乱/电机配置被「串台」 | 队列元素是**指针**，消息体是全局单例：发送方 memset/strcpy 后立刻入队，接收方稍后读到的是被下一帧覆盖的内容 | 队列传值（小结构体）或每次 malloc+接收方 free；消息体加序号校验 |
| 196 | 主循环里的逻辑永远不执行 | `loop()` 只有 `delay(10000)`——所有逻辑都在 FreeRTOS 任务里 | 明确「Arduino 主任务空转」是设计；新手别把业务写进 loop() 期待它跑 |
| 197 | 触摸页面切换迟钝，或转旋钮时触摸误触发 | `touchRead` 被塞进 LVGL 的 `encoder_read` 回调，每帧读一次；阈值 15 未做板间标定 | 触摸单独任务或定时器按 10–20ms 采样；阈值按板实测；回调里只读缓存结果 |
| 198 | 换到 ESP32-C3 板子后电机没力/使能错脚 | 驱动器 EN 写死 GPIO21（经典 ESP32 的 C3 上该脚不存在或复用不同），C3 分支只改了任务创建方式 | 引脚集中到 board 配置；C3 用 GPIO 表重映射；编译期 `#if CONFIG_IDF_TARGET_*` 断言 |
| 199 | 播放灯效时旋钮手感「顿」、力矩环抖动 | WS2812 效果内部全是 `delay()` 阻塞循环，且 Task_ws2812 优先级(4) 高于 Task_foc(2)、同核 | 灯效改非阻塞状态机（定时器/任务内按时间片推进）；或降到低优先级+独立核 |
| 200 | 换个人 clone 下来编译，屏幕不亮 | `User_Setup.h` 是库目录内的手工补丁（GC9A01/引脚），不在版本库 | 用 `User_Setup_Select.h` + 项目内 include 覆盖；或换 `TFT_eSPI` 的 build_flags 注入 |
| 201 | 开 LVGL 后堆不够、WiFi/BLE 初始化失败 | 240×240 双缓冲各 28.8KB，共 57.6KB 内部 DMA RAM；再加 WiFi+BLE 栈就紧 | 单缓冲+局部刷新；或降色深/分块；必要时 PSRAM（需 DMA 能力） |
| 202 | 快速甩旋钮时突然「吸住」再松开，手感断崖 | 速度守护阈值 `60 rad/s` 对本电机过低，超过即 `move(0)` 硬切 | 按电机 KV/减速比实测上调阈值；或改线性衰减而非硬切 |
| 203 | 触感档位与页面绑定关系错乱，改一处牵连一片 | 页面里用魔法数字直接 `update_motor_config(1/2/4)`，与 KnobConfig 数组下标隐式耦合 | 定义具名枚举（HAPTIC_RATCHET/FINE/…）；配置表按名查找 |

## 掌机/多 App 模拟器类（204–215）

源自 retro-go 1.41（ducalex，GPL-2.0，IDF 4.2–5.2）ESP32-S3 双目标副本（esplay-s3 完整板级/esp32s3-devkit-c 最小板级）源码精读；上游已上板，转写未二次复测。详见 [retrogo-s3-handheld.md](retrogo-s3-handheld.md)。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 204 | 【显示】按 ILI9341 时序调 ST7789V 屏，参数怎么都不对/颜色反 | `RG_SCREEN_DRIVER 0` 宏名与整套 `ILI9341_CMD` 宏沿用 ILI9341 命名，实际序列按 ST7789 语义写（0x21 反色、0x3A=0x55、借自 jobitjoseph/retro-go-ST7789）——驱动名与实屏不符，读者按 ILI9341 手册对表必错 | 命名与实屏一致（宏/注释/commit）；ST7789 与 ILI9341 命令地址大量重叠但语义有差，以实屏手册为准 |
| 205 | 【设置】改了「屏幕旋转」设置，重启后旋转没生效、缩放却被重置 | `rg_display_set_rotation` 复制粘贴自 set_scaling：NVS 写的是 `SETTING_SCALING` 键（加载却读 SETTING_ROTATION），rotation 永不持久化还毁 scaling | setter 的键名与 getter 一一核对；复制粘贴生成的 setter 必须 review 键常量 |
| 206 | 【输入】按 R 键偶发同时触发 OPTION；手柄行为对不上键位表 | 目标板 `RG_GAMEPAD_GPIO_MAP` 里 OPTION 与 R 都配 GPIO_NUM_41——一脚双键靠组合键语义共存 | 一脚多功能要在键位表注释显式声明；不能共存就改脚或删冗余键位 |
| 207 | 【输入】I2C 扩展手柄（排线松/芯片挂）后整机「没反应」，无任何报错 | `rg_i2c_read(0x20,...)` 失败分支=当帧无键静默返回，不上抛、不计数、无 LED 告警；组合键救不了（也没键可组合） | 输入子系统健康度可观测：连续 N 帧读失败要日志+指示；启动期首读失败应阻止进入游戏 |
| 208 | 【存储】S3 上 SDMMC 1-bit 初始化失败或用到神秘固定脚 | S3 `SOC_SDMMC_USE_GPIO_MATRIX`：SDMMC 引脚走 GPIO 矩阵可任意分配（不同于经典 ESP32 固定 IO_MUX），但 d1/d3 须显式 -1，否则 slot 配置残留默认脚 | S3 用 sdmmc_slot_config_t 显式填全部引脚；1-bit 模式 d1/d3=-1；CMD/CLK/D0 逐脚核对 |
| 209 | 【存储】SD 挂载偶发失败，只有特定错误码会自动重试 | 降速重试白名单只有 TIMEOUT/INVALID_RESPONSE/INVALID_CRC 三类，其余错误（如 INVALID_ARG、无卡）直接判失败不重试 | 按需求扩展重试错误集；无卡与配置错误确实不该重试，但要有可区分的错误上报 |
| 210 | 【内存】无 PSRAM 模组跑模拟器：弹窗警告后照样崩 | `lowMemoryMode` 只弹「External memory not detected…will surely crash」然后**继续 boot**——帧缓冲必然放不进内部 RAM，崩溃只是时间问题 | 无 PSRAM 即降级功能（无边界图/降分辨率/拒进大核心），或干脆拒绝启动；「警告后继续」是给人看的不是给系统兜底 |
| 211 | 【超频】菜单开 overclock 后设备随机死机/USB 掉线，且无官方文档可查 | `rg_system_set_overclock` 直写 BBPLL ROM I2C 寄存器（rom_i2c_writeReg 0x66，480M 档 div=(level+4)*8，level -4..+3），代码自注「None of this is documented by espressif」 | 未文档化寄存器操作属风险自担：保留基准值快照+level 0 恢复路径（本工程做法）；产品固件不放用户菜单 |
| 212 | 【安全】Web 文件管理器/更新器对任意 HTTPS 源放行，可被中间人投固件 | `CONFIG_ESP_TLS_INSECURE=y` + `ESP_TLS_SKIP_SERVER_CERT_VERIFY=y`（注释自嘲「不想管 CA」）+ WebUI 无认证 | 下载固件走带证书校验的 HTTPS 或内置 fingerprint pinning；WebUI 加 token；「固件被投=整机被控」是最高危面 |
| 213 | 【架构】模拟器崩溃后重启进不了 launcher，卡死在坏 app | 多 App 切换靠 NVS boot args + `esp_ota_set_boot_partition`；若写完 NVS 未及 commit 或分区表被改坏，重启仍进坏分区循环 | 切换前先 `rg_settings_commit()`；bootloader 层加「连续 N 次启动失败回退 factory/launcher」逻辑（本工程靠 RG_BOOT_ONCE 只覆盖正常路径） |
| 214 | 【迁移】把本工程组件搬进 IDF 5.3 工程：i2s/i2c/dac 全部弃用告警或编不过 | 全库用 legacy 驱动：driver/i2s.h（i2s_driver_install/set_pin/write）、i2c_param_config/i2c_driver_install、内部 DAC 差分输出（经典 ESP32 专属，S3/C3 无此外设直接 #error） | 抄架构不抄 API：显示 SPI 队列/脏行思路可平移；音频迁 i2s_std.h、I2C 迁 i2c_master.h（本 skill 对应配方文档）；内部 DAC 方案仅经典 ESP32 可用 |
| 215 | 【音频】按注释把 dma_buf_len 当字节数调整，结果欠载杂音规律性出现 | legacy i2s `dma_buf_len` 单位是**每缓冲样本数**（立体声=4 字节/样本）：4×180=720 样本≈16ms@44.1k；总水位目标 ~800 样本是注释写明的调优锚点 | 调整先算总水位（count×len×sampleTime）再动参数；数字音频缓冲区余量按 ms 预算，不按字节数 |

## 量产烧录/分发类（216–223）

源自「固件、烧录工具、操作教程」ESP32-C3 无线音频收发器量产分发包（WiFiScan v1.0，固件 2023-05-17 / IDF 4.4.2-dirty 时代，含三份真实烧录日志与操作教程 docx）；bin 逐字节验尸，转写未上板复测。详见 [production-flash-pack.md](production-flash-pack.md)。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 216 | 【C3】GPIO11 当 IO 用：输出恒 3.3V / 拉不高拉不低 / 外设电源被顶 | ESP32-C3 复位默认 GPIO11=VDD_SPI 电源输出脚（给 SPI flash 供电），不是普通 IO；板上 flash 另有供电时该脚仍占着电源职责 | `espefuse.py -p COMx burn_efuse VDD_SPI_AS_GPIO 1` 永久释放为普通 IO（先确认板上 flash 不靠 GPIO11 供电，否则解锁=变砖） |
| 217 | 【efuse】犹豫不敢烧 / 烧错想恢复 | VDD_SPI_AS_GPIO 是 eFuse 一次性熔丝，不可逆、无恢复路径；教程敢写因为它先验证了硬件供电拓扑 | 烧前三查：原理图 flash 供电路径、样机验证、命令逐字对官方 espefuse 文档；产线把 efuse 检查交给 FDT 的 EFUSE CHECK 停线机制 |
| 218 | 【烧录】同一镜像 FDT 选 QIO/80M 与镜像头 DIO 不一致，不知谁生效 | 合并镜像 0x0 头部自带 spi_mode/speed（E9 后第 2/3 字节）；FDT 的 flash_freq/mode 配 `keep` 时跟镜像头，选了具体值则是工具层覆盖 | 发分包时写死口径（本包教程=让选 80MHz/QIO）；验尸用 esptool image_info 读头，两处不一致以实际下发为准 |
| 219 | 【文档】照教程接「DTR、DTS」复位不管用 | 教程笔误：自动复位电路需要 DTR+**RTS** 两根（DTS 不存在于 USB-TTL 信号集）；操作员逐字照抄接线即失败 | 编写 SOP 时信号名过一遍数据手册；「给机器看的字段人类照抄」=文档笔误传染（同 #155 家族） |
| 220 | 【分区】量产镜像用默认 Arduino 分区表，app 逼近上限且无升级通道 | 出厂最小分区（本包实证：nvs 0x9000/0x6000 + phy_init + factory 1MB，无 OTA 无 spiffs）省空间但**没有 OTA 上升空间，升级只能现场重烧** | 无网络产品可用最小表；有任何升级诉求必须留 ota_0/ota_1（参照 production-readiness §OTA 铁律反向适用） |
| 221 | 【审计】产线烧了什么片、哪块板，事后说不清 | FDT 每次烧录自动写 logs/&lt;MAC&gt;.txt：含芯片 MAC、flash JEDEC id（0xEF4016=W25Q32/4MB、0xEF4017=W25Q64/8MB）、字节数/耗时/校验结果 | 把日志文件名当 SN 归档；JEDEC id 对号=免费 BOM 审计（防供应商换片不报） |
| 222 | 【烧录】带电源按键的电池设备烧到一半断电、反复失败 | 设备靠按键维持供电，烧录 30s 内按键状态不稳；本板须用排针帽短接「开机按钮旁两排针」保持通电 | 电池产品预留烧录供电跳线/排针；SOP 把「保持供电」写成烧录前置步骤而非备注 |
| 223 | 【产线】想提波特率上 921600 提速，结果批量失败率上升 | 量产夹具/杜邦线/接地质量决定波特率上限；本包锁 115200（552KB 压缩后 27.8s，有效 158.6kbit/s）是产线稳定优先 | 首件验证波特率阶梯（115200→460800→921600）取良率 100% 的档；宁可慢 20 秒不返工 |

## SPI 屏驱动类（224–226）

聚合自 display-recipes.md（库内 5 工程+官方文档对齐，未逐款复测；具体模组参数以屏手册为准）。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 224 | 【显示】ST7789 小尺寸屏（1.14/1.3 寸）点亮后画面只占左上/偏移一块区域，或右侧彩条 | 该类模组显存与可视区不对齐：发窗口前必须加固定偏移（1.14 寸 135×240 常见 x+52/y+40 系，1.3 寸 240×240 常见 y+80——**具体值以模组手册/实测为准，不同厂家不同**） | 在 lcd_window 里按模组加偏移；首次点亮先发纯色整屏验证四角；偏移写进板级配置不写死驱动 |
| 225 | 【显示】屏上红蓝对调，改了字节序又变「斑驳错色」，来回调不好 | 两层换位被混着调：颜色通道序（MADCTL 0x36 的 BGR bit3）与字节序（RGB565 大端 vs 内存小端）是两件独立的事——改串了症状叠加 | 排障树固定顺序：先只动 BGR 位（纯色测试：FF0000 应显示红）；颜色对了但错色斑驳 → 软件层 byte swap（setSwapBytes/(p<<8)\|(p>>8)）；一次只动一个变量（同 #149 家族） |
| 226 | 【显示】SPI 屏跑 80MHz 花屏/丢帧，40MHz 正常；跳线/面包板搭建必现 | 80MHz 是走线质量上限：杜邦线/面包板/FPC 延长的信号完整性撑不住；官方开发板直连才稳（retro-go esplay-s3 板级 80MHz、devkit-c 裸板退 40MHz 的实证） | 裸线搭建直接用 40MHz 起步；产线/PCB 再冲 80MHz；稳态后逐步提频验证；仍不稳降 SPI 驱动强度/加端接（以硬件设计为准） |

## 写字机/闭环运动控制类（227–238）

源自 3-DIM-Motion-Platform-ESP32 写字机器人（经典 ESP32 + IDF 5.2.0 + NimBLE，已上板）；CONFIG_FREERTOS_HZ=100 为 #227 前提。详见 [writerbot-motion-platform.md](writerbot-motion-platform.md)。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 227 | 【I2C】总线异常从机失联后读到垃圾值，程序毫无报错 | 超时实参写 `1 / portTICK_PERIOD_MS`：HZ=100 时 =10，整数除法 `1/10=0`，**每次调用超时恒 0 tick**；且调用点返回值全被忽略（write/read 返回 void），交易照发、错误全吞 | 一律 `pdMS_TO_TICKS(ms)`（≥1 tick）；封装层带 esp_err 返回值并在调用点检查；FreeRTOS 时间常量永远不做整型算术 |
| 228 | 【I2C】单从机偶发能读，挂多从机后总线偶发卡死/时钟被拉住 | `i2c_master_read(..., I2C_MASTER_ACK)`：末字节仍回 ACK 不发 NACK，从机以为主机还要继续，违反协议尾序 | 末字节必须 `I2C_MASTER_LAST_NACK`（新 i2c_master 驱动已内置，无需手管） |
| 229 | 【BLE】上位机一次写 256B 命令批，固件收不到/部分机型收得到 | ATT 单包写上限=MTU−3，默认 MTU 23（20B）；NimBLE 默认本地 MTU 256 也装不下 259B 写命令 PDU；WRITE_NO_RSP 超 MTU 静默丢弃不重试 | 客户端协商 MTU≥259 或用 Prepare/Execute 长写；固件把批尺寸降到 ≤MTU−3（如 10×16B=160B）或分片；以 nRF Connect 实测协商值为准 |
| 230 | 【BLE】发现列表一堆重名设备认不出自己的板 | GAP 设备名留模板残留 `nimble-bleprph`，型号字段还写着别的项目（"Quadcopter-v0"） | 出厂前改 `ble_svc_gap_device_name_set()` 与 0x180A 型号/版本；设备名写进 MANIFEST 一起核对 |
| 231 | 【工程】改了 GATT 服务不生效 | `gatt_server.c` 与 `gatt_server.cpp` 双实现并存且内容漂移（.c 版还多了 ble_svc_ans_init），CMake SRCS 只编 .cpp——改到 .c 白改 | 删死文件；同 155/232 家族：先查构建清单再改代码 |
| 232 | 【LEDC】创建第 5 个 PWM 对象后它永远没输出 | 构造器 `static timer_num` 计数，`>3` 时打印"超上限"后直接 return：pin/freq/timer_num_this 均未赋值，半初始化对象照常存在且不报错 | 构造失败要有可检测状态（isValid 标志/断言/异常）；LEDC 经典 ESP32 共 8 通道 4 定时器，资源盘点写进文档 |
| 233 | 【移植】LEDC 代码搬到 ESP32-S3/C3 编译失败 | `LEDC_HIGH_SPEED_MODE` 只在经典 ESP32 存在；S3/C3 全系仅低速档 | 统一用 `LEDC_LOW_SPEED_MODE`（经典芯片上功能等价）；与 #214/#214 家族（legacy 驱动）不同：高速档是芯片能力差异 |
| 234 | 【队列】上位机连发命令，后半段莫名消失 | `xQueueSendToBack(queue, item, 0)` 超时 0：队满立即丢弃，只 printf 一行，无回压/无 ACK 协议，上位机无从得知 | 生产者用带超时发送+统计丢包；协议层加已执行计数回读（本工程 1025 特征就是为此）——发送前先读水位 |
| 235 | 【编码器】快速转动后位置累计错一圈 | MT6701 多圈 unwrap 用 25° 固定阈值：采样间隔内角变化 >25° 判不了方向，漏计整圈 | unwrap 阈值按最大角速度×采样周期核算并留 2× 余量；高速场景换 AB 增量+索引或提高采样率 |
| 236 | 【日志】printf 偶发打印乱码/死机 | Logger 用 `vsprintf` 写 64B 栈缓冲（三个 %f+中文必溢出），又 `printf(result)` 把内容当格式串（内容含 % 即二次解析） | `vsnprintf` 限长+`ESP_LOGI(TAG, fmt, ...)`；格式串永远是字面量（同 #118 参数校验缺失家族） |
| 237 | 【C++】角度运算偶发返回垃圾值/编译器警告缺失 | `Angle::operator-` 两个 if 分支外的路径（差值恰在 −180..180）没有 return —— UB | 分支穷尽+末尾默认 return 或改 `std::fmod` 一行式；开 `-Wreturn-type` 让它编译期报错 |
| 238 | 【并发】BLE 写 FFE4 改 PID 参数/舵机角度时控制环抖动 | NimBLE host 任务回调里直接写 `pid.Kp` 等字段并 `setAngle` 驱动舵机：与 10ms PID 任务跨核并发，多字段更新非原子（单 float 写原子、字段组不一致），执行器无仲裁 | 回调只投递（队列/通知），执行统一在控制任务；参数组用序号+双缓冲或逐字段阈值检查 |

## LTE 短信寻呼机类（239–250）

> 源自 EDA-Pager ESP32-C3 短信寻呼机商用成品（LTE 模组+ST7920+ESPAsyncWebServer，已上板分发）。AT/PDU 逐行核验。

| 编号 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 239 | 【AT】手机发短信设备无反应，重启发现在——新短信 URC（`+CMTI`）在 `sendATCommand` 等待命令响应期间到达，被吞进响应串随返回值丢弃；而 `AT+CMGL` 只在启动时调用，通知永久丢失（每 60s 的 `CCLK?` 同步都是吞 URC 窗口） | AT 命令收发与 URC 事件共用一个「读到 OK 就 break」的同步读循环 | AT 收发与 URC 分离：行缓冲队列先把完整行分类（响应行/URC 行），URC 永远进事件队列再分发；或等待响应期间遇 +CMTI 先提取再继续等 OK |
| 240 | 【串口】模组初始化随机失败/收到乱码指令/烧录后 AT 无响应 | AT 会话与调试日志共用 `Serial`：`Serial.println` 调试字节直通模组，引导期垃圾也进模组；烧录口与通信口无隔离 | 模组放独立 UART1（C3 任意引脚映射，`Serial1.begin(baud, SERIAL_8N1, rx, tx)`），调试走 USB-CDC；商用板物理隔离 |
| 241 | 【编码】短信含中文时 HTTP 转发偶发乱码/崩溃 | 手写 `urlEncode` 中 `isalnum(c)` 直接传 `char`：UTF-8 中文负值字节进 ctype 表负索引=UB | 所有 ctype 调用一律 `isalnum((unsigned char)c)`；手写编解码先用 `uint8_t` 接收 |
| 242 | 【Web】点「测试HTTP」后整个配置页面/收件箱冻结 10 秒 | ESPAsyncWebServer 回调内跑阻塞 `HTTPClient`（10s 超时）——async_tcp 任务被卡死，全部 Web 服务停摆；`/reboot` 的 `delay(1000)` 同罪 | 异步回调只置标志/入队，重活（HTTP、SMS 发送、delay）回主 loop 执行；对照 #238 家族：回调永远不做慢事 |
| 243 | 【安全】连上设备 AP 即可读走家庭 WiFi 密码 | `/config` GET 明文回显 `wifiPassword`；AP 密码硬编码 "12345678" 弱默认 | 密码只写不读（回显掩码）；AP 密码首配强制改；敏感配置改 PIN 解锁后可见 |
| 244 | 【安全】收到含 `<script>`/`<img onerror>` 的短信，打开收件箱即执行 | `/sms` 前端用 `innerHTML` 插入 `sms.content` 原文——短信内容=不可信输入 | `textContent` 或 HTML 转义；所有外部文本（短信/串口/网络报文）按不可信数据处理 |
| 245 | 【阻塞】模态界面（等按键 10s、逐步阅读 delay 遍地）期间来的短信丢失/蜂鸣器迟钝 | 主 loop 被模态 while+delay(50~2000) 长期占住，串口 RX 缓冲溢出丢 URC，`showSms` 滚动停 | 模态用状态机改造：loop 每轮≤50ms；长等待期持续喂串口读任务 |
| 246 | 【时间】显示时间比实际快 8 小时/跨天日期错 | `syncTime` 硬编码 `(hour+8)%24`：CCLK 返回的多已是网络本地时间（再 +8=双倍校正），且跨天只改时辰不改日期 | 先验证模组时区语义（`AT+CTZU`/CCLK 是否自动时区），按 TZ 字段换算或 `configTzTime` 全链路；跨天必须联动日期 |
| 247 | 【协议】同一条长短信被拆成两条显示/内容重复 | 双合并机制并存打架：UDH 正规长短信路径（ref/total/part）与「同发送者 3 秒窗口 ` | ` 连接」启发式各自工作，无 UDH 的相邻短信也可能被误合 | 一套机制：有 UDH 走重组器，无 UDH 不猜；启发式合并仅显式开启 |
| 248 | 【协议】长短信分段被当普通短信弹出/闪一下被覆盖 | 分段到达时把 `sms.content` 改写成 `"[长短信分段 x/y]"` 当带外标记，主循环用 `startsWith` 识别——正文恰好以该前缀开头即误判 | 结构体加显式 `bool isConcatPart` 字段；永远不用内容字段传控制语义 |
| 249 | 【文案】配置页显示 AP 名与实际热点名不符（"SMS-Pager" vs "EDA-Pager"） | `showConfigInfo` 硬编码字符串，未引用 `AP_SSID` 常量——复制粘贴化石 | 显示文案一律引用配置常量；跨文件同名信息单一事实源 |
| 250 | 【API】蜂鸣器变调偶发卡顿/编译警告 legacy | 每次 `speak()` 都 `ledcSetup` 重配通道+改频率（重复初始化），`noTone` 与 LEDC 混用；均为 arduino-esp32 2.x legacy API（3.x 已弃用，对照 #214） | 通道初始化一次，变调用 `ledcWriteTone(channel, freq)`；3.x 迁移 `ledcAttach` 新 API |

## 消费云控/巴法云类（251–256）

> 源自 esp_usb_hub ESP32-C3 巴法云 USB 智能开关（4 路 GPIO 通断+SK6812+SmartConfig；上板状态未知，代码精读实锤）。

| 编号 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 251 | 【MQTT】杂散主题/空消息随机开关端口；保留的空 retained 消息一上线就触发 | 下行解析 `strncmp(event->topic, mqtt_topics[i], event->topic_len)` 只比较收到长度：短主题共享前缀即误命中；`strncmp(event->data, "on", event->data_len)` 在 `data_len==0` 时恒等于 0——空载荷=ON | 主题匹配先比长度：`event->topic_len == strlen(topic) && memcmp(...)==0`；载荷判 `data_len==2` 再比；>1KB 分片载荷按 current_data_offset 拼装（对照 #142） |
| 252 | 【安全】固件镜像泄露即可被任何人控制设备 | 巴法云私钥走 Kconfig 编译期烘焙（`CONFIG_BEMFA_MQTT_CLIENT_ID`）进 flash 明文 | 私钥运行期注入（配网页/NV
S），量产一机一密；镜像内不留凭据 |
| 253 | 【安全】云链路被嗅探即私钥暴露（无用户名密码可换） | 巴法云 9501 明文 TCP MQTT，私钥即 client_id 单一凭据，无 TLS | 可用 8883 TLS 口（以巴法文档为准）；或换自建 broker+用户名密码双凭据 |
| 254 | 【并发】指示灯偶发错闪/选中态残留 | button 回调（组件任务）与 led_flash_task 共写 `current_selection/is_selected/is_flashing` 无锁，双核 C3 可真并发 | 灯任务唯一写者：回调只投递事件；或状态用原子/互斥 |
| 255 | 【安全】量产日志串口里直接看到用户家庭 WiFi 密码 | `SC_EVENT_GOT_SSID_PSWD` 里 `ESP_LOGI("SSID:%s PASSWORD:%s")` 明文打印凭据 | 配网凭据永不入日志；调试期打印也用掩码 |
| 256 | 【配网】ESPTOUCH 配不上/代码里 V2 分支永不触发 | `esp_smartconfig_set_type(SC_TYPE_ESPTOUCH)`（V1）却保留 `SC_TYPE_ESPTOUCH_V2` 的 rvd_data 处理——半迁移状态；V1 手机端生态现状以官方文档为准 | 明确用 V2（`SC_TYPE_ESPTOUCH_V2`+esptouch-v2 App）或换 BLE 配网；删死分支 |

### 以太网 RMII/SPI 以太网类（257–266，源：ethernet-rmii.md · pocket-dial 实战转写）

| 坑号 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 257 | 【以太网】RMII 板烧录偶尔失灵/进不了下载模式 | GPIO0 既输出 50MHz RMII 参考时钟又是 boot strapping 脚（经典 ESP32 唯一 CLK-OUT 脚） | 烧录时按住 BOOT 键或硬件断时钟；文档标注双身份 |
| 258 | 【以太网】MDIO 读全 0xFF / PHY 完全不应答 | PHY 电源使能脚没有先拉高并等稳定就碰 MDIO | 初始化第一步：power 拉高→10ms→再配置 EMAC/PHY |
| 259 | 【以太网】PHY 复位行为诡异/复位了别的器件 | 板厂 config.h 的 NRST 脚其实是 4G modem 复位而非 PHY reset | reset_gpio_num=-1 交 power-enable 兜底；逐板核原理图 |
| 260 | 【以太网】esp_eth_driver_install 后无限复位循环（rst:0xc 连刷 108 次） | 引脚图两对调换+缺复位线→ESP_ERR_TIMEOUT→ESP_ERROR_CHECK abort→复位循环且无网可远程诊断 | 引脚三重核对；install 失败降级为日志+有限重启计数而非 abort |
| 261 | 【以太网】SPI 请求 60MHz 实测 40MHz | GPSPI 整数分频：40..79 全落 40；80MHz 硬失败 ESP_ERR_TIMEOUT | 直接请求 40MHz；W5500 稳定时钟上限写入板级注释 |
| 262 | 【以太网】事件回调被双份分发 | 用了弃用的 esp_event_handler_register（无 instance 句柄），重初始化路径堆叠 handler | 一律 esp_event_handler_instance_register |
| 263 | 【以太网】驱动装好了却永远等不到 DHCP | esp_eth_new_netif_glue OOM / esp_netif_attach 失败被静默丢弃，驱动没接 lwIP | glue 判空 abort；attach 用 ESP_ERROR_CHECK |
| 264 | 【以太网】保存 syslog/UDP 主机后每次重启都 boot loop | socket 在 esp_netif_init 之前打开，lwIP tcpip 线程未起（tcpip_send_msg_wait_sem assert） | socket 类初始化放 esp_netif_init 之后 |
| 265 | 【以太网】纯有线固件加 ADC/I2S 后随机数变弱 | bootloader_random_enable 开着 SAR/I2S0 熵源与用户 ADC/I2S 冲突（无 WiFi/BT 时必须开熵源） | 构型级取舍：用 ADC/I2S 前显式关熵源，或接受弱随机 |
| 266 | 【以太网】自写 RX 帧钩子随机崩溃 | 非 IRAM/转发后乱 free buf/与 CONFIG_ESP_NETIF_L2_TAP 冲突 | 钩子四铁律：IRAM+无锁零分配、esp_netif_receive 拿走 buf 只转发一次、seqlock 读 IP、L2 TAP 用 #error 拦 |

### USB-OTG / TinyUSB 类（267–278，源：usb-otg-tinyusb.md · esp-usb 官方仓库精读）

| 坑号 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 267 | 【USB】复合设备（CDC+MSC/HID 等）插上 Windows 枚举失败/设备管理器叹号/系统报错 | device descriptor 缺 IAD 三元组：class 必须 TUSB_CLASS_MISC(0xEF)/MISC_SUBCLASS_COMMON(2)/MISC_PROTOCOL_IAD(1)，USB 规范对 IAD 复合设备的要求 | 三元组照 §3.2 填；自定义 composite 同样适用（tinyusb.h 注释明示） |
| 268 | 【USB】在 callback_rx 里 write_flush(timeout) 后任务卡住超时返回 | TinyUSB 会推迟 endpoint 冲刷直到回调返回——回调内 flush 带超时=自死锁 | 回调只 queue/置标志；flush 交用户任务（esp_tinyusb 头文件注释明示此陷阱） |
| 269 | 【USB】menuconfig 开了 HID/MIDI/Vendor 后 install 报 ESP_ERR_INVALID_ARG「configuration descriptor must be provided」 | esp_tinyusb 默认 config descriptor 只覆盖 CDC/MSC/MTP/NCM；其余 class 必须自写 `.descriptor.full_speed_config` | 自写 TUD_*_DESCRIPTOR 数组传入；模板见 usb-otg-tinyusb.md §3.3 |
| 270 | 【USB】产品字符串后半截被截断（主机看到不完整名） | tud_descriptor_string_cb 静态缓冲 MAX_DESC_BUF_SIZE=32（含头），ASCII→UTF-16 转换前 strnlen 截到 31 字符，无告警 | 字符串控制在 31 字符内；要长串需自实现 string callback 或改库内常量 |
| 271 | 【USB】CDC 能发不能收（或收全是残包） | menuconfig 里 CFG_TUD_CDC_EP_BUFSIZE > CFG_TUD_CDC_RX_BUFSIZE，编译只出 #warning「RX 路径不正确，仅限纯发送」不报错 | 调大 CONFIG_TINYUSB_CDC_RX_BUFSIZE ≥ EP_BUFSIZE；把该 #warning 当 error 处理 |
| 272 | 【USB】升 esp_tinyusb v3 后链接报 tud_suspend_cb/tud_resume_cb 重复定义，或 suspend 事件不再到达应用 | v3 组件自己实现了这两个回调并转成 TINYUSB_EVENT_SUSPENDED/RESUMED，应用再定义即冲突 | 删应用侧 tud_suspend_cb/tud_resume_cb；统一在 tinyusb_config_t.event_cb 处理 |
| 273 | 【USB】同一块板改了 class 组合（如加 MSC）后插主机识别异常/驱动错乱 | 主机按 VID+PID 缓存驱动：默认 PID=0x4000|class bitmap，组合一变 PID 变——但用户如果固定了自定义 PID 又改组合，主机用旧驱动解析新接口 | 改 class 组合就换 PID（或用默认 bitmap PID 自动变）；bcdDevice 递增也可强制主机重枚举 |
| 274 | 【USB】双 CDC（CDC_COUNT=2）第二口主机收不到/数据错位 | 接口号与 EP 号由 enum 顺序自动分配：CDC0=itf0/1(notif 0x81,data 0x02/0x82)，CDC1=itf2/3(0x83,0x04/0x84)——config descriptor 里的 TUD_CDC_DESCRIPTOR 参数写错位 | 照 usb_descriptors.c enum 顺序写：ITF_NUM_CDC→DATA→CDC1→DATA1；模板直接抄 test_cdc.c |
| 275 | 【USB】自供电设备插主机反复枚举/掉线 | self_powered=true 但 vbus_monitor_io 没给或脚选错；P4 HS 口/S31 的 VBUS 硬件不能自动监测，必须显式 GPIO 监视 | 给对 vbus_monitor_io；P4 HS+S31 走 tinyusb_vbus_monitor 显式初始化（组件内部已处理，条件是 io 有效） |
| 276 | 【USB】S2/S3 上调 TINYUSB_CONFIG_HIGH_SPEED() 直接编译失败 | 防呆设计：FS-only 芯片上该宏故意不定义，让误用编译期暴露 | S2/S3 用 TINYUSB_DEFAULT_CONFIG()（自动 FS）；HS 需求换 P4/S31 |
| 277 | 【USB】U 盘模式（MSC）用一阵后文件系统损坏 | 同一介质双面访问：USB 主机侧与本地 FATFS 同时读写——tud_mount_cb/umount_cb 只切"挂载权"，不挡应用在切换前后瞬时写 | 应用侧自加互斥：ATTACHED 后停止本地写、DETACHED 回调后延迟再恢复本地访问 |
| 278 | 【USB】主机 ALL_CLIENTS 事件模式下 CDC-ACM open 卡死/事件不响应 | 该模式下驱动不建私任务，install/handle_events/uninstall 必须同一任务上下文顺序调用，跨任务调用破坏内部状态机 | 三个调用钉在同一个任务里（README 明示）；或换 PER_CLIENT 模式换 RAM |

## ESP-NOW Mesh 组网（FDRS）类（279–300）

> 源自 timmbogner/Farm-Data-Relay-System v2.0.1 源码精读（references/espnow-mesh-fdrs.md），未上板实测。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 279 | 【FDRS】ESP-NOW 网关一开 WiFi 就全网丢包 | USE_ESPNOW 与 USE_WIFI 同机：WiFi 关联会切信道，ESP-NOW peer 全在旧信道（config 注释自警） | 双机 UART 桥接（UART 网关+MQTT 网关 TX/RX 交叉）或 USE_ETHERNET；ESP-NOW 网关永不连 WiFi |
| 280 | 【FDRS】Controller 只收到单条数据，网关批量下发整帧被丢 | 网关 sendESPNowPeers/sendESPNowNbr 发 n×7 字节帧，节点 OnDataRecv 只认 len==sizeof(DataReading)==7 | 接收侧用 len%sizeof(DR)==0 分流；发送/接收两侧帧长约定写进协议（FDRS v2.0.1 实测源码缺陷） |
| 281 | 【FDRS】网关分包发数据时尾部出现乱码 DataReading | DataReading thePacket[ln] VLA 按全长开，循环触发 j>espnow_size 时 esp_now_send 发 sizeof(thePacket)=ln×7 字节但只填了 j 条 | 分包时按实际填充数发 j*sizeof(DR)；VLA 不配合部分填充使用 |
| 282 | 【FDRS】第 17 个 Controller 向网关注册后网关崩溃/重启 | peer_list[16] 满，find_espnow_peer() 返回 -1 未判，peer_list[-1] 越界写 | 注册入口判 -1 拒绝或 LRU 淘汰；文档明确单网关 16 个 ESP-NOW Controller 上限（LoRa 无上限） |
| 283 | 【FDRS】ESP-NOW 节点收不到周期授时，只在注册瞬间拿到一次时间 | sendTimeESPNow() 调 sendESPNow(nullptr,&sp)，其 else 分支直接 esp_now_send(nullptr,…) 失效返回 | 发给注册节点要显式遍历 peer_list；nullptr 参数应 fail-fast 而非静默传给底层 |
| 284 | 【FDRS】两个 FDRS 网关连同一 MQTT broker 互踢重连风暴 | clientId 硬编码 "FDRS_GATEWAY"（fdrs_gateway_mqtt.h:87） | clientId 拼设备地址/随机后缀；同名 client 互踢是 MQTT 重连风暴经典根因 |
| 285 | 【FDRS】一次上行 30+ 条 DataReading 时 MQTT 静默丢失 | PubSubClient 缓冲 1024 字节，35 条 DR 的 JSON≈1.2KB 超限，publish 返回 false 仅 DBG 打印 | setBufferSize 按需扩大并限条数分批 publish；发送失败必须回传上层 |
| 286 | 【FDRS】节点发送失败数据即丢、无法重发 | sendFDRS 失败分支同样 data_count=0；LoRa 重试耗尽直接 drop data（作者防重传风暴的取舍） | 需可靠上行在应用层 NVS 暂存重发；读懂库语义：返回 false=数据已丢 |
| 287 | 【FDRS】RadioLib 初始化失败/SPI 接线错后设备永久挂死不重启 | 库内 4 处错误处理 while(true);，Arduino loop 任务默认不挂 TWDT | 失败路径 esp_restart() 重启或降级继续；死循环永远不是错误处理 |
| 288 | 【FDRS】定时任务/注册刷新/统计间隔越跑越慢 | schedule/handle_schedule 全用 start=millis() 重置基点，回调耗时累计进周期（同 #86 家族，本库全库如此） | 周期任务用 next+=period 增量法对齐绝对时间 |
| 289 | 【FDRS】LoRa 节点每次重启换地址，网关侧身份漂移 | 节点 LoRa 地址=radio.randomByte()×2 每次上电重抽（fdrs_lora.h:343） | 持久身份存 NVS/Preferences，或用真实 MAC 派生 |
| 290 | 【FDRS】节点 sendFDRS 偶发死等挂死 | 同步自旋等 esp_now_ack_flag 无超时；回调未触发（peer 表异常等）即永久循环 | 自旋必须带超时；或改事件+信号量 |
| 291 | 【FDRS】DEBUG_CONFIG 配置页密码显示乱码；UNKNOWN 设备分支编译失败 | obfuscatePassword 返回未初始化 VLA；fdrs_checkConfig.h:376 把 DBG 拼成 DGB | 输出缓冲先初始化；拼写错误靠编译期把全分支编进来暴露 |
| 292 | 【FDRS】第 256 项订阅永不生效 | handleIncoming/subscribeFDRS 循环上界 j<255 而表长 256（off-by-one 家族） | 循环上界=表长；表长提取成命名常量 |
| 293 | 【FDRS】没定义 DEEP_SLEEP 时 sleepFDRS(60) 阻塞 60 秒；ESP8266 深睡睡死不醒 | 未定义 DEEP_SLEEP 走 delay(s*1000)；ESP8266 深睡需 GPIO16 接 RST（Node.md 明示） | 按需选 DEEP_SLEEP/delay 两种语义；8266 检查 WAKE→RST 硬线 |
| 294 | 【FDRS】只改 fdrs_globals.h 不另写设备级时间配置时编译报 STD_OFFSET 未定义 | fdrs_globals.h:33 的 GLOBAL_DST_OFFSET 引用了 GLOBAL_STD_OFFSET 的短名 STD_OFFSET | 全局宏只引用全局名；示例 config 双份 define 掩盖了该缺陷 |
| 295 | 【FDRS】2035-06 之后 FDRS 时间功能整体静默失效 | VALID_TS 硬编码窗口 [1718000000,3318000000]，越界 validTimeFlag=false 且无告警 | 时间窗参数化并打印失效日志；借鉴『有效期窗口』设计本身（防收到 1970 脏时间） |
| 296 | 【FDRS】LoRa SF12 时 ACK 永远超时引发重传风暴 | GLOBAL_ACK_TIMEOUT=1000ms 小于 SF12 单帧 ToA（125kHz 下 2s+） | 高 SF 同步调大 ACK_TIMEOUT 与 LORA_INTERVAL（须大于 ToA） |
| 297 | 【FDRS】网关改 MAC 后 ESP-NOW 全断 | esp_wifi_set_mac 必须在 WiFi.mode(STA)+disconnect 之后、esp_now_init 之前，且只改 STA 接口 MAC | 调用序固定；MAC_PREFIX 区分多套网络时全网统一前缀 |
| 298 | 【FDRS】ESP8266 网关加 GPS 直接编译 #error | 8266 唯一 UART 无第二路收 GPS（fdrs_globals.h:55-57 显式拦截） | GPS 网关用 ESP32 双 UART 起 |
| 299 | 【FDRS】串口桥接双网关时调试口也被灌数据 | sendSerial() 同时写 UART_IF 和 Serial（非 8266） | 数据口/调试口分离；量产关 FDRS_DEBUG |
| 300 | 【FDRS】局域网任意主机可 OTA 刷写网关 | ArduinoOTA 默认无认证（fdrs_gateway_ota.h 注释保留 setPassword 示例） | setPassword(Hash) 必开；任何 OTA 入口都要认证 |

## 量产安全类（301–320）

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 301 | 【安全】启用签名+加密后烧录 boot loop / `invalid header: 0xffffffff` | bootloader 体积变大仍用 0x8000 分区表偏移，与 bootloader 重叠 | `CONFIG_PARTITION_TABLE_OFFSET=0x9000/0xD000`（官方安全示例两档） |
| 302 | 【安全】`ESP_ERR_NVS_CORRUPT_KEY_PART` 且不可恢复 | nvs_keys 分区带旧密文/脏数据，与新密钥对不上 | 烧前整区擦净（pytest 先例 `erase_partition('nvs_key')`）；密钥一旦换旧数据即废 |
| 303 | 【安全】RELEASE 模式下 `idf.py flash` 烧不进/烧进不跑 | 明文路径被禁 + esptool stub 干扰密文写入 | `encrypted-app-flash` / `encrypted-flash`；手动路径 `esptool --no-stub write-flash --force` |
| 304 | 【安全】想验证加密生效但读回全是明文 | 用 `esp_partition_read` 验证（走 MMU 解密路径） | 验证必须 `esp_flash_read(NULL, buf, addr, len)` 读原始密文 |
| 305 | 【安全】离线 encrypt_flash_data 结果与芯片运行时不一致 | AES-XTS 双密钥两半相同（espsecure 不接受对称密钥；全零仅 ESP32 旧 AES 可用） | XTS 两半必须不对称（官方 pytest 用 0xFF+31×0x00 形态） |
| 306 | 【安全】烧错 JTAG 禁用等级设备变砖 | 混淆三层：HARD_DIS_JTAG / DIS_PAD_JTAG 均不可逆，SOFT_DIS_JTAG 才可逆 | 产线一律 SOFT_DIS_JTAG=7 留 RMA 余量；烧前 espefuse summary 核对 |
| 307 | 【安全】JTAG 状态判定与预期不符 | SOFT_DIS_JTAG 是奇偶计数（置位奇数=禁用）非布尔；官方脚本按置位数取模判断 | 判定顺序：硬禁→pad 禁→SOFT 奇偶三层级联 |
| 308 | 【安全】enable_jtag 成功后一重启 JTAG 又失效 | token 使能是会话级（esp_hmac_jtag_enable 到下次复位） | 每次上电重新 enable；产线固件可内嵌 token 自动重放（target_add_binary_data TEXT） |
| 309 | 【安全】RMA token 永远验证失败 | 自造 HMAC 消息/加盐 | 消息固定为 32 字节全 0x00（jtag_example_helper.py generate_token 实现） |
| 310 | 【安全】多 purpose eFuse 块时第二块启用结果被吞 | 官方例把 esp_err_t 当布尔 `status = status && esp_hmac_jtag_enable(...)`（OK=0 为假短路） | esp_err_t 不参与逻辑运算；逐块 `if (ret != ESP_OK)` 串联 |
| 311 | 【安全】倒计时日志瞬间刷完（官方例同款） | `vTaskDelay(1/portTICK_PERIOD_MS)` 整数除法得 0 tick | `vTaskDelay(pdMS_TO_TICKS(1))` |
| 312 | 【安全】签名私钥丢失后设备整体变砖 | 未用的 SECURE_BOOT_DIGEST1/2 被固件首启自动烧 revoke 位（eFuse 不可逆） | PEM 离线备份入保险柜；用 DIGEST1/2 烧多把密钥留升级通道 |
| 313 | 【安全】首启日志报 SB/FE 模式不匹配错误误判为故障 | 固件自烧 eFuse 前后的 RELEASE/DEVELOPMENT 过渡态（烧完 esp_restart 即对齐） | 属预期日志，等重启完成再下结论，不要当场刷机 |
| 314 | 【安全】自定义 NVS 分区初始化拿不到 HMAC 派生密钥 | `nvs_flash_read_security_cfg_v2` 只读不生成；密钥生成只发生在默认分区 `nvs_flash_init()` | 先初始化默认 NVS 分区再挂自定义分区；顺序不可倒 |
| 315 | 【安全】HMAC 派生 NVS 解密失败 | `CONFIG_NVS_SEC_HMAC_EFUSE_KEY_ID` 默认 0 与实际烧录块号错位 | menuconfig 显式设成 burn_key 所用块号；espefuse summary 双侧核对 |
| 316 | 【安全】Key Manager 工程编译失败/签名缓冲溢出 | 仅 C5/P4/S31 支持；RSA 位宽随目标 SOC_RSA_MAX_BIT_LEN（C5=3072、P4=4096） | 签名缓冲用宏推导；跨芯片移植重算 RSA_KEY_BYTES |
| 317 | 【安全】psa_destroy_key 之后内存泄漏 | PSA opaque key 的载体结构体（esp_ecdsa_opaque_key_t/recovery_info/ds_data）是普通堆内存 | destroy 只销毁 PSA 句柄；结构体与缓冲手动 free |
| 318 | 【安全】给 esp_secure_cert 分区再叠加 flash 加密期待双保险 | DS 预配设备该分区存的是设备证书+CA+密文私钥，本身已安全 | 只在非 DS 设备或 USER_DATA 明文槽需要额外保护时加密 |
| 319 | 【安全】esp_secure_cert 写 API/secure verification 编译直接报错 | 两者硬门槛 IDF ≥ 5.3（CMake FATAL_ERROR，非运行时判断） | 升级 IDF≥5.3 或关闭对应 CONFIG |
| 320 | 【安全】拉取 esp_secure_cert_mgr 报 404 / 找不到分支 | 该仓库默认分支是 main（非 master）；trees API 按 master 查必 404 | git/API 均用 main；组件管理器走 components.espressif.com |

## ADC/传感器文档校准类（321）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 321 | 【ADC】照抄文档写 `adc_oneshot_new_adc_unit()` 编译报 undefined reference；C3 按 0–3.1V 设计分压近满量程读数失真 | 5.3 实际函数名是 `adc_oneshot_new_unit`（`_adc_unit` 是社区常见笔误）；C3 在 12dB 衰减下推荐量程约 0–2.5V，与 S3 的 0–3.1V 不可混用 | 头文件 esp_adc/adc_oneshot.h 为准（正例评测探针 m09207 实锤修正：peripheral-recipes.md §7 已同步改）；采锂电 4.2V 用 ≥2:1 分压留 20% 裕量 |


## IDF 轨 NimBLE/GATT 类（322–335）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 322 | `ble_gatts_start()` 返回 `ESP_ERR_NO_MEM` 或启动断言 | 资源未按 count_cfg 预留/超上限；count_cfg 只计数、不分配 | 按 `ble_gatts_count_cfg()` 返回的用量调 `sdkconfig`（BLE_GATTS_MAX_*），`start` 才真正 malloc |
| 323 | 服务表少哨兵 → 遍历越界崩溃 | `ble_gatt_svc_def[]` 末项必须全零 | 数组以 `{0}` 结尾，不要用 NULL 指针混排 |
| 324 | `val_handle` 句柄乱码/写坏 | 存放句柄的变量是栈局部，注册后函数返回 | 句柄用全局/静态变量，注册与连接回调间生命周期对齐 |
| 325 | notify 发出但对端收不到 | 对端未写 CCCD 订阅，驱动不自动判断 | 只有收到 `ESP_GATTS_CONF_EVT` 或对端 CCCD 写入后才发；开发期可用 `ble_gatts_notify_custom` 强发（不查 CCCD） |
| 326 | 单包 >20 字节被截断 | MTU 未交换（默认 23） | 连接后 `ble_gattc_exchange_mtu` 或对端主动；应用层分包 |
| 327 | 断开后 conn_handle 复用导致异常 | handle 是循环复用的，回调里存了旧 handle | 以 `ESP_GATTS_DISCONNECT_EVT` 为准清零状态 |
| 328 | host 任务栈溢出 | `CONFIG_BT_NIMBLE_HOST_TASK_STACK_SIZE` 默认 4096 偏小 | 提到 5120-8192，大 GATT 表/多连接必调 |
| 329 | 广播 UUID 端序错误 | 16 位 UUID 按小端在 `ble_uuid_t` 里 | 用 `BLE_UUID16_INIT()` 宏，勿手写字节序 |
| 330 | 开 EXT_ADV 后 legacy 广播返回 ENOTSUP | `BT_NIMBLE_EXT_ADV=y` 时老 API 全部失效 | 迁移到 `ble_gap_ext_adv_*` 全套，或关掉 EXT_ADV |
| 331 | 手动 controller init 返回 INVALID_STATE | `nimble_port_init()` 自动拉起 controller/HCI | 不要再手动 `esp_bt_controller_init/enable`（除非用 host-only 配置） |
| 332 | deinit 后重启状态残留/断言 | `nimble_port_deinit` 后需同步 `esp_nimble_hci_deinit` 的顺序 | 按文档顺序 deinit：停 host → hci deinit → controller deinit |
| 333 | periodic adv 在 ESP32 上不可用 | ESP32 不支持扩展广播硬件 | 换 S3/C3/C6，或放弃周期广播 |
| 334 | 多连接下 mbuf 耗尽 | `CONFIG_BT_NIMBLE_MSYS_1_BLOCK_COUNT` 偏小 | 按连接数×包数调大 msys 块数 |
| 335 | 绑定掉电丢失 | `BT_NIMBLE_NVS_PERSIST` 默认 n，bond 只存 RAM | Kconfig 开 `BT_NIMBLE_NVS_PERSIST=y` 即可：端口的 `MYNEWT_VAL_BLE_STORE_CONFIG_PERSIST` 随之置 1，bond 存取由 NimBLE 自己接管，不要手动调 `ble_store_config_init()`（无头文件声明，仅限 sysinit 调用） |

## ULP 协处理器类（336–348）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 336 | 主核读 ULP 变量恒 0 | 生成声明不带 volatile | 主核侧自写 `extern volatile uint32_t ulp_x;` |
| 337 | `ulp_riscv_load_binary` 返回 `ESP_ERR_INVALID_SIZE` | bin 超保留区（S2/S3 上限 8176B） | 精简 ULP 代码或调 `CONFIG_ULP_COPROC_RESERVE_MEM`（S2/S3 硬顶 8176） |
| 338 | 改 ULP 代码不生效 | bin 已嵌入主固件，只重烧主核不重编 | `idf.py build flash` 全量（ULP 无独立烧录） |
| 339 | 深睡中 ULP 访问 SPI/UART 挂死 | ULP 只映射 RTC 域 | 只用 ADC/RTC IO/RTC I2C(S3)/touch/RTC_CNTL/SENS |
| 340 | ULP 里 `printf` 链接失败 | ULP 工程无 newlib | `ulp_riscv_print_install` + `print_*` |
| 341 | GPIO 唤醒重复触发/睡不下去 | 电平状态未清 | 每轮 `ulp_riscv_gpio_wakeup_clear()` |
| 342 | ULP 栈被踩/异常复位 | `__stack_top` 即保留区末尾，栈无固定大小 | 减大 buffer、避免深调用链 |
| 343 | 触摸唤醒无效 | 唤醒源枚举只有 TIMER/GPIO | ULP 侧判阈值后 `ulp_riscv_wakeup_main_processor()`（SW 中断） |
| 344 | S3 首次 `ulp_riscv_run` 挂死（IDF-4510） | `COCPU_SEL` 清除时机 | 用 `ulp_riscv_config_and_run`，勿手抄寄存器操作 |
| 345 | 深睡电流不降 | ULP `main` 没停机 | `main` 直接返回（自动 halt）或显式 `ulp_riscv_halt()` |
| 346 | C6 抄 `ulp_riscv_*` 编译失败 | C6 是 LP core（组件 `ulp/lp_core`） | 用 `ulp_lp_core_run/load_binary/stop` + 位掩码唤醒源 |
| 347 | ULP 内部中断不触发 | `ULP_RISCV_INTERRUPT_ENABLE` 默认 n | menuconfig 打开该选项 |
| 348 | RTC ADC 读恒 0 | 未 `ulp_adc_init` 且只支持 ADC_UNIT_1 | 深睡前初始化 + 给 RTC_PERIPH 保电 |

## 经典蓝牙 A2DP 类（349–357）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 349 | `esp_bt_controller_enable(CLASSIC_BT)` 返回 `ESP_ERR_NOT_SUPPORTED` | S3/C3/C6 无 Classic BT 硬件 | 换 ESP32；Kconfig 里 A2DP 菜单项都不会出现 |
| 350 | 上电即爆音/卡顿 | `data_cb` 里写 I2S/打日志/阻塞 | 回调里只 memcpy 进 ringbuf |
| 351 | 周期性断流 underflow | ringbuf 水位不足或 I2S 任务饿死 | 加大 32KB 水位、提 BtI2STask 优先级 |
| 352 | 事件丢失、漏 `PROF_STATE_EVT` | 回调注册晚于 `sink_init`；队列 10 且只等 10ms | 注册顺序放 `bluedroid_enable` 后 `sink_init` 前 |
| 353 | 音调/声道错、首包咔哒 | 忽略 `ESP_A2D_AUDIO_CFG_EVT`；DMA 残留 | 按 mcc.cie.sbc 重配采样率/声道，保持 `auto_clear=true` |
| 354 | 断开后手机搜不到 | 连接时设了 NON_DISCOVERABLE 且未恢复 | 断开事件里恢复 `set_scan_mode` |
| 355 | 重连失败 | 对已连状态直接 connect | 先 `esp_a2d_sink_disconnect` 再 connect |
| 356 | 初始化内存不足 | BLE 内存未释放 | `esp_bt_controller_mem_release(ESP_BT_MODE_BLE)` + BR/EDR only |
| 357 | Wi-Fi 大流量时卡顿/断流 | 软件共存抢占 | 开 `CONFIG_ESP_COEX_SW_COEXIST_ENABLE`，必要时 bluedroid 锁核 |

## IDF 轨 esp32-camera 驱动类（358–373）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 358 | `frame buffer malloc failed` | PSRAM 未开/太小（UXGA JPEG 384KB/帧，fb_count=2 需 ≥4MB） | 开 `CONFIG_SPIRAM`，降分辨率或 fb_count |
| 359 | fb_count=2 + LATEST 只见 1 帧缓冲 | 队列被压成 `fb_count-1` | fb_count=3，或改 WHEN_EMPTY |
| 360 | `fb_get` 卡 4s 返 NULL | 无 VSYNC/PCLK：接线/PWDN/XCLK 不对 | 看 `Detected camera at address=` 日志，量 XCLK |
| 361 | 调 `jpeg_quality` 画质反降/体积反增 | 两套语义相反：config 0-63 越小越好；`frame2jpg` 0-100 越大越好 | 按接口分别记忆，转码用 frame2jpg 语义 |
| 362 | RGB565 偏色（红蓝互换/发紫） | 转换器默认按**大端**解释 | `jpgSetRgb565BE(false)` 或自行 swap |
| 363 | RGB/YUV 慢、丢行，开 Wi-Fi 更糟 | 每帧 memcpy 过滤 + 写 PSRAM | 采 JPEG，再 `fmt2rgb888/frame2bmp` |
| 364 | PSRAM DMA 偶发花屏/半帧 | DMA 绕 cache，读 fb 前未同步 | 保持驱动 `esp_cache_msync`；读 fb 前勿假设一致 |
| 365 | 20MHz 下 OV2640 丢帧 | >10MHz 切高速采样，时序更敏感 | 降 10MHz 验证；S3 注意 160MHz 整除 |
| 366 | 上电黑屏、探测全失败 | 反相 PWDN 模组按 1=断电处理 | 改 `pin_pwdn=-1` 或加反相电路 |
| 367 | 指定 `sccb_i2c_port` 无效 | 仅 `pin_sccb_sda == -1` 时才读该字段 | 二者对齐，或 sda=-1 复用系统总线 |
| 368 | SCCB 提速 400k 不生效 | 默认 100000（范围 100k-400k，**非上限**） | 改 `CONFIG_SCCB_CLK_FREQ` |
| 369 | 多任务同时 `fb_get` 抢帧/死等 | 全局单 `cam_obj`/单队列 | 单抓帧任务 + 自建分发队列 |
| 370 | 丢帧 `FBQ-SND/OVF` | 消费慢，队满丢最旧或停 DMA | 降分辨率/质量，或改 LATEST |
| 371 | S3 找不到“硬件 JPEG 编码器” | 不存在；`esp_jpeg` 只是解码 | 转码只能软件 `fmt2jpg` |
| 372 | GC0308/GC2145 设 JPEG 无效 | `support_jpeg=false`，`set_quality` 是 dummy | 只能 RGB565/YUV422/GRAYSCALE |
| 373 | 重复归还 fb / 归还后再读 buf 画面花 | `fb_return` 后槽位重新开 DMA 覆写 | 归还即弃指针，读数据必须在 `fb_return` 前完成 |

## Matter/Thread 类（374–387）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 374 | Matter 设备配网"成功"但重启后失忆 | `nvs_flash_init` 在 `esp_matter::start` 之后才调 | 必须先 init NVS（含 erase 重试），再建 node |
| 375 | esp-matter 编译报 connectedhomeip 组件冲突 | main 分支配 IDF 5.3（该组合要求 IDF 6.0.2） | 按分支对应 IDF：v1.4 线 ↔ 5.3.x |
| 376 | `ESP_MATTER_PATH` 未设置，build 找不到 chip 组件 | 环境变量缺失 | `export ESP_MATTER_PATH=<esp-matter 根>`，并 source export.sh |
| 377 | 子模块陈旧导致编译错 | 未 `git submodule update --init --recursive` | 更新子模块 + 删 build/sdkconfig 重来 |
| 378 | 设备上生产后生态拒配 | 示例的测试 VID/PID/DAC 未替换 | 换 CSA 签发 VID/PID/DAC/PAI/CD，写入生产分区 |
| 379 | BR 起不来，H2 侧无响应 | RCP 固件没刷或版本不匹配 | 刷 ot_rcp 或开 `AUTO_UPDATE_RCP`，H2 与主机同版本线 |
| 380 | 亮度调节几天后设备假死 | 高频属性未设 deferred persistence，NVS 写穿 | `attribute::set_deferred_persistence()` |
| 381 | C6（纯 Thread 配置）RAM 莫名紧张 | 忘关 Wi-Fi station | `CONFIG_ENABLE_WIFI_STATION=n` |
| 382 | BR 能连 Thread 但终端出不去 | 缺 IPv6 路由钩子 | `LWIP_HOOK_IP6_ROUTE_DEFAULT=y` + BR 自带钩子 |
| 383 | 4MB flash 模组 Matter 固件装不下 | 双 OTA + 1.26MB+ 固件 | 8MB flash 起步 |
| 384 | console "matter" 命令不存在 | 命令在 `esp_matter::start` 之前注册 | 启动后再 `esp_matter::console::init()` |
| 385 | 配网成功瞬间崩溃（栈溢出） | `CHIP_TASK_STACK_SIZE`/`THREAD_TASK_STACK_SIZE` 太小 | 官方值：chip 10K、thread 8K、主任务 7.2K |
| 386 | 控制器发现不了设备 | mDNS/DNS-SD 被裁剪 | `USE_MINIMAL_MDNS=n` + `ENABLE_EXTENDED_DISCOVERY=y` |
| 387 | 被移除 fabric 后设备不可再配 | 未处理 `kFabricRemoved` | fabric 数归零时重开 commissioning window |

## Core Dump 取证类（388–397）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 388 | 设备重启后完全无 core 可看 | `ESP_COREDUMP_ENABLE_TO_FLASH` 默认 None | 量产前显式开 Flash 模式 |
| 389 | `esp_core_dump_init` 报 "No core dump partition" | 分区表缺 `data,coredump` | 加 128–256KB 分区 |
| 390 | 崩溃写 core 时直接 assert 二次崩溃 | 分区 64KB 装不下多任务栈 | 按任务数×8KB 估算扩容 |
| 391 | `espcoredump.py` 报 SHA256 mismatch | 用了不同固件的 .elf | 固件与 core 严格配套；build 目录保留 |
| 392 | 加密 flash 下 core 分区明文 | 分区未标 `encrypted` | 分区 flags 加 encrypted，或只回传 summary |
| 393 | 改分区表后旧 core 解析失败 | config CRC 不匹配 | 清空 core 分区重新抓 |
| 394 | 崩溃时任务栈大量丢失 | `MAX_TASKS_NUM` 太小（默认 64 也可能不够） | 调大；确认分区容量 |
| 395 | 第二次崩溃覆盖了第一现场 | 默认覆盖写 | `ESP_COREDUMP_FLASH_NO_OVERWRITE=y` |
| 396 | 开了 CAPTURE_DRAM 后写 core 卡死 | 全内存快照体积巨大 | 只抓栈；需要全内存时确认分区足够 |
| 397 | UART 模式 core 被日志截断 | base64 段与日志混流 | 用起止标记解析，或专口输出 |

## ESP-DL 边缘 AI 类（398–407）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 398 | C3 上跑 YOLO 直接 OOM | 无 PSRAM/算力不足 | S3/P4 + 8MB PSRAM 起步 |
| 399 | 量化脚本报算子不支持就放弃 | 未先查 `operator_support_state.md` | 换算子或改模型结构后再量化 |
| 400 | 实机精度暴跌，板上"模型不准" | 校准集与部署分布偏差大 | 校准集覆盖光照/角度/背景 |
| 401 | 推理时 Wi-Fi 断开/重启 | `max_internal_size` 抢光内部 RAM | 内部 RAM 封顶 256–512KB，其余进 PSRAM |
| 402 | 每帧卡顿 300ms | 每帧 new Model（重复初始化） | 常驻加载一次 |
| 403 | 推理正常但结果全错 | 前处理（归一化/BGR 顺序）与训练不一致 | 逐位对齐训练脚本 |
| 404 | `.espdl` 加载失败 | 模型格式版本与 ESP-DL 不兼容 | 用同版本 esp-ppq 重新导出 |
| 405 | 模型放 flash rodata 后内存仍爆 | 未开 `CONFIG_SPIRAM_RODATA` | 开 SPIRAM_RODATA 或改分区加载 |
| 406 | 固件塞不进 flash | 模型文件过大 | 独立模型分区/外挂存储，按需加载 |
| 407 | float 模型跑得极慢 | S3 无 FPU 加速 | 必须量化（w8a8 起步） |

## ESP_PM / Light Sleep 类（408–415）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 408 | `esp_pm_configure` 返回 NOT_SUPPORTED | `CONFIG_PM_ENABLE` 未开 | menuconfig 打开 PM |
| 409 | configure 返回 INVALID_ARG | `min_freq_mhz` 不在芯片档位 | 用 40/80/160/240（S3）合法档 |
| 410 | 电流降不下来 | 电源锁泄漏（acquire 未 release） | `esp_pm_dump_locks` 排查；异常路径配对释放 |
| 411 | light sleep 配置了但从不睡 | 业务任务 10ms 忙等轮询 | 改事件驱动（队列/中断） |
| 412 | 唤醒后立刻又唤醒（死循环） | GPIO 电平唤醒未等电平恢复 | 等 inactive（例程 `example_wait_gpio_inactive`） |
| 413 | light sleep 丢串口日志/命令 | 睡前进 UART FIFO 未发完 | `uart_wait_tx_idle_polling` |
| 414 | I2C 事务偶尔超时/错乱 | 事务跨进 light sleep 被截断 | 事务前置 `ESP_PM_NO_LIGHT_SLEEP` 锁 |
| 415 | Matter 设备配 light sleep 后失联 | 用了 Deep Sleep 语义/断连 | Matter 只能用 light sleep 档 |

## esp_console REPL 类（416–423）

| # | 症状 | 根因 | 修法 |
|---|---|---|---|
| 416 | 命令行输入乱码/丢字符 | 开了二级串口 console | `CONFIG_ESP_CONSOLE_SECONDARY_NONE` |
| 417 | UART 打印与命令互相打断 | 两个驱动抢同一 UART | 只用 REPL；日志另口或过滤 |
| 418 | 命令执行段错误 | argtable 表缺 `arg_end` | 参数表末项 `arg_end(n)` |
| 419 | 命令里大缓冲导致栈溢出 | REPL 任务栈小 | 大缓冲用堆/缩短命令处理 |
| 420 | 历史文件里有明文密码 | 历史持久化未掩码 | 敏感命令禁用历史或掩码 |
| 421 | 量产固件仍有调试后门 | 命令未按编译开关剔除 | `#if CONFIG_ENABLE_DEBUG_CMDS` 包住 |
| 422 | USB-JTAG 下 console 无输入 | 未关二级 console / 行尾模式错 | 关二级口，用 `esp_console_new_repl_usb_serial_jtag` |
| 423 | `idf.py monitor` 与 REPL 冲突 | monitor 抢串口 | 用 REPL 时以 `idf.py monitor` 优先，或换口 |

## ESP-IDF 6.x 迁移类（424–465）

从 5.3 升到 5.4 / 5.5 / 6.0 / 6.1 时的编译期与运行期变化。完整对照见 [idf-migration-v6.md](idf-migration-v6.md)。

| # | 症状 | 根因 | 修法 |
|---|------|------|------|
| 424 | 5.3 工程在 IDF 6.x 编译报 `driver/adc.h: No such file or directory`（`dac` / `i2s` / `timer` / `pcnt` / `rmt` / `mcpwm` / `sigmadelta` / `temp_sensor` 同理） | 6.0 彻底删除 legacy 驱动，依赖的 HAL 层一并删除 | 换新驱动（`esp_adc/adc_oneshot.h`、`driver/gptimer.h`、`driver/pulse_cnt.h` 等）；别把旧头文件拷进工程 |
| 425 | `REQUIRES driver` 的工程在 6.x 报 `gpio.h: No such file or directory` | 6.0 起 legacy `driver` 不再连带 18 个 `esp_driver_*` 组件 | 逐个写 `esp_driver_gpio`、`esp_driver_spi` 等依赖 |
| 426 | I2C 探测设备在线：NACK 分支不再进入 | 6.0 新 I2C master 遇 NACK 返回 `ESP_ERR_INVALID_RESPONSE`（原 `ESP_ERR_INVALID_STATE`） | 两个码都当「无应答」处理；探测用 `i2c_master_probe` |
| 427 | 多唤醒源设备唤醒后判断错唤醒原因 | `esp_sleep_get_wakeup_cause()` 只返回一个源，6.0 已弃用 | 用 `esp_sleep_get_wakeup_causes()` 位图逐位判断 |
| 428 | GPIO 深睡唤醒在 6.x 编译报 `esp_deep_sleep_enable_gpio_wakeup` 未声明 | 6.0 API 改名 | `esp_sleep_enable_gpio_wakeup_on_hp_periph_powerdown()`；驱动级用 `gpio_wakeup_enable_on_hp_periph_powerdown_sleep()` |
| 429 | 自定义 VFS 在 6.x 编译时满屏 `Context pointer-less API is deprecated` 告警；把警告当错误的 CI 因此挂掉 | 无 `ctx` 的回调成员带 deprecated 属性（`vfs/include/esp_vfs.h:71-78`）。6.0 起「默认警告即错误」有例外：v6.1.1 默认带 `-Wno-error=deprecated-declarations`（`tools/cmake/build.cmake:186`），按源码推断只告警、不中断编译（未编译实测）；工程自己加了 `-Werror=deprecated-declarations` 才会直接失败 | 用带 `void *ctx` 的 `_p` 回调 + `ESP_VFS_FLAG_CONTEXT_PTR`，或迁到 `esp_vfs_register_fs()`；临时压掉开 `CONFIG_VFS_SUPPRESS_CTX_DEPRECATION` |
| 430 | 6.x 链接报 `tcsetattr` / `tcgetattr` undefined reference | 6.0 `CONFIG_VFS_SUPPORT_TERMIOS` 默认关 | menuconfig 打开该选项 |
| 431 | 升到 6.x 后 flash 擦写期间任务调度 / 队列操作变慢 | FreeRTOS 与 ring buffer 函数默认放 flash（5.3 默认 IRAM） | 确认是时序问题后开 `CONFIG_FREERTOS_IN_IRAM` / `CONFIG_RINGBUF_IN_IRAM` |
| 432 | 5.3 的 `CONFIG_SPI_MASTER_IN_IRAM=y` 在 6.x 不生效 | 6.0 起该选项依赖 `CONFIG_FREERTOS_IN_IRAM` 且默认 n | 先开 `CONFIG_FREERTOS_IN_IRAM` |
| 433 | 6.x 上按任务重定向 `stdin/stdout/stderr` 不再生效 | 6.0 默认 libc 改 Picolibc，标准流是全局的 | 日志重定向改 `esp_log_set_vprintf()`；或切回 `CONFIG_LIBC_NEWLIB` |
| 434 | Release 构建里 `assert(check())` 的副作用消失 | 6.0 `CONFIG_COMPILER_ASSERT_NDEBUG_EVALUATE` 默认 n，定义了 `NDEBUG` 时表达式不求值 | 副作用移出 assert |
| 435 | 升到 6.x 后全局对象构造顺序与 5.3 相反 | 6.0 `.init_array` 统一按 `__libc_init_array()` 升序（原降序） | 用 `__attribute__((constructor(PRIO)))` 显式定序；靠头插建链表的改尾插 |
| 436 | 量产烧了 `nvs_keys` 分区，NVS 加密却没按预期工作 | 6.0 起「有 HMAC 外设且开 flash 加密」的芯片默认改 HMAC 密钥保护方案 | 沿用旧方案显式设 `CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC=y`；用 HMAC 方案改烧 eFuse HMAC 密钥 |
| 437 | 6.x 上 `mbedtls_sha256_*` / `mbedtls_md_*` 链接失败；或连老服务端 TLS 握手失败 | Mbed TLS 4.0：legacy crypto API 删除；DHE、无前向保密的 RSA 密钥交换、<250 位曲线删除 | 迁 PSA Crypto；对端换 ECDHE 套件 |
| 438 | 6.x 上 ESP-ECDSA 旧接口（5.x 的 `ecdsa_alt.h` 里那几个 `esp_ecdsa_*` 函数）未定义；或 HMAC / DS 新代码照 5.x 教程直接调 `esp_hmac_calculate()` / `esp_ds_sign()` | 硬件加密外设的官方接口改走 PSA 驱动。已核 6.1.1：ECDSA 旧接口连同 `ecdsa_alt.h` 一起删除（5.3.1 的声明在 `components/mbedtls/port/include/ecdsa/ecdsa_alt.h`）；`esp_hmac_calculate()`、`esp_ds_sign()` **仍在**（头文件移到 `esp_security/include/`，没标弃用），旧代码能编译，只是不再是推荐路径 | 新代码用 `esp_hmac_opaque_key_t` / `esp_rsa_ds_opaque_key_t` + `psa_import_key()`（官方迁移指南写法）；旧调用可先保留 |
| 439 | 以太网工程在 6.x 报 `esp_eth_mac_new_w5500` 未声明，或 `CONFIG_ETH_RMII_CLK_INPUT` 不存在 | 6.0 PHY / SPI 网卡驱动外移到组件库，RMII 时钟 Kconfig 删除 | `idf.py add-dependency "espressif/w5500"` 等对应组件；RMII 时钟改在 `eth_esp32_emac_config_t.clock_config.rmii` 里配 |
| 440 | `esp_wifi_init()` 第二次调用返回 `ESP_ERR_INVALID_STATE`（5.3 返回 `ESP_OK`） | 6.0 行为变更：重复初始化直接报错 | 整个工程只初始化一次 Wi-Fi，其余模块用 `esp_wifi_start/stop` |
| 441 | 升到 5.5+ 后 ESP-NOW 发送回调签名不匹配 | 回调参数改为 `const esp_now_send_info_t *tx_info` | 回调里用 `tx_info->des_addr` |
| 442 | ESP-NOW 设置速率报 `esp_wifi_config_espnow_rate` 未声明 | 6.0 删除 | `esp_now_set_peer_rate_config(peer_addr, &config)` |
| 443 | 6.x 上 `cJSON.h` / `mqtt_client.h` / `wifi_provisioning.h` 找不到 | 组件外移：`json`、`mqtt`、`wifi_provisioning`（改名 `network_provisioning`）、`usb`、`touch_element` | `idf.py add-dependency` 加对应组件；配网 API `wifi_prov_*` 改 `network_prov_*`，其余 API 不变 |
| 444 | 6.x 编译报 `xTaskGetAffinity` / `xTaskGetIdleTaskHandleForCPU` / `xQueueGenericReceive` 未定义 | 6.0 删除 FreeRTOS 兼容函数。已核 6.1.1：`task.h`、`queue.h`、`idf_additions.h`、`portmacro.h` 都没有旧名。别误判：`vTaskDelayUntil` **没删**，`task.h:899–907` 仍是兼容宏 | `xTaskGetCoreID`、`…HandleForCore`、`xQueueReceive`；`pxTaskGetStackStart` 已弃用，改 `xTaskGetStackStart` |
| 445 | 6.1 上 `idf.py flash` 后新片 / 擦过的片运行异常 | 6.1 默认快速重烧，只写与上次不同的区 | 新片、空片用 `idf.py flash -a` 全量烧录 |
| 446 | `idf.py efuse …` 报错要求端口 | 6.0 eFuse 命令必须指定 `--port` / `ESPPORT` | 显式指定端口；eFuse 不可逆，烧前核对参数 |
| 447 | 升到 6.x 后编码器 / 脉冲计数乱跳 | 新 PCNT 驱动不再自动配置输入脚上下拉，悬空输入引入干扰 | 输入脚加外部上拉或 `gpio_set_pull_mode()` |
| 448 | 升到 5.4.3+ 后重连逻辑里改 Wi-Fi 配置失败，返回 `ESP_ERR_WIFI_STATE` | `esp_wifi_set_config()` 在 STA 正在连接时直接返回该错误码 | 连接过程中不改配置；要改先 `esp_wifi_disconnect()`，在 `WIFI_EVENT_STA_DISCONNECTED` 里再设 |
| 449 | 升到 5.4.1+ 后串口定长帧读到半帧 | UART VFS 的 `read()` 等到第一个字节后只返回当下可读的字节数，不再等凑满 `size` | 定长帧用 `uart_read_bytes()` 并检查返回长度；用 `read()` 就循环读到够 |
| 450 | 升到 5.4.5+ 后 `esp_timer_restart()` 返回 `ESP_ERR_INVALID_STATE` | 定时器已过期或未运行时不能 restart | 检查返回值；已停止的定时器用 `esp_timer_start_periodic()` / `esp_timer_start_once()` 重新启动 |
| 451 | 6.x 编译报 `IP_EVENT_AP_STAIPASSIGNED` 弃用（告警即错误） | 6.0 改名 `IP_EVENT_ASSIGNED_IP_TO_CLIENT`，旧名是 deprecated 别名 | 全局替换为新事件名 |
| 452 | 6.x 编译报 `WIFI_BAND_2G_5G` 未定义 | 5.4 起从 `wifi_band_t` 删除，只剩 `WIFI_BAND_2G` / `WIFI_BAND_5G` | 按频段分别配置 |
| 453 | 用 SPIRAM 的工程卡死后要等约 0.8 s 才报 `Interrupt wdt timeout on CPU0` | 启用 SPIRAM 的配置里中断看门狗默认超时改为 800 ms（原 300 ms） | 按触发时间判断卡死位置的排障要改；要旧节奏就显式配 `CONFIG_ESP_INT_WDT_TIMEOUT_MS` |
| 454 | `esp_https_ota()` 用 `http://` 地址直接失败 | `CONFIG_ESP_HTTPS_OTA_ALLOW_HTTP` 默认 n，明文 URL 被拒 | 换 HTTPS；仅测试版打开该选项 |
| 455 | 旧版（< 3.0）ESP32-P4 烧入 6.x 固件后启动异常 | 6.0 起默认按 rev ≥ 3.0 编译 | sdkconfig 加 `CONFIG_ESP32P4_SELECTS_REV_LESS_V3=y` |
| 456 | 靠 `sdmmc_host_init()` 返回码判断初始化状态的 SD 热插拔逻辑走错分支 | 已初始化时不再返回 `ESP_ERR_INVALID_STATE`，改返回 `ESP_OK`（release notes 5.4） | 自己记录初始化状态，不靠返回码 |
| 457 | SPI 外设初始化失败，日志提示 `intr_flags` 非法 | 5.4.4 起 SPI master / slave 不再接受 `ESP_INTR_FLAG_SHARED`（release notes） | `intr_flags` 去掉该标志 |
| 458 | 带预置参数分区的固件挂载只读 NVS 失败 | 5.5 起小于 0x3000 的只读 NVS 分区必须在分区表 CSV 标 `readonly`（release notes） | CSV 该行加 `readonly` |
| 459 | 自写 MbedTLS 握手的客户端报证书校验失败 | 5.4.2 起，直接用 MbedTLS 校验服务器证书前必须调 `mbedtls_ssl_set_hostname()`；走 esp-tls 层不受影响（release notes） | 握手前补 `mbedtls_ssl_set_hostname()`，或改用 esp-tls |
| 460 | OTA 升到 6.0.2+ 后读不到 PSA 持久密钥 | ECDSA / HMAC opaque key 的持久存储格式改为扁平结构，旧密钥要重新导入（release notes） | 升级流程里重新写入密钥 |
| 461 | NimBLE 工程编译报 `link_estab`、`min`、`max` 未定义 | 5.5 删除 `BLE_GAP_EVENT_LINK_ESTAB` 与 `link_estab` 结构体；5.4 起 `os.h` 不再定义 `min` / `max`（release notes） | 改用 `BLE_GAP_EVENT_CONNECT`；用到 `min` / `max` 的文件自己定义 |
| 462 | 经典蓝牙改名编译不过，或 GATT 属性值写满 512 字节被截 | `esp_bt_dev_set_device_name` 等弃用（6.0）；属性值最大长度提到 517（5.5）（release notes） | 改用 `esp_bt_gap_set_device_name` / `esp_bt_gap_get_device_name`；按 517 重算缓冲区 |
| 463 | C5 / P4 / S31 工程编译报 `key_mgr` 组件找不到 | 6.1.1 移除这三块芯片的 Key Manager（release notes） | 升级前确认目标芯片是否支持；改用芯片的硬件加密外设或 PSA 接口 |
| 464 | ESP-NOW 发 251–1470 字节，一端发得出一端收不到 | v2.0 单帧上限 `ESP_NOW_MAX_DATA_LEN_V2` = 1470，v1.0 仍为 250；v1.0 设备收到超长帧会截断或丢弃 | 两端都为 v2.0（`esp_now_get_version()` 确认）；否则控制在 250 字节以内 |
| 465 | 5.3 的 CAN 代码升到 ESP-IDF 6.x：以为 `driver/twai.h` 旧驱动被删了，急着重写；反过来，在 ESP32-C5 / H4 / S31 上编译又报 `undefined reference to 'twai_driver_install'` | **旧驱动没删，只是弃用**：v6.1.1 的 `driver/twai.h` 整份包在 `#if !CONFIG_TWAI_SUPPRESS_DEPRECATE_WARN` + `#warning` 里，`twai.c` 只在 `CONFIG_SOC_TWAI_SUPPORTED AND NOT CONFIG_SOC_TWAI_FD_SUPPORTED` 时编译（已核源码）。把「弃用」当成「已删除」的来源是只看指南标题（5.5 → 6.0）就默认删干净了：5.5 指南写的是 legacy 仍可用，6.0 指南写的是不推荐、可压警告 | 不用重写：先原样编译，不想看警告就开 `CONFIG_TWAI_SUPPRESS_DEPRECATE_WARN`；C5 / H4 / S31 必须迁到 `esp_twai.h` 节点驱动（新旧驱动不能混用）。方法：迁移清单里每一项都落到目标版本的头文件上核对（搜声明 + Kconfig），别用二手结论——`tests/test_r16_against_tree.py` 对检查器 R16 表这样复核，第一次跑就查出 3 条写错（TWAI 并未删除、`esp_sleep_enable_ext1_wakeup` 没有弃用属性、`twai_driver_delete` 从来不存在） |

使用约定：新坑追加编号＋症状原文，标注「未实测/已实测」；实测后把「以官方文档为准」替换为实测值。
