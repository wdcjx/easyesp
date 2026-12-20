# ESP-IDF 5.3 → 6.x 迁移对照（API 改名、删除、默认值变化）

> 何时读：用户要把 ESP-IDF 5.3 工程升到 5.4 / 5.5 / 6.0 / 6.1；用户说目标版本 ≥ 5.4；生成的代码要在 6.x 上编译；6.x 上出现「头文件找不到 / 未声明 / 行为与 5.3 不一样」。
> 状态：知识沉淀。依据 v6.1.1 源码树内的官方迁移指南（`docs/en/migration-guides` 下 5.4 / 5.5 / 6.0 / 6.1 共 32 份 rst）转写，关键条目已对 v6.1.1 头文件与 Kconfig 复核（标「已核源码」）。技能示例 `blink_uart_demo` 由 CI 的 idf-v6 job 在 `espressif/idf:v6.1.1` 容器里编译（ESP32 / S3 / C3 / C6，结果以仓库 Actions 为准）；本页其余修法代码**未逐条编译**。坑位 #424–464、#465。
> 基线：本技能生成代码的基线是 v5.3.1。6.0 指南标题是「5.5 → 6.0」，所以从 5.3 升级必须把 5.4、5.5、6.0、6.1 四份连着看，本页已合并。
> 速记：**编译期看「头文件 / 组件依赖」两栏，运行期看「默认值变了」一节**——前者报错就知道，后者不报错但行为变了，最容易漏。

## 1. 先定位：目标版本先问清

写任何迁移建议前先确认目标版本（`idf.py --version` 或用户告知）。四份指南的覆盖范围：

| 目标版本 | 必看 | 主要内容 |
|---|---|---|
| 5.4 | §2.3、§4.9、§10.3 | GCC 14、ROM 头路径、`CONFIG_LOG_COLORS`、WPA3-Enterprise 识别 |
| 5.5 | §4.8、§4.9、§3.4 | Touch / TWAI 新驱动、Log V2（可选）、ESP-NOW 发送回调签名 |
| 6.0 | 全部 | 大版本：删 legacy 驱动、Picolibc、PSA Crypto、组件外移、默认值收紧 |
| 6.1 | §4.4、§10.3、§2.5 | UART 唤醒新 API、LCD 回调、`idf.py flash` 快速重烧、Bluedroid Kconfig |

## 2. 构建系统、编译器、工具

### 2.1 编译与链接

| 5.3 写法 | 6.x 写法 | 版本 | 备注 |
|---|---|---|---|
| 链接脚本没安排的段被静默放置 | 孤儿段（orphan section）直接**报错** | 6.0 | 删掉无用代码，或用 linker fragment 显式安放；`CONFIG_COMPILER_ORPHAN_SECTIONS` 设 `warning`/`place` 可压掉，官方不推荐 |
| 靠链接顺序决定全局构造顺序（降序） | `.init_array` / `.ctors` 统一按 `__libc_init_array()` **升序** | 6.0 | 要固定顺序用 `__attribute__((constructor(PRIO)))`，数值小的先执行；靠「头插」建链表的改尾插 |
| 默认警告只是警告 | 默认编译器警告**视为错误**（`CONFIG_COMPILER_DISABLE_DEFAULT_ERRORS` 默认 n）。有例外：`unused-function` / `unused-variable` / `unused-but-set-variable` / `deprecated-declarations` / `extra` 这几类默认仍是告警（已核 v6.1.1 `tools/cmake/build.cmake:178-188`），所以带 deprecated 属性的旧 API 不中断编译 | 6.0 | 坑 #429 |
| GCC 13.2.0 | GCC 14.2.0（5.4）→ GCC 15.1.0（6.0） | 5.4 / 6.0 | 见 §2.2 |
| `assert(x++)` 靠副作用 | `CONFIG_COMPILER_ASSERT_NDEBUG_EVALUATE` 默认 n：定义了 `NDEBUG` 时 assert 表达式**不再求值** | 6.0 | 回归 C 标准；副作用移出 assert。坑 #434 |
| bootloader 用 `-O0` | 选项 `CONFIG_BOOTLOADER_COMPILER_OPTIMIZATION_NONE` 删除 | 6.0 | 调试用 `-Og`（`CONFIG_BOOTLOADER_COMPILER_OPTIMIZATION_DEBUG`） |
| Kconfig 里旧的条件/表达式写法 | esp-idf-kconfig v3 语法 | 6.0 | 细则见 esp-idf-kconfig 的迁移指南（外部链接，未转写） |

### 2.2 GCC 升级带来的新警告（警告即错误，所以要处理）

- **5.4（GCC 14）**：`-Wno-calloc-transposed-args`——`calloc(sizeof(int), n)` 参数写反；总开关 `CONFIG_COMPILER_DISABLE_GCC14_WARNINGS`。
- **6.0（GCC 15）**；总开关 `CONFIG_COMPILER_DISABLE_GCC15_WARNINGS`：
  - `-Wunterminated-string-initialization`：`char arr[3] = "foo";` → 给数组加 `NONSTRING_ATTR`。
  - `-Wheader-guard`：`#ifndef X` 与 `#define Y` 名字不一致。
  - 仅 C++：`-Wself-move`、`-Wtemplate-body`、`-Wdangling-reference`、`-Wdefaulted-function-deleted`。
- `#include <sys/dirent.h>` 不再带函数原型（`opendir` 报 implicit declaration）→ 改 `#include <dirent.h>`。

### 2.3 工具

| 项 | 5.3 | 6.x |
|---|---|---|
| Python | ≥ 3.9 | ≥ 3.10 |
| CMake | 更低 | ≥ 3.22.1（`./tools/idf_tools.py install cmake`） |
| `idf.py flash` | 每次全写 | 6.1 起构建目录有 `*_flashed.bin` 时只写变化区，写完校验、失败才全写；全写用 `idf.py flash -a`（`--all`）。**新片 / 擦过的片一律 `-a`**（坑 #445） |
| `idf.py efuse*` | 可不指定端口 | 必须 `--port` 或 `ESPPORT`，否则报错（eFuse 操作不可逆，坑 #446） |
| `idf.py size --legacy` | 可用 | 删除；`ESP_IDF_SIZE_LEGACY` 失效 |
| `idf.py size --format json` | 扁平字段 | 改 `--format json2`：`layout[]` 每区 `total/used/free` + `parts{}` |
| `idf.py gdbgui` / `--enable-gdbgui` | 可装 | 安装脚本不再支持；用 `idf.py gdb` |
| `tools/catch`（Catch2 头文件版） | 自带 | 删除；改组件库 Catch2 3.x（`espressif/catch2`） |
| 旧 unit-test-app | 自带 | 移到组件库：`idf.py create-project-from-example espressif/unit-test-app:unit-test-app` |

### 2.4 ROM 头文件（5.4）

- 芯片专属头从 `components/esp_rom/include/{target}/` 移到 `esp_rom/{target}/include/{target}/`。报 `fatal error: esp32s3/rom/efuse.h: No such file or directory` 时，去掉 include 里带芯片名的前缀路径。
- 各芯片的 `rom/miniz.h` 删除。
- `esp_bt.h` 里的 `esp_wifi_bt_power_domain_on/off` 移到 `esp_phy_init.h`（内部用途）。
- ROM `ets_sys.h` 的 `STATUS` 类型删除 → `ETS_STATUS`；GPIO ROM 函数加 `rom_` 前缀（见 §4.1）。
- `__VA_NARG__` 等宏改名加 `ESP_` 前缀（`ESP_VA_NARG`）。

## 3. 系统（libc、FreeRTOS、日志、睡眠、堆）

### 3.1 libc：默认从 Newlib 换成 Picolibc

- `CONFIG_LIBC` 默认 `LIBC_PICOLIBC`（clang 工具链下仍默认 Newlib）；要切回去选 `CONFIG_LIBC_NEWLIB`。
- `CONFIG_LIBC_PICOLIBC_NEWLIB_COMPATIBILITY` 默认开，保留线程局部的 `stdin/stdout/stderr` 与 `getreent()`。
- **破坏性变化**：不能再按任务重定向 `stdin/stdout/stderr`，三个流是全局的（POSIX 行为）。坑 #433。日志改走 `esp_log_set_vprintf()`（`esp_log_write.h:33`，仍在）而不是换流。
- `<sys/signal.h>` 删除 → `<signal.h>`。
- 官方给 ESP32-C3 的对比（`fprintf` 测试程序）：二进制 280,128 → 224,656 字节（−19.8%）；栈 1,748 → 802 字节（−54.1%）；堆 1,652 → 376 字节（−77.2%）；CPU 周期 +0.6%。即使 Newlib 开 nano format，Picolibc 仍小 6%（224,592 对 239,888 字节）。
- RISC-V 芯片：`CONFIG_LIBC_OPTIMIZED_MISALIGNED_ACCESS` 默认开，`memcpy/memcmp/memmove/strcpy/strncpy/strcmp/strncmp` 对非对齐指针改用按字访问，多占约 800–1000 字节 IRAM。C3 上 4096 字节缓冲：memcpy 32,873 → 4,200 周期，memcmp 57,436 → 14,722，memmove 49,336 → 9,237，strcpy 28,678 → 16,659，strcmp 36,867 → 11,146。

### 3.2 FreeRTOS

