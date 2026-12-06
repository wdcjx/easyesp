# LTE 短信寻呼机（EDA-Pager）实战档

> 何时读：要做「收短信/收验证码/短信转发/双通道通知」类 LTE Cat.4 模组（SIM7600/A76xx/EC800 等标准 AT 集）项目；或要实现 SMS PDU 收发、长短信重组、AT URC 事件处理。
> 状态：知识沉淀（源自 EDA-Pager ESP32-C3 商用成品固件，已上板分发——固件目录含 boot_app0/bootloader/firmware/partitions 四 bin；本文对其 PDU 实现逐行核验，标注源码实锤 bug）。

## 1. 系统定位与硬件事实

| 项 | 值 | 备注 |
|---|---|---|
| 主控 | ESP32-C3 DevKitC-02 | PlatformIO + Arduino 框架 |
| LTE 模组 | 标准 AT 集模组（Serial 口） | 源码未指明型号；AT+CMGF/CMGL/CMGR/CMGS/CSCS/CCLK 全标准 |
| 显示 | ST7920 128×64，U8g2 SW-SPI | CLK=4 / MOSI=6 / CS=7；全缓冲 F 变体（1KB） |
| 按键 | GPIO 0（左/BOOT 复用）/ 1（中）/ 2（右） | INPUT_PULLUP 低有效，纯轮询 |
| 蜂鸣器 | GPIO 5，LEDC ch0 8bit | 收信三连音 1200/1600/2000Hz |
| 背光 | GPIO 3，三模式 | 0=关 / 1=常亮 / 2=收信亮-已读灭 |
| AP | SSID "EDA-Pager" / 密码 "12345678" | 硬编码弱密码（坑 243） |
| 库 | U8g2@2.36.15 / ArduinoJson@7 / ESPAsyncWebServer-esphome@3.1.0 | |
| 工作模式 | MODE_OFFLINE 收信 / MODE_ONLINE 转发 / MODE_CONFIG 配置 | 开机按键选择 |

双转发通道：①HTTP 推送（GET `{sms}` 占位符或 POST 查询参数转 JSON）；②短信转发到另一号码（PDU 模式发送）。特色功能：**验证码 4-8 位连续数字自动提取，大字体居中显示**，配合蜂鸣提示——收验证码神器定位。

## 2. AT 命令层（最小可用集）

```cpp
// 初始化：PDU 模式 + UCS2 字符集
bool LTEModule::begin() {
  Serial.begin(115200);
  if (sendATCommand("AT", 2000).indexOf("OK") < 0) return false;
  if (sendATCommand("AT+CMGF=0", 2000).indexOf("OK") < 0) return false;  // PDU 模式
  sendATCommand("AT+CSCS=\"UCS2\"", 2000);                                // 中文支持
  return true;
}

// 发命令并等 OK/ERROR（同步阻塞式）
String LTEModule::sendATCommand(const char* command, unsigned long timeout) {
  String response;
  Serial.println(command);
  Serial.flush();
  unsigned long start = millis();
  while (millis() - start < timeout) {
    if (Serial.available()) {
      response += (char)Serial.read();
      if (response.indexOf("OK") != -1 || response.indexOf("ERROR") != -1) break;
    }
  }
  return response;
}

// URC 轮询：跨调用持续累积 messageBuffer，找 +CMTI: "SM",<idx>
int LTEModule::checkForNewMessage() {
  while (Serial.available()) {
    messageBuffer += (char)Serial.read();
    int p = messageBuffer.indexOf("+CMTI:");
    if (p != -1) {
      int nl = messageBuffer.indexOf('\n', p);
      if (nl != -1) {
        String line = messageBuffer.substring(p, nl);
        messageBuffer = messageBuffer.substring(nl + 1);
        int comma = line.lastIndexOf(',');
        int idx = line.substring(comma + 1).trim().toInt();
        if (idx > 0) return idx;
      }
    }
    if (messageBuffer.length() > 512)
      messageBuffer = messageBuffer.substring(messageBuffer.length() - 256);
  }
  return -1;
}
```

AT 集与用途：`AT+CMGL=0` 列未读（启动时批量拉取，5s 超时）；`AT+CMGR=<idx>` 读单条（3s）；`AT+CMGS=<len>` + `>` + PDU + 0x1A 发送；`AT+CCLK?` 时间同步（60s 周期）。

**坑 239 核心**：`sendATCommand` 会把等待期间到达的一切串口字节（包括新短信 URC `+CMTI`）吞进命令响应串并随响应丢弃。每 60 秒一次的 `CCLK?` 同步窗口内到达的 URC 即永久丢失——而 `CMGL` 只在启动时调用。正确做法见 §7（URC 分离）。

**坑 240**：AT 与调试日志共用同一个 `Serial`（源码 `Serial.println` 直通模组）。烧录后引导期垃圾字节会进 modem；调试打印会污染 AT 会话。商用产品应把模组放到独立 UART（C3 还有 UART1 可映射任意引脚）。

