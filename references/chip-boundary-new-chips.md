# 新芯片边界：C5 / C6 / C61 / H2 / H21 / H4 / P4 / S31 本技能支持到哪

> 何时读：用户点名 ESP32-C5 / C6 / C61 / H2 / H21 / H4 / P4 / S31 / C2 / S2；`idf.py set-target` 报 `is still in preview`；要把基线芯片的配方搬到别的芯片之前。
> 状态：知识沉淀（**未上板**）。能力矩阵逐项取自 v5.3.1 与 v6.1.1 源码树各芯片的 `components/soc/<目标>/include/soc/soc_caps.h`；目标归属取自两版 `tools/idf_py_actions/constants.py`；strapping 表取自各芯片 datasheet PDF 的 Boot Configurations 章。除 ESP32 / ESP32-S3 / ESP32-C3 外，没有任何一块芯片在真实板子上验证过。
> 基线：本技能的实测与 CI 基线是 ESP32 / ESP32-S3 / ESP32-C3（见 [chip-family-notes.md](chip-family-notes.md)）。其余芯片一律按本页的「可生成 + 降级声明」处理。

## 1. 一分钟选轨

| 芯片 | IDF 5.3.1 | IDF 6.1.1 | Arduino 3.3.12 | MicroPython 1.29 | 本技能结论 |
|---|---|---|---|---|---|
| ESP32-C5 | 预览 | 正式 | 有 | 有 | 只走 IDF 6.x 轨 |
| ESP32-C6 | 正式 | 正式 | 有 | 有 | 可生成 |
| ESP32-C61 | 预览 | 正式 | 有 | 无 | 只走 IDF 6.x / Arduino 轨 |
| ESP32-H2 | 正式 | 正式 | 有 | 有 | 可生成 |
| ESP32-C2 | 正式 | 正式 | 有 | 有 | 可生成（低配） |
| ESP32-P4 | 正式 | 正式 | 有 | 有 | 可生成（自身无 Wi-Fi / 蓝牙） |
| ESP32-S31 | 无 | 正式 | 无 | 无 | 仅 IDF 6.1+，无本技能验证 |
| ESP32-H21 / H4 | 无 | 预览 | 无 | 无 | 不做量产代码 |
| ESP32-S2 | 正式 | 正式 | 有 | 有 | 可生成（无 Wi-Fi / 蓝牙） |

- **「预览」的含义**：目标在 `PREVIEW_TARGETS` 里，`idf.py set-target esp32c5` 会报 `esp32c5 is still in preview. You have to append '--preview' option after idf.py to use any preview feature.`，要写成 `idf.py --preview set-target esp32c5`（v5.3.1 `core_ext.py:190–192`、v6.1.1 `core_ext.py:253–256`）。
- **v5.3.1**：`SUPPORTED_TARGETS = ['esp32', 'esp32s2', 'esp32c3', 'esp32s3', 'esp32c2', 'esp32c6', 'esp32h2', 'esp32p4']`；`PREVIEW_TARGETS = ['linux', 'esp32c5', 'esp32c61']`。
- **v6.1.1**：`SUPPORTED_TARGETS = ['esp32', 'esp32s2', 'esp32c3', 'esp32s3', 'esp32c2', 'esp32c6', 'esp32h2', 'esp32p4', 'esp32c5', 'esp32c61', 'esp32s31']`；`PREVIEW_TARGETS = ['linux', 'esp32h21', 'esp32h4']`。
- **Arduino 列**：`esp32:esp32@3.3.12` 的 `boards.txt` 有 `esp32`、`esp32s2`、`esp32s3`、`esp32c2`（板 `cw02`）、`esp32c3`、`esp32c5`、`esp32c6`、`esp32c61`、`esp32h2`、`esp32p4` 板级定义。
- **MicroPython 列**：官方下载页 esp32 port 的 MCU 筛选项为 esp32、esp32c2、esp32c3、esp32c5、esp32c6、esp32h2、esp32p4、esp32s2、esp32s3。
- Arduino / MicroPython 两列只表示「有板级定义 / 有官方固件」，**不代表本技能的库配方在该芯片上可用**；本技能的 Arduino / MicroPython 文档只在三块基线芯片上沉淀。