| 5.3 写法 | 6.x 写法 | 备注 |
|---|---|---|
| `vTaskDelayUntil(&last, pdMS_TO_TICKS(x))` | `xTaskDelayUntil(&last, …)` | **旧名没删**：6.1.1 `task.h:899–907` 仍保留兼容宏（转调 `xTaskDelayUntil`），旧代码可编译；改用新名是为了拿到「是否按周期延迟」的返回值。坑 #444 |
| `xTaskGetAffinity(h)` | `xTaskGetCoreID(h)` | 6.0 删除（已核 6.1.1：`task.h`、`idf_additions.h`、`portmacro.h` 都没有旧名） |
| `xTaskGetIdleTaskHandleForCPU(n)` / `xTaskGetCurrentTaskHandleForCPU(n)` | `…HandleForCore(n)` | 6.0 删除（已核 6.1.1 `esp_additions/include/freertos/idf_additions.h`：只有 `ForCore` 版本） |
| `xQueueGenericReceive(...)` | `xQueueReceive` / `xQueuePeek` / `xQueueSemaphoreTake` | 6.0 删除（已核 6.1.1 `queue.h`） |
| `pxTaskGetStackStart(h)` | `xTaskGetStackStart(h)` | 弃用（`idf_additions.h:635` 带 deprecated 属性；v6.1.1 默认只告警，见 §2.1） |
| `freertos/task_snapshot.h` | `freertos/freertos_debug.h` | 旧头还在，只剩 `#warning`「v7.0 删除」（已核 6.1.1）。任务快照 API 转公开；调度器运行时先 `vTaskSuspendAll()` 再调用 |

- **对照表要落到目标版本的头文件上**：官方迁移指南把 `vTaskDelayUntil` 列为改名项，6.1.1 其实还留着兼容宏。上表写「已核」的行是对照 v6.1.1 源码的结果，没写的按指南原文转写。
- `ulTaskNotifyTake` / `xTaskNotifyWait` 仍是宏，参数表不变（已核源码 `task.h:2275`、`:2529`），源码级兼容。
- **默认值变了**：FreeRTOS 函数默认放 flash（5.3 默认 IRAM），省 IRAM 但略慢。`CONFIG_FREERTOS_PLACE_FUNCTIONS_INTO_FLASH` 删除，恢复旧行为开 `CONFIG_FREERTOS_IN_IRAM`（先跑性能测试）。坑 #431。ring buffer 同理：`CONFIG_RINGBUF_PLACE_FUNCTIONS_INTO_FLASH` 删除 → `CONFIG_RINGBUF_IN_IRAM`。
- `vTaskGetSnapshot` 仍留 IRAM（除非开 `CONFIG_FREERTOS_PLACE_ISR_FUNCTIONS_INTO_FLASH`）。
- `esp_event.h` 与**所有驱动公开头文件**不再连带 FreeRTOS 头：用到队列/信号量/任务 API 的文件自己 `#include "freertos/queue.h"`、`"freertos/semphr.h"`。

### 3.3 日志

| 5.3 写法 | 6.x 写法 | 版本 |
|---|---|---|
| `esp_log_buffer_hex()` / `esp_log_buffer_char()` | `ESP_LOG_BUFFER_HEX()` / `ESP_LOG_BUFFER_CHAR()` 宏 | 5.4 弃用 → 6.0 删除 |
| `esp_log_internal.h` | `esp_log_buffer.h` | 6.0 |
| 默认彩色日志 | `CONFIG_LOG_COLORS` 默认 n；颜色由 IDF Monitor 在主机侧加（`idf.py monitor --disable-auto-color` 关闭） | 5.4 |
| Log V1 | Log V2 可选（`CONFIG_LOG_VERSION`），**默认仍是 V1**（已核源码 `log/Kconfig`） | 5.5 |

Log V2：`esp_log_write` / `esp_log_writev` → `esp_log` / `esp_log_va`；可改用 `ESP_LOG_LEVEL_LOCAL`。V2 的栈和 IRAM 略增、二进制更小；V2 专属特性（动态格式化、执行上下文检测）与 V1 不兼容。

### 3.4 睡眠与唤醒

| 5.3 写法 | 6.x 写法 | 备注 |
|---|---|---|
| `esp_sleep_get_wakeup_cause()` 返回单个枚举 | `uint32_t esp_sleep_get_wakeup_causes()` 位图：`if (causes & BIT(ESP_SLEEP_WAKEUP_TIMER))` | 6.0：旧函数只返回一个源，多源同时触发会漏；已标 deprecated（已核源码 `esp_sleep.h:777–785`）。坑 #427 |
| `esp_deep_sleep_enable_gpio_wakeup(mask, ESP_GPIO_WAKEUP_GPIO_LOW)` | `esp_sleep_enable_gpio_wakeup_on_hp_periph_powerdown(mask, mode)` | 6.0 删除旧名（已核源码 `esp_sleep.h:504`） |
| `gpio_deep_sleep_wakeup_enable/disable()` | `gpio_wakeup_enable_on_hp_periph_powerdown_sleep()` / `gpio_wakeup_disable_on_hp_periph_powerdown_sleep()` | 6.0 |
| `esp_deepsleep_gpio_wake_up_mode_t` | `esp_sleep_gpio_wake_up_mode_t` | 6.0 |
| `GPIO_IS_DEEP_SLEEP_WAKEUP_VALID_GPIO()` | `GPIO_IS_HP_PERIPH_PD_WAKEUP_VALID_IO()` | 6.0 |
| `esp_sleep_enable_ext1_wakeup(mask, mode)` | `esp_sleep_enable_ext1_wakeup_io(mask, mode)`；`esp_sleep_disable_ext1_wakeup_io(mask)` | 旧函数在 v6.1.1 头文件里**没有** deprecated 属性（`esp_hw_support/include/esp_sleep.h:355`，L333 注释写明将弃用），引用它不报警；带 deprecated 属性的是更早的 `esp_sleep_enable_ext1_wakeup_with_level_mask`（`esp_sleep.h:465-466`）。`_io` 版本在 5.x 的引入版本未核对 |
| `ESP_EXT1_WAKEUP_ALL_LOW` | ESP32 之外改 `ESP_EXT1_WAKEUP_ANY_LOW` | 非 ESP32 分支里 `ALL_LOW` 只是 `ANY_LOW` 的别名并带 deprecated 属性（已核 `esp_sleep.h:38-39`）；经典 ESP32 分支里它是正式枚举值、没有替代项，validator R16 因此不报它 |
| `uart_set_wakeup_threshold(num, 3)` | `uart_wakeup_setup(num, &cfg)`，头文件 `driver/uart_wakeup.h` | 6.1 弃用旧 API，见 §4.4 |

新的 GPIO 唤醒 API 同时覆盖深睡与「关外设电源的轻睡」（`PM_POWER_DOWN_PERIPHERAL_IN_LIGHT_SLEEP`）。

### 3.5 其余系统项

| 项 | 5.3 → 6.x | 版本 |
|---|---|---|
| Core dump | 二进制格式删除（`CONFIG_ESP_COREDUMP_DATA_FORMAT_BIN`），ELF 为默认；CRC32 校验删除（`ESP_COREDUMP_CHECKSUM_CRC32`），SHA256 为默认；读空白（已擦除）分区的返回值从 `ESP_ERR_INVALID_SIZE` 改为 `ESP_ERR_NOT_FOUND`（指南写作 `esp_core_dump_partition_and_size_get()`；这个名字两版公开头文件里都没有，属 espcoredump 内部实现） | 6.0 |
| OTA | 部分下载（partial download）默认关，要用开 `CONFIG_ESP_HTTPS_OTA_ENABLE_PARTIAL_DOWNLOAD`（已核 Kconfig）；`esp_ota_get_app_description` → `esp_app_get_description`，`esp_ota_get_app_elf_sha256` → `esp_app_get_elf_sha256`（头文件 `esp_app_desc.h`，组件 `esp_app_format`） | 6.0 |
| App trace | 组件改 `esp_trace`（`app_trace` 成为其子组件）；菜单搬到 Component config → ESP Trace Configuration，先选 `ESP-IDF apptrace` 传输再配目的地；所有 apptrace API 去掉 destination 参数；`ESP_APPTRACE_DEST_TRAX` → `ESP_APPTRACE_DEST_JTAG`；UART 目的地 `CONFIG_APPTRACE_DEST_UART0/1` → `CONFIG_APPTRACE_DEST_UART` + `CONFIG_APPTRACE_DEST_UART_NUM`；`CONFIG_APPTRACE_PENDING_DATA_SIZE_MAX` 删除。独立模式 sdkconfig：`CONFIG_ESP_TRACE_ENABLE=y`、`CONFIG_ESP_TRACE_LIB_NONE=y`、`CONFIG_ESP_TRACE_TRANSPORT_APPTRACE=y` | 6.0 |
| SystemView / gcov | 外移为托管组件 `espressif/esp_sysview: ^1`、`espressif/esp_gcov: ^1`；`CONFIG_APPTRACE_GCOV_ENABLE` → `CONFIG_ESP_GCOV_ENABLE`；头文件改 `esp_gcov.h` | 6.0 |
| USB 控制台 | `esp_vfs_cdcacm.h` 移到组件 `esp_usb_cdc_rom_console`（已核 v6.1.1：`components/esp_usb_cdc_rom_console/include/`），要显式加 `REQUIRES`；指南同一句把组件名写成了 `esp_usb_cdc_romconsole`（少一个下划线），以源码树为准 | 6.0 |
| ULP | LP-Core 在深睡中遇到异常会唤醒主 CPU（默认开，`CONFIG_ULP_TRAP_WAKEUP`） | 6.0 |
| `MALLOC_CAP_EXEC` | 开了 `CONFIG_ESP_SYSTEM_MEMPROT` 时该宏**不定义**，引用即编译错误 | 6.0 |
| `EXT_RAM_ATTR` | 删除 → `EXT_RAM_BSS_ATTR`（把 `.bss` 放 PSRAM） | 6.0 |
| `RTC_DATA_ATTR` 等 | 没有 RTC 内存的芯片上删除。已核源码 `esp_attr.h:95–138`：没有 `SOC_RTC_FAST/SLOW_MEM_SUPPORTED` 的芯片这些宏变成 `ESP_STATIC_ASSERT(0, "… is not supported on this chip. Use DRAM_ATTR instead.")`；v6.1.1 里指 esp32c2、esp32c61、esp32h4 | 6.0 |
| 时间 | `{target}/rtc.h` 删除（5.5 弃用）→ `esp_rtc_time.h`；`RTC_CLK_SRC_INT_RC32K` 删除（极端温度下不稳） | 5.5 / 6.0 |
| hw-support 头 | `soc_memory_types.h` → `esp_memory_utils.h`；`intr_types.h` → `esp_intr_types.h`；`esp_private/interrupt_deprecated.h` 删除；`esp_fault.h` 移到 `esp_common`（报错就加 REQUIRES） | 6.0 |
| Xtensa 特殊寄存器 | `specreg.h` 弃用 → `xt_specreg.h`，寄存器名加 `XT_REG_` 前缀 | 6.0 |
| HTTP 服务请求头 | `CONFIG_HTTPD_MAX_REQ_HDR_LEN` 改为「上限」，实际按收到的头大小分配 | 5.5 |
| `pre_encrypted_ota` 例程 | 移到 idf-extra-components（`esp_encrypted_img`） | 5.5 |