## 3. SMS PDU 接收解析（完整实现）

PDU 帧结构（SMSC 省略型）：

```
[SMSC 长度(1B)][SMSC 地址][PDU type(1B)][发送者长度(1B)][发送者类型(1B)+号码]
[PID(1B)][DCS(1B)][时间戳(7B 半字节交换)][UDL(1B)][UDHL(1B)][UDH][用户数据]
```

| 字段 | 解码规则 | 源码实现 |
|---|---|---|
| PDU type | bit6 (0x40)=UDHI 长短信标志 | `hasUDHI = (pduType & 0x40) != 0` |
| 发送者号码 | 半字节交换（12→21），F 为填充；类型 0x91 前加 + | `decodePduPhoneNumber` 逐对交换 |
| 时间戳 | 7 字节 YY MM DD HH MM SS TZ，每字节半字节交换 | TZ 忽略（运营商已发本地时间的常见约定，hedge） |
| DCS | `(dcs&0x0C)==0x08`→UCS2；`==0x00`→7bit | 8bit 或其他原样返回 |
| UDH | IEI 0x00（8 位参考号，3B）/0x08（16 位参考号，4B）：ref/total/part | `parseConcatHeader` 双格式 |

UCS2→UTF-8 转换（4 hex→码点→1/2/3 字节 UTF-8）与 7bit 位拆包（LSB-first，`char7bit = (bytes[i*7/8] >> shift) & 0x7F` 再从下一字节补高位）均为教科书式正确实现，可直接复用。

### 长短信重组（值得整段抄）

```cpp
#define MAX_CONCAT_MESSAGES 5   // 同时 5 条长短信
#define MAX_CONCAT_PARTS 10     // 每条最多 10 段
#define CONCAT_TIMEOUT_MS 60000 // 60s 超时兜底

// 键 = (refNumber, sender)；槽满 LRU 覆盖最老槽
// 分段到达按 partNumber-1 存入，重复段去重（valid 标志）
// 完成条件：receivedParts == totalParts 或 60s 超时（缺失段输出 "[缺失分段N]"）
```

分段消息的 `content` 被改写为 `"[长短信分段 x/y]"`，主循环据此跳过立即显示，等 `getConcletedConcatSms()` 输出合体消息——**用内容字段当带外标记**是能跑但脆弱的做法（正文恰好以该前缀开头会误判；正规做法是 SmsData 加个 `bool isConcatPart` 字段）。

## 4. SMS PDU 发送（UCS2）

```cpp
String LTEModule::buildPduSms(const String& phoneNumber, const String& message) {
  String pdu;
  pdu += "00";                            // 1. SMSC：用默认（0 长度）
  pdu += "11";                            // 2. SMS-SUBMIT，VPF=relative
  pdu += "00";                            // 3. 消息参考号：模组自动分配
  // 4. 目标号码长度（十进制位数）
  String clean = phoneNumber; if (clean.startsWith("+")) clean = clean.substring(1);
  char lenHex[3]; sprintf(lenHex, "%02X", (int)clean.length()); pdu += lenHex;
  pdu += encodePduPhoneNumber(phoneNumber); // 5. TON/NPI + 半字节交换
  pdu += "00";                            // 6. PID
  pdu += "08";                            // 7. DCS=UCS2（中文必走）
  pdu += "AA";                            // 8. VP=4 天
  String ud = encodeUcs2(message);        // 9. 用户数据：UTF-8→码点→4hex
  sprintf(lenHex, "%02X", (int)(ud.length() / 2)); pdu += lenHex;  // UDL=字节数
  pdu += ud;
  return pdu;
}

// 发送时序：AT+CMGS=<pduLen-2)/2> → 等 '>'（5s）→ 发 PDU → 0x1A(Ctrl-Z) → 等 OK（10s）
```

字段顺序（PID→DCS→VP→UDL）核验正确。两处协议混淆如实记录：`AT+CSMP=33,167,0,0` 是**文本模式**参数，在 CMGF=0 下被模组忽略（无害但无意义）；`encode7bit()` 名为 7bit 实为纯 hex dump（幸而 DCS 恒为 08，从未被调用——死代码）。

## 5. 应用层正招

| 模式 | 实现 | 复用价值 |
|---|---|---|
| HTTP 转发-GET | URL 中 `{sms}` 占位符，手写 urlEncode 替换 | 群机器人/Bark 类通知 |
| HTTP 转发-POST | URL 查询参数自动转 JSON 体：`https://x/api?token=abc&msg={sms}` → `{"token":"abc","msg":"<内容>"}` | 无需用户懂 JSON，配置门槛低 |
| 短信转发 | readSms 后 buildPduSms 发到配置号码 | 无网环境接力 |
| 验证码提取 | 4-8 位连续数字扫描，大字体 10x20 居中 + 发送方名（【】内） | 收码场景核心卖点 |
| 消息合并 | 同发送者 3 秒窗口内多条以 `" | "` 连接（运营商拆单的启发式补救） | 与 UDH 正规路径并存（坑 248） |
| 限频 | MIN_SEND_INTERVAL 5s，仅成功发送计数 | 防轰炸 |

