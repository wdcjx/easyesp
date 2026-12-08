# ESP-NOW Mesh 中继组网：FDRS 范式

> 来源：timmbogner/Farm-Data-Relay-System main（library.properties version=2.0.1，MIT，Arduino 库）源码精读。
> 场景：不依赖 WiFi/LoRaWAN 基础设施的 ESP-NOW + LoRa 远距传感器组网——网关链式定向路由、双传输冗余、MQTT 前端接入。
> 状态：库研读档（源码逐文件精读；未上板复测）。API 以官方仓库为准。
> 精读文件：`src/` 全部 16 模块（fdrs_node.h 439 行、fdrs_gateway.h 306 行、fdrs_lora.h 1023 行、fdrs_gateway_espnow.h 531 行、fdrs_gateway_wifi.h 275 行、fdrs_gateway_mqtt.h 198 行、fdrs_gateway_serial.h 274 行、fdrs_time.h 408 行、fdrs_datatypes.h 166 行、fdrs_globals.h 68 行、fdrs_debug.h、fdrs_checkConfig.h 403 行、fdrs_gateway_ota.h、fdrs_gateway_scheduler.h、fdrs_oled.h 143 行、fdrs_node_espnow.h 178 行）+ 6 示例 + extras/Gateway.md/Node.md。
> 依赖：ArduinoJson、RadioLib（LoRa）、PubSubClient（MQTT）；内置 ThingPulse SSD1306 驱动副本（src/ESP8266_and_ESP32_OLED_driver_for_SSD1306_displays/）。
> 支持芯片：ESP32 / ESP8266（loose 分支含 RP2040/SAMD 痕迹：fdrs_lora.h 的 ARDUINO_ARCH_RP2040 SPI1、fdrs_gateway_serial.h 的 ARDUINO_ARCH_SAMD）。

## 1. 架构与角色

两类设备（README 术语）：

| 角色 | 职责 | 关键文件 |
|---|---|---|
| **Gateway** | 基础设施：收 ESP-NOW/LoRa/UART/MQTT 包，按配置的「事件→动作」宏转发；预定向路由（无路由表、无自组织、无泛洪） | fdrs_gateway.h |
| **Node** | 端点：**Sensor**（loadFDRS/sendFDRS 上行）、**Controller**（addFDRS 注册+subscribeFDRS 订阅下行回调）、或两者兼备 | fdrs_node.h |

- **拓扑**：线/星型。网关最多配 2 个 ESP-NOW 邻居 + 2 个 LoRa 邻居（`ESPNOW_NEIGHBOR_1/2`、`LORA_NEIGHBOR_1/2`）。约定「MQTT 网关地址恒 0x00，ESP-NOW/LoRa 网关从 0x01 起」。
- **前端**（front-end）：MQTT broker 或 UART 上的 Node-RED/InfluxDB 等。官方双机方案：UART 网关（0x01）+ MQTT 网关（0x00）用 TX/RX 交叉串口对接（ ThingPulse ESPGateway 双 ESP32 板即为此设计，14/15 脚互联）。
- **中继器**（repeater）= 特殊路由配置的网关：`ESPNOW1_ACT sendESPNowNbr(2); sendESPNowPeers();`、`ESPNOW2_ACT sendESPNowNbr(1);`——前向数据走 Nbr2，反向（前端下发的控制指令）走 Nbr1（examples/2_ESPNOW_Repeater/fdrs_gateway_config.h）。
- WiFi 与 ESP-NOW 网关不能同机（§12 坑 279），跨 WiFi 边界用双机串口或 `USE_ETHERNET`。
- 依赖库极简主义：无 FreeRTOS 任务/队列——全部在 Arduino loop 上下文里用回调+自旋（yield+delay(0)）驱动，靠宏做配置组合裁剪（`#ifdef USE_*`），每设备一个 .ino + 一份 fdrs_*_config.h。

## 2. 寻址体系