## 4. 外设

### 4.0 三条通则（6.0）

1. **legacy `driver` 组件不再连带 18 个新驱动组件**（`esp_driver_gpio`、`ledc`、`spi`、`uart`、`i2s`、`rmt`、`pcnt`、`mcpwm`、`gptimer`、`dac`、`sdm`、`sdspi`、`sdmmc`、`sdio`、`tsens`、`twai`、`parlio`、`ana_cmpr`、`usb_serial_jtag`）。`REQUIRES driver` 的工程要逐个改成 `esp_driver_gpio` 这样的新组件名。坑 #425
2. 所有驱动的 `io_loop_back` 配置删除：不同驱动用同一个 GPIO 号即可回环。
3. 外设时钟门控与 RTC 子系统控制改私有：`driver/periph_ctrl.h`、`driver/rtc_cntl.h` 删除（分别由 `esp_private/periph_ctrl.h`、`esp_private/rtc_ctrl.h` 取代）。

### 4.1 彻底删除的 legacy 驱动（坑 #424）

| 旧头文件（5.3 仍可用，已弃用） | 6.x 用 | 新组件 |
|---|---|---|
| `driver/adc.h` | `esp_adc/adc_oneshot.h`、`esp_adc/adc_continuous.h`、`esp_adc/adc_cali.h`、`esp_adc/adc_cali_scheme.h` | `esp_adc` |
| `driver/mcpwm.h` | `driver/mcpwm_prelude.h` | `esp_driver_mcpwm` |
| `driver/timer.h` | `driver/gptimer.h` | `esp_driver_gptimer` |
| `driver/i2s.h` | `driver/i2s_std.h`、`driver/i2s_pdm.h`、`driver/i2s_tdm.h`（`i2s_set_adc_mode`、`i2s_adc_enable`、`i2s_adc_disable` 一并删除） | `esp_driver_i2s` |
| `driver/pcnt.h` | `driver/pulse_cnt.h` | `esp_driver_pcnt` |
| `driver/rmt.h` | `driver/rmt_tx.h`、`driver/rmt_rx.h`、`driver/rmt_encoder.h` | `esp_driver_rmt` |
| `driver/dac.h` | `driver/dac_oneshot.h`、`driver/dac_continuous.h`、`driver/dac_cosine.h` | `esp_driver_dac` |
| `driver/temp_sensor.h` | `driver/temperature_sensor.h` | `esp_driver_tsens` |
| `driver/sigmadelta.h` | `driver/sdm.h`（`sdm_channel_set_duty` → `sdm_channel_set_pulse_density`） | `esp_driver_sdm` |

别把旧头文件拷进工程绕过——这些驱动依赖的 HAL 层也已删除。

### 4.2 新驱动内部的破坏性变化

- **GPIO**：`gpio_iomux_in/out` → 私有 `gpio_iomux_input/output`（`esp_private/gpio.h`）；ROM 版加 `rom_` 前缀（`rom_gpio_iomux_in`）；`MAX_PAD_GPIO_NUM`、`MAX_GPIO_NUM`、`DIG_IO_HOLD_BIT_SHIFT` 删除；`gpio_uninstall_isr_service()` 返回 `esp_err_t`。
- **LEDC**：`ledc_timer_set` 删除 → `ledc_timer_config` / `ledc_set_freq`；`LEDC_APB_CLK_HZ`、`LEDC_REF_CLK_HZ` 删除；`LEDC_SLOW_CLK_RTC8M` / `LEDC_USE_RTC8M_CLK` → `LEDC_SLOW_CLK_RC_FAST` / `LEDC_USE_RC_FAST_CLK`；`ledc_isr_register` 与 `ledc_channel_config_t::intr_type` 弃用（渐变结束中断用 `ledc_cb_register` 回调）。
- **UART**：`UART_FIFO_LEN` → `UART_HW_FIFO_LEN`；`soc/uart_channel.h` 删除 → `soc/uart_pins.h`（`UART_NUM_0_TXD_DIRECT_GPIO_NUM` ≡ `U0TXD_GPIO_NUM`）。
- **I2C master**（新驱动本身的变化）：总线 NACK 时 `i2c_master_transmit`、`i2c_master_multi_buffer_transmit`、`i2c_master_transmit_receive`、`i2c_master_execute_defined_operations` 返回 `ESP_ERR_INVALID_RESPONSE`，不再返回 `ESP_ERR_INVALID_STATE`（已核源码 `i2c_master.h:170–277`）。坑 #426
- **PCNT**：不再自动配置输入脚的上下拉，悬空输入要自己 `gpio_set_pull_mode()` 或外接上拉（坑 #447）。
- **RMT / MCPWM**：`io_od_mode` 成员删除，开漏改调 `gpio_od_enable()`。MCPWM 另有：`mcpwm_generator_config_t`、`mcpwm_gpio_fault_config_t`、`mcpwm_gpio_sync_src_config_t`、`mcpwm_capture_channel_config_t` 的 `pull_up` / `pull_down` 删除 → `gpio_set_pull_mode()`；变参版 `mcpwm_generator_set_actions_on_compare_event(…)` 删除 → 每个动作调一次 `mcpwm_generator_set_action_on_compare_event(…)`；组时钟默认分频改为 1（分辨率更高；显式给了 `resolution_hz` 的工程输出频率不变，此点未实测）。
- **I2S**：`i2s_port_t` 类型删除 → `int`（`I2S_NUM_0/1/2`、`I2S_NUM_AUTO` 仍是宏）。
- **DMA**：拆成独立组件 `esp_driver_dma`（`esp_async_memcpy.h`、`esp_dma_utils.h` 要加依赖）；`gdma_new_channel` → `gdma_new_ahb_channel` / `gdma_new_axi_channel`；`sram_trans_align` / `psram_trans_align` 删除 → `dma_burst_size`；`esp_dma_capable_malloc/calloc` 删除 → `heap_caps_malloc(…, MALLOC_CAP_DMA | MALLOC_CAP_CACHE_ALIGNED)`；`GDMA_ISR_IRAM_SAFE` 删除。
- **SDMMC**：`sdmmc_host_t::get_dma_info` 删除。
- **LCD**：GPIO 号由 `int` 改 `gpio_num_t`（`5` → `GPIO_NUM_5`）；i80 / RGB 总线配置的 `sram_trans_align`、`psram_trans_align` → `dma_burst_size`；`color_space` + `rgb_endian` → `rgb_ele_order`；`esp_lcd_panel_disp_off` → `esp_lcd_panel_disp_on_off`；RGB 回调 `on_bounce_frame_finish` → `on_frame_buf_complete`；I2C 接口 LCD 只支持新 I2C master；DPI 的 `pixel_format`、`use_dma2d` 删除（用 `in_color_format`、`esp_lcd_dpi_panel_enable_dma2d()`）；NT35510 外移为 `espressif/esp_lcd_nt35510`。6.1：DPI 的 `on_refresh_done` 弃用 → `on_frame_buf_complete`，VSYNC 时序事件走 `on_vsync`。
- **颜色类型**：`color_space_t`、`color_space_pixel_format_t` 删除 → `esp_color_fourcc_t`（已核 v6.1.1 `hal/color_types.h`：RGB565 对应 `ESP_COLOR_FOURCC_RGB16`，RGB888 对应 `ESP_COLOR_FOURCC_RGB24`，宏名里没有 RGB565）。
- **PSRAM / Flash**：`esp_spiram.h` 删除 → `esp_psram.h`；`esp_spi_flash.h` 删除 → `spi_flash_mmap.h`；`esp_flash_speed_t` 删除（主 flash 频率只由 `CONFIG_ESPTOOLPY_FLASHFREQ` 决定）；`spi_flash_dump_counters()` / `spi_flash_get_counters()` / `spi_flash_reset_counters()` → `esp_flash_dump_counters()` / `esp_flash_get_counters()` / `esp_flash_reset_counters()`；`CONFIG_SPI_FLASH_ROM_DRIVER_PATCH` 删除；`esp_flash_t` 定义移到 `esp_flash_chips/esp_flash_types.h`，应用别再直接读 `chip->size`（用 `esp_flash_get_size()`）。5.4：XMC-C 系列 flash 的 suspend 支持删除（`CONFIG_SPI_FLASH_FORCE_ENABLE_XMC_C_SUSPEND` 强制开）。