## 2. 能力矩阵（v6.1.1）

| 能力 |ESP32|C2|C3|C5|C6|C61|H2|H21|H4|P4|S2|S3|S31|
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `WIFI` |✓|✓|✓|✓|✓|✓|–|–|–|–|✓|✓|✓|
| `WIFI_SUPPORT_5G` |–|–|–|✓|–|–|–|–|–|–|–|–|–|
| `WIFI_HE_SUPPORT` |–|–|–|✓|✓|✓|–|–|–|–|–|–|✓|
| `BT_CLASSIC` |✓|–|–|–|–|–|–|–|–|–|–|–|✓|
| `BLE` |✓|✓|✓|✓|✓|✓|✓|✓|✓|–|–|✓|✓|
| `BLE_50` |–|✓|✓|✓|✓|✓|✓|✓|✓|–|–|✓|✓|
| `IEEE802154` |–|–|–|✓|✓|–|✓|✓|✓|–|–|–|✓|
| `SPIRAM` |✓|–|–|✓|–|✓|–|–|✓|✓|✓|✓|✓|
| `USB_OTG` |–|–|–|–|–|–|–|–|✓|✓|✓|✓|✓|
| `USB_SERIAL_JTAG` |–|–|✓|✓|✓|✓|✓|✓|✓|✓|–|✓|✓|
| `SDMMC_HOST` |✓|–|–|–|–|–|–|–|–|✓|–|✓|✓|
| `SDMMC_UHS_I` |–|–|–|–|–|–|–|–|–|✓|–|–|✓|
| `EMAC` |✓|–|–|–|–|–|–|–|–|✓|–|–|✓|
| `MIPI_DSI` |–|–|–|–|–|–|–|–|–|✓|–|–|–|
| `MIPI_CSI` |–|–|–|–|–|–|–|–|–|✓|–|–|–|
| `LCDCAM` |–|–|–|–|–|–|–|–|–|–|–|–|✓|
| `LCD_RGB` |–|–|–|–|–|–|–|–|–|✓|–|✓|✓|
| `H264_ENCODER` |–|–|–|–|–|–|–|–|–|✓|–|–|–|
| `PPA` |–|–|–|–|–|–|–|–|–|✓|–|–|✓|
| `DMA2D` |–|–|–|–|–|–|–|–|–|✓|–|–|✓|
| `JPEG_CODEC` |–|–|–|–|–|–|–|–|–|✓|–|–|✓|
| `ISP` |–|–|–|–|–|–|–|–|–|✓|–|–|–|
| `LP_CORE` |–|–|–|✓|✓|–|–|–|–|✓|–|–|✓|
| `ULP` |✓|–|–|✓|✓|–|–|–|–|✓|✓|✓|✓|
| `MCPWM` |✓|–|–|✓|✓|–|✓|✓|✓|✓|–|✓|✓|
| `PCNT` |✓|–|–|✓|✓|–|✓|✓|✓|✓|✓|✓|✓|
| `RMT` |✓|–|✓|✓|✓|–|✓|✓|✓|✓|✓|✓|✓|
| `DAC` |✓|–|–|–|–|–|–|–|–|–|✓|–|–|
| `TWAI` |✓|–|✓|✓|✓|–|✓|✓|✓|✓|✓|✓|✓|
| `TWAI_FD` |–|–|–|✓|–|–|–|–|✓|–|–|–|✓|
| `TOUCH_SENSOR` |✓|–|–|–|–|–|–|–|✓|✓|✓|✓|✓|
| `I3C_MASTER` |–|–|–|–|–|–|–|–|–|✓|–|–|–|
| `ECDSA` |–|–|–|✓|–|✓|✓|✓|✓|✓|–|–|✓|
| `DIG_SIGN` |–|–|✓|✓|✓|–|✓|✓|–|✓|✓|✓|✓|
| `HMAC` |–|–|✓|✓|✓|–|✓|✓|✓|✓|✓|✓|✓|
| `HUK` |–|–|–|✓|–|–|–|–|–|✓|–|–|✓|

