# ESP-IDF 轨 BLE：NimBLE Host 实战参考（GATT 服务端 / 客户端）

> **适用**：ESP-IDF 5.3.x + NimBLE（`IDF 5.3.1` 内置 `nimble-1.5.0-idf`）；ESP32 / ESP32-S2 / ESP32-S3 / ESP32-C3 / ESP32-C6。
> **状态**：官方源码精读沉淀（`esp-nimble` 与 IDF 示例源码逐行核对，证据附 `file:line`），**未上板实测**；API 对齐 ESP-IDF 5.3.x。Arduino 轨 BLE 见 `ble-hid-arduino.md` / `ble-weapp-morse-trainer.md`（两轨概念互通，第 9 节有迁移对照表）。

## 0. 定位：什么时候用 IDF 轨 NimBLE

- **需要自定义 GATT 服务**（高吞吐数据管道、手机 App 协议定制、多服务设备）——Arduino 轨的 `BLECharacteristic` 封装在 IDF 轨不存在，必须直接写 NimBLE。
- **需要与 BLE 主机/控制器参数、多连接、扩展广播、隐私（RPA）等底层能力打交道**。
- 需要与 ESP-IDF 的 Wi-Fi 共存、OTA、电源管理深度集成。
- 不需要 BLE 周边生态封装（HID 键盘走 `ble-hid-arduino.md` 更省事；小数据量单服务走 Arduino 轨也够用）。

**先记住三个版本事实**（v5.3.1 源码核对）：

1. NimBLE 1.5 已把 `ble_gatts.h` / `ble_gattc.h` 并入 `host/ble_gatt.h`；旧版按旧头文件写的代码直接编译失败。
2. 全树**不存在** `ble_gatts_start_svcs`、`ble_gattc_subscribe`、`ble_gap_conn_cfg`——网上/旧文档里这三个名字是错的，真实入口见第 3/6 节。
3. `nimble_port_init()` **内部已初始化并启用 controller**，再手动调 `esp_bt_controller_init/enable` 会 `ESP_ERR_INVALID_STATE`（见第 9 节坑 #330）。

## 1. 芯片与特性矩阵

| 特性 | ESP32 | ESP32-S2 | ESP32-S3 | ESP32-C3 | ESP32-C6 |
|---|---|---|---|---|---|
| BLE 5.0 特性（`SOC_BLE_50_SUPPORTED`） | —（BT4.2） | — | ✅ | ✅ | ✅ |
| 扩展广播 ext adv | — | — | ✅ | ✅ | ✅ |
| 周期广播 periodic adv | 示例不支持 | 示例不支持 | ✅ | ✅ | ✅ |
| 主机隐私 HOST_BASED_PRIVACY | ✅ 仅此芯片 | — | — | — | — |
| 最大连接数默认 | 3（受 `BTDM_CTRL_BLE_MAX_CONN` 约束） | 3 | 3 | 3（受 `BT_CTRL_BLE_MAX_ACT`） | 3 |

## 2. 集成与生命周期

标准启动顺序（`examples/bluetooth/nimble/bleprph/main/main.c:518-562`）：

```c
nvs_flash_init();                                   // BLE 配置/绑定存储依赖 NVS
nimble_port_init();                                 // 内部完成 controller init+enable（自动）
ble_hs_cfg.sm_io_cap = CONFIG_EXAMPLE_IO_TYPE;      // 安全配置（第 5 节）
ble_hs_cfg.sm_bonding = 1;                          // 绑定
gatt_svr_init();                                    // count_cfg + add_svcs（第 3 节）
ble_svc_gap_device_name_set("my-device");           // 设备名（GAP 服务内置）
ble_store_config_init();                            // 挂 NVS 读/写/删回调（绑定持久化）
nimble_port_freertos_init(host_task);               // 起 host 任务，之后自动 ble_hs_start
```

