# Matter / Thread：esp-matter SDK 与 Border Router

> **适用版本**：ESP-IDF v5.3.1+（esp-matter `release/v1.4` 线）与 esp-matter `main`（Matter 1.6/1.7，推荐 IDF v6.0.2）
> **状态**：**源码精读（仓库级）**——esp-matter 仓库 main 快照实读：README/SUPPORTED_DEVICE_TYPES/release notes、`examples/light` 主程序、`examples/thread_border_router`；IDF 侧组件行为按官方文档对齐（未逐行核对）。
> **与近邻文档分工**：**[ble-hid-keyboard.md](ble-hid-keyboard.md) / [ble-sensor-server.md](ble-sensor-server.md)** 是"裸 BLE"（GATT 自定义服务）；本文是**应用层协议栈**：Matter 数据模型 + Thread/Wi-Fi 承载 + Border Router。**[iot-gateway-patterns.md](iot-gateway-patterns.md)** 讲私有云 MQTT 网关，本文讲标准生态（Apple/Google/Alexa 直连）。
> **何时读**：用户要做 Matter 设备（灯泡/插座/开关/传感器/门锁）、Thread 边界路由器、C6/H2 的 802.15.4 组网、chip-tool 配网调试时。

## 0. 一页速查

| 要做的事 | 用啥 | 关键约束 |
|---|---|---|
| Matter over Wi-Fi 设备 | ESP32 / C 系列 / S 系列（有 Wi-Fi 的） | 配网走 BLE，运维走 Wi-Fi |
| Matter over Thread 设备 | **ESP32-H2 / C5 / C6**（802.15.4） | 无 Wi-Fi 芯片只能 Thread；配网走 BLE 或 MeshCoP |
| Thread Border Router | **ESP32-S3 或 C6 主机 + ESP32-H2 RCP** | 官方板：ESP Thread Border Router Board（S3+H2） |
| 一个芯片同时 Wi-Fi+Thread | **仅 C5/C6**（双模） | 双网络接口用 secondary_network_interface |
| P4 跑 Matter | **不行（无射频）** | 必须 `esp_hosted` + 外接 C6 作为无线从机 |
| 私有部署/自己当控制器 | esp_matter_controller + chip-tool | 需要 Linux/WSL 主机 |

## 1. 家族与版本矩阵（先选对分支，再谈代码）

esp-matter 是 connectedhomeip 之上的**精简 SDK**：保留 Matter 协议栈，替换 API 层（`esp_matter::` 命名空间）、外设驱动与生产工具。

| Matter 规格 | esp-matter 分支 |
|---|---|
| 1.4 | `release/v1.4` |
| 1.4.2 | `release/v1.4.2` |
| 1.5 / 1.5.1 | `release/v1.5` |
| 1.6 / 1.6.1 | `release/v1.6` |
| 1.7（进行中） | `main` |

**IDF 版本对应**（以分支 README 的 Supported ESP-IDF 节为准）：`main` 推荐 **IDF v6.0.2**；`release/v1.4` 线对应 **IDF v5.3.x**（技能环境默认线）。**不要拿 main 配 5.3.1**——connectedhomeip 的 `connectedhomeip` 子模块与 chip 组件 Kconfig 会大量冲突。S31/H21/H4 三个新芯片要求 IDF `e9da155` 或更新（`--preview`）。

**仓库结构**（`components/`）：

| 组件 | 作用 |
|---|---|
| `chip` | connectedhomeip 移植层（platform/ESP32、OpenThread） |
| `esp_matter` | 数据模型 API：node/endpoint/cluster/attribute/event |
| `esp_matter_bridge` | 桥接框架（非 Matter 设备转 Matter） |
| `esp_matter_controller` | 控制器侧（配对/控制别人） |
| `esp_matter_console` | 串口命令 `matter ...`（配网、诊断、工厂命令） |
| `esp_matter_ota_provider` | OTA Provider 端（被 OTA Requestor 拉取） |
| `esp_matter_rainmaker` | RainMaker 云集成 |

## 2. 芯片选型与 target 全表