**ESP-NOW 侧（自造 MAC）**：
- 6 字节 = `MAC_PREFIX`（默认 0xAA,0xBB,0xCC,0xDD,0xEE 5 字节，区分不同 FDRS 网络）+ 8 位 `UNIT_MAC`（网关）或 `GTWY_MAC`（节点指向的网关）。
- 网关在 `begin_espnow()` 里 `esp_wifi_set_mac(WIFI_IF_STA, &selfAddress[0])` **覆盖真实 STA MAC**（须在 `esp_wifi_init` 完成、`esp_now_init` 之前；ESP8266 用 `wifi_set_macaddr(STATION_IF, selfAddress)`）。节点不改 MAC（用真实 MAC 做身份）。
- ESP-NOW peer 配对靠这 5+1 字节地址；广播 MAC FF×6 加为首个 peer。

**LoRa 侧（16 位地址）**：
- `uint16_t addr = (mac_prefix[4] << 8) | UNIT_MAC/GTWY_MAC`（fdrs_lora.h:124-134）；广播 0xFFFF。
- **节点 LoRa 地址每次启动随机**：`selfAddress[4]=radio.randomByte(); selfAddress[5]=radio.randomByte();`（fdrs_lora.h:343-345）——节点用真实 ESP-NOW MAC 但 LoRa 身份不持久。

**节点数据身份**：`READING_ID`（uint16，0–65535），DataReading 的 id 字段；一个节点可订阅 256 个 id、也可用多个 id 发送。

## 3. 数据帧格式

```c
typedef struct __attribute__((packed)) DataReading {
  float d;       // 4B 数据值
  uint16_t id;   // 2B 传感器/数据点 id
  uint8_t t;     // 1B 类型码（0-37，预留高 2 位）
} DataReading;   // 共 7 字节

typedef struct __attribute__((packed)) SystemPacket {
  uint8_t cmd;    // cmd_t: clear/ping/add/ack/time
  uint32_t param; // 5 字节
} SystemPacket;
```

- **类型码 38 种**（fdrs_datatypes.h:127-164）：STATUS_T=0、TEMP_T=1、HUMIDITY_T=3、PRESSURE_T=4、LIGHT_T=5、SOIL_T=6、CO2_T=11、MOTION_T=15、VOLTAGE_T=16、CURRENT_T=18、IT_T=20（迭代计数）、LATITUDE_T=21…PM10_T=29、POWER_T=30、ENERGY_T=32、WEIGHT_T=34、NOISE_T=36。作者预留前 2 bit 扩展（64 种上限）。
- **帧大小预算不一致**：节点 `espnow_size=(250-15)/7=33`（fdrs_node.h:16），网关 `espnow_size=250/7=35`（fdrs_gateway_espnow.h:12）。
- **LoRa 帧**：`dst16 | src16 | DataReading[n] | CRC16`（头 4B + 数据 + 2B CRC；无 ACK 请求时 CRC 追加算一个 0xA1 字节作标记）。CRC 用 Modbus 多项式 0xA001 的 `crc16_update()`（fdrs_lora.h:180-194）。LoRa 包同样按 LORASIZE=(250-15)/7=33 条分包。
- **UART/MQTT JSON 协议**：`[{"id":i,"type":t,"data":d},...]`；SystemPacket 变体 `[{"cmd":c,"param":p}]`（fdrs_gateway_serial.h:155-211 按首元素有无 type/cmd 分流）。

## 4. 节点 API（fdrs_node.h）

```cpp
#include "fdrs_node_config.h"
#include <fdrs_node.h>
void setup() { beginFDRS(); }
void loop()  { loadFDRS(21.0, TEMP_T); sendFDRS(); sleepFDRS(60); }
```