- **host 任务**：`xTaskCreatePinnedToCore(host_task,"nimble_host",NIMBLE_HS_STACK_SIZE,...,configMAX_PRIORITIES-4,...)`（`porting/nimble/src/nimble_port_freertos.c:43-44`）；栈默认 `CONFIG_BT_NIMBLE_HOST_TASK_STACK_SIZE=4096`，**生产建议 6144-8192**（Arduino 轨 NimBLE-Arduino 默认 20000B 可参考）。
- **GATT 注册时机**：服务在 `ble_hs_start()`（`nimble/host/src/ble_hs.c:634-690`）里才真正注册，因此 `gatt_svr_init` 必须在 `nimble_port_freertos_init` **之前**调用。
- **停止/重启**：`nimble_port_stop()`（`nimble_port.c:260-296`）→ `nimble_port_deinit()`（只停 controller，:227-257）→ `nimble_port_freertos_deinit()`（只 `vTaskDelete`，:79-83）。三步顺序错乱会残留 host 状态；重启流程必须从头 `nimble_port_init`。
- `ble_hs_cfg` 字段（`ble_hs.h:274-328`）：`sm_io_cap` / `sm_bonding` / `sm_mitm` / `sm_sc` / `sm_our_key_dist` / `sm_their_key_dist` / `sm_oob_data_flag` / `sm_keypress`（注明 unsupported）。

## 3. GATT 服务端

### 3.1 静态服务表（唯一推荐形态）

```c
static uint16_t gatt_svr_chr_val_handle;                       // static！注册回填指针目标
static const struct ble_gatt_svc_def gatt_svr_svcs[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = BLE_UUID16_DECLARE(0x180F),                    // 电池服务示例
        .characteristics = (struct ble_gatt_chr_def[]){         // 必须以 {0,} 结尾
            {
                .uuid = BLE_UUID16_DECLARE(0x2A19),
                .access_cb = gatt_svr_chr_access,
                .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_NOTIFY,
                .val_handle = &gatt_svr_chr_val_handle,
            },
            { 0 },                                              // sentinel
        },
    },
    { 0 },                                                      // sentinel
};
```

- 结构字段：`ble_gatt_svc_def`（`ble_gatt.h:977-1004`）：`type`（`END 0 / PRIMARY 1 / SECONDARY 2`）、`uuid`、`includes`、`characteristics`；`ble_gatt_chr_def`（:936-975）：`uuid` / `access_cb` / `arg` / `descriptors` / `flags` / `min_key_size` / `val_handle` / `cpfd`；`ble_gatt_dsc_def`（:1006-1024）：`uuid` / `att_flags` / `min_key_size` / `access_cb` / `arg`。
- 带 `NOTIFY`/`INDICATE` 的特征会自动附加 CCCD 描述符，**不要手写 CCCD**。

### 3.2 flags 与安全位（`ble_gatt.h:75-126`）

| flag | 值 | 含义 |
|---|---|---|
| `BLE_GATT_CHR_F_READ` | 0x02 | 可读 |
| `BLE_GATT_CHR_F_WRITE_NO_RSP` | 0x04 | 无响应写 |
| `BLE_GATT_CHR_F_WRITE` | 0x08 | 带响应写 |
| `BLE_GATT_CHR_F_NOTIFY` | 0x10 | 通知（需 CCCD 订阅） |
| `BLE_GATT_CHR_F_INDICATE` | 0x20 | 指示（带 ack） |
| `BLE_GATT_CHR_F_READ_ENC` | 0x200 | 读需加密（LESC 配对） |
| `BLE_GATT_CHR_F_READ_AUTHEN` | 0x400 | 读需认证（MITM） |
| `BLE_GATT_CHR_F_WRITE_ENC` | 0x1000 | 写需加密 |
| `BLE_GATT_CHR_F_WRITE_AUTHEN` | 0x2000 | 写需认证 |

`min_key_size`（:963）：要求的最小加密密钥长度（7-16 字节），0 = 不限制；防降级用。

### 3.3 注册流程与资源模型

`ble_gatts_count_cfg()`（`ble_gatt.h:1276` / `ble_gatts.c:3132-3151`）**只做计数**（累加 `ble_hs_max_services/attrs`、`client_configs += cccds*(MAX_CONNECTIONS+1)`）；`ble_gatts_add_svcs()`（:1220 / :2941-2969）只 realloc 入队；**真正的内存分配在 `ble_gatts_start()`**（`ble_gatt.h:1383` / `ble_gatts.c:1614-1665`，按计数 malloc 属性表）。

含义：**服务表定稿后再 count → add → 启动**，中途改表或漏 count 都会在 start 时 `BLE_HS_ENOMEM`（坑 #322）。运行时增删服务用动态服务 `ble_gatts_add_dynamic_svcs()`（`ble_gatt.h:1235`）。

### 3.4 notify / indicate 的正确姿势