`idf.py set-target` 可用值（来自 esp-matter developing.rst）：`esp32` `esp32c2` `esp32h2` `esp32c6` `esp32c5` `esp32c61` `esp32p4` `esp32s31*` `esp32h21*` `esp32h4*`（`*` = `--preview`）。

| 芯片 | 无线 | Matter 承载 | 典型角色 |
|---|---|---|---|
| ESP32 / C2 / C3 / S3 | Wi-Fi + BLE | Wi-Fi（配网 BLE） | 灯泡/插座/传感器 |
| **H2** | 802.15.4 + BLE，**无 Wi-Fi** | Thread | Thread 终端设备 / RCP |
| C6 | Wi-Fi 6 + BLE + 802.15.4 | Thread 或 Wi-Fi | 双模终端 / BR 主机 |
| C5 | Wi-Fi 6（双频）+ BLE + 802.15.4 | Thread 或 Wi-Fi | 同上（更新） |
| P4 | **无射频** | Wi-Fi via esp_hosted | 高性能网关（外接 C6） |

**硬规则**：S3 没有 802.15.4——S3 做 Thread 只能当 **BR 主机**（配 H2 RCP），不能当 Thread 节点。用户说"C6+H2 组合"，典型就是 **C6 主机 + H2 RCP 的 BR** 或 C6 自身双模。

## 3. 最小设备骨架（light 例程的精读顺序）

`app_main` 的顺序**不能乱**（顺序错 = 白屏级调试）：

```c
// 1. NVS（Matter 的 fabric/凭据全在 NVS）
nvs_flash_init();                       // 失败先 erase 再 init
// 2. 先建驱动（回调里要用驱动句柄）
light_handle = app_driver_light_init();
// 3. 建 node（端点 0 = Root Node，自动带 Basic Information/Network Commissioning）
node_t *node = node::create(&node_config, app_attribute_update_cb, app_identification_cb);
// 4. 建业务端点（配置结构体字段 = 默认值）
endpoint_t *ep = extended_color_light::create(node, &light_config, ENDPOINT_FLAG_NONE, light_handle);
// 5. 高频属性标 deferred persistence（防 NVS 写穿）
attribute::set_deferred_persistence(attribute::get(ep_id, LevelControl::Id, CurrentLevel::Id));
// 6. Thread 芯片：设置 OpenThread 平台配置（必须在 start 前）
set_openthread_platform_config(&(esp_openthread_platform_config_t){
    .radio_config = ESP_OPENTHREAD_DEFAULT_RADIO_CONFIG(),
    .host_config  = ESP_OPENTHREAD_DEFAULT_HOST_CONFIG(),
    .port_config  = ESP_OPENTHREAD_DEFAULT_PORT_CONFIG(),
});
// 7. 启动（阻塞式初始化 + 建 Matter 任务）
esp_matter::start(app_event_cb);
// 8. 驱动同步默认值 → console 命令注册 → 主循环
```

要点：

- `node::create` 之前必须 `nvs_flash_init`，否则 start 后 fabric 表写入失败（表现为配网"成功"但重启失忆）。
- 属性回调 `esp_err_t app_attribute_update_cb(type, endpoint_id, cluster_id, attribute_id, val, priv)` 里 **PRE_UPDATE 才驱动硬件**，POST_UPDATE 只做记录；返回非 ESP_OK 会让 attribute 更新失败。
- `attribute::set_deferred_persistence`：亮度/色温这类高频属性不标它，每次 dimming 都写 NVS，几天就写坏 flash（与 [flash-nvs-partitioning.md](flash-nvs-partitioning.md) 的写入频率红线同源）。
- `esp_matter::start` 之后才注册 console 命令（`esp_matter::console::init()`）。

## 4. 事件模型（配网/失忆/OTA 的钩子）

`event_callback_t` 收到 `ChipDeviceEvent`，常用类型：

