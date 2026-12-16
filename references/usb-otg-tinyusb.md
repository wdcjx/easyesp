# USB-OTG / TinyUSB（设备栈 + 主机栈 + Type-C）

> 何时读：要在 ESP32-S2/S3/P4（或 S31）上做 USB 设备（CDC 串口、MSC U盘、复合设备、HID）、USB 主机（读U盘/键鼠/摄像头）或 Type-C 供电协商时。本文是 espressif/esp-usb（master，2026-12 快照）官方仓库的精读沉淀：设备栈 esp_tinyusb v3.0.x（内含 TinyUSB 0.21.0~6 submodule）、主机栈 espressif/usb + class 驱动、Type-C usb_tcpm。
> 状态：知识沉淀（源码精读，未上板实测；API 以 IDF 5.3+ / esp_tinyusb ~3.0.0 为准）。坑位 #267–278。
> 分层速记：**应用 → esp_tinyusb 封装 → TinyUSB 栈（submodule）→ DWC2 控制器驱动 → USB PHY**；主机侧：**应用 → class 驱动（cdc/hid/msc/uac/uvc）→ espressif/usb 主机库（单例）→ DWC2**。

## 1. 仓库结构与组件选型

espressif/esp-usb 三大顶层目录，按角色取用：

| 目录 | 组件 | 角色 | 添加依赖 |
|---|---|---|---|
| device/esp_tinyusb | `esp_tinyusb~3.0.0` | USB **设备**栈（含 TinyUSB submodule，无需单独装 tinyusb） | `idf.py add-dependency esp_tinyusb~3.0.0` |
| host/usb | `espressif/usb` | USB **主机**库（单例，供所有 class 驱动共用；IDF 5.x 内置同源版本，IDF 6.0 起必须走组件管理器） | `idf.py add-dependency espressif/usb` |
| host/class/* | cdc_acm / hid / msc / uac / uvc / vcp | 主机 class 驱动（各自独立组件） | 同上按需 |
| type_c/usb_tcpm | `espressif/usb_tcpm` | Type-C CC 检测/角色（FUSB302，experimental） | 同上 |

芯片前提：**USB-OTG 仅 S2/S3/P4（HS 口）/S31/H4 有**；经典 ESP32 与 C3 无 OTG（C3 只有 USB-Serial-JTAG，不是 OTG，不能跑 TinyUSB 设备栈做自定义 class）。C3 想要自定义 USB 设备请换 S2/S3。

## 2. 设备栈：安装与配置（v3 API）

### 2.1 一次性安装

```c
#include "tinyusb.h"
#include "tinyusb_default_config.h"

tinyusb_config_t tusb_cfg = TINYUSB_DEFAULT_CONFIG();   // 或带参: (event_cb) / (event_cb, arg)
ESP_ERROR_CHECK(tinyusb_driver_install(&tusb_cfg));
```

`tinyusb_config_t` 全字段（include/tinyusb.h）：

| 字段 | 类型 | 说明 |
|---|---|---|
| .port | tinyusb_port_t | S2/S3 只填 `TINYUSB_PORT_FULL_SPEED_0`；P4 多口可选 `TINYUSB_PORT_HIGH_SPEED_0` |
| .phy | {skip_setup, self_powered, vbus_monitor_io} | PHY 自动配置开关；自供电设备必须给 vbus_monitor_io |
| .task | {size, priority, xCoreID} | 默认 TINYUSB_TASK_DEFAULT()=4096B / prio 5 / 多核绑 CPU1（unicore 绑 0） |
| .descriptor | {device, qualifier, string, string_count, full_speed_config, high_speed_config} | 全部可 NULL 走默认；指针必须**生命周期常驻**（static/全局） |
| .pm_lock_enable | bool | true=USB 活动期间持有 ESP_PM_NO_LIGHT_SLEEP 锁，suspend 时自动释放 |
| .event_cb / .event_arg | 回调/用户参数 | 事件见 §2.2 |

关键宏语义：`TINYUSB_DEFAULT_CONFIG()` 在 P4/S31 上自动选 HS 口，其他芯片选 FS 口；**FS-only 芯片（S2/S3）上手工调用 `TINYUSB_CONFIG_HIGH_SPEED()` 会直接编译失败**——宏故意不定义（tinyusb_default_config.h:486-491 注释明说）。这是防呆设计，不是 bug。

错误码：`ESP_ERR_INVALID_STATE`=任务已在跑（不可重复 install，先 uninstall）；`ESP_ERR_NO_MEM`；任务启动内部等 5s 通知超时返回 `ESP_ERR_TIMEOUT`。

### 2.2 设备事件回调

```
TINYUSB_EVENT_ATTACHED   // SetConfiguration(n≠0)：主机完成配置（Windows 仅在有 class 时发）
TINYUSB_EVENT_DETACHED   // SetConfiguration(0) 或拔线
TINYUSB_EVENT_SUSPENDED  // .suspended.remote_wakeup=主机是否允许远程唤醒
TINYUSB_EVENT_RESUMED
```

**v3 起应用不得定义 `tud_suspend_cb()/tud_resume_cb()`**——esp_tinyusb 自己实现了并把事件转成 TINYUSB_EVENT_*；重复定义=链接冲突/事件丢失（坑 #272）。

### 2.3 卸载顺序

`tinyusb_driver_uninstall()`：停任务 → 卸 PM 子模块 → 删 PHY（仅 install 时自动创建的）→ HS 口反初始化 VBUS 监视。MSC 打开时 `tud_mount_cb/umount_cb` 内部自动做 `msc_storage_mount_to_usb/mount_to_app` 切换。

## 3. Descriptor 体系（最容易踩坑的一层）

### 3.1 默认 descriptor 覆盖范围

esp_tinyusb 对 NULL 字段提供默认值，但覆盖范围有限：

- device descriptor：默认 VID=0x303A（Espressif）、PID=`0x4000 | (CDC<<0)|(MSC<<1)|(HID<<2)|(MIDI<<3)|(AUDIO<<4)|(VENDOR<<5)|(MTP<<6)`（按启用 class 自动组合，见 usb_descriptors.c:1858-1860）
- string descriptors：默认 4 项（语言 0x0409/厂商/产品/序列号），**序列号运行时从 eFuse base MAC 生成 12 位大写 hex**（v3 删除了 Kconfig 序列号选项）
- **full/high-speed config descriptor：默认只为 CDC/MSC/MTP/NCM 生成**。启用 HID/MIDI/Vendor/DFU/BTH 而不提供自定义 `.descriptor.full_speed_config` → `ESP_ERR_INVALID_ARG`「must be provided for this device」（坑 #269）
- qualifier/other-speed：仅 HS 芯片相关，默认自动补

### 3.2 复合设备必须 IAD

CDC（含 NCM/RNDIS）启用时，device descriptor 的 class 三元组**必须**是：

```c
.bDeviceClass    = TUSB_CLASS_MISC,      // 0xEF
.bDeviceSubClass = MISC_SUBCLASS_COMMON, // 0x02
.bDeviceProtocol = MISC_PROTOCOL_IAD,    // 0x01
```

否则 Windows 枚举复合设备失败甚至系统报错（坑 #267）。自定义 composite 同样适用（tinyusb.h:135-137 注释明示）。

### 3.3 自定义 descriptor 模板（CDC 单口）

```c
static const tusb_desc_device_t dev_desc = {
    .bLength = sizeof(dev_desc), .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200, .bDeviceClass = TUSB_CLASS_MISC, .bDeviceSubClass = MISC_SUBCLASS_COMMON, .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,       // 64
    .idVendor = 0x303A, .idProduct = 0x4002, .bcdDevice = 0x0100,
    .iManufacturer = 1, .iProduct = 2, .iSerialNumber = 3, .bNumConfigurations = 1,
};
static const uint16_t cfg_len = TUD_CONFIG_DESC_LEN + CFG_TUD_CDC * TUD_CDC_DESC_LEN;
static const uint8_t cfg_desc[] = {
    TUD_CONFIG_DESCRIPTOR(1, 2, 0, cfg_len, TUSB_DESC_CONFIG_ATT_REMOTE_WAKEUP, 100),
    TUD_CDC_DESCRIPTOR(0, 4, 0x81, 8, 0x02, 0x82, (TUD_OPT_HIGH_SPEED ? 512 : 64)),
};
tinyusb_config_t tusb_cfg = TINYUSB_DEFAULT_CONFIG();
tusb_cfg.descriptor.device = &dev_desc;
tusb_cfg.descriptor.full_speed_config = cfg_desc;
```

要点：EP 地址 0x80|n=IN；FS 下 data EP 64B、HS 512B（同一份宏参数要条件化）；接口号/EP 号用 enum 顺序分配（双 CDC 见 test_cdc.c：ITF 0/1 数据对 + ITF 2/3 数据对，notif EP 0x81/0x83，data EP 0x02/0x82、0x04/0x84）。

字符串描述符：`tud_descriptor_string_cb` 用 32 字（MAX_DESC_BUF_SIZE）静态缓冲做 ASCII→UTF-16 转换——**>31 字符静默截断**（坑 #270）；serial 为 NULL 时自动填 eFuse MAC。

## 4. CDC-ACM（USB 串口）

### 4.1 初始化与事件

```c
#include "tinyusb_cdc_acm.h"
tinyusb_config_cdcacm_t acm_cfg = {
    .cdc_port = TINYUSB_CDC_ACM_0,
    .callback_rx = my_rx_cb,               // CDC_EVENT_RX：有数据可读
    .callback_rx_wanted_char = NULL,        // 指定字符到达
    .callback_line_state_changed = my_ls_cb, // DTR/RTS 变化（判断"终端已打开"）
    .callback_line_coding_changed = NULL,   // 波特率等 SET_LINE_CODING
};
ESP_ERROR_CHECK(tinyusb_cdcacm_init(&acm_cfg));
```

### 4.2 读写与 flush 语义

```c
size_t n = tinyusb_cdcacm_write_queue(itf, buf, len);   // 入 TX FIFO，返回实际入队数
esp_err_t r = tinyusb_cdcacm_write_flush(itf, timeout_ticks);  // 0=非阻塞(ESP_ERR_NOT_FINISHED=还有未发完)
size_t k; tinyusb_cdcacm_read(itf, out_buf, sz, &k);    // k=实际读出
```

**flush 陷阱（坑 #268）**：带超时的 flush 不能在 CDC 回调（callback_rx 等）里调用——TinyUSB 会推迟 endpoint 冲刷直到回调处理完，调用会阻塞到超时耗尽。回调里只该 queue 数据、置标志，flush 交给用户任务。

**缓冲配置（menuconfig）**：`CONFIG_TINYUSB_CDC_RX_BUFSIZE`、`CONFIG_TINYUSB_CDC_TX_BUFSIZE`、`CONFIG_TINYUSB_CDC_EP_BUFSIZE`（三者默认都是 512；EP 调到 8192 吞吐最好）；`CFG_TUD_CDC_EP_BUFSIZE > CFG_TUD_CDC_RX_BUFSIZE` 时编译只给一条 #warning（接收路径不正确，仅限纯发送设备），链接照过——开大 EP 忘开 RX 会静默丢收（坑 #271）。

### 4.3 VFS 挂载（printf 走 USB 串口）

```c
#include "vfs_tinyusb.h"
esp_vfs_tusb_cdc_register(TINYUSB_CDC_ACM_1, "/dev/usb-cdc1");
esp_vfs_tusb_cdc_set_rx_line_endings(ESP_LINE_ENDINGS_CRLF);  // 主机发 CRLF
esp_vfs_tusb_cdc_set_tx_line_endings(ESP_LINE_ENDINGS_LF);    // 回给主机 LF
FILE *f = fopen("/dev/usb-cdc1", "r+");
```

行尾两端不对称是常态（主机终端 CRLF 进、LF 出）。要把整个标准流切到 USB，用 `tinyusb_console.h` 的 `tinyusb_console_init(int cdc_intf)`：它先把 CDC 接口注册到 VFS，再用 `freopen()` 把 stdin / stdout / stderr **三个流都**指过去（不是只改 stdout）；该 CDC 接口没初始化时返回 `ESP_ERR_INVALID_STATE`。恢复用 `tinyusb_console_deinit()`，它把三个流重新指回 `/dev/uart/` 下 `CONFIG_ESP_CONSOLE_UART_NUM` 对应的串口。旧名 `esp_tusb_init_console()` / `esp_tusb_deinit_console()` 已删，见 §9 迁移。

## 5. MSC（USB 大容量存储 / 让板子变 U 盘）

三层：`tinyusb_msc.c`（类驱动）+ storage 后端三选一：

| 后端 | 建实例的 API | 说明 |
|---|---|---|
| SPI Flash（分区） | `tinyusb_msc_new_storage_spiflash()` | 把 FATFS spiflash 分区当 U 盘，配置里给 `wl_handle_t` |
| SDMMC 卡 | `tinyusb_msc_new_storage_sdmmc()` | 整卡或分区，配置里给 `sdmmc_card_t *` |
| 自定义块设备 | `tinyusb_msc_new_storage_blockdev()`（IDF ≥ 6.0.4 才编进来） | 传 `esp_blockdev_handle_t`；再往下一层的后端接口是 `include_private/msc_storage.h` 的 `storage_medium_t`：mount / unmount / read / write / get_info / close |

v3 迁移重点：旧 `tinyusb_msc_storage_init_spiflash()` / `tinyusb_msc_storage_init_sdmmc()` / `tinyusb_msc_storage_deinit()` 系列已删，改两步走——先 `tinyusb_msc_install_driver()` 装驱动，再按介质用上表三个 `tinyusb_msc_new_storage_*()` 建实例（配置类型 `tinyusb_msc_storage_config_t`，定义在 `tinyusb_msc.h`）；事件字段 `mount_changed_data` 弃用（坑 #272 家族）。

双面访问模型：同一介质**同一时刻只能一面用**——USB 主机侧（tud_mount_cb 自动切）或本地 FATFS（umount_cb 切回）。两任务同时对读写=数据损坏；切换由栈自动做，应用要做的是**别在 DETACHED 前后立即写本地**。

## 6. 电源管理与远程唤醒

- `CONFIG_TINYUSB_PM=y` + `.pm_lock_enable=true`：USB 活动持 NO_LIGHT_SLEEP 锁、suspend 释放——配合自动轻睡场景。`tinyusb_pm_get_lock_status()` 可查询。
- 远程唤醒：`tinyusb_remote_wakeup()`，前置条件三连（不满足返回相应错误码）：驱动已装、当前处于 suspended、主机允许 remote wakeup。**一次 suspend 只能唤醒一次**（用后 s_ctx.remote_wakeup_en 清零，下次 suspend 才重置）。
- 自供电设备：`.phy.self_powered=true` 且必须给 `vbus_monitor_io`；P4 HS 口/S31 的 VBUS 硬件不能自动监测，必须显式 GPIO（tinyusb.c:1204-1225）。P4 HS 口 + VBUS 监视时需先 `gpio_install_isr_service()`（tinyusb.h:41-43 注释）。
- 深睡 USB 唤醒：`CONFIG_TINYUSB_USB_OTG_WAKEUP`。

## 7. 主机栈（espressif/usb + class 驱动）

### 7.1 主机库单例与事件模式

```c
usb_host_config_t host_config = { .intr_flags = ESP_INTR_FLAG_LEVEL1 };
ESP_ERROR_CHECK(usb_host_install(&host_config));   // 全部 class 驱动共用一次
```

事件处理（下面两项与 `usb_host_common_clients_handle_events()` 出自 esp-usb 仓库 usb_host_cdc_acm 的 README，描述的是**独立演进的主机库**；**IDF 5.3.1 内置栈的 Kconfig 里没有这两项**，头文件里也没有这个函数——内置栈是每个 client 自己调 `usb_host_client_handle_events()`，库级事件用 `usb_host_lib_handle_events()`）：
- `CONFIG_USB_HOST_CLIENT_EVENT_HANDLING_PER_CLIENT`：每个 client 驱动自己的事件任务（耗 RAM）
- `CONFIG_USB_HOST_CLIENT_EVENT_HANDLING_ALL_CLIENTS`：应用**一个任务**循环调 `usb_host_common_clients_handle_events()`——此时 CDC-ACM 驱动不建私任务，install/handle_events/uninstall 必须同一任务上下文调用（README 原话）

内置栈与独立主机库已有差异：换用组件管理器版主机库前，先核对它那个版本的 Kconfig 与头文件。

### 7.2 常用 class 驱动速查

| 驱动 | 典型流程 | 备注 |
|---|---|---|
| usb_host_cdc_acm | install → `cdc_acm_host_open()`（阻塞等设备）→ `cdc_acm_host_data_tx_blocking()` → RX 自动回调 → close | 支持 CDC-ACM 与 CDC-like vendor（0xFF 接口）；`CDC_HOST_ANY_VID/PID` 通配仅当只有一台同型设备；多台同 VID/PID 要用 dev_addr 精确寻址 |
| usb_host_vcp | 注册各 VCP 驱动（ch34x/cp210x/ftdi）后统一 open | USB-UART 桥接芯片统一接口层 |
| usb_host_msc | install → CONNECTED 事件后 `msc_host_install_device()` → `msc_host_vfs_register()` → 直接 fopen/fread | BOT+SCSI only（UASP/CB 不支持）；IDF6 分层：msc 只给 esp_blockdev，FatFS diskio 由 IDF 拥有；**每设备同时只允许一次 vfs_register 挂载**，要多挂用 get_blockdev 多句柄 |
| usb_host_hid | install → open → start（开收输入报告）→ 回调收 INPUT_REPORT | Boot Protocol 设备才有专用事件解析，其余 raw 报告自解 |
| uvc/uac | 见各 README | 摄像头/音频 |

MSC 性能：Newlib 文件缓存 `setvbuf()` 调到 16KB 封顶（再大无收益，README 实测结论）；HS 才显著，FS 无所谓。

## 8. Type-C（usb_tcpm，experimental）

FUSB302 TCPC：`usb_tcpm_install()`（共享 worker 任务）→ `usb_tcpm_port_create_fusb302()` → `USB_TCPM_EVENT`（esp_event）收 attach/detach/极性/角色 → `usb_tcpm_get_status()` 快照 → destroy → uninstall。适合需要 CC 极性检测/DRP 角色控制的非 OTG 芯片方案。

## 9. v2 → v3.0.0 迁移清单（官方 migration guide）

1. IDF ≥ 5.3（旧版兼容层全删）
2. 删 `CONFIG_TINYUSB_MODE_SLAVE/DMA`（v3 只有 Buffer DMA，Slave/IRQ 模式彻底移除，`CFG_TUD_DWC2_SLAVE_ENABLE` 失效）
3. 删 `CONFIG_TINYUSB_SUSPEND_CALLBACK/RESUME_CALLBACK`；**应用删掉自己的 `tud_suspend_cb/tud_resume_cb`**，改 event_cb 收 SUSPENDED/RESUMED
4. 删 `CONFIG_TINYUSB_DESC_SERIAL_STRING`：默认序列号=eFuse MAC（12 位大写 hex）；要固定值就在 `descriptor.string[iSerialNumber 下标]` 运行时给
5. 删 `idf_component.yml` 里独立 `tinyusb`/`espressif/tinyusb` 依赖（v3 submodule 自带，保留会编译出第二份 TinyUSB，版本选择混乱）
6. 旧 API 全废：`tusb_cdc_acm_init/deinit/initialized`（→ tinyusb_cdcacm_*）、`esp_tusb_init_console/deinit_console`、`tinyusb_msc_storage_init_spiflash/init_sdmmc/deinit`

## 10. 与本 skill 主纪律的对照

- **回调纪律**（同 #126/#238/#242 家族）：CDC/tinyusb 所有回调在 TinyUSB 栈任务上下文执行——回调内禁止 flush(带超时)、禁止长活，只入队/置标志。
- **静态生命周期纪律**（同 #227 超时家族）：descriptor 指针 install 后必须常驻；`tud_descriptor_string_cb` 的 32 字静态缓冲在多口并发请求下的重入以当前版本为准。
- **并发**：CDC 读写在内部 critical section 保护下，但应用层多任务共用一个 CDC 口仍需自己的互斥（write_queue 与 read 无原子性关系）。
- **芯片差异**：S2/S3 FS-only；P4 双口（OTG1.1 FS + OTG2.0 HS，P4 的 OTG1.1 口要 IDF 支持 USB_PHY_SUPPORTS_P4_OTG11 否则 install 拒绝）；S31 单口 HS-only（内部无 FS PHY，强制 UTMI+HIGH）；经典 ESP32/C3 无 OTG。

## 11. 坑位索引（known-pitfalls.md #267–278）

| 坑号 | 一句话 |
|---|---|
| 267 | 复合设备缺 IAD 三元组 Windows 枚举失败 |
| 268 | CDC 回调内 flush(带超时) 阻塞到超时 |
| 269 | HID/MIDI/Vendor 无默认 config descriptor 直接 INVALID_ARG |
| 270 | 字符串描述符 >31 字符静默截断 |
| 271 | CDC EP_BUFSIZE > RX_BUFSIZE 只编译警告 RX 静默坏 |
| 272 | v3 应用定义 tud_suspend_cb/tud_resume_cb 与组件实现冲突 |
| 273 | 同 VID/PID 换 class 组合撞主机缓存驱动（PID bitmap 机制） |
| 274 | 双 CDC 接口/EP 号顺序分配错位（enum 顺序即接口号） |
| 275 | 自供电未给 vbus_monitor_io（P4 HS/S31 必须手动 GPIO） |
| 276 | FS 芯片误用 TINYUSB_CONFIG_HIGH_SPEED 编译失败（防呆设计） |
| 277 | MSC 介质双面同时访问数据损坏（attach/detach 自动切换语义） |
| 278 | 主机 ALL_CLIENTS 模式下 CDC install/handle/uninstall 不在同任务调用卡死 |

## 12. 实战配方入口

- CDC 虚拟串口 + stdout 重定向：本文 §4
- 复合设备（CDC+MSC 等）：§3.2/§3.3 + test_apps/cdc/main/test_cdc.c 双 CDC 模板
- U 盘（SPI flash/SD 分区映射）：§5 + esp_tinyusb test_apps/msc_storage
- 主机读 U 盘/键鼠：§7.2 + esp-idf examples/peripherals/usb/host/{msc,hid,cdc}
