# 以太网 RMII（内部 EMAC + LAN8720）与 W5500 对照配方

> 何时读：接有线以太网——经典 ESP32 走内部 EMAC + RMII PHY（LAN8720/IP101）、S3 走 SPI 以太网（W5500）、或两条路线之间选型/迁移；也覆盖以太网事件流、DHCP、静态 IP、L2 入口钩子。
> 状态：实战转写（pocket-dial——SIP 服务器整机，双以太网路径同仓对照：T-Internet-COM 经典 ESP32+LAN8720 RMII 与 T-ETH-ELITE S3+W5500 SPI；LAN8720 路径源工程标注 build-verified only（无板复测）、W5500 路径 2026-09-07 硬件实测）。

## 1. 三条以太网路线对照

| 路线 | 芯片 | 芯片内资源 | 实测状态 | 适合 |
|---|---|---|---|---|
| 内部 EMAC + RMII PHY | **仅经典 ESP32** | EMAC+专用 RMII 引脚组 | build-verified | 线速 10/100，省 SPI，1 个 PHY 芯片 |
| SPI 以太网（W5500） | 全系（S3 常见） | 占一组 SPI+INT+CS | 硬件实测 | 唯一可靠 S3 路线；引脚自由；吞吐受 SPI 限 |
| Arduino ETH 库 | 经典（LAN8720/IP101） | 同 RMII | — | 原型快，注意与 IDF 路线 API 不可混 |

**S3 裁决**：S3 无内部 EMAC 的 RMII 路线（数据手册为准），有线网=SPI MAC（W5500/DM9051/KSZ8851 类）。env-controller 的 W5500 走 MicroPython+C 下沉（§12），本档是 IDF esp_eth 驱动路线——两者互补。

## 2. RMII 完整初始化配方（IDF 5.3.x，LAN8720）

源码顺序（eth_init_lan8720）——**顺序是坑位的一部分**：

```c
// ① PHY 上电先行：拉高 power 引脚并给 PHY 稳定时间，再碰 MDIO/RMII 时钟
gpio_config_t pwr = { .mode = GPIO_MODE_OUTPUT, .pin_bit_mask = 1ULL << LAN8720_POWER_GPIO };
ESP_ERROR_CHECK(gpio_config(&pwr));
gpio_set_level(GPIO_NUM_4, 1);
vTaskDelay(pdMS_TO_TICKS(10));

// ② 内部 EMAC：默认配置起步，钉死 SMI 引脚与 RMII
eth_esp32_emac_config_t emac_cfg = ETH_ESP32_EMAC_DEFAULT_CONFIG();
emac_cfg.smi_gpio.mdc_num  = 23;   // T-Internet-COM ETH_MDC
emac_cfg.smi_gpio.mdio_num = 18;   // ETH_MDIO
emac_cfg.interface         = EMAC_DATA_INTERFACE_RMII;
// 50MHz 参考时钟从内部 APLL 引出、经 GPIO0 输出（ETH_CLOCK_GPIO0_OUT 接法）
emac_cfg.clock_config.rmii.clock_mode = EMAC_CLK_OUT;
emac_cfg.clock_config.rmii.clock_gpio = GPIO_NUM_0;

eth_mac_config_t mac_config = ETH_MAC_DEFAULT_CONFIG();
esp_eth_mac_t* mac = esp_eth_mac_new_esp32(&emac_cfg, &mac_config);

// ③ PHY（lan87xx 家族驱动）
eth_phy_config_t phy_config = ETH_PHY_DEFAULT_CONFIG();
phy_config.phy_addr       = 0;    // T-Internet-COM ETH_ADDR
phy_config.reset_gpio_num = -1;   // 见 §3 坑 259
esp_eth_phy_t* phy = esp_eth_phy_new_lan87xx(&phy_config);

// ④ 装驱动 + 设 efuse 全局唯一 MAC
esp_eth_config_t eth_config = ETH_DEFAULT_CONFIG(mac, phy);
esp_eth_handle_t eth_handle;
ESP_ERROR_CHECK(esp_eth_driver_install(&eth_config, &eth_handle));
uint8_t mac_addr[6];
esp_read_mac(mac_addr, ESP_MAC_ETH);
ESP_ERROR_CHECK(esp_eth_ioctl(eth_handle, ETH_CMD_S_MAC_ADDR, mac_addr));
```