| API | 行为 |
|---|---|
| `beginFDRS()` | Serial 115200、POWER_CTRL 拉高供电传感器（delay 50）、I2C/OLED、ESP-NOW（STA 模式+disconnect、广播+网关双 peer、可选 `USE_LR` 长距协议）/LoRa 初始化 |
| `loadFDRS(float d, uint8_t t)` / `loadFDRS(float d, uint8_t t, uint16_t id)` | 装载一条 DR；装满 espnow_size=33 条自动 flush |
| `bool sendFDRS()` | 同步发送：`esp_now_send` 后自旋等 `esp_now_ack_flag`（OnDataSent 回调置位）；**成功失败都清空 data_count**（fire-and-forget）。LoRa 走 `transmitLoRaSync` + ACK 重试 |
| `bool sendFDRSAsync()` | 异步入队（LoRa ring buffer；ESP-NOW 其实还是直接 send） |
| `sleepFDRS(uint32_t s)` | DEEP_SLEEP 定义时 `esp_sleep_enable_timer_wakeup(s*1e6)+esp_deep_sleep_start()`；否则 `delay(s*1000)`。睡前等 LoRa 异步完成至多 1000ms |
| `pingFDRS(timeout)` / `reqTimeFDRS()` | cmd_ping/cmd_time 探测网关、要时间 |
| `bool addFDRS(void(*cb)(DataReading))` | 注册 Controller：发 cmd_add 给网关，自旋 1000ms 等 cmd_add 回执（回执 param=网关设置的 gtwy_timeout，默认 300000ms） |
| `subscribeFDRS(uint16_t)` / `unsubscribeFDRS` | 订阅/退订 id（subscription_list[256]+active_subs[256]） |
| `loopFDRS()` | handleTime + handleLoRa + Controller 的 handleIncoming（回调分发）+ 注册刷新（`TDIFF(last_refresh, gtwy_timeout)` 前重发 cmd_add）+ 定时 printTime |

- `handleIncoming()`（fdrs_node.h:148-170）：对每条收到的 DR，扫订阅表命中则调 `callback_ptr`——**循环上界 j<255 而表长 256**（坑 292，最后一项永不匹配）。
- 节点接收分流（fdrs_node_espnow.h:88-122）：`len==5`（SystemPacket）处理 ping 回执/注册回执/时间；`len==7`（**恰好一条** DR）→ `newData=event_espnowg`；**其余长度一律按"unexpected size"丢弃**（坑 280：网关批量下发帧节点收不了）。
- ESP32 新回调签名 `OnDataRecv(const esp_now_recv_info *pkt_info, const uint8_t*, int)` 与 ESP8266 旧签名用 `#if defined()` 双轨共存（arduino-esp32 3.x 兼容写法，值得抄）。

## 5. 网关路由：事件→动作宏（fdrs_gateway.h）

配置文件里把「事件」宏定义为若干「动作」函数调用（零开销路由表）：

```cpp
// 示例：0_MQTT_Gateway —— ESP-NOW 收到未知来源数据 → 空；串口来数据 → 发 MQTT
#define ESPNOWG_ACT                       // 未知 ESP-NOW 来源（视为传感器上行）
#define ESPNOW1_ACT  sendESPNowNbr(2);    // 来自邻居 1（上游方向）→ 转邻居 2 + 广播给注册节点
#define SERIAL_ACT   sendMQTT();          // UART JSON → MQTT
#define MQTT_ACT     sendSerial();        // MQTT 命令 → UART（下行）
#define INTERNAL_ACT sendMQTT();          // 网关自身数据（loadFDRS 装载）
#define LORAG_ACT / LORA1_ACT / LORA2_ACT / ESPNOW2_ACT
```