- `ble_gatts_notify_custom(conn, att_handle, om)`（`ble_gatt.h:796` / `ble_gattc.c:4410`）**不检查对端是否订阅**——没有订阅时数据直接发出去（对端忽略），且每次调用要自备 `os_mbuf`（传 NULL 时内部取 mbuf，失败返回 ENOMEM）。
- 推荐：`ble_gatts_chr_updated(chr_val_handle)`（`ble_gattc.c:2041` → `ble_gatts_tx_notifications` :2332）——遍历所有连接、**逐个查 CCCD**（:2251/:2312），只发给已订阅连接。
- 订阅记录：监听 `BLE_GAP_EVENT_SUBSCRIBE` 事件自行记状态（`blehr` 例：`main.c:176` 用 `notify_state` 标志）。
- 数据 > MTU-3 时 notify_custom 会截断；分片由应用层做（MTU 最大 527，`ble_att.h:271`）。

## 4. 广播、连接与 MTU

### 4.1 legacy 广播（默认）

```c
static const struct ble_gap_adv_params adv_params = {
    .conn_mode = BLE_GAP_CONN_MODE_UND,     // 可连接非定向
    .disc_mode = BLE_GAP_DISC_MODE_GEN,     // 通用可发现
    .itvl_min  = 0,                         // 0 = 默认
    .itvl_max  = 0,
    .channel_map = 7,
};
ble_gap_adv_set_fields(&fields);            // 广播包
ble_gap_adv_rsp_set_fields(&rsp_fields);    // 扫描响应包
ble_gap_adv_start(BLE_OWN_ADDR_PUBLIC, NULL, BLE_HS_FOREVER, &adv_params, gap_event_cb, NULL);
```

- `ble_gap_adv_set_fields()`（`ble_gap.c:3186`）只允许设置**一整套**字段（`ble_hs_adv_fields` 全量覆盖）；字段拼装要点：`uuids16 + num_uuids16 + uuids16_is_complete` 三件套（`bleprph/main.c:178-182`）；**空口 UUID16 小端**（`put_le16`/`htole16`，`ble_hs_adv.c:255-259`），`BLE_UUID16_INIT(x)` 存的是主机序，手拼裸字节才需转端序。
- 参数校验（`ble_gap.c:2939-2981`）：`itvl_min >= 0x20`、`itvl_max <= 0x4000`（也即 20ms-2.56s），否则 `BLE_HS_EINVAL`；已处于广播时再 start 返回 `BLE_HS_EALREADY`。

### 4.2 扩展广播（EXT_ADV）

Kconfig `CONFIG_BT_NIMBLE_EXT_ADV=y` 之后：`ble_gap_ext_adv_configure()` / `_set_data()` / `_start()`（`ble_gap.h:2027/2079/2058`）；**legacy 的 `adv_start`/`adv_set_fields` 会整体返回 `BLE_HS_ENOTSUP`**（`ble_gap.c:3029-3122/3186-3217`），必须切换实例 API（坑 #331）。多个广播实例用 `MAX_EXT_ADV_INSTANCES`（默认 1）。

### 4.3 连接参数与 MTU

- `ble_gap_connect(own, peer, timeout, &conn_params, cb, arg)`（`ble_gap.h:2828` / `ble_gap.c:5958`）。
- 连接参数校验（`ble_gap.c:6632-6681`）：`itvl_min >= 6`（7.5ms）、`itvl_max <= 0xC80`（4s）、`latency <= 0x1F3`、`sup_timeout > ((1+latency)*itvl_max)/4`，否则 `BLE_HS_EINVAL`。参数更新用 `ble_gap_update_params()`（:3059）。
- MTU：默认 `BLE_ATT_MTU_DFLT 23`（`ble_att.h:265`）；本端偏好 `CONFIG_BT_NIMBLE_ATT_PREFERRED_MTU=256`（Kconfig）；`ble_att_set_preferred_mtu()`（`ble_att.c:535-574`）限制 23-527 且只对尚未发起 MTU 交换的连接生效。**交换只能由客户端发起**；服务端收到 `BLE_GAP_EVENT_MTU` 的 `event->mtu.value` 后按新 MTU 分片。
- 连接生命周期：`BLE_GAP_EVENT_DISCONNECT` 里 `conn_handle` 立即失效，必须清零并重启广播（`blehr` 例：`main.c:200` 起）；notify 前判非零（坑 #327）。

## 5. 安全：配对、绑定与持久化