| 事件 | 时机 | 该做什么 |
|---|---|---|
| `kCommissioningSessionStarted/Stopped` | BLE 配网会话开关 | LED 指示；停广播省电 |
| `kCommissioningComplete` | 配网成功 | 关 BLE（省 60–80KB heap）；落日志 |
| `kCommissioningWindowOpened/Closed` | 开/关配网窗口（300s 默认） | UI 提示 |
| `kFailSafeTimerExpired` | 配网超时 | 提示重试 |
| `kFabricRemoved` | 被移除 fabric | **fabric 数归零时重开配网窗口**（保持可被再配） |
| `kBLEDeinitialized` | BLE 释放 | 记录 heap 释放量 |

`kFabricRemoved` 分支的标准写法见 light 例程：`FabricCount()==0` 时 `OpenBasicCommissioningWindow(300s, kDnssdOnly)`。

## 5. Thread 专用配置（C6/H2）

### 5.1 C6 Thread 设备（`sdkconfig.defaults.c6_thread`）

关键项：`CONFIG_OPENTHREAD_ENABLED=y`、`OPENTHREAD_SRP_CLIENT=y`、`OPENTHREAD_DNS_CLIENT=y`、`CONFIG_LWIP_IPV6_AUTOCONFIG=n`（Thread 自己管地址）、`CONFIG_USE_MINIMAL_MDNS=n` + `ENABLE_EXTENDED_DISCOVERY=y`（mDNS/DNS-SD 是 Matter 发现生命线）、`CONFIG_ENABLE_WIFI_STATION=n`（纯 Thread 设备关 Wi-Fi 省 RAM）、`CONFIG_BT_NIMBLE_EXT_ADV=n`、`HCI_EVT_BUF_SIZE=70`。

构建：`idf.py -DSDKCONFIG_DEFAULTS="sdkconfig.defaults;sdkconfig.defaults.c6_thread;sdkconfig.defaults.thread_commission" set-target esp32c6 build`

### 5.2 Thread MeshCoP 配网（`thread_commission`，免 BLE）

`CONFIG_OPENTHREAD_JOINER=y` + `CONFIG_CHIP_DEVICE_ENABLE_THREAD_MESHCOP=y` + `CONFIG_ENABLE_CHIPOBLE=n` + **EC-JPAKE/DTLS 全套 mbedTLS**（`MBEDTLS_KEY_EXCHANGE_ECJPAKE/SSL_PROTO_DTLS/ECJPAKE_C/CMAC_C`）。意义：**没有 BLE 也能配网**（对 H2 这种 BLE 天线占用大的设备友好），代价是主机侧必须 chip-tool 走 MeshCoP。

### 5.3 Border Router（S3 或 C6 主机 + H2 RCP）

- 官方硬件：**ESP Thread Border Router Board = ESP32-S3 + ESP32-H2**；分区表含 `rcp_fw`（0xA0000）+ `fctry`（0x6000）+ 双 OTA（各 0x370000），8MB flash。
- H2 必须刷 **OpenThread RCP**：`examples/openthread/ot_rcp`（`idf.py --target esp32h2`）。开 `AUTO_UPDATE_RCP` 后，S3 固件内嵌 RCP 镜像，启动自动刷 H2。
- 主机侧关键 Kconfig：`LWIP_IPV6_FORWARD=y`、`LWIP_MULTICAST_PING=y`、`LWIP_HOOK_IP6_ROUTE_DEFAULT=y`、`ENABLE_ROUTE_HOOK=n`（BR 自己开钩子）、`THREAD_TASK_STACK_SIZE=8192`、`CHIP_TASK_STACK_SIZE=10240`、`MBEDTLS_KEY_EXCHANGE_ECJPAKE=y`。
- 配网后设置 Thread 网络（dataset 是 TLV hex）：

```
chip-tool generalcommissioning arm-fail-safe 180 1 0x7283 0
chip-tool threadborderroutermanagement set-active-dataset-request hex:<dataset-tlvs> 0x7283 1
chip-tool generalcommissioning commissioning-complete 0x7283 0
```

## 6. 内存与 Flash 预算（官方数字，C3/H2，light 例程）