### 4.3 SPI

`CONFIG_SPI_MASTER_IN_IRAM` 现在依赖 `CONFIG_FREERTOS_IN_IRAM` 且默认 n（已核 Kconfig）——5.3 的 sdkconfig 里这一行在 6.x 不生效，要先开 `CONFIG_FREERTOS_IN_IRAM`。坑 #432。ESP32 / ESP32-S2 上弃用的 HSPI / VSPI IOMUX 引脚宏删除。

### 4.4 UART 唤醒（6.1）

`uart_set_wakeup_threshold()` / `uart_get_wakeup_threshold()` 弃用，只支持「RXD 边沿门限」一种模式。

```c
#include "driver/uart_wakeup.h"
uart_wakeup_cfg_t wakeup_cfg = {
    .wakeup_mode = UART_WK_MODE_ACTIVE_THRESH,   // 对应旧 API
    .rx_edge_threshold = 3,                      // 对应旧的 wakeup_threshold
};
ESP_ERROR_CHECK(uart_wakeup_setup(UART_NUM_0, &wakeup_cfg));
ESP_ERROR_CHECK(esp_sleep_enable_uart_wakeup(UART_NUM_0));
```

四种模式：`UART_WK_MODE_ACTIVE_THRESH`（0）、`UART_WK_MODE_FIFO_THRESH`（1）、`UART_WK_MODE_START_BIT`（2）、`UART_WK_MODE_CHAR_SEQ`（3），是否可用看芯片的 `SOC_UART_WAKEUP_SUPPORT_XXX_MODE`。新 API 没有 getter，配置值自己存。

### 4.5 I2C：legacy 驱动进入 EOL

- `driver/i2c.h`（`i2c_param_config` / `i2c_driver_install` 那一套）在 6.0 标 **End-of-Life，计划 7.0 删除**；不再有及时修复与安全补丁。仍要用，就在 menuconfig 开 `CONFIG_I2C_SUPPRESS_DEPRECATE_WARN`（已核 `driver/Kconfig:7`）压掉编译警告。
- 5.4 重写的旧 I2C slave 驱动在 6.0 删除：`i2c_slave_receive` 删除（改回调收数），`i2c_slave_transmit` → `i2c_slave_write`，`i2c_slave_write_ram` / `i2c_slave_read_ram` 删除。

### 4.6 TWAI（5.5 新驱动）

新驱动在 `esp_driver_twai`，头文件 `esp_twai.h`、`esp_twai_onchip.h`：事件驱动、可注册多个回调、运行时改波特率与滤波、支持 TWAI FD（`CONFIG_SOC_TWAI_FD_SUPPORTED`，v6.1.1 只有 C5 / H4 / S31 置 1）、可同时用多个控制器。

| 旧（`driver/twai.h`） | 新驱动对应 |
|---|---|
| `twai_read_alerts` | 无——用 `on_state_change` / `on_error` 回调 |
| `twai_receive` | `twai_node_receive_from_isr`，且只能在 `on_rx_done` 回调里调 |
| `twai_clear_transmit_queue` | 暂不支持 |
| `twai_clear_receive_queue` | 无——事件驱动收包，目前不提供阻塞收包 API |

legacy `driver/twai.h` **没有删，只是弃用**（已核 v6.1.1 源码）。`twai_driver_install()` / `twai_start()` / `twai_transmit()` / `twai_receive()` 等旧 API 全部还在，整份头文件包在 `#if !CONFIG_TWAI_SUPPRESS_DEPRECATE_WARN` + `#warning "The legacy TWAI driver is deprecated, please use esp_twai.h"` 里（`driver/twai/include/driver/twai.h:16-18`）。用之前知道三件事：

- **新旧驱动不能混用**：混用启动时告警，甚至崩溃重启；冲突检查可用 `CONFIG_TWAI_SKIP_LEGACY_CONFLICT_CHECK` 关掉。
- **legacy 驱动不加新特性**（如 TWAI FD）。`twai.c` 只在 `CONFIG_SOC_TWAI_SUPPORTED AND NOT CONFIG_SOC_TWAI_FD_SUPPORTED` 时编译（`driver/CMakeLists.txt`），所以 **C5 / H4 / S31 上引用旧 API 会链接失败**，这三块必须迁到 `esp_twai.h`。
- **5.3 的 TWAI 代码可以先不动**：头文件里的弃用警告默认不中断编译（§2.1），想清掉就开 `CONFIG_TWAI_SUPPRESS_DEPRECATE_WARN`。检查器 R16 对旧 API 报 WARNING 而不是 VIOLATION。坑 #465。

### 4.7 触摸

- 5.5：新驱动 `esp_driver_touch_sens`，头文件 `driver/touch_sens.h`（各硬件版本统一一套 API，FSM 保证时序，线程安全，ESP32 加软件滤波）。legacy `driver/touch_sensor.h` 仍可用但默认告警（`CONFIG_TOUCH_SUPPRESS_DEPRECATE_WARN`）。
- 6.0：`touch_element` 组件外移（`idf.py add-dependency "espressif/touch_element"`）；v3 触摸的 `touch_sensor_sample_config_t::bypass_shield_output` 删除；ULP 触摸驱动不再依赖 legacy 驱动，通道号用 `int` 而非 `touch_pad_t`。

### 4.8 USB

`usb` 组件外移：`idf.py add-dependency "espressif/usb"`。（USB-OTG / TinyUSB 的接口变化不在迁移指南里，见 [usb-otg-tinyusb.md](usb-otg-tinyusb.md)。）

### 4.9 外设相关其余项

- 组件级外移（含 `touch_element`、`usb`）汇总见 §11。
- `esp_vfs_console` 组件改名 `esp_stdio`，是公共组件，原来声明过的依赖可删。

## 5. 存储

### 5.1 VFS

| 5.3 写法 | 6.x 写法 | 备注 |
|---|---|---|
| `esp_vfs_register(base_path, &vfs, ctx)`（`esp_vfs_t`） | 仍可编译，指南称弃用、下个大版本删除 → 改 `esp_vfs_register_fs(base_path, &ops, flags, ctx)`，类型 `esp_vfs_fs_ops_t` | 已核源码 `esp_vfs_ops.h:339/370`；带 id 的用 `esp_vfs_register_fs_with_id(&ops, flags, ctx, &id)`，`esp_vfs_register_with_id` 已标 deprecated |
| 回调不带 `void *ctx`（如 `read(int fd, …)`） | 带 `ctx` 的 `_p` 版本（`read_p(void *ctx, int fd, …)`），注册时加 `ESP_VFS_FLAG_CONTEXT_PTR`，不需要上下文就传 `NULL` | 无 `_p` 的成员全部带 deprecated 属性（`Context pointer-less API is deprecated`），叠加「警告即错误」就编不过。坑 #429；可临时开 `CONFIG_VFS_SUPPRESS_CTX_DEPRECATION` |
| `tcsetattr` / `tcgetattr` | 同名，但 termios 默认关 | 6.0 `CONFIG_VFS_SUPPORT_TERMIOS` 默认 n（已核 Kconfig），否则链接报 undefined reference。坑 #430 |
| `esp_vfs_dev_uart_*` | `uart_vfs_dev_*` | 6.0 删除 |
| `esp_vfs_dev_usb_serial_jtag_*` | `usb_serial_jtag_vfs_*` | 6.0 删除 |
| `esp_vfs_register_fd_range` | 私有，签名已改（`esp_private/socket.h`） | 6.0 |

### 5.2 FATFS

- `esp_vfs_fat_sdmmc_unmount` 删除 → `esp_vfs_fat_sdcard_unmount`；`esp_vfs_fat_register` 原型改成与 `esp_vfs_fat_register_cfg` 一致（后者弃用）。
- **默认值变了**：`CONFIG_FATFS_USE_DYN_BUFFERS` 默认 y（多卷挂载时省静态内存）；长文件名默认用堆缓冲（`CONFIG_FATFS_LFN_HEAP`），超 8.3 的文件名开箱可用（均已核 Kconfig）。

## 6. 配网

- `wifi_provisioning` 组件从 IDF 删除，改名 `network_provisioning`（新增 Thread 配网）。`idf.py add-dependency "espressif/network_provisioning"`（指南给的版本 `^1.1.0`）。坑 #443
- API 普遍由 `wifi_prov_xx` 改 `network_prov_xx`，指南列出的例外：

| 旧 | 新 |
|---|---|
| `wifi_prov_mgr_is_provisioned` | `network_prov_mgr_is_wifi_provisioned` |
| `wifi_prov_mgr_configure_sta` | `network_prov_mgr_configure_wifi_sta` |
| `wifi_prov_mgr_reset_provisioning` | `network_prov_mgr_reset_wifi_provisioning` |
| `wifi_prov_mgr_reset_sm_state_on_failure` | `network_prov_mgr_reset_wifi_sm_state_on_failure` |
| `wifi_prov_mgr_reset_sm_state_for_reprovision` | `network_prov_mgr_reset_wifi_sm_state_for_reprovision` |