- `ble_hs_cfg.sm_*` 语义见第 2 节。IO 能力 `sm_io_cap`（`BLE_HS_IO_NO_INPUT_OUTPUT / DISPLAY_ONLY / DISPLAY_YESNO / KEYBOARD_ONLY / KEYBOARD_DISPLAY`）；分配位 `sm_our_key_dist` / `sm_their_key_dist`：`ENC 0x01 / ID 0x02 / SIGN 0x04 / LINK 0x08`（`ble_sm.h:53-57`）。
- **passkey 注入**：`struct ble_sm_io { uint8_t action; union { uint32_t passkey; uint8_t oob[]; } }` + `ble_sm_inject_io(conn, &io)`（`ble_sm.h:100-116`）；按 `BLE_GAP_EVENT_PASSKEY_ACTION` 的 action 分支（`bleprph/main.c:352-391`）。
- **重复配对**：`BLE_GAP_EVENT_REPEAT_PAIRING` 时先 `ble_store_util_delete_peer(&desc.peer_id_addr)` 再返 `BLE_GAP_REPEAT_PAIRING_RETRY`（`main.c:344-349`）。
- **绑定持久化到 NVS 只有一个开关**：`CONFIG_BT_NIMBLE_NVS_PERSIST=y`（默认 **n**，`Kconfig.in:160`）。开了之后端口配置把 `MYNEWT_VAL_BLE_STORE_CONFIG_PERSIST` 置 1（`esp_nimble_cfg.h:920-925`），bond 存取的初始化由 NimBLE 自己做（`ble_store_config_init()` 在 `pkg.yml:38` 注册到 sysinit 阶段、`ble_store_config.c:1037` 定义）。**应用不要自己调 `ble_store_config_init()`**：它没有任何头文件声明，函数开头注释写明只允许 sysinit 调用（`ble_store_config.c:1039`）。开关关着时 bond 只在 RAM，重启即丢（坑 #335）。
- 安全等级：`CONFIG_BT_NIMBLE_SM_LVL`（默认 0 = 无要求）、`SM_LEGACY`/`SM_SC`（默认都 y）。生产建议 ≥3（认证+加密）并用 `_ENC/_AUTHEN` 权限位锁特征。

## 6. GATT 客户端

- 发现：`ble_gattc_disc_all_svcs(conn, cb, arg)`（`ble_gatt.h:529`）/ `disc_svc_by_uuid`（:545）/ `disc_all_chrs`（:584）/ `disc_all_dscs`（:626）。
- 读写：`ble_gattc_read`（:643）、`ble_gattc_write`（:770）、`ble_gattc_write_flat`（:790，小数据无需自备 mbuf）。
- 订阅通知：**没有 `ble_gattc_subscribe()`，也没有 `ble_gattc_register_for_notification()`**（后者是 Bluedroid 的 `esp_ble_gattc_register_for_notify`，两套栈别混）。NimBLE 里订阅就是自己写 **CCCD**（Client Characteristic Configuration Descriptor，UUID 0x2902）：`ble_gattc_write_flat(conn, cccd_handle, two_bytes, 2, cb, NULL)`，内容 `0x0001` = 通知、`0x0002` = 指示、`0x0000` = 取消。CCCD 句柄通常紧跟值句柄（值句柄 + 1），但规范不保证，稳妥做法是先用 `ble_gattc_disc_all_dscs()` 找出 UUID 0x2902 的描述符句柄。
- MTU：`ble_gattc_exchange_mtu(conn, cb, arg)`（`ble_gatt.h:516`）。

## 7. Kconfig 默认值速查（`components/bt/host/nimble/Kconfig.in`）

| 项 | 默认 | 说明 |
|---|---|---|
| `BT_NIMBLE_MAX_CONNECTIONS` | 3 | C2=2 / C6=70 / H2=35 变体 |
| `BT_NIMBLE_MAX_BONDS` | 3 | 绑定设备数 |
| `BT_NIMBLE_MAX_CCCDS` | 8 | 订阅描述符存储上限 |
| `BT_NIMBLE_ATT_PREFERRED_MTU` | 256 | 本端 MTU 偏好 |
| `BT_NIMBLE_HOST_TASK_STACK_SIZE` | 4096 | 建议 6144-8192 |
| `BT_NIMBLE_PINNED_TO_CORE` | 0 | host 任务绑核 |
| `BT_NIMBLE_SECURITY_ENABLE` | y | 含 SM |
| `BT_NIMBLE_SM_LEGACY` / `_SC` | y / y | 配对算法 |
| `BT_NIMBLE_SM_LVL` | 0 | 安全等级要求 |
| `BT_NIMBLE_50_FEATURE_SUPPORT` | y | 依 `SOC_BLE_50_SUPPORTED` |
| `BT_NIMBLE_EXT_ADV` | n | 开后 legacy 广播 API 全废 |
| `BT_NIMBLE_ENABLE_PERIODIC_ADV` | y | 只在 `BT_NIMBLE_EXT_ADV` 打开后才出现（`Kconfig.in:601`）；EXT_ADV 默认 n，ESP32 不支持周期广播（坑 #333） |
| `BT_NIMBLE_HOST_BASED_PRIVACY` | n | 仅 ESP32 |
| `BT_NIMBLE_NVS_PERSIST` | n | 绑定持久化开关 |
| `BT_NIMBLE_MSYS_1_BLOCK_COUNT` | 12/24 | mbuf 池（随芯片） |
| `BT_NIMBLE_HS_STOP_TIMEOUT_MS` | 2000 | 停止超时 |