- 可用动作：`sendESPNowNbr(1|2)`、`sendESPNowPeers()`、`sendESPNow(0xNN)`、`sendLoRaNbr(1|2)`、`broadcastLoRa()`、`sendSerial()`、`sendMQTT()`。
- 事件来源判定：ESP-NOW 收到帧后 `memcmp(&incMAC,&ESPNOW1,6)` 判邻居 1/2，否则 general（fdrs_gateway_espnow.h:60-71）；LoRa 按 16 位 src 判（fdrs_lora.h:546-556）。
- `loopFDRS()` 调度全家桶：handleTime→handle_schedule→handleCommands（SystemPacket 命令：ping 回复/注册/时间应答）→handleSerial→handleLoRa→handleMQTT→handleOTA→OLED 绘页→handleActions（数据路由分发）。
- 网关自身数据：`scheduleFDRS(sendReading, interval_ms)` 定时回调里 `loadFDRS(v,VOLTAGE_T,id); sendFDRS();` → INTERNAL_ACT（Gateway.md §User-Defined Functions）。
- 网关 16 槽调度器（fdrs_gateway_scheduler.h）：`ScheduleItem{interval,start,*fn,active}`，`millis()-start>interval` 触发后 **start=millis() 重置**——非增量法，周期漂移（坑 288）。
- UART：ESP32 `UART_IF=Serial1` 于 `RXD2/TXD2`（默认引脚按芯片：ESP32=14/15、S2/S3=18/17、C3=2/3，其余 `#error`，fdrs_gateway_serial.h:17-33）；ESP8266 与 Serial 共用。`handleSerial()` while 可用字节循环 `getSerial()`。

## 6. ESP-NOW 传输细节（fdrs_gateway_espnow.h）

- **peer 注册表**：`FDRSPeer peer_list[16]`（mac[6]+last_seen）。`add_espnow_peer()`（cmd_add 触发）：先 `getFDRSPeer` 查重→没有则 `find_espnow_peer()`（空槽 or 回收 last_seen 超 PEER_TIMEOUT=300000 的）→`esp_now_add_peer`+回发 `cmd_add` 回执（param=PEER_TIMEOUT）→时间有效再发 cmd_time（注册即授时）。文档明确：**单网关最多 16 个 ESP-NOW Controller，LoRa Controller 无上限**（broadcastLoRa 不需要注册）。
- **找满返回 -1 未检查**：第 17 个控制器注册时 `peer_list[open_peer=-1]` 越界写 UB（fdrs_gateway_espnow.h:164-172，坑 282）。
- `sendESPNowPeers()`（fdrs_gateway_espnow.h:311-337）：对每个未超时 peer 发 `thePacket[j*7]` 字节——**节点侧只认 7 字节帧**（坑 280）；且分包循环 `if(j>espnow_size){j=0; esp_now_send(ESPNOW1,&thePacket,sizeof(thePacket));}` 发的是 **VLA 全长 ln*7**（含未填数据，坑 281 一体）。
- `sendESPNow(uint8_t *dest, SystemPacket *data)`（fdrs_gateway_espnow.h:341-374）：临时 peer（发送前 add、发完 del）；**dest=nullptr 直落 `esp_now_send(nullptr,...)`**——`sendTimeESPNow()` 用它"发给所有注册节点"实为失效调用（坑 283），ESP-NOW 定时授时实际只在注册应答时发生一次。
- 发送完成等待：`esp_now_sent_flag` 回调置位 + `while(!esp_now_sent_flag) yield();`。
- `recvTimeEspNow()` 网关版（fdrs_gateway_espnow.h:475-495）：时间源优先级 `tmNetIf <= TMIF_ESPNOW` 才接受（NTP/串口/GPS/本地 RTC 优先于网间 ESP-NOW）。

## 7. LoRa 传输细节（fdrs_lora.h，RadioLib）