- 在 5.x 工程里想用新组件：加 `idf_component.yml` 即可拉取，并在项目 `CMakeLists.txt` 写 `set(EXCLUDE_COMPONENTS wifi_provisioning)` 排除旧组件。
- Protocomm 安全版本 0 / 1 默认关（`CONFIG_ESP_PROTOCOMM_SUPPORT_SECURITY_VERSION_0`、`…_1` 默认 n），用到要显式开。

## 7. 安全

### 7.1 Mbed TLS 4.0：PSA Crypto 成为主接口（坑 #437、#438）

- 大部分 legacy `mbedtls_*` 加密 API（`mbedtls_sha256_*`、`mbedtls_md_*` 等）删除，改 PSA Crypto API。
- 任何加密操作前必须 `psa_crypto_init()`（包括间接操作：解析密钥 / 证书、发起 TLS 握手）。IDF 在正常启动流程里已初始化；**早于正常启动流程运行的代码**（如二级 bootloader、深度定制的启动代码）要自己调。
- 需要 `f_rng` / `p_rng` 回调的 API 改用 PSA RNG（X.509 写入、SSL cookie、SSL ticket）。
- **TLS 1.2 / DTLS 1.2 互通性**：删除有限域 DHE 密钥交换、无前向保密的 RSA 密钥交换、静态 ECDH；对端只支持这些套件时握手失败（服务端换 ECDHE 套件）。
- 证书与 TLS 不再支持小于 250 位的椭圆曲线（secp192r1 / secp224r1）。
- 体积增加 3%–6%：`esp_http_client` 609,041 → 646,293 字节（+5.76%），`https_server` 871,021 → 898,717（+3.08%），`http_server/simple` 785,825 → 826,909（+4.97%）。
- **默认值变了**：`MBEDTLS_ARIA_C` 默认关；secp192r1 默认关（TLS / 证书之外仍要用，定义 `PSA_WANT_ECC_SECP_R1_192=1`，下个小版本可能关）；`MBEDTLS_THREADING_C`、`MBEDTLS_THREADING_PTHREAD` 默认开，`MBEDTLS_THREADING_ALT` 默认关。
- PSA 持久存储（ITS）落在 NVS 上：用 PSA 持久密钥前确保 NVS 已初始化。
- 头文件删除：`esp32/aes.h`、`esp32/sha.h`、`esp32s2/aes.h`、`esp32s2/sha.h`、`esp32s2/gcm.h`、`sha/sha_dma.h`、`sha/sha_block.h` → `aes/esp_aes.h`、`sha/sha_core.h`、`aes/esp_aes_gcm.h`。

### 7.2 硬件加密外设改走 PSA 驱动

| 外设 | 5.3 写法 | 6.x 写法 |
|---|---|---|
| DS | `esp_ds_context_t` + `esp_ds_sign()` / `esp_ds_encrypt_params()`；`esp_ecdsa_pk_conf_t` | TLS：开 `CONFIG_ESP_TLS_USE_DS_PERIPHERAL`，`esp_tls_cfg_t.ds_data` 照旧传。直接调用：开 `CONFIG_MBEDTLS_HARDWARE_RSA_DS_PERIPHERAL`，填 `esp_rsa_ds_opaque_key_t` 后 `psa_import_key()`（lifetime `PSA_KEY_LIFETIME_ESP_RSA_DS_VOLATILE`），再 `psa_sign_hash()` / `psa_asymmetric_decrypt()`。`esp_ds.h` 同在 `esp_security/include/`，`esp_ds_sign()` 6.1.1 仍保留 |
| ECDSA | `esp_ecdsa_load_pubkey()`、`esp_ecdsa_privkey_load_mpi()`、`esp_ecdsa_privkey_load_pk_context()`、`esp_ecdsa_set_pk_context()` | 全部删除（已核 6.1.1：`ecdsa_alt.h` 连同所在目录都没了，5.3.1 的声明在 `components/mbedtls/port/include/ecdsa/ecdsa_alt.h`；指南同句还列了两个 TEE 版函数，5.3.1 里本来就没有）；填 `esp_ecdsa_opaque_key_t` 后 `psa_import_key()` |
| HMAC | `esp_hmac_calculate()` | 新代码：填 `esp_hmac_opaque_key_t`，`psa_import_key()`（lifetime `PSA_KEY_LIFETIME_ESP_HMAC`），`psa_mac_compute()`。旧函数**没删也没标弃用**（已核 6.1.1 `esp_security/include/esp_hmac.h:43`），旧代码可编译。坑 #438 |

### 7.3 其余安全项

| 项 | 6.x | 版本 |
|---|---|---|
| `esp_aes_encrypt` / `esp_aes_decrypt` | 删除 → `esp_internal_aes_encrypt/decrypt`（新函数返回错误码） | 6.0 |
| `esp_crypto_shared_gdma_start` | → `esp_crypto_shared_gdma_start_axi_ahb` | 6.0 |
| SHA 子函数 `esp_sha_block` / `esp_sha_dma` | 调用前必须先 `esp_sha_set_mode(SHA2_256)`（原来内部自动设） | 5.5 |
| `esp_flash_encryption_enabled()` | 弃用 → `esp_efuse_is_flash_encryption_enabled()`（组件由 `bootloader_support` 改 `efuse`） | 6.0 |
| `esp_secure_boot_verify_signature_block` | 删除 → `esp_secure_boot_verify_ecdsa_signature_block` | 6.0 |
| Secure Boot ECDSA | 用 NISTP256 / NISTP384；NISTP192 弃用（`CONFIG_SECURE_BOOT_ECDSA_KEY_LEN_192_BITS` 显式开），Mbed TLS 4.1 起删除 | 6.0 |
| NVS 加密密钥保护方案 | 有 HMAC 外设且开了 flash 加密的芯片，默认改 **HMAC 方案**（已核 `nvs_sec_provider/Kconfig`）。要沿用 flash 加密方案（`nvs_keys` 分区）显式设 `CONFIG_NVS_SEC_KEY_PROTECT_USING_FLASH_ENC=y`；HMAC 方案的 eFuse 键槽 `NVS_SEC_HMAC_EFUSE_KEY_ID` 默认 −1（范围 −1..5）。坑 #436 | 6.0 |
| BluFi | 协议子版本 `BTC_BluFi_SUB_VER` 0x03 → 0x04，安全协商改 PSA Crypto；**旧手机 App 可能无法与新固件互通**，固件与 App 要一起升级 | 6.0 |

## 8. 网络

### 8.1 以太网（坑 #439）

- **PHY 与 SPI 网卡驱动全部外移**到 esp-eth-drivers 仓库 / 组件库，IDF 内不再有：`esp_eth_phy_new_ip101`、`_lan87xx`、`_rtl8201`、`_dp83848`、`_ksz80xx`、`esp_eth_mac_new_dm9051`、`esp_eth_phy_new_dm9051`、`esp_eth_mac_new_ksz8851snl`、`esp_eth_phy_new_ksz8851snl`、`esp_eth_mac_new_w5500`、`esp_eth_phy_new_w5500`（已核源码：v6.1.1 的 `components/` 下这些声明零命中）。迁移：`idf.py add-dependency` 加对应组件（组件名是芯片短名，**不是** `esp_eth_w5500`：W5500 是 `espressif/w5500`，v2.0.1，要求 IDF ≥ 6.0 并依赖 `espressif/wiznet_common`，已核组件库），头文件与函数名不变；或直接用 `espressif/ethernet_init` 组件按 menuconfig 初始化。
- **RMII 时钟 Kconfig 删除**：`CONFIG_ETH_PHY_INTERFACE_RMII`、`CONFIG_ETH_RMII_CLK_INPUT`、`CONFIG_ETH_RMII_CLK_OUTPUT`、`CONFIG_ETH_RMII_CLK_IN_GPIO`、`CONFIG_ETH_RMII_CLK_OUTPUT_GPIO0`、`CONFIG_ETH_RMII_CLK_OUT_GPIO`。改在代码里配：

```c
eth_esp32_emac_config_t emac_config = ETH_ESP32_EMAC_DEFAULT_CONFIG();
emac_config.clock_config.rmii.clock_mode = EMAC_CLK_OUT;   // 或 EMAC_CLK_EXT_IN
emac_config.clock_config.rmii.clock_gpio = 0;              // ESP32 用 GPIO0
```

`emac_rmii_clock_mode_t`、`EMAC_CLK_OUT`、`EMAC_CLK_EXT_IN`、`eth_esp32_emac_config_t::clock_config` 本身未变（已核源码 `esp_eth_mac_esp.h:32–144`），默认宏里是 `EMAC_CLK_EXT_IN`。
- 自写 PHY 驱动：`esp_eth_phy_802_3_reset_hw(phy)` 只剩一个参数（复位时长改为初始化时配置）。
- PTP 的 ioctl 命令删除（`ETH_MAC_ESP_CMD_PTP_ENABLE`、`S_PTP_TIME`、`G_PTP_TIME`、`ADJ_PTP_FREQ`、`ADJ_PTP_TIME`、`S_TARGET_TIME`、`S_TARGET_CB`），改用新 PTP API。

### 8.2 ESP-NETIF / lwIP

