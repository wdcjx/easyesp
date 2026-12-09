# 经典蓝牙 A2DP 音频（ESP32 Sink）实战参考

> **适用**：ESP-IDF 5.3.x + Bluedroid + **ESP32（仅此一芯片有 Classic BT）**。ESP32-S3 / C3 / C6 **不支持经典蓝牙**——A2DP 在它们上面不可用，别花时间找开关。
> **状态**：官方源码精读沉淀（`components/bt/host/bluedroid/api/` + `examples/bluetooth/bluedroid/classic_bt/a2dp_sink/`，v5.3.1 逐行核对），**未上板实测**。
> **范围**：A2DP **Sink**（做蓝牙音箱、接收手机音频）。Source 方向、HFP hands-free、AVRCP 深度交互不展开。

## 0. 芯片能力矩阵（先查再动手）

| 芯片 | `SOC_BT_CLASSIC_SUPPORTED` | A2DP Sink |
|---|---|---|
| ESP32 | 1（`soc/esp32/include/soc/soc_caps.h:442`） | ✅ |
| ESP32-S3 | 未定义（`soc/esp32s3/include/soc/soc_caps.h:41` 只有 BT_SUPPORTED） | ❌ |
| ESP32-C3 / C6 | 未定义 | ❌ |

Kconfig 硬门禁：`BT_CLASSIC_ENABLED` 依赖 `SOC_BT_CLASSIC_SUPPORTED`（`bluedroid/Kconfig.in:50-52`），`BT_A2DP_ENABLE` 依赖前者（`:83-85`）——不支持的芯片**菜单项根本不出现**，手写 sdkconfig 无效；C3 控制器直接拒绝非 BLE 模式返回 `ESP_ERR_NOT_SUPPORTED`（`controller/esp32c3/bt.c:1365-1368`）。

## 1. 初始化全链（顺序敏感）

```c
nvs_flash_init();
esp_bt_controller_mem_release(ESP_BT_MODE_BLE);          // 释放约 70KB，A2DP 必需
esp_bt_controller_config_t cfg = BT_CONTROLLER_INIT_CONFIG_DEFAULT();
esp_bt_controller_init(&cfg);
esp_bt_controller_enable(ESP_BT_MODE_CLASSIC_BT);        // 与 init 模式一致（init 默认也设了这个）
esp_bluedroid_config_t bcfg = BT_BLUEDROID_INIT_CONFIG_DEFAULT();  // ssp_en = true
esp_bluedroid_init_with_cfg(&bcfg);
esp_bluedroid_enable();
/* ⚠️ 回调必须在 bluedroid_enable 之后、sink_init 之前注册，否则丢 PROF_STATE_EVT */
esp_a2d_register_callback(&bt_app_a2d_cb);
esp_a2d_sink_register_data_callback(&bt_app_a2d_data_cb);
esp_a2d_sink_init();                                     // 完成 → PROF_STATE_EVT/INIT_SUCCESS
esp_bt_gap_set_device_name("ESP_SPEAKER");
esp_bt_gap_register_callback(&bt_app_gap_cb);
esp_bt_gap_set_scan_mode(ESP_BT_CONNECTABLE, ESP_BT_GENERAL_DISCOVERABLE);
```

佐证：`main.c:192-224`、`esp_bt_main.h:35-38,55,76`、`esp_a2dp_api.h:249,266,283`、`esp_gap_bt_api.h:584,600,951`。示例先 init 后注册回调（`main.c:164-166`）会漏事件——示例代码不完全是规范。

- 主动连设备：`esp_a2d_sink_connect(esp_bd_addr_t)`（`esp_a2dp_api.h:314`），地址来自 `ESP_BT_GAP_DISC_RES_EVT`（发现用 `esp_bt_gap_start_discovery`，:621）。
- 重连前必须 `esp_a2d_sink_disconnect`（:330），不能对已连状态再 connect。

## 2. 事件与数据流

| 事件 | 含义 |
|---|---|
| `ESP_A2D_CONNECTION_STATE_EVT` | state 四态：DISCONNECTED/CONNECTING/CONNECTED/DISCONNECTING；`disc_rsn` 区分正常/异常断开 |
| `ESP_A2D_AUDIO_STATE_EVT` | SUSPENDED / STARTED（`STOPPED` 是 deprecated 别名） |
| `ESP_A2D_AUDIO_CFG_EVT` | **仅 Sink**，携带 SBC 4 字节 CIE（采样率/声道编码） |
| `ESP_A2D_MEDIA_CTRL_ACK_EVT` | 媒体控制命令结果 |
| `ESP_A2D_PROF_STATE_EVT` | profile 初始化完成 |

**数据流（延迟/卡顿的全部根源在这里）**：

```
SBC 解码 → data_cb(buf, len)            ← A2DP sink 任务上下文，buf 是静态内存、下帧即覆盖
  → write_ringbuf（拷贝！）              32KB BYTEBUF ringbuf
  → BtI2STask（栈 2048）接收
  → i2s_channel_write(tx, buf, len, &w, portMAX_DELAY)
```