**坑 241**：手写 `urlEncode` 中 `isalnum(c)` 直接传 `char`——中文 UTF-8 字节为负值，ctype 表索引越界（未定义行为）。必须 `isalnum((unsigned char)c)`。这是手写编解码最常见的 UB。

## 6. Web 配置层（AP+STA）

`WiFi.mode(WIFI_AP_STA)` 同时提供配置热点与外网连接；ESPAsyncWebServer 路由表（PROGMEM 单页 HTML，配置/收件箱两 tab）：`/config` GET 回显全部配置、`/sms` GET 收件箱（倒序 50 条）、`/saveWiFi /saveHttp /saveSmsForward /toggleMute /setBacklight` POST JSON、`/test` GET 试发、`/reboot`。

安全实锤三连（坑 242–244）：
- `/config` **明文回显 WiFi 密码**（连上 AP 即可读取）；
- `/sms` 收件箱用 `innerHTML` 插入 `sms.content` 原文——**短信内容可注入 `<script>` 执行**（XSS；改 `textContent` 或转义）；
- `/test` 在 AsyncWebServer 回调里跑阻塞 `HTTPClient`（10s 超时）——**卡死 async_tcp 任务**，期间整个 Web 服务冻结；`/reboot` 的 `delay(1000)` 同罪。AsyncWebServer 回调只该排队/置标志，重活回主循环做。

回调还直接写 `configManager`/`speaker`/`display` 共享状态，与主 loop 无锁并发（Arduino 轨常态病，对照 #238）。

## 7. 与本库纪律的对照

| 源码做法 | 本库纪律 | 坑号 |
|---|---|---|
| URC 吞进命令响应 | AT 收发与 URC 分离：独立读任务+行缓冲队列，URC 永远先进队再分发 | 239 |
| AT 与调试共用 Serial | 模组独立 UART1（任意引脚映射），调试走 USB-CDC | 240 |
| `isalnum(c)` 裸 char | 所有 ctype 一律 cast `(unsigned char)` | 241 |
| 阻塞回调里跑 HTTPClient | AsyncWebServer 回调只置标志，主 loop 执行 | 242 |
| 明文回显密码+弱 AP 密码 | 密码只写不读；AP 密码首配强制改 | 243 |
| innerHTML 插短信原文 | 短信/任何外部文本按不可信数据处理 | 244 |
| 模态 UI（10s 等按键）遍地 delay | 主 loop 永不阻塞>50ms；模态用状态机 | 245 |
| 硬编码 (hour+8)%24 | CCLK 返回值时区语义先验证（多为网络本地时间，+8 即双倍校正）| 246 |
| UDH 路径与 3s 合并窗口并存 | 一套机制：有 UDH 走 UDH，无 UDH 不猜 | 247 |
| content 字段当带外标记 | 结构体显式标志字段 | 248 |
| "AP: SMS-Pager" 硬编码 vs 实际 "EDA-Pager" | 显示文案引用常量，不复制粘贴 | 249 |
| ledcSetup 每次发声重配+noTone 混用 | LEDC 初始化一次，变调用 ledcWriteTone | 250 |

## 8. 可复用模式（6 条）

1. **PDU 收发完整闭环**：本档 §3/§4 代码可直接复用（收：SMSC 跳过→UDHI→半字节号码→DCS 分支→UDH 重组；发：11/00/08/AA 骨架+encodeUcs2）。
2. **验证码大字显示**：4-8 位连续数字扫描 + 10x20 字体居中 + 按中键看全文——收码设备的交互范式。
3. **查询参数转 JSON**：`?token=abc&msg={sms}` → POST JSON 体，用户配置只需贴一个 URL。
4. **AP+STA 双模配置流**：先起 AP（Web 配置页永远可达）再连 STA（转发通道），断网不失去配置入口。
5. **长短信重组容器**：5×10 槽、(ref,sender) 键、LRU、超时兜底、缺失段标记——内存固定的无堆方案。
6. **背光三模式语义**：关/常亮/收信亮-已读灭，NVS 持久化，按键与 Web 双入口。

## 9. 坑位索引

坑 239–250（LTE/短信寻呼机类），详见 known-pitfalls.md：239 URC 吞失 / 240 单串口共用 / 241 isalnum UB / 242 异步回调阻塞 / 243 密码回显+弱 AP / 244 短信 XSS / 245 模态阻塞丢 URC / 246 硬编码时区双倍校正 / 247 双合并机制打架 / 248 content 当标记 / 249 AP 名两处不一致 / 250 LEDC 重配置+legacy API。
