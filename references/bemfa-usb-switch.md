# 巴法云 USB 智能开关（esp_usb_hub）实战档

> 何时读：要做「巴法云（bemfa.com）云控设备」「SmartConfig/ESPTOUCH 配网」「USB 口/继电器电源通断」「单按键+RGB 状态灯的极简智能硬件」。
> 状态：知识沉淀（源自 esp_usb_hub ESP32-C3 工程代码精读；工程虽名 usb_hub，**不涉及 USB 协议栈**——是 GPIO 通断 USB 口供电的云控开关；上板状态未知，如实记录）。

## 1. 系统定位与硬件事实

| 项 | 值 | 备注 |
|---|---|---|
| 主控 | ESP32-C3 | IDF ≥5.3，CMake 工程 |
| 被控对象 | 4 路 USB 口供电通断 | GPIO 6/5/3/4 直推 EN（MOSFET/负载开关，板外电路） |
| 指示灯 | SK6812 RGB ×4 | GPIO 8，led_strip RMT（10MHz），GRB 格式 |
| 按键 | GPIO 9（BOOT 复用） | espressif/button v3.3.1 |
| 云 | 巴法云 bemfa.com:9501 明文 MQTT | client_id=私钥（无用户名/密码），topic `usbhubNcode006` |
| 组件 | espressif/button ^3.3.1 / espressif/led_strip ^2.5.5 | |
| 配网 | SmartConfig（ESPTOUCH）+ 长按 5s 清除重配 | esp_wifi_restore |
| 持久化 | NVS namespace "storage"，4 个 `usb_state_N` i8 | 掉电记忆开关状态 |

代码量极小（main 329 行 + wifi_helper 160 行），是**消费级 IoT 极简范本**：云开关 + 本地按键 + 状态灯。

## 2. 巴法云 MQTT 接入事实

```c
esp_mqtt_client_config_t mqtt_cfg = {
    .broker.address.uri = "mqtt://bemfa.com",
    .broker.address.port = 9501,
    .credentials.client_id = BEMFA_MQTT_CLIENT_ID,  // 私钥即 client_id，无用户名密码
    .session.keepalive = 60,
};
```

| 约定 | 值 |
|---|---|
| 控制下行 topic | `usbhub1code006` … `usbhub4code006`（主题即「设备名+编号」） |
| 状态上行 topic | `usbhubNcode006/up`，载荷 `on` / `off`，QoS 1 |
| 鉴权 | 私钥=client_id，明文 TCP（无 TLS） |
| 私钥来源 | Kconfig `BEMFA_MQTT_CLIENT_ID`，**编译期烘焙进固件**（坑 252） |
| 连接语义 | MQTT_EVENT_CONNECTED 后订阅 4 topic 并主动上报当前状态（正招：连云即对账） |

## 3. SmartConfig 配网流（wifi_helper.c）

- 无配置（`esp_wifi_get_config` 的 SSID 为空）→ 起 `SC_TYPE_ESPTOUCH` 任务，白灯 500ms 闪烁指示；
- `SC_EVENT_GOT_SSID_PSWD` → `esp_wifi_set_config` + connect（凭据存 NVS 由 IDF 自动完成）；
- `SC_EVENT_SEND_ACK_DONE` → `esp_smartconfig_stop()` + 自删任务；
- 长按 5s → `esp_wifi_restore()` + `esp_restart()` 重配；
- 断线事件直接 `esp_wifi_connect()` 无限重连（简单设备够用）。

**坑 255**：`SC_EVENT_GOT_SSID_PSWD` 里 `ESP_LOGI(TAG, "SSID:%s / PASSWORD:%s")` **明文打印家庭 WiFi 密码**——量产日志即泄密。**坑 256**：`esp_smartconfig_set_type(SC_TYPE_ESPTOUCH)`（V1）却保留了 `SC_TYPE_ESPTOUCH_V2` 的 rvd_data 处理分支；V1 手机端生态现状以官方文档为准（精读提示：两者混用是半迁移状态）。

## 4. 按键交互与状态灯（单键四路选择）

| 手势 | 语义 | 实现 |
|---|---|---|
| 单击 | 循环选中下一路（0→1→2→3→0） | `BUTTON_SINGLE_CLICK` |
| 长按 ≥300ms 抬起 | 切换选中路开关 | `BUTTON_LONG_PRESS_UP` |
| 长按 5s | 清 WiFi 重配网 | `BUTTON_LONG_PRESS_START` press_time=5000 |

状态灯：每路一灯，开=暗绿（RGB 5,1,0）、选中叠加蓝闪（200ms 节拍，10s 超时自动退出选中）。`led_flash_task` 独立任务减 `flash_timer`，与 button 回调共享 `current_selection/is_selected/is_flashing` **无锁**（坑 254，视觉级竞态，重控制类须队列化）。

## 5. MQTT 下行解析的典型错误（坑 251 核心）

```c
// 源码写法（前缀误匹配 + 空载荷误触发）
if (strncmp(event->topic, mqtt_topics[i], event->topic_len) == 0)
    usb_states[i] = (strncmp(event->data, "on", event->data_len) == 0);
```

两个实锤问题：
1. **主题前缀匹配**：`event->topic_len` 是收到主题的长度。收到 `usbhub1`（7 字符）时会与 `usbhub1code006` 比较前 7 字符→**误命中第 1 路**。正确写法：`event->topic_len == strlen(mqtt_topics[i]) && memcmp(event->topic, mqtt_topics[i], event->topic_len) == 0`。
2. **空载荷=ON**：`data_len == 0` 时 `strncmp(...,0)` 恒返回 0 → 空消息把该路置 ON。任何 retained 空消息/心跳杂散都会误开关。正确写法：先判 `event->data_len == 2` 再比较，或用 `esp_mqtt_eventhandle` 的 `event->current_data_offset` 分片拼装（>1KB 载荷会分片，同坑 #142 家族）。

另外回调内直接 `update_usb_state()+save_usb_states()`（NVS commit 在 MQTT 事件任务里）——低频可控，但严格按本库纪律应置标志主循环落盘（对照 #238）。

## 6. 可复用模式（5 条）

1. **巴法云接入三件套**：client_id=私钥、主题命名 `设备名+编号`、状态回 `topic/up`——最小代码量上云（国内无服务器个人 IoT 常用）。
2. **连云即对账**：CONNECTED 后订阅+全量上报，云端永远能拿到当前真实状态。
3. **SmartConfig+长按清除**：无屏设备的零成本配网/重配网闭环（`esp_wifi_restore` 一行清凭据）。
4. **单键多路选择状态机**：单击轮选+长按确认+超长按重配，配合 N 路灯条可视化——免面板交互范式。
5. **NVS 掉电记忆开关位**：上电 `load_usb_states()` 先恢复 GPIO 再起网络，断网期间本地控制照常。

## 7. 坑位索引

坑 251–256（消费云控/巴法云类），详见 known-pitfalls.md：251 主题前缀误匹配+空载荷=ON / 252 私钥编译期烘焙 / 253 明文 MQTT 私钥即凭据 / 254 按键回调与灯任务共享状态无锁 / 255 SmartConfig 凭据明文日志 / 256 ESPTOUCH V1/V2 半迁移。