读法：

- ✓ 表示该芯片 `soc_caps.h` 里 `SOC_<行名>_SUPPORTED` 为 1，– 表示为 0 或未定义。行名省略了 `SOC_` 前缀与 `_SUPPORTED` 后缀（例如 `WIFI_HE_SUPPORT` 对应 `SOC_WIFI_HE_SUPPORT_SUPPORTED`）。
- 跨芯片代码用这些宏做编译期守卫（`#if SOC_BLE_SUPPORTED`），不要用 `#if CONFIG_IDF_TARGET_ESP32 … #else` 二分。
- **5.3.1 与 6.1.1 的矩阵差异只有一类**：C5 / C61 在 5.3.1 树里的宏是占位的 0，`WIFI` / `WIFI_SUPPORT_5G` / `WIFI_HE_SUPPORT` / `BLE` / `IEEE802154` / `SPIRAM` / `USB_SERIAL_JTAG` / `LP_CORE` / `ULP` / `MCPWM` / `TWAI_FD` 共 11 项到 6.1.1 才变 1。所以不要拿 5.3.1 的 `soc_caps` 判断 C5 / C61 的能力。
- 矩阵是「IDF 当前版本承认的能力」。已知一处与芯片宣传不符：C61 的 `WIFI_SUPPORT_5G` 在 6.1.1 里是 –，以所用 IDF 版本的实际支持为准。

### 2.1 最容易踩的边界

| 需求 | 哪些芯片有 | 对本技能配方的影响 |
|---|---|---|
| 经典蓝牙（A2DP / SPP） | 仅 ESP32、S31 | S3 没有；[classic-bt-a2dp.md](classic-bt-a2dp.md) 不能套到 S3 / C3 / C6 |
| Wi-Fi | ESP32、C2、C3、C5、C6、C61、S3、S31 | P4、S2、H2、H21、H4 没有；P4 要外挂无线协处理器（ESP-Hosted），本技能没有对应文档 |
| BLE | 除 S2、P4 外都有 | [idf-ble-nimble.md](idf-ble-nimble.md) 套到别的芯片前先过 `#if SOC_BLE_SUPPORTED` |
| PSRAM | ESP32、C5、C61、H4、P4、S2、S3、S31 | C2 / C3 / C6 / H2 / H21 没有：摄像头、大帧缓冲、全帧 LVGL 缓存方案只能给 ✓ 的芯片 |
| USB-OTG | H4、P4、S2、S3、S31 | [usb-otg-tinyusb.md](usb-otg-tinyusb.md) 只适用这些芯片；C3 / C5 / C6 / C61 / H2 / H21 只有 USB-Serial-JTAG，ESP32 / C2 两者都没有 |
| 以太网 MAC | ESP32、P4、S31 | [ethernet-rmii.md](ethernet-rmii.md) 的内置 MAC 配方只对这三块成立；其余芯片只能用 SPI 网卡 |
| DAC | 仅 ESP32、S2 | 其余芯片的模拟输出用 PWM + 滤波或外挂 DAC |
| CAN | 除 C2、C61 外都有；CAN FD 仅 C5、H4、S31 | TWAI 经典帧配方可跨芯片，CAN FD 不行；C5 / H4 / S31 上 legacy `driver/twai.h` 驱动不参与编译（[idf-migration-v6.md](idf-migration-v6.md) §4.6） |
| ECDSA 硬件签名 | C5、C61、H2、H21、H4、P4、S31 | C3 / C6 / H2 / S2 / S3 / P4 / S31 另有 DS 或 HMAC，ESP32 两者都没有，安全启动方案要分别写 |
| RTC 慢速内存 | 仅 ESP32、S2、S3 | C2 / C61 / H4 连 RTC 快速内存也没有，`RTC_DATA_ATTR` 在这些芯片上会展开成 `ESP_STATIC_ASSERT(0, "RTC_DATA_ATTR is not supported on this chip. Use DRAM_ATTR instead.")`（v6.1.1 `esp_attr.h:132–138`），light sleep 保变量的写法要加 `#if SOC_RTC_FAST_MEM_SUPPORTED || SOC_RTC_SLOW_MEM_SUPPORTED` 守卫 |