| 5.3 写法 | 6.x 写法 | 备注 |
|---|---|---|
| `esp_netif_next(it)` 遍历 | `esp_netif_next_unsafe(it)`，或在 `esp_netif_tcpip_exec()` 里调；按条件查找用 `esp_netif_find_if(pred, ctx)` | 6.0 删除旧函数（不持锁，天然不安全） |
| `LWIP_DHCPS_ADD_DNS` | 删除 | 6.0。见下 |
| `#include "sntp.h"` | `#include "esp_sntp.h"` | 6.0 删除旧头 |
| `esp_ping.h` / `ping.h`、`ping_init()`、`ping_deinit()`、`esp_ping_set_target()`、`esp_ping_get_target()`、`esp_ping_result()` | 删除 → `ping/ping_sock.h`：`esp_ping_new_session(&config, &cbs, &ping)`、`esp_ping_start(ping)` | 6.0 |

SoftAP 的 DHCP 服务器：不再自动把服务器 IP 当 DNS 下发。要下发 DNS → `esp_netif_dhcps_option(…, ESP_NETIF_DOMAIN_NAME_SERVER, …)` 打开，再用 `esp_netif_set_dns_info()` 设地址（设 `0.0.0.0` 表示不下发 DNS）。lwIP 的 TCP/IP 线程名由 `tiT` 改为 `tcpip`（按线程名过滤日志的脚本要改）。

## 9. 协议

- **cJSON**：内置 `json` 组件删除 → `idf.py add-dependency "espressif/cjson"`（指南给 `^1.7.19`），并从 `REQUIRES` / `PRIV_REQUIRES` 去掉 `json`；`cJSON.h` 与 API 不变。坑 #443
- **ESP-MQTT**：组件删除 → `idf.py add-dependency espressif/mqtt`；`mqtt_client.h` 与 API 不变；`examples/protocols/mqtt/ssl*` 删除，新参考例程 `protocols/mqtt`（TLS）与 `protocols/mqtt5`。
- **ESP-Modbus**：v1 的例程从 IDF 删除，用组件库 v2.x（`mb_serial_slave`、`mb_serial_master`、`mb_tcp_slave`、`mb_tcp_master`）。
- **ESP-TLS**：
  - 内置 wolfSSL 支持删除（`CONFIG_ESP_TLS_USING_WOLFSSL`、`CONFIG_ESP_DEBUG_WOLFSSL`、`CONFIG_ESP_TLS_OCSP_CHECKALL` 删除）→ 默认 mbedTLS，或开 `CONFIG_ESP_TLS_CUSTOM_STACK` 自注册（实现 `esp_tls_stack_ops_t`，连接前调 `esp_tls_register_stack()`）。
  - `esp_tls_conn_http_new` 删除 → `esp_tls_conn_http_new_sync` / `esp_tls_conn_http_new_async`，并用 `esp_tls_init()` 创建 `esp_tls_t`。
  - `use_secure_element = true` 不再生效（连接 / 启动返回 `ESP_ERR_NOT_SUPPORTED`）→ `esp_key_config_t` + `ESP_KEY_SOURCE_PSA` + `psa_import_key()` 得到的 key id。ATECC608A 的 `atcab_init()` 改由应用层调用。`esp_transport_ssl_use_secure_element()` → `esp_transport_ssl_set_client_key_config()`。Kconfig `CONFIG_MBEDTLS_ATCA_HW_ECDSA_SIGN/VERIFY` 合并为 `CONFIG_MBEDTLS_SECURE_ELEMENT_DRIVER_ENABLED`（旧名由 `sdkconfig.rename` 自动映射）。
- **HTTP Server**：从 **6.0.1** 起 WebSocket URI handler 不再在握手阶段被调用，`if (req->method == HTTP_GET)` 那段连接时初始化不会再执行。修法：开 `CONFIG_HTTPD_WS_POST_HANDSHAKE_CB_SUPPORT`，在 `httpd_uri_t` 里填 `.ws_post_handshake_cb`（最小改动：把它设成与 `.handler` 同一个函数）。6.0 的指南覆盖不到 6.0.1 的补丁变化，查补丁版本的变化要看对应小版本的迁移指南。
- **HTTPS Server**：证书选择钩子改开 `CONFIG_ESP_HTTPS_SERVER_CERT_SELECT_HOOK`（5.4，会自动选中原来的 `CONFIG_ESP_TLS_SERVER_CERT_SELECT_HOOK`）。

## 10. 无线

### 10.1 Wi-Fi（6.0）

**删除**

| 旧 | 新 |
|---|---|
| `esp_wifi_set_ant_gpio` / `get_ant_gpio` / `set_ant` / `get_ant` | `esp_phy` 组件同名函数：`esp_phy_set_ant_gpio` 等 |
| `esp_supp_dpp_event_cb_t`、`esp_supp_dpp_event_t` | 直接用 Wi-Fi 事件 `WIFI_EVENT_DPP_URI_READY`、`WIFI_EVENT_DPP_CFG_RECVD`、`WIFI_EVENT_DPP_FAILED` |
| `esp_rrm_send_neighbor_rep_request` | `esp_rrm_send_neighbor_report_request` |
| `esp_wifi_config_espnow_rate` | `esp_now_set_peer_rate_config(peer_addr, &config)`（已核源码 `esp_now.h:283`）。坑 #442 |
| `WIFI_AUTH_WPA3_EXT_PSK`、`WIFI_AUTH_WPA3_EXT_PSK_MIXED_MODE` | `WIFI_AUTH_WPA3_PSK` |
| `wifi_event_neighbor_report_t::report` | `n_report`（柔性数组成员） |
| `esp_interface.h`（`ESP_IF_WIFI_STA`、`ESP_IF_WIFI_AP`） | `wifi_interface_t` 定义在 `esp_wifi_types_generic.h`，直接用 `WIFI_IF_STA`、`WIFI_IF_AP` |
| `WIFI_REASON_ASSOC_EXPIRE`、`WIFI_REASON_NOT_AUTHED`、`WIFI_REASON_NOT_ASSOCED` | `WIFI_REASON_AUTH_EXPIRE`、`WIFI_REASON_CLASS2_FRAME_FROM_NONAUTH_STA`、`WIFI_REASON_CLASS3_FRAME_FROM_NONASSOC_STA` |
| `WIFI_BW_HT20`、`WIFI_BW_HT40` | `WIFI_BW20`、`WIFI_BW40` |

**签名/行为变化**

- `esp_supp_dpp_init(void)` 不再收回调；`esp_wifi_wps_start(void)` 不再收 `timeout_ms`。
- `wifi_action_tx_req_t` 新增 `bssid`（放进 Action 帧的 Address3），要显式初始化；全 0 等同旧行为（驱动填广播地址）。
- `wifi_roc_req_t` 新增 `allow_broadcast`（默认 false），remain-on-channel 期间要不要把广播 / 组播 Action 帧交给 `rx_cb`。
- **`esp_wifi_init` 重复调用返回 `ESP_ERR_INVALID_STATE`，不再重新初始化**（5.3 返回 `ESP_OK`）。坑 #440
- NAN 拆成 NAN-Sync 与 NAN-USD：`esp_wifi_nan_start/stop` → `esp_wifi_nan_sync_start/stop`；`wifi_nan_config_t` → `wifi_nan_sync_config_t`；`WIFI_NAN_CONFIG_DEFAULT()` → `WIFI_NAN_SYNC_CONFIG_DEFAULT()`；事件 `WIFI_EVENT_NAN_STARTED/STOPPED` → `WIFI_EVENT_NAN_SYNC_STARTED/STOPPED`；各结构体的 `svc_info` → `ssi` + `ssi_len`；发布配置与订阅配置新增 `usd_discovery_flag` 位域，要用指定初始化器。
- FTM：`wifi_ftm_initiator_cfg_t::use_get_report_api`、`wifi_event_ftm_report_t::ftm_report_data` 删除 → `esp_wifi_ftm_get_report()`。

### 10.2 Wi-Fi（5.4 / 5.5）

- **5.5：ESP-NOW 发送回调签名变了**：`void cb(const uint8_t *mac_addr, esp_now_send_status_t st)` → `void cb(const esp_now_send_info_t *tx_info, esp_now_send_status_t st)`，取地址用 `tx_info->des_addr`，另有 `src_addr`、`ifidx`（已核源码 `esp_now.h:81/127`、`esp_wifi_types_generic.h:1738–1740`）。坑 #441
- 5.4：WPA3-Enterprise-Only 的 AP 识别为 `WIFI_AUTH_WPA3_ENTERPRISE`，Transition 模式识别为 `WIFI_AUTH_WPA2_WPA3_ENTERPRISE`（以前都报 `WIFI_AUTH_WPA2_ENTERPRISE`）。只判 `WIFI_AUTH_WPA2_ENTERPRISE` 的代码认不出这两类 AP。
- 5.4：`wifi_ap_record_t::bandwidth` 由 `uint8_t` 改为 `wifi_bandwidth_t`。

### 10.3 蓝牙