- **`data_cb` 里只做拷贝进 ringbuf**，绝不在里面写 I2S/打日志/阻塞——否则爆音卡顿（坑 #350）。
- 32KB ringbuf ≈ 186ms 缓冲（44.1k 立体声估算）；underflow 断流就加大水位或提任务优先级（`bt_app_core.c:25-26,134-137,213`）。
- PCM 格式：16bit 有符号、双声道（或单声道）、16k/32k/44.1k/48k；示例按主机小端 16bit slot 原样写 I2S，无字节交换。
- **无时间戳接口**，抖动缓冲只能靠 ringbuf 水位。

## 3. 参数协商

- 仅 SBC（无 AAC/aptX，`README.md:75`），位深固定 16bit，`mcc.cie.sbc[4]` 无位深字段。
- 采样率/声道从 `mcc.cie.sbc[0]` 解析，缺省 44100（`bt_app_av.c:305-316`）。
- 改采样率：disable → `i2s_channel_reconfig_std_clock` → `i2s_channel_reconfig_std_slot` → enable（`:334-339`）；44.1k 由 I2S 时钟源自动分频。
- bitrate 无 sink 侧 API，由对端编码器决定。

## 4. 线程与任务模型

- `data_cb` 运行在 **A2DP sink 任务**上下文（`esp_a2dp_api.h:253-256`）。
- 重活在 `BtI2STask`（栈 2048、优先级 `configMAX_PRIORITIES-3`）；控制事件深拷贝到 `BtAppTask`（栈 3072、优先级 10、队列深度 10）——队列只有 10 且 `xQueueSend` 只等 10ms，事件风暴时丢事件（坑 #352）。
- **Sink 最多一条连接**；不能与 Source 同时启用；可与 SPP/HFP 共存。

## 5. 发现 / 配对 / 设备名

- `esp_bt_gap_set_scan_mode(CONNECTABLE, GENERAL_DISCOVERABLE)`；连接后示例改 NON_CONNECTABLE+NON_DISCOVERABLE、断开恢复——忘了恢复会导致断线后手机搜不到（坑 #354）。
- SSP：`ssp_en=true` 默认开；`IO_CAP_IO` + 自动 `esp_bt_gap_ssp_confirm_reply(bda, true)` 即 just-works 配对；数字比较要补 `esp_bt_gap_ssp_passkey_reply`；关 SSP 退回固定 PIN "1234"。
- 设备名：`esp_bt_gap_set_device_name(const char*)`（`esp_bt_dev_set_device_name` 已 deprecated）。
- CoD（设备类别）：`esp_bt_gap_set_cod(cod, mode)` 必须在 profile 初始化**之后**调用，否则被覆盖；`esp_bt_cod_t` 位域 service:11/major:5/minor:6，音箱常用 major=Audio/Video。

## 6. 延迟上报与链路质量

- `esp_a2d_sink_set_delay_value()` 默认 1200（=120ms），**低于 120ms 返回失败**；示例设 1250（+5ms）。
- 链路：`esp_bt_gap_set_qos`、`esp_bt_gap_read_rssi_delta`。

## 7. 与既有 I2S 文档的关系

I2S 驱动（`i2s_channel_init_std_mode/配置结构/i2s_channel_write`）见 `i2s-audio-recipes.md`；本文只补「Classic BT 接入层」：初始化顺序、A2DP 事件机、`data_cb → ringbuf → I2S 任务` 解耦、运行时重配。示例引脚是 PCM5102（BCLK=GPIO25 / LRCK=GPIO26 / DIN=GPIO22）。

## 8. 常见配对与调优

| 需求 | 做法 |
|---|---|
| 降低时延 | 延迟上报 >120ms + 减小 ringbuf 水位（牺牲抗抖动） |
| Wi-Fi 共存卡顿 | 开 `CONFIG_ESP_COEX_SW_COEXIST_ENABLE` |
| 时延抖动（bluedroid 跨核） | `CONFIG_BT_BLUEDROID_PINNED_TO_CORE` 锁核 |
| 首包咔哒 | 保持 `auto_clear=true`，按 mcc 重配后启动 I2S |
| 内存不足 | `esp_bt_controller_mem_release(ESP_BT_MODE_BLE)` + BR/EDR only |

## 9. 坑位索引（完整条目见 `known-pitfalls.md` #349–357）

| # | 症状一句话 |
|---|---|
| 349 | S3/C3 enable 返回 `ESP_ERR_NOT_SUPPORTED`（无 Classic BT） |
| 350 | 上电即爆音/卡顿（data_cb 里干重活） |
| 351 | 周期性断流 underflow |
| 352 | 事件丢失、漏 `PROF_STATE_EVT`（回调注册晚于 init） |
| 353 | 音调/声道错、首包咔哒（忽略 AUDIO_CFG_EVT） |
| 354 | 断开后搜不到（连接时设了不可发现） |
| 355 | 重连失败（未先 disconnect） |
| 356 | 内存不足（BLE 内存没释放） |
| 357 | Wi-Fi 大流量时卡顿（共存没开） |

## 10. 验证路线

1. `idf.py set-target esp32 build` 编过示例（本机无 Classic BT 芯片时以编译+源码核对为主）。
2. 手机蓝牙搜到 "ESP_SPEAKER" → 配对 → 播放音乐 → 串口应打印 `PROF_STATE_EVT`/`CONNECTION_STATE_EVT`/`AUDIO_STATE_EVT`/`AUDIO_CFG_EVT` 序列。
3. 播放中拔 Wi-Fi 验证共存影响；用示波器/逻辑分析仪看 I2S BCLK 频率与 mcc 采样率一致。