## 3. Strapping 引脚与启动模式

| 芯片（datasheet 版本） | strapping 引脚 | 启动模式 | ROM 日志打印 | flash 电压 | JTAG 源选择 |
|---|---|---|---|---|---|
| ESP32（v5.3） | GPIO0、GPIO2、MTDI（GPIO12）、MTDO（GPIO15）、GPIO5 | GPIO0=1 → SPI 启动；GPIO0=0 且 GPIO2=0 → 下载 | MTDO（GPIO15） | MTDI：0 = 3.3 V，1 = 1.8 V（eFuse 可覆盖） | 无引脚选择 |
| ESP32-S2（v1.9） | GPIO0、GPIO46、GPIO45 | GPIO0=1 → SPI 启动；GPIO0=0 且 GPIO46=0 → 联合下载 | GPIO46 | GPIO45：0 = 3.3 V，1 = 1.8 V | 无 |
| ESP32-S3（v2.2） | GPIO0、GPIO46、GPIO45、GPIO3 | GPIO0=1 → SPI 启动；GPIO0=0 且 GPIO46=0 → 联合下载 | GPIO46 | GPIO45：0 = 3.3 V，1 = 1.8 V | GPIO3（无内部上下拉） |
| ESP32-C2（v2.3） | GPIO8、GPIO9 | GPIO9=1 → SPI 启动；GPIO9=0 且 GPIO8=1 → 联合下载 | GPIO8 | 无引脚选择（flash 为 SiP） | 无 |
| ESP32-C5（v1.5） | GPIO8、GPIO9、GPIO15、GPIO27、GPIO28 | GPIO9=1 → SPI 启动；GPIO8=1 且 GPIO9=0 → 联合下载；GPIO8=0 且 GPIO9=0 → 应避免 | GPIO8 | eFuse 选（默认 3.3 V） | GPIO15 |
| ESP32-C6（v1.6） | GPIO8、GPIO9、MTDI（GPIO4）、MTDO（GPIO15） | 同 C5 | GPIO8 | eFuse 选（默认 3.3 V） | GPIO15 |
| ESP32-C61（v1.1） | GPIO8、GPIO9、GPIO7（另有 MTDI / MTMS 两项未确认） | 同 C5 | GPIO8 | eFuse 选（默认 3.3 V） | GPIO7 |
| ESP32-H2（v1.3） | GPIO8、GPIO9、MTDI（GPIO4）、MTDO（GPIO15） | 同 C5 | GPIO8 | eFuse 选（默认 3.3 V） | GPIO15 |
| ESP32-P4（v0.7） | GPIO34、GPIO35、GPIO36、GPIO37、GPIO38 | GPIO35=1 → SPI 启动；GPIO35=0 且 GPIO36=1 → 联合下载；GPIO37 / GPIO38 任意 | GPIO36 | eFuse 选（VDDO_FLASH 默认 3.3 V） | GPIO34（无内部上下拉） |

通用要点：

- **保持时间**：经典 ESP32 是 1 ms，其余芯片都是 3 ms（复位释放后 strapping 脚才能当普通 IO 用）。
- **新芯片的 GPIO8 / GPIO9**：GPIO9 内部弱上拉（=1 正常启动），GPIO8 悬空、无内部上下拉。Hardware Design Guidelines 建议 GPIO9 加外部上拉、不要挂大电容，否则可能进下载模式（C6 / C2 的 schematic-checklist 原文）。
- **flash 电压**：C6 / H2 / C5 / C61 / C2 / P4 不再用引脚选 flash 电压，改由 eFuse 选（C6 / H2 / C5 / C61 是 `EFUSE_VDD_SPI_FORCE` 与 `EFUSE_VDD_SPI_TIEH`，P4 是 `EFUSE_0PXA_TIEH_SEL_0`）。经典 ESP32 的 MTDI 选 flash 电压那类坑，在这些芯片上不成立。
- **USB-Serial-JTAG 引脚**：C6 GPIO12 / GPIO13；C61 GPIO12 / GPIO13；C5 GPIO13 / GPIO14；H2 GPIO26 / GPIO27；P4 GPIO24 / GPIO25（P4 另有 USB 2.0 全速 OTG 的 GPIO26 / GPIO27 和高速 OTG 专用脚）；C2 无 USB。
- **GPIO 数（ESP-IDF 的 physical GPIO 口径）**：C6 31（带 SiP flash 的型号只剩 22 个可用）；H2 28（带 SiP flash 的型号只剩 GPIO0–5、8–14、22–27）；C5 29；C61 30；P4 55；C2 21（带 SiP flash 的型号只剩 14 个）。datasheet 封装表的 GPIO 计数口径更小，两个数不要混用。