- **Classic（6.0）**：`esp_bt_dev_set_device_name` / `esp_bt_dev_get_device_name` 删除 → `esp_bt_gap_set_device_name` 或 `esp_ble_gap_set_device_name`；`esp_spp_init(mode)` 删除 → `esp_spp_enhanced_init(const esp_spp_cfg_t *cfg)`；`esp_hf_ag_devices_status_indchange()` → `esp_hf_ag_ciev_report()`；`ESP_BT_GAP_RSSI_HIGH_THRLD` / `LOW_THRLD` 删除；`esp_bluetooth_sdp_hdr_overlay_t` 的 `user2_ptr` / `user2_ptr_len` 删除（5.4 弃用）；A2DP 的 `ESP_A2D_MEDIA_CTRL_STOP` → `ESP_A2D_MEDIA_CTRL_SUSPEND`，`esp_a2d_mcc_t` 的 `sbc/m12/m24/atrac` → `sbc_info/m12_info/m24_info/atrc_info`；`ESP_A2D_SBC_CIE_ALLOC_MTHD_SRN` → `…_SNR`（旧名暂留，带告警）。
- **5.4**：调 SDP API 前要开 `CONFIG_BT_SDP_COMMON_ENABLED`（原来误挂在 `CONFIG_BT_L2CAP_ENABLED` 下）。
- **6.1**：`BT_ENC_KEY_SIZE_CTRL_ENABLED` 弃用——控制器支持时改发标准 `HCI_Set_Min_Encryption_Key_Size`；不支持时开 `CONFIG_BT_CLASSIC_ENABLE_ENC_KEY_SIZE_CTRL_VSC` 回退到厂商命令。
- **6.1**：ESP32-S31 换用 Orca BR/EDR 控制器，选项在 Component config → Bluetooth → Controller Options → BR/EDR Controller Options，与 ESP32 的选项不可互换；LM / LMP 特性要在 Kconfig 显式开，没开的特性对应 HCI 命令返回 Unknown HCI Command（`0x01`）。
- BLE / NimBLE 的迁移指南见各自版本的 `bt_common` / `ble-mesh` 等页，本页未转写。

## 11. 外移到组件库 / 独立仓库的组件汇总（坑 #443）

| 原 IDF 内 | 6.x 获取方式 |
|---|---|
| `json` | `espressif/cjson`（`^1.7.19`） |
| `mqtt` | `espressif/mqtt` |
| `wifi_provisioning` | `espressif/network_provisioning`（`^1.1.0`） |
| `usb` | `espressif/usb` |
| `touch_element` | `espressif/touch_element` |
| SystemView / gcov | `espressif/esp_sysview`（`^1`）/ `espressif/esp_gcov`（`^1`） |
| NT35510 面板驱动 | `espressif/esp_lcd_nt35510` |
| 以太网 PHY / SPI 网卡驱动 | esp-eth-drivers 仓库下的各组件（如 `espressif/w5500`、`espressif/lan87xx`、`espressif/ip101`），或 `espressif/ethernet_init` |
| Catch2（`tools/catch`）/ unit-test-app | `espressif/catch2` / `espressif/unit-test-app` |

v6.1.1 源码树里 `components/` 顶层已无 `json`、`mqtt`、`wifi_provisioning`、`usb`、`touch_element`、`newlib`、`esp_vfs_console`、`idf_test`（已核 `git ls-tree`）。

## 12. 默认值变了（不报错，但行为不同）

| 配置项 | 5.3 默认 | 6.x 默认 | 影响 |
|---|---|---|---|
| libc | Newlib | Picolibc | 体积 / 栈变小；不能按任务重定向标准流 |
| FreeRTOS / ring buffer 函数位置 | IRAM | flash | 省 IRAM；flash 擦写期间调用更慢 |
| `CONFIG_COMPILER_DISABLE_DEFAULT_ERRORS` | y | n | 默认警告即错误 |
| `CONFIG_COMPILER_ASSERT_NDEBUG_EVALUATE` | y | n | `NDEBUG` 下 assert 不求值 |
| `CONFIG_SPI_MASTER_IN_IRAM` | （可独立开） | 默认 n，依赖 `CONFIG_FREERTOS_IN_IRAM` | 5.3 的配置行不生效 |
| `CONFIG_ESP_HTTPS_OTA_ENABLE_PARTIAL_DOWNLOAD` | 随 HTTPS OTA | n | 部分 OTA 下载不可用 |
| `CONFIG_VFS_SUPPORT_TERMIOS` | y | n | `tcsetattr` 链接失败 |
| `CONFIG_FATFS_USE_DYN_BUFFERS` | n | y | FATFS 改用堆缓冲 |
| 长文件名缓冲 | 栈 | 堆（`CONFIG_FATFS_LFN_HEAP`） | 堆占用随卷数增加 |
| Protocomm 安全版本 0 / 1 | y | n | 旧配网 App 连不上 |
| `MBEDTLS_THREADING_C` / `_PTHREAD` | n | y | PSA 密钥管理线程安全，体积略增 |
| `MBEDTLS_ARIA_C` | y | n | ARIA 套件不可用 |
| NVS 加密密钥保护 | flash 加密方案 | HMAC 方案（有 HMAC 外设的芯片） | 量产流程与 `nvs_keys` 分区 |
| `CONFIG_LOG_COLORS` | y | n（5.4） | 串口工具里不再看到颜色码 |
| `CONFIG_HTTPD_MAX_REQ_HDR_LEN` | 固定预分配 | 仅上限（5.5） | 按实际请求头大小分配 |
| MCPWM 组时钟默认分频 | 2 | 1 | 分辨率更高 |

5.3→5.5 之间各默认值的第一手来源是各版本 `sdkconfig.rename` 与 Kconfig；本表只列迁移指南点名的项。

## 12.1 补丁线里顺带生效的行为变化（5.4–6.1.1）