接 netif（顺序同样关键）：`esp_netif_new(&ESP_NETIF_DEFAULT_ETH())` → `esp_eth_new_netif_glue(eth_handle)`（**判空，OOM 失败要炸响**，见坑 263）→ `esp_netif_attach(netif, glue)` → `esp_eth_start(eth_handle)`。

**IDF v6 迁移注意**（源码注释实证）：`EMAC_APPL_CLK_OUT_GPIO` 枚举已删除，`clock_config.rmii.clock_gpio` 变成普通 int GPIO 号（eth_mac_clock_config_t）；W5500 MAC/PHY 驱动拆出核心 esp_eth 组件成 `espressif/w5500` managed 组件。

## 3. 引脚表与 strapping 冲突（T-Internet-COM 实测板）

| 信号 | GPIO | 备注 |
|---|---|---|
| MDC/MDIO（SMI 管理） | 23 / 18 | |
| PHY 地址 | 0 | |
| PHY power enable | 4 | **必须先于 MDIO 拉高**（坑 258） |
| PHY reset | **-1（不管理）** | 板厂 config.h 的 NRST=5 实为 4G modem 复位线——交给 power-enable 兜底（坑 259） |
| RMII 参考时钟输出 | **GPIO0** | 经典 ESP32 **唯一** RMII CLK-OUT 脚，50MHz 自 APLL |

**GPIO0 双重身份是 RMII 路线最大坑**（坑 257）：既是 boot strapping 脚。运行期输出 50MHz 时钟后，esptool 自动进下载模式可能失灵——烧录 flaky 时按住 BOOT 键（或断时钟）再同步。

## 4. W5500 对照（S3 路线，硬件实测）

| 板 | SCLK/MISO/MOSI | CS | INT | RST |
|---|---|---|---|---|
| LilyGO T-ETH-ELITE S3 | 48/47/21 | 45 | 14 | **-1（未接线）** |
| Waveshare ESP32-S3-ETH | 13/12/11 | 14 | 10 | 9（真实复位线） |

- **SPI 分频实证（坑 261）**：GPSPI 整数分频——请求 80MHz 硬失败（esp_eth_driver_install 返 ESP_ERR_TIMEOUT）；**请求 40..79MHz 全部实际跑 40**。稳定上限 40MHz。
- **引脚图错的症状链（坑 260）**：MISO/SCLK、CS/INT 两对调换+缺复位线 → 不是链路失败而是 driver install 超时 → ESP_ERROR_CHECK abort → **复位循环**（实测一帧抓到 108 次连续 rst:0xc），且无网络可远程诊断。
- SPI2_HOST 挂 W5500，第二总线 SPI3 才给 SD（Elite）；Waveshare 的 9-14 脚组被 W5500 占用导致同板 SD 不可用——**先画总线预算再选板**。

## 5. 事件流与 IP 管理

- 事件注册必须用 `esp_event_handler_instance_register`（**坑 262**：v4.2 起 bare `esp_event_handler_register` 弃用且无 instance 句柄——重初始化路径会堆叠重复 handler 造成双重分发）。
- 关注三事件：`ETHERNET_EVENT_CONNECTED/DISCONNECTED`（置/清事件组位）+ `IP_EVENT_ETH_GOT_IP`（记 IP）+ `IP_EVENT_ETH_LOST_IP`（清 IP 缓存）。
- 等 IP 用事件组 30s 有限等待，超时炸响退出（不要无限等）。
- 静态 IP 段（可选）：`esp_netif_dhcpc_stop` → `esp_netif_set_ip_info`；INFRA 拓扑还能在 eth netif 上 `esp_netif_dhcps_start` 反向发地址（网关模式）。

## 6. L2 入口钩子（帧级监控，#1145 模式）

替换 glue 的 `eth_input_to_netif` 输入路径为自写钩子：计数后原样转发 `esp_netif_receive()`。**铁律**（源码实证）：