- **模块配置**：`RADIOLIB_MODULE SX1276/SX1278/SX1262`、`LORA_SS/LORA_RST/LORA_DIO/LORA_BUSY`（SX126x：DIO=DIO1+BUSY 引脚；SX127x：DIO=DIO0、BUSY=RADIOLIB_NC）；`USE_SX126X` 换 begin 参数（TCXO 1.6V）与 `setDio1Action`（否则 `setDio0Action(setFlag, RISING)`）；`CUSTOM_SPI` 自定义 SPI 引脚（ESP32 `SPI.begin(SCK,MISO,MOSI)`，RP2040 SPI1.setRX/TX/SCK）。
- **射频参数**（fdrs_globals.h 全局→设备配置可覆盖）：FREQUENCY 915.0、SF 7、BW 125.0、CR 5、SYNCWORD 0x12（0x34 留给 LoRaWAN）、TXPWR 17、`LORA_INTERVAL` 5000ms 缓冲释放间隔（须大于 ToA）。
- **硬件 CRC 关**：`radio.setCRC(false)`，用应用层 CRC16（含地址段的 0xA001 多项式）。
- **发送管线**：`transmitLoRaAsync` 入 DR/SP 环形缓冲（DRBUFFSIZE 100、SPBUFFSIZE 10，满则丢最旧）→ `handleLoRa()` 每次只发一包：`transmitSameAddrLoRa()` 聚合同目的地的连续 DR（上限 33）→ malloc 拷出连续段 → 发送。**包间延迟** `INTERMSGDELAY 100 + random(0,50)` ms 防碰撞（fdrs_lora.h:927-936）。
- **中断状态机**：DIO 脚 `setFlag()`（`ICACHE_RAM_ATTR`，ESP8266 ISR 要求）置 `operationDone` → `LoRaTxRxOperation()` 分流：刚才是 TX → `finishTransmit`+`startReceive` 回听+启动 ACK 计时；是 RX → `receiveLoRa()` 解包（含 CRC 校验/ACK 回发 cmd_ack/时间处理）。
- **ACK 模式**（`LORA_ACK` 定义时）：发 DR 后 `loraAckState=stInProcess`，等网关 cmd_ack/CRC_OK；超时 `FDRS_ACK_TIMEOUT`（GLOBAL_ACK_TIMEOUT 1000ms）重发，重试 `FDRS_LORA_RETRIES`（默认 2，范围 0-3）耗尽则**丢数据**（防"transmit to death"，fdrs_lora.h:832-846）。网关侧 NAK 回发被注释禁用。
- `transmitLoRaSync`：同步版（自旋 LoRaTxRxOperation），用于节点 sendFDRS。
- **错误处理 = while(true) 死循环**：radio.begin/startTransmit/startReceive 失败一律 "program halted" 挂死（fdrs_lora.h:249-252 等 4 处，坑 287）。
- 统计：rx/tx DR/SP/Unk 计数 + CRC 成功率百分比每 305s 打印。

## 8. 时间同步体系（fdrs_time.h，本库最精巧部分）

- **时间源仲裁**：`TimeSource{tmNetIf, tmAddress, tmSource, tmLastTimeSet}`。
  - `TmNetIf` 优先级（数值越大越优先）：`TMIF_NONE < TMIF_LORA < TMIF_ESPNOW < TMIF_SERIAL < TMIF_LOCAL`。
  - `TmSource`：`TMS_NONE < TMS_NET < TMS_RTC < TMS_NTP < TMS_GPS`——**收 NTP 的网关仍是 TMS_NTP，但 tmNetIf=TMIF_LOCAL**，所以「有本地源就不接受网间时间」。
  - 网间时间（LoRa/ESP-NOW/串口）只在 `tmNetIf` 低于或等于该来源时接受，且认主后只认同地址（防多网关互抢）。