从 5.3.1 一步升到 6.x 时，5.4 / 5.5 / 6.0.x / 6.1.x 的 release notes 条目同样生效，而它们不在 6.0 迁移指南里。下表只收「不报错但行为不同」和「容易漏」的。「核实」列写「源码」的条目已对过 v6.1.1 源码树，其余来自官方 release notes（[espressif release notes](https://release-notes.espressif.com/)）。

| 变化 | 生效版本 | 对 5.3.1 代码的影响 | 核实 |
|---|---|---|---|
| `esp_wifi_set_config()` 在「正在连接」时返回 `ESP_ERR_WIFI_STATE` | 5.4.3 | 连接过程中改配置会失败；要改先 `esp_wifi_disconnect()`，在 `WIFI_EVENT_STA_DISCONNECTED` 里再设 | 源码 `esp_wifi.h:1072` |
| `IP_EVENT_AP_STAIPASSIGNED` 改名 `IP_EVENT_ASSIGNED_IP_TO_CLIENT`，旧名保留为 deprecated 别名 | 6.0 | 默认告警即错误，旧名编译不过；全局替换 | 源码 `esp_netif_types.h:101–105` |
| `wifi_band_t` 删除 `WIFI_BAND_2G_5G`，只剩 `WIFI_BAND_2G` / `WIFI_BAND_5G` | 5.4 | 编译错误 | 源码 `esp_wifi_types_generic.h:397–398` |
| SoftAP 的 `wifi_ap_config_t::dtim_period` 默认 1 | 5.4 | 休眠客户端的组播 / 广播投递节奏变化 | 源码 `esp_wifi_types_generic.h:548` |
| ESP-NOW v2.0 单帧上限 `ESP_NOW_MAX_DATA_LEN_V2` = 1470，v1.0 仍为 250 | 5.4 | 超过 250 字节要两端都走 v2.0 | 源码 `esp_now.h:36–37` |
| UART VFS 的 `read()` 等到第一个字节后只返回当下可读的字节数，不再等凑满 `size`；行结束符按普通字节处理 | 5.4.1 / 5.5 | 用 `read(fd, buf, N)` 做定长帧解析会读到半帧；`uart_read_bytes()` 行为不变 | 源码 `uart_vfs.c:275–300` |
| `esp_timer_restart()` 在定时器已过期 / 未运行时返回 `ESP_ERR_INVALID_STATE` | 5.4.5 | 返回值不检查就以为重启成功；已停止的定时器用 `esp_timer_start_periodic()` / `esp_timer_start_once()` | 源码 `esp_timer.h:224,242` |
| `sdmmc_host_init()` 在已初始化时返回 `ESP_OK`（原 `ESP_ERR_INVALID_STATE`） | 5.4 | 靠返回码判断「是否已初始化」的状态机走错分支 | release notes |
| SPI master / slave 初始化不再接受 `ESP_INTR_FLAG_SHARED` | 5.4.4 | `intr_flags` 带该标志时初始化失败 | release notes |
| I2C master 使能上拉时同时禁用内部下拉 | 5.5 | 依赖内部下拉的总线电平变化 | release notes |
| MCPWM 组时钟默认预分频改为 1（分辨率更高） | 6.0 | 同样的 `mcpwm_timer_config_t` 得到的分辨率与可达频率范围变化 | release notes |
| 小于 0x3000 的只读 NVS 分区必须在分区表 CSV 里标 `readonly` | 5.5 | 预置参数分区不加标记会挂载失败 | release notes |
| 中断看门狗默认超时在启用 SPIRAM 的配置里由 300 ms 改为 800 ms | 5.5.5 / 6.1 | 卡死后要等约 0.8 s 才报 `Interrupt wdt timeout` | 源码 `esp_system/Kconfig:284–285` |
| ESP32-P4 默认按 rev ≥ 3.0 编译，旧芯片要配 `CONFIG_ESP32P4_SELECTS_REV_LESS_V3` | 6.0（5.5.3 起） | < 3.0 的 P4 烧入后不兼容 | 源码有该符号 |
| GCC 由 esp-14.2.0_20241119 升到 esp-15.2.0_20251204；esptool 升到 v5+，`.py` 后缀脚本弃用 | 6.0 / 6.1 | GCC 15 带来新告警（默认告警即错误）；CI 脚本里的 `esptool.py` 要改 | release notes |
| `esp_https_ota()` 拒绝明文 `http://` URL（`CONFIG_ESP_HTTPS_OTA_ALLOW_HTTP` 默认 n） | 5.4.5 / 6.1.1 | 用 `http://` 的 OTA 地址直接失败 | 源码 `esp_https_ota/Kconfig:12–14` |
| `esp_ota_begin()` 会让上次启动所用 app 的 ota data 槽失效；新增 `esp_ota_mark_app_invalid_rollback()` | 5.5 | 自绘的回滚状态机要适配 | release notes |
| ECDSA Secure Boot V2 在 ESP32-H2 / C5 / P4 上禁用 | 6.1（H2 自 5.5.5） | 这三块芯片的安全启动改走 RSA 的 Secure Boot V2 | release notes |
| PSA 的 ECDSA / HMAC opaque key 持久存储格式改为扁平结构，旧版本写入的密钥必须重新导入 | 6.0.2 / 6.1 | OTA 升级后读不到旧的持久密钥 | release notes |
| 直接用 MbedTLS 校验服务器证书时，连接前必须调 `mbedtls_ssl_set_hostname()`（走 esp-tls 层不用改） | 5.4.2 | 自写 MbedTLS 握手的代码校验失败 | release notes |
| Key Manager 在 ESP32-C5 / P4 / S31 上移除 | 6.1.1 | 这三块芯片上用到 `key_mgr` 的代码编译失败 | release notes |
| NimBLE 删除 `BLE_GAP_EVENT_LINK_ESTAB` 与 `link_estab` 结构体；`os.h` 不再定义 `min` / `max` | 5.5 / 5.4 | 编译错误；改用 `BLE_GAP_EVENT_CONNECT`，`min` / `max` 自己定义 | release notes |
| Bluedroid：`esp_bt_dev_set_device_name` 改 `esp_bt_gap_set_device_name`、`esp_bt_dev_get_device_name` 改 `esp_bt_gap_get_device_name`；属性值最大长度提到 517 | 6.0 / 5.5 | 弃用告警即错误 | release notes |
| `esp_console_repl_config_t` 新增 `max_cmdline_args` | 5.4.5 | 参数多的控制台命令被截断时调大 | release notes |

## 13. 迁移步骤（建议顺序）

1. 确认目标版本（§1），装对应工具链，先跑 `idf.py set-target` 重新生成 sdkconfig——不要直接拷 5.3 的 sdkconfig。
2. 先过编译：按报错查 §4.1（legacy 驱动头）、§11（外移组件）、§4.0（`REQUIRES`）、§2.2（新警告）、§3.2（FreeRTOS 删除函数）。
3. 再过 §12 默认值表与 §7（安全）：这些不报错。
4. 全量烧录（6.1 起 `idf.py flash -a`），跑原有功能测试，重点看睡眠唤醒（§3.4）、TLS 互通（§7.1）、NVS 加密（§7.3）、I2C 错误处理（§4.2）。
5. 量产件额外验证：NVS 加密方案、Secure Boot 密钥长度、BluFi / 配网 App 兼容性。

## 14. 本技能里的受影响点

生成的代码基线是 5.3.1；用户目标是 6.x 时按本页替换。对 v6.1.1 头文件逐词核对，命中旧写法的文档：

| 主题 | 旧写法 | 出现的文档 |
|---|---|---|
| ADC / I2S / 定时器 | `driver/adc.h`、`driver/i2s.h` + `i2s_driver_install`、`driver/timer.h` | ble-hid-arduino.md、pov-fan-display.md、retrogo-s3-handheld.md、i2s-audio-recipes.md、peripheral-recipes.md、known-pitfalls.md |
| PCNT / MCPWM | `driver/pcnt.h` + `pcnt_set_filter_value` + `pcnt_counter_clear`；`driver/mcpwm.h` + `mcpwm_init` + `mcpwm_gpio_init` + `mcpwm_set_duty` + `mcpwm_set_signal_high/low` | mindplus-robot-ext.md、known-pitfalls.md、symptom-quickref.md |
| I2C | `driver/i2c.h` + `i2c_param_config` + `i2c_driver_install`；`i2c_master_transmit` / `i2c_master_transmit_receive` 的错误码 | writerbot-motion-platform.md、retrogo-s3-handheld.md、peripheral-recipes.md、known-pitfalls.md；检查器 `scripts/validate_esp_generated.py` 与测试样本 `tests/bad_sample_rs485.c`、`tests/rule_snippets/r12_legacy_driver.c` |
| RMT | `driver/rmt.h` | pov-fan-display.md |
| TWAI（legacy） | `twai_driver_install` / `twai_start` / `twai_receive` / `twai_transmit` / `twai_*_config_t`：6.x 没删、仍可编译链接，带弃用警告（C5 / H4 / S31 除外，见 §4.6） | motor-control-foc.md、known-pitfalls.md |
| 唤醒 | `esp_deep_sleep_enable_gpio_wakeup`；`esp_sleep_get_wakeup_cause` | power-and-sleep.md、pm-light-sleep.md、ulp-riscv-coprocessor.md、known-pitfalls.md |
| SPI | `CONFIG_SPI_MASTER_IN_IRAM` | display-recipes.md |
| RTC 属性 | `RTC_DATA_ATTR` / `RTC_NOINIT_ATTR` | power-and-sleep.md、index.md、retrogo-s3-handheld.md |
| FreeRTOS | `vTaskDelayUntil`（6.1.1 仍是兼容宏，不受影响）；`ulTaskNotifyTake` / `xTaskNotifyWait`（仍是宏，不受影响） | freertos-on-esp32.md、realtime-control.md、isr-and-concurrency-rules.md；检查器 `scripts/validate_esp_generated.py` 与 `tests/evals.json` |
| 硬件加密 | `esp_hmac_calculate`（6.1.1 仍有声明，旧代码可编译；新代码按 §7.2 走 PSA） | voice-assistant-xiaozhi.md |
| 以太网 | `esp_eth_phy_new_lan87xx`、`esp_eth_mac_new_w5500`、`EMAC_CLK_OUT`、`eth_esp32_emac_config_t` | ethernet-rmii.md、micropython-env-controller.md、`tests/evals.json` |
| Wi-Fi / 蓝牙 | `esp_now_register_send_cb` 的回调签名；`WIFI_REASON_AUTH_EXPIRE`（未删，仍可用）；`esp_bt_dev_set_device_name` | isr-and-concurrency-rules.md、wifi-networking.md、classic-bt-a2dp.md |
| MQTT | `mqtt_client.h`、`esp_mqtt_client_config_t`（API 不变，需加组件依赖） | esp-idf-basics.md、wifi-networking.md、bemfa-usb-switch.md、known-pitfalls.md |

未命中（无需改）：`sntp`、`esp_vfs_*`、`ping`、`wifi_provisioning`、`esp_lcd_*`、`ledc_*`、`mbedtls_*`、`cJSON`、WebSocket。secure-boot-flash-encryption.md 的 DS / ECDSA 示例已是 PSA 写法。

## 15. 未验证与边界

- 除技能示例 `blink_uart_demo`（CI 的 idf-v6 job 在 v6.1.1 下编译，结果以 Actions 为准）外，未在 6.x 工具链下编译，也未上板；本页所有「修法」来自官方迁移指南与头文件核对（标「已核」的条目对照的是 v6.1.1 源码）。
- 检查器 R16（本页「已删除 / 已弃用」的机器可查版）由 `tests/test_r16_against_tree.py --idf <源码树>` 对完整源码树逐条复核，CI 的 idf-v6 job 在示例 / 测试 / 检查器有改动时对容器内的源码树重跑；本页其余条目没有这种机器复核，仍靠人工对照。
- 没转写的内容：esp-idf-kconfig v3 语法细则；BLE（Bluedroid BLE / NimBLE）迁移指南各页；各芯片的 migration-guide；LCD、PTA/共存、Matter 相关的组件级变化。需要时读 v6.1.1 源码树 `docs/en/migration-guides/` 对应页。
- 没逐一核对组件库里的精确组件名与版本。已确认：`espressif/ethernet_init` v1.5.0、`espressif/w5500` v2.0.1（组件库页面）；`espressif/lan87xx`、`espressif/ip101` 的清单文件版本 1.1.0（未开组件库页面）。其余 `idf.py add-dependency` 时以组件库为准。
- `esp_sleep_enable_ext1_wakeup_io` 在 5.x 的引入版本未核对；MCPWM 组时钟默认预分频改为 1（6.0，见 §12.1）对既有工程的实际输出未实测。
- §7.2 的三个 opaque 结构与 lifetime 宏已对 v6.1.1 完整源码树核对到声明：`esp_hmac_opaque_key_t` + `PSA_KEY_LIFETIME_ESP_HMAC`（`mbedtls/port/psa_driver/include/psa_crypto_driver_esp_hmac_opaque.h:31`、`psa_crypto_driver_esp_hmac_opaque_contexts.h:34`）、`esp_rsa_ds_opaque_key_t` + `PSA_KEY_LIFETIME_ESP_RSA_DS_VOLATILE`（`psa_crypto_driver_esp_rsa_ds.h:36`、`psa_crypto_driver_esp_rsa_ds_contexts.h:58`）、`esp_ecdsa_opaque_key_t` + `PSA_KEY_LIFETIME_ESP_ECDSA_VOLATILE`（`psa_crypto_driver_esp_ecdsa.h:43`、`psa_crypto_driver_esp_ecdsa_contexts.h:57`）。用法（填结构 → `psa_import_key()`）仍按指南，没编译。旧接口的去留：ECDSA 旧头文件不在了，HMAC / DS 旧函数仍在。
- 6.0.1 及之后的小版本可能带行为变化（如 WebSocket 握手回调），升级到具体补丁版本时补看该版本迁移指南。