- 钩子跑在 Ethernet RX 任务（4KB 栈）每帧一次：**IRAM、无锁、零分配、无逐帧日志**。
- 缓冲所有权：`esp_netif_receive()` 永远拿走 buf——钩子只转发一次、转发后不 free 不触碰。
- IP 三元组缓存用 **seqlock 单写多读**（writer=默认事件循环任务，reader=RX 任务）：gen 置奇→写→gen+偶序 release；撕裂快照=本帧延迟分类。
- 与 `CONFIG_ESP_NETIF_L2_TAP` 互斥（glue 输入路径被替换，L2 TAP 依赖它）——编译期 `#error` 拦截。

## 7. 熵源与外设互斥（无 WiFi/BT 构型）

纯以太网固件无射频，`esp_random()` 退化为伪随机——TLS/会话密钥全用它。解法：boot 早期 `bootloader_random_enable()` 并**保持开启**（经典 ESP32 走 I2S0+SAR2 路径，**不碰 APLL**，与 RMII GPIO0 时钟输出无冲突）。**但此后本构型禁用 ADC/I2S 用户**——先关熵源再用（坑 265）。

## 8. 与其他文档的层次

引脚/时钟整体预算→gpio-pinout-guide；WiFi+以太网共存（NAT/APSTA）→wifi-nat-relay；MicroPython W5500 商用路线→micropython-env-controller §12；本档=IDF esp_eth 驱动两条数据链。

## 9. 可复用模式（源工程直接可抄）

1. **双以太网路径同仓对照**：`idf.py -D SIP_TRANSPORT=lan8720|w5500` 一宏切入口文件，板级差异全在各自 .cpp；
2. PHY 先上电再 MDIO 的两段初始化；
3. 等待类事件全部事件组+有限超时（30s IP/10s 上下文）+ 失败炸响（glue OOM 也 abort）；
4. 跨核单指针发布用 `std::atomic` + release/acquire（SMP 上裸指针是跨核数据竞争）；
5. 长任务自订阅 TWDT（esp_task_wdt_add(NULL) 失败记日志不 fatal）+ 心跳每 30s 复播复位原因（晚接串口也能看到）。

## 10. 坑位索引（以太网类 257–266）

| 坑号 | 症状 | 根因 | 修法 |
|---|---|---|---|
| 257 | RMII 板烧录偶尔失灵/进不了下载 | GPIO0 既输出 50MHz 又是 strapping | 烧录时按住 BOOT；或硬件断时钟 |
| 258 | MDIO 读全 0xFF/PHY 不应答 | PHY 电源未先拉高稳定 | init 第一步 power→10ms→MDIO |
| 259 | PHY 复位行为怪 | 板厂 config.h 的 NRST 是别的器件（4G modem） | reset_gpio_num=-1 交 power 兜底，逐板核对原理图 |
| 260 | driver install 后复位循环（rst:0xc 连刷） | 引脚图错→ESP_ERR_TIMEOUT→ESP_ERROR_CHECK abort，无网可诊断 | 三重引脚核对；install 失败降级为日志+重启计数而非 abort |
| 261 | 请求 60MHz 实测 40 | GPSPI 整数分频，40..79 全落 40；80 硬失败 | 直接请求 40MHz；文档写明分频规则 |
| 262 | 事件双发 | 弃用的 bare register 无句柄可注销 | 一律 instance_register |
| 263 | 永远等不到 DHCP | glue OOM/attach 失败被静默丢弃，驱动装了没接 lwIP | glue 判空 abort；attach ESP_ERROR_CHECK |
| 264 | 保存 syslog 主机后每次重启循环 | socket 在 esp_netif_init 之前打开，tcpip 线程未起 | socket 类初始化放 esp_netif_init 之后 |
| 265 | 加了 ADC/I2S 后随机数变弱/音频抢占 | bootloader_random_enable 与 ADC/I2S0/SAR2 共路径 | 用 ADC/I2S 前显式关熵源（构型级取舍） |
| 266 | 自写 RX 钩子随机崩 | 非 IRAM/乱 free buf/与 L2 TAP 冲突 | §6 铁律四条全守 |