## 4. 核实范围与未确认项

已核：

- 能力矩阵：两版源码树的 `soc_caps.h`，脚本逐项提取，无人工转写。
- 目标归属与 `--preview` 报错：两版 `constants.py` 与 `core_ext.py` 原文。
- Arduino 板级定义：`arduino-esp32` 3.3.12 的 `boards.txt`。
- RTC 属性守卫：v6.1.1 `components/esp_common/include/esp_attr.h`。

未确认（写代码前查对应 datasheet，不要凭本页下结论）：

1. **P4 的 GPIO37 / GPIO38**：datasheet 只写「Any value」，功能在 TRM 的 Chip Boot Control 章，未查到。
2. **C5 的 GPIO27 / GPIO28**：出现在 strapping 描述里，具体作用与默认值未逐项抄录。
3. **C6 / H2 / C5 / C61 的 SDIO slave 采样时钟相位表**：只确认该 strapping 存在（C6 / H2 是 MTDI = GPIO4），逐行的沿选择表未抄录。
4. **C61 是否真有 SDIO 采样相位 strapping**：C61 datasheet 的 boot 配置里只明确列了 JTAG 源选择。
5. **S2 的 USB D- / D+ GPIO 编号**：未查到。
6. **P4 的 Hardware Design Guidelines 里的 strapping 建议**：未抽取到。
7. **H21 / H4 / S31 的 strapping 与 GPIO 数**：未收录。

## 5. 生成代码时的规则

1. **先对版本再写代码**：目标不在所用 IDF 版本的 `SUPPORTED_TARGETS` 里就先告诉用户换版本，不要硬生成。C5 / C61 在 5.3.1 上是预览目标，必须走 6.x 轨，API 按 [idf-migration-v6.md](idf-migration-v6.md) 换。
2. **预览目标（H21 / H4）**：提示要加 `idf.py --preview`，并在交付说明里写明不适合量产。
3. **能力守卫用 `SOC_*` 宏**，不用目标名二分；light sleep 保变量、摄像头、BLE、USB 这几类配方先过 §2.1 的表再决定能不能给。
4. **复用基线文档时降级声明**：把「未在目标芯片上验证」写进交付说明，并点名哪些配方被裁掉了。
5. **选型一句话**（只依据 §2 矩阵）：要 Thread / Zigbee 加 Wi-Fi 6 → C5、C6 或 S31；要 802.15.4 或 BLE 的低功耗节点 → H2；要多媒体 / 大屏 / 摄像头且不需要板载无线 → P4（另配无线协处理器）；要 CAN FD → C5、P4 或 S31；要经典蓝牙 → 只剩 ESP32 与 S31。

## 6. 验证梯度

| 层级 | 覆盖范围 |
|---|---|
| 读源码核实 | 能力矩阵、目标归属、`--preview` 行为、Arduino 板级定义、RTC 属性守卫（出处见 §4） |
| 读 datasheet | §3 的 strapping 表（未确认项见 §4） |
| 编译 | 基线三芯片在 v5.3.1 上由 CI 编译；非基线芯片的编译覆盖见下 |
| 上板 | 只有基线三芯片；非基线芯片零实测 |

<!--CI_COVERAGE-->