- **有效性窗口**：`MIN_TS 1718000000`（2024-06-10）`< now < MAX_TS 3318000000`（2035-06-08），越界 `validTimeFlag=false` 不发时间不设 RTC（宏 `VALID_TS`，fdrs_time.h:7-9）——**2035 年后全库时间功能静默失效**。
- `setTime()`：校验窗口→算 slewSecs→settimeofday 同步系统钟→checkDST→写 RTC（**限每 60min 一次防 EEPROM 类磨损**，DS3231）→`FDRS_TIME_SEND_INTERVAL==0` 时立即对外发时间。
- **授时链**：NTP 网关（fetchNtpTime，UDP 8888→123，8s 超时）→ `sendTime()` 广播：LoRa 广播+两邻居、ESP-NOW（见坑 283 实际失效）、串口 JSON。网关节点也每 10min ping 时间源算**单向链路延迟** `netTimeOffset=ping/2/1000` 秒并 `adjTimeforNetDelay()` 校正（LoRa 长链路特性）。
- 2 小时无网间时间源心跳 → tmNetIf 重置 NONE 重新仲裁（fdrs_time.h:385-390）。
- **DST 手工实现**：USDST（3 月第 2 个周日/11 月第 1 个周日）与 EUDST（3/10 月最后一个周日）规则用 mktime 算具体日期；回拨小时防抖：`lastDstCheck += (65-tm_min)*60`（跳过整个重叠小时，fdrs_time.h:291）。
- GPS 授时：$GNZDA/$GNRMC 手工解析（60s 一次、连读 20 行），ESP8266 因单 UART 被 `#error` 禁用 GPS（fdrs_globals.h:55-57）。

## 9. MQTT / 以太网 / OTA / OLED

- **MQTT**（PubSubClient）：`client.setBufferSize(1024)`（MQTT_MAX_BUFF_SIZE）；`clientId` **硬编码 "FDRS_GATEWAY"**（fdrs_gateway_mqtt.h:87，坑 284）；重连：启动 5 次尝试（间隔 3s）+ loop 里每 5s 静默 1 次；订阅 `fdrs/command`；`mqtt_callback` 解析 JSON 数组→theData→event_mqtt。
- **以太网**：`USE_ETHERNET`（隐含 USE_WIFI 编译路径）→ ETH.begin+WiFiEvent 事件机（ARDUINO_EVENT_ETH_GOT_IP 置 eth_connected）；begin_wifi 阻塞等连接。WiFi 版：可选静态 IP（stringToByteArray 点分转 byte[4]）、连不上 10s 后 WiFi.reconnect 循环。
- **OTA**：标准 ArduinoOTA，hostname "FDRSGW"，**默认无密码**（坑 300）。
- **OLED**（SSD1306Wire 0x3C）：4 页轮播（OLED_PAGE_SECS 30s）：页 0=调试日志（5 行环形 debug_buffer，DBG 宏镜像输出）、页 4=黑屏屏保；DBG 进 OLED 会拖慢 OTA 进度条（#ifndef USE_OLED 跳过）。init_oled 硬件复位 OLED_RST。
- **USE_SD_LOG/USE_FS_LOG**：checkConfig 提示闪存日志毁 flash（fdrs_checkConfig.h:87）。

## 10. 可移植与借鉴要点（写进自己 ESP-NOW 网络时）

1. **配置三级覆盖**：`fdrs_globals.h`（全网络默认）→ 设备 `fdrs_*_config.h`（`#define WIFI_SSID` 等局部覆盖）→ 库内 `#if defined(L) #define FDRS_L L #else #define FDRS_GLOBAL_G` 桥接宏——宏级配置继承的干净范式。
2. **事件→动作宏路由**：零运行时开销、编译期裁剪、配置文件即路由表；适合功能固定的网关类固件。
3. **双轨 ESP8266/ESP32 回调签名**：`#if defined(ESP8266) 旧签名 #elif defined(ESP32) esp_now_recv_info 新签名`——多核 Arduino 库兼容样板。
4. **SystemPacket(5B)/DataReading(7B) 按长度分流**：一根管道复用控制面与数据面。
5. **PEER_TIMEOUT 半软注册**：cmd_add 注册+回执带 TTL+节点超时前重注册——无需持久化的动态 peer 管理。
6. **授时链设计**（NTP→网关→网间广播→节点，带优先级仲裁/单向延迟校正/有效期窗口）可直接搬到任何无网传感器网络。
7. **环形缓冲+同址聚合+包间随机抖动**的 LoRa 发送管线：带宽受限共享信道上的礼貌发送范式。
8. **双机串口桥接**（ESP-NOW 网关 ⇄ MQTT 网关，TX/RX 交叉，JSON 行协议）：ESP-NOW 与 WiFi 信道冲突的官方解法。
9. DEBUG_CONFIG 开机配置自检（fdrs_checkConfig.h 403 行打印全部生效配置+检查缺失）——量产前防呆。