| 优化项 | 效果 |
|---|---|
| 默认 light（C3） | 开机 free heap **~36KB**；配网后 **~101KB**（BLE 释放） |
| 默认 light（H2） | 开机 ~44KB；配网后 ~78KB |
| `CONFIG_USE_BLE_ONLY_FOR_COMMISSIONING=y` | 配网后 BLE 释放（主要收益）+ `app_ble_disable()` 显式关 |
| 关 `CONFIG_ENABLE_CHIP_SHELL` | C3：flash **-66KB**，heap +10KB；H2：-55KB |
| `CONFIG_ESP_MATTER_MAX_DYNAMIC_ENDPOINT_COUNT=2`（默认 16） | DRAM -6.6KB（每端点 ~550B） |
| `CONFIG_NEWLIB_NANO_FORMAT=y` | flash **-47KB**，栈水位降低 |
| 关日志/降 LOG_LEVEL | 数十 KB（与 [production-readiness.md](production-readiness.md) §日志一致） |

**结论**：4MB flash 的 C3 跑 Matter 非常紧张（1.26–1.5MB 固件 + 双 OTA）；**量产推荐 8MB flash + PSRAM（S3）或 C6**。低于 4MB 的模组不要接 Matter 需求。

## 7. 生产清单（VID/PID/DAC 三件套）

Matter 设备的身份不止 MAC：**VID（CSA 分配）+ PID（厂商自定）+ DAC/PAI/PAA 证书链 + CD（认证声明）+ setup passcode/discriminator + 生产分区**。

- `esp_secure_cert` 分区存 DAC 私钥（**加密分区**），`fctry` 分区存 PAI/CD/设备信息。
- 示例用测试值（`0xFFF1/0x8001`、测试 DAC）——量产必须换成 CSA 签发值，否则无法通过认证/被生态拒绝。
- `CONFIG_FACTORY_PARTITION_DAC_PROVIDER` / `ESP32SecureCertDACProvider` 两种 provider 路径；`CONFIG_ENABLE_SET_CERT_DECLARATION_API` 注入 CD。
- 出厂流程见 [production-readiness.md](production-readiness.md)（产测/烧号/唯一性）+ 本文 service 节：Espressif 提供预置 DAC 模组与产线服务（matter-pki@espressif.com）。

## 8. 常见误用

| 误用 | 后果 | 正解 |
|---|---|---|
| main 分支配 IDF 5.3 | 编译爆炸 | 选 `release/v1.4` 线 |
| S3 想直接做 Thread 设备 | 无射频 | 只能当 BR 主机（+H2 RCP） |
| BR 的 H2 RCP 固件没刷/版本不配 | BR 起不来 | ot_rcp 或 AUTO_UPDATE_RCP |
| 高频属性不设 deferred persistence | NVS 写穿 | `set_deferred_persistence` |
| 纯 Thread 设备留 Wi-Fi station | DRAM 白烧 | `CONFIG_ENABLE_WIFI_STATION=n` |
| 4MB flash 接 Matter | 装不下双 OTA | 8MB flash 起步 |
| Windows 原生编译 | esp-matter 不支持 | WSL2 或 Docker 镜像 |
| 忘记 mDNS/DNS-SD | 控制器发现不了 | `ENABLE_EXTENDED_DISCOVERY` + `USE_MINIMAL_MDNS=n` |

## 9. 坑位索引

本文配套的坑：#374–#387（见 [known-pitfalls.md](known-pitfalls.md)）——NVS 未初始化即 start / ESP_MATTER_PATH 未导出 / 子模块陈旧 / 测试 DAC 上量 / RCP 版本不配 / 高频属性写穿 / C6 Thread 忘关 Wi-Fi / BR 缺路由钩子 / 4MB flash 塞 Matter / console 命令在 start 前注册 / 栈不够（Thread 8K、Chip 10K）/ mDNS 发现失败 / BLE 配网后不释放 / WSL 下 USB 串口透传 / preview target 直接用官方 IDF / 生产分区未加密 / 设备移除 fabric 后不可再配。

> **配套**：[symptom-quickref.md](symptom-quickref.md) §9.31（Matter 症状映射）；坑清单按"症状→原因→修复→证据"组织。