## 8. 坑位索引（完整条目见 `known-pitfalls.md` #322–335）

| # | 症状一句话 |
|---|---|
| 322 | `ble_gatts_start` 返回 ENOMEM / 启动断言 |
| 323 | 服务表漏 sentinel → 越界崩溃 |
| 324 | `val_handle` 指向栈变量 → 句柄乱码 |
| 325 | notify 发出但对端收不到（未订阅） |
| 326 | >20 字节截断（MTU 23 未交换） |
| 327 | 断开后 conn_handle 复用导致异常 |
| 328 | host 任务栈溢出（默认 4096 偏小） |
| 329 | 广播 UUID 端序错误 |
| 330 | 开 EXT_ADV 后 legacy 广播 ENOTSUP |
| 331 | 手动 controller init 返回 INVALID_STATE |
| 332 | deinit 后重启状态残留 |
| 333 | periodic adv 在 ESP32 上不可用 |
| 334 | 多连接下 mbuf 耗尽 |
| 335 | 绑定掉电丢失（NVS_PERSIST 默认关） |

## 9. Arduino 轨 → IDF 轨迁移对照

| 概念 | Arduino（NimBLE-Arduino） | IDF（NimBLE） |
|---|---|---|
| 初始化 | `NimBLEDevice::init()` | `nimble_port_init()` + `nimble_port_freertos_init()` |
| 服务定义 | 运行时 `createServer/addService/addCharacteristic` | 静态 `ble_gatt_svc_def[]` + `count_cfg/add_svcs` |
| 句柄 | `chr->getHandle()` | 自填 `val_handle`（static 变量） |
| 读回调 | `onRead` 返回 String | `access_cb` 写 `ctxt->om` |
| notify | `chr->notify()`（自动查 CCCD） | `notify_custom`（**不查 CCCD**）或 `chr_updated` |
| 广播 | `getAdvertising()->start()` | `adv_set_fields` + `adv_start` |
| MTU | `setMTU()` | `ATT_PREFERRED_MTU` + 客户端 `exchange_mtu` |
| 安全 | `setSecurityAuth()` | `ble_hs_cfg.sm_*` + passkey 注入 |
| 断线重播 | `onDisconnect` 里 `start()` | DISCONNECT 事件里重调 `adv_start` |
| host 栈 | 默认 20000B | 默认 4096B（建议调大） |

## 10. 验证路线（未上板，给出可执行路径）

1. `idf.py set-target esp32s3 && idf.py build`（示例 `examples/bluetooth/nimble/bleprph` 直接可编）。
2. 烧录后用 nRF Connect / LightBlue：扫描应见设备名与广播 UUID；连接后 MTU 交换应 ≥23（可请求 247）。
3. 订阅通知特征后，设备端每 2s `ble_gatts_chr_updated()` 应收到数据。
4. 断开重连：日志应出现 `BLE_GAP_EVENT_DISCONNECT` → 自动重广播。
5. 绑定持久化：`CONFIG_BT_NIMBLE_NVS_PERSIST=y` 时配对后重启，手机应直接重连成功、不再要求重新配对。
6. 安全：把特征改为 `READ_AUTHEN` 后未配对读应立即失败（ATT 错误 0x08 / 0x0F）。

> 与既有文档关系：`ble-hid-arduino.md`、`ble-weapp-morse-trainer.md`（Arduino 轨）与本篇（IDF 轨）互补；`modbus-rtu-485.md` 的 UART 事件驱动不与 BLE 冲突。