## 11. 纪律对照（easyesp 既有规则在本库的印证）

| easyesp 纪律 | FDRS 印证 |
|---|---|
| ESP-NOW 前 `WiFi.mode(WIFI_STA)+disconnect()` | fdrs_node.h:91-92 / fdrs_gateway_espnow.h:77-78 一致 |
| 先 add peer 再 send、临发 peer 发完删 | sendESPNow(uint8_t*,SystemPacket*) 临时 peer 模式 |
| 信道一致性：不能与 WiFi STA 连接并存 | 整个架构用双机串口规避（坑 279） |
| ISR 里只置标志位 | setFlag()（ICACHE_RAM_ATTR）→ 主循环 LoRaTxRxOperation 处理 |
| 深睡前等异步发送完成 | sleepFDRS 的 isLoRaAsyncComplete 1000ms 等待 |
| ESP8266 深睡需 GPIO16→RST | Node.md:92 明示 |
| millis 周期用增量法防漂移 | 本库全部用重置法——**反面教材**（坑 288，与坑 86 同族） |
| 量产关 debug 输出防拖时序 | DBG 宏三级 verbosity + OLED 镜像开关 |

## 12. 坑位索引（→ known-pitfalls.md #279-300）

| # | 症状 | 根因 | 对策 |
|---|---|---|---|
| 279 | ESP-NOW 网关一开 WiFi 就全网丢包 | USE_ESPNOW+USE_WIFI 同机：WiFi 关联会换信道，ESP-NOW peer 全在旧信道 | 双机 UART 桥接（0_MQTT+1_UART 例）或 USE_ETHERNET；config 头注释即警告 |
| 280 | Controller 只收到单条数据，网关批量下发被丢 | 网关 sendESPNowPeers/sendESPNowNbr 发 n×7 字节帧，节点 OnDataRecv 只认 `len==sizeof(DataReading)`==7 | 自写网络接收侧用 `len%sizeof(DR)==0`；分包发送方与接收方帧长约定要写进协议文档 |
| 281 | 网关分包发数据时尾部出现乱码 DR | `DataReading thePacket[ln]` VLA 按全长初始化，循环里 `j>espnow_size` 时 `esp_now_send(…,sizeof(thePacket))` 发 ln×7 字节但只填了 j 条 | 分包时按实际填充数发 `j*sizeof(DR)`；VLA 别偷懒 |
| 282 | 第 17 个控制器注册后网关崩溃/重启 | peer_list[16] 满，find_espnow_peer 返回 -1 未判，`peer_list[-1]` 越界写 | 注册入口判 -1 拒绝或LRU 淘汰；文档明确 16 上限 |
| 283 | ESP-NOW 节点收不到周期授时（只在注册瞬间有） | `sendTimeESPNow()` 调 `sendESPNow(nullptr,&sp)`，其 else 分支直接 `esp_now_send(nullptr,…)` 失效 | 发给注册节点要显式遍历 peer_list；nullptr 参数当 fail-fast 断言处理 |
| 284 | 两个 FDRS 网关连同一 MQTT broker 互踢 | clientId 硬编码 "FDRS_GATEWAY" | clientId 拼设备地址/随机后缀；broker 侧同名 client 互踢是重连风暴经典根因 |
| 285 | ln≥30 条 DR 时 MQTT 上行静默丢失 | PubSubClient 缓冲 1024 字节，35 条 DR 的 JSON ≈1.2KB 超限，publish 返回 false 仅 DBG | setBufferSize 上限内（PubSubClient 硬顶 16KB 级）限条数分批发 |
| 286 | 节点发送失败数据就没了 | sendFDRS 失败分支同样 `data_count=0`；LoRa 重试耗尽 drop data（防重传风暴的设计取舍） | 需可靠上行就在应用层存 NVS 重发；明确「返回 false=已丢」语义 |
| 287 | RadioLib 初始化/SPI 接线错 → 设备永久挂死不重启 | 4 处错误处理 `while(true);`，Arduino loop 任务默认不挂 TWDT | 失败路径 reboot（esp_restart()）或打印后继续降级；永远别用死循环当错误处理 |
| 288 | 定时任务/注册刷新/统计间隔越跑越慢 | `start=millis()` 重置基点 + 回调耗时累计（同坑 86 家族，FDRS 全库如此） | 周期任务用 `next+=period` 增量法 |
| 289 | LoRa 节点每次重启换地址，网关侧身份漂移 | 节点 LoRa 地址 = `radio.randomByte()`×2 每次上电重抽 | 持久身份存 NVS/Preferences；或用真实 MAC 派生 |
| 290 | 节点 sendFDRS 偶发死等 | 同步等 `esp_now_ack_flag` 自旋无超时；回调异常未触发就永久循环 | 自旋加超时；或改事件+计数信号量 |
| 291 | DEBUG_CONFIG 开机配置页密码显示乱码；UNKNOWN 分支编译失败 | obfuscatePassword 返回未初始化 VLA；fdrs_checkConfig.h:376 `DGB` 拼写 | 输出前初始化缓冲；拼写用编译期断言兜底 |
| 292 | 第 256 项订阅永不生效 | handleIncoming/subscribeFDRS 循环 `j<255` 而表长 256（off-by-one 家族） | 循环上界=表长；表长用常量 |
| 293 | 没定义 DEEP_SLEEP 时 sleepFDRS(60) 卡 60 秒；ESP8266 深睡睡死 | 未定义时走 `delay(s*1000)` 阻塞；ESP8266 深睡需 GPIO16 接 RST | 供电不足/需假睡就明确用 delay 版并接受阻塞；8266 检查 wake 线 |
| 294 | fdrs_globals.h 直接编译报 STD_OFFSET 未定义 | `#define GLOBAL_DST_OFFSET (STD_OFFSET + 1)` 引用了 GLOBAL_STD_OFFSET 的短名 | 全局宏只引用全局名；示例配置都另 define DST_RULE/STD_OFFSET 双份掩盖 |
| 295 | 2035-06 后 FDRS 时间功能整体静默失效 | VALID_TS 窗口硬编码 [1718000000, 3318000000] | 时间窗参数化；失效要打日志而不是静默 |
| 296 | LoRa SF12 时 ACK 永远超时 → 重传风暴 | GLOBAL_ACK_TIMEOUT=1000ms < SF12 单帧 ToA（2s+） | 高 SF 调大 ACK_TIMEOUT；INTERVAL> ToA 同理 |
| 297 | 网关改 MAC 后 ESP-NOW 全断 | esp_wifi_set_mac 必须在 WiFi.mode(STA)+disconnect 之后、esp_now_init 之前；且只改 STA 接口 | 序序序；用 MAC_PREFIX 隔离多套网络时全网络统一前缀 |
| 298 | ESP8266+GPS 编译直接 #error | 8266 单 UART 无第二路收 GPS | ESP32 双 UART 起步 |
| 299 | 串口桥接双网关的数据同时打到 USB 调试口 | sendSerial() 同时写 UART_IF 和 Serial（非 8266） | 调试口与数据口分离；量产关 FDRS_DEBUG |
| 300 | 局域网任意主机可 OTA 刷写网关 | ArduinoOTA 默认无认证 | setPassword(Hash)；固件OTA口永远要认证 |

— FDRS 坑 279–300 完（22 条）。本文件信息密度来源：src/ 逐行精读，行号引用以 v2.0.1 main 为准。
