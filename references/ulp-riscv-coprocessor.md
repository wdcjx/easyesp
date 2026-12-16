# ULP 协处理器：RISC-V ULP（S2/S3）与 LP core（C6）实战参考

> **适用**：ESP-IDF 5.3.x；ESP32-S2 / ESP32-S3 的 ULP-RISC-V 协处理器（`SOC_RISCV_COPROC_SUPPORTED`），以及 ESP32-C6 的 LP core（`SOC_LP_CORE_SUPPORTED`，API 不同，见第 1 节）。
> **状态**：官方源码精读沉淀（`components/ulp/ulp_riscv/` + `examples/system/ulp/ulp_riscv/`，v5.3.1 逐行核对），**未上板实测**。（老 ESP32 的 ULP-FSM 不覆盖：它走 `ulp_fsm` 组件与汇编编程，深度睡眠期 FSM 用 16 位内存模型，本文不展开。）
> **与 `power-and-sleep.md` 分工**：总览讲 sleep mode / `esp_sleep_enable_*` / 唤醒原因 / RTC 域保电；本文讲 **ULP 编程模型、ULP 侧 API、ULP 唤醒矩阵、构建与 Kconfig 数值、ULP 专属坑**。

## 0. 定位：什么时候用 ULP

- 深睡期间要周期性采样（电池电压、水位、光强）并只在越阈值时唤醒主核——比「主核定时唤醒再睡」省 10-100× 功耗。
- 深睡期间要监控按键/门磁/水浸等 RTC GPIO 边沿，轻量计数后再唤醒。
- 主核在深睡时仍要驱动少量 RTC 域外设（RTC I2C —— S3 有、S2 无；RTC UART 只有 bit-bang TX）。
- 不适合：需要 Wi-Fi/BLE、需要访问 SPI/UART 外设、需要浮点或大内存的常驻逻辑（ULP 只有 RTC 域和 8KB 级共享内存）。

## 1. 芯片差异（先查这张表）

| 维度 | ESP32-S2 | ESP32-S3 | ESP32-C6 |
|---|---|---|---|
| 协处理器 | ULP-RISC-V | ULP-RISC-V | **LP core（不是 ULP-RISC-V）** |
| 入口 API | `ulp_riscv_*` | `ulp_riscv_*` | `ulp_lp_core_run/load_binary/stop` |
| 频率线索（源码） | `ULP_RISCV_CYCLES_PER_US 8.5`（≈8.5MHz） | `17.5`（≈17.5MHz） | 无（LP core 独立时钟） |
| 保留区上限 | 8176 B | 8176 B | 16352 B |
| RTC I2C | 无 | ✅（`RTC_I2C 0xEC00`） | 无 |
| 唤醒源 | TIMER / GPIO | TIMER / GPIO | 位掩码 5 种：HP_CPU / LP_UART / LP_IO / ETM / LP_TIMER |
| 中断位 | `SW_INT BIT13` / `TRAP_INT BIT17` | 同 | `ulp_lp_core_sw_intr_trigger` |

注意：**C6 上抄 `ulp_riscv_*` 直接编译失败**（`include/ulp_riscv.h:43-45` 对非 S2/S3 `#error`）。C6 的 LP core 是另一套组件（`components/ulp/lp_core`），概念同族、API 不通用。

## 2. 开发模型（S2/S3）

### 2.1 工程结构

- ULP 程序写在主工程的 `main/ulp/` 子目录（`ulp/main.c`），CMake 里 `set(ulp_app_name ulp_${COMPONENT_NAME})` + `ulp_embed_binary(...)`（`examples/system/ulp/ulp_riscv/adc/main/CMakeLists.txt:8-23`）。
- 构建产物：`ulp_main.{elf,bin,map,sym,ld,h}`；**bin 通过 `target_add_binary_data` 嵌入主固件**（`project_include.cmake:86`）——所以**改 ULP 代码必须 `idf.py build flash` 全量重烧主固件**（坑 #338）。
- 链接脚本：`ld/ulp_riscv.ld:12` `ORIGIN=0, LENGTH=CONFIG_ULP_COPROC_RESERVE_MEM`；向量段必须在偏移 0（:20）；`__stack_top = ORIGIN+LENGTH`（:47）——**栈没有固定大小**，等于保留区剩余空间（网上流传的「默认 512B 栈」不成立）。
- 启动：`start.S:16` 置 sp → `:24-26` `rescue_from_monitor` → `main` → `ulp_riscv_halt`；**`main` 返回即停机**（这是正常结束方式）。
- **无 `ulp_main_entry`**：`ulp_riscv_run(void)`（`ulp_riscv.h:88`，实现 `ulp_riscv.c:165-169`）不接收入口地址，入口由向量表固定；不要与 FSM 的 `ulp_run(&ulp_entry-RTC_SLOW_MEM)` 混淆。

### 2.2 共享内存

- ULP 变量在主核侧通过 `ulp_main.h` 暴露：`extern uint32_t ulp_<name>;`（`esp32ulp_mapgen.py:43-45`），基址 `0x50000000`（RTC_SLOW_MEM），主核按绝对地址直读，无映射步骤。
- 所有 ULP 变量**按 uint32_t 宽度**访问（`ulp.rst:88-94`）；16 位共享变量在 FSM 才有限制，RISC-V ULP 是 32 位全宽。
- 可见性：ULP 写、主核读的变量**必须在主核侧声明为 `volatile`**（生成的声明不带 volatile，坑 #336）。

### 2.3 启动与加载（主核侧）

```c
ulp_adc_init(&adc_cfg);                              // 若用 ADC：配置 RTC ADC 通道（第 4 节）
ulp_riscv_load_binary(ulp_main_bin_start, (size_t)(ulp_main_bin_end - ulp_main_bin_start));
ulp_set_wakeup_period(0, 20000);                     // 20ms，period_index 0-4
ulp_riscv_run();                                     // 或 config_and_run（带唤醒源）
esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON);   // 保 RTC 域供电
esp_sleep_enable_ulp_wakeup();
esp_deep_sleep_start();                              // noreturn
```

- `ulp_riscv_load_binary(const uint8_t*, size_t)`（`ulp_riscv.h:105`）返回 `esp_err_t`；实现（`ulp_riscv.c:201-217`）先 `hal_memset` 清整个保留区（含 .bss），再 memcpy；**超长返回 `ESP_ERR_INVALID_SIZE`**（:206-207），S2/S3 硬顶 8176B（坑 #337）。
- 唤醒源必须在 **`ulp_riscv_run`/`config_and_run` 之前**配好（`ulp_riscv.c:102/122` 只在启动时读唤醒源配置）。

## 3. 唤醒源矩阵

| 源 | 主核侧 | ULP 侧 | 约束 |
|---|---|---|---|
| **TIMER** | `esp_sleep_enable_ulp_wakeup()` + `ulp_set_wakeup_period(idx, period_us)`（`ulp_common.h:45`） | `ulp_riscv_run()`；停机后定时器自动重载周期 | `period_index <= 4`（`ulp_common.c:22`）；周期按 RTC_SLOW_CLK 换算 ticks 写 `RTC_CNTL_ULP_CP_TIMER_1_REG`（`ulp_common.c:42-52`），S2/S3 默认 90kHz 源 |
| **GPIO** | `gpio_wakeup_enable(pin, GPIO_INTR_LOW_LEVEL)` + `esp_sleep_enable_gpio_wakeup()`（`gpio_interrupt/main/ulp_riscv_gpio_intr_example_main.c:39`） | `cfg.wakeup_source = ULP_RISCV_WAKEUP_SOURCE_GPIO; ulp_riscv_config_and_run(&cfg)`（:84-88）；每轮 `ulp_riscv_gpio_wakeup_clear()`（`ulp_riscv_utils.h:112`） | **仅 RTC GPIO 0-21**（`ulp_riscv_gpio.h:42`）；主核侧置 `RTC_CNTL_ULP_CP_GPIO_WAKEUP_ENA`（`ulp_riscv.c:88`）；`esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ON)` 保电 |
| **触摸** | 无专用唤醒源 | ULP 侧读 touch 数据（`ulp_riscv_touch_*.h`），判阈值后 `ulp_riscv_wakeup_main_processor()`（SW 中断，`ulp_riscv_utils.c:21-24`） | 枚举只有 TIMER/GPIO（`ulp_riscv.h:20-22`）——**没有 `ULP_RISCV_WAKEUP_SOURCE_TOUCH`**（坑 #341） |
| **UART** | 无（不是唤醒源） | 仅 ULP 侧 bit-bang **TX**：`ulp_riscv_uart_init/putc` | 没有 RX（`ulp_riscv_uart_ulp_core.h:16-18`）；`ULP_RISCV_UART_BAUDRATE` 默认 9600 |

典型组合：GPIO 唤醒 + 每次唤醒读传感器 + 超阈值才 `ulp_riscv_wakeup_main_processor()`；否则 `ulp_riscv_halt()` 等下次 GPIO/TIMER 事件。

## 4. ULP 侧 API（`ulp_core/`）

| 类别 | 关键 API（签名见 `include/*.h`） |
|---|---|
| ADC | `int32_t ulp_riscv_adc_read_channel(adc_unit_t adc_n, int channel)`（`ulp_riscv_adc_ulp_core.h:29`；失败返 -1；**只支持 ADC_UNIT_1**） |
| GPIO | `ulp_riscv_gpio_init/deinit/output_enable/output_disable/input_enable/input_disable(gpio_num_t)`；`ulp_riscv_gpio_output_level/get_level`；`ulp_riscv_gpio_pullup/pulldown`、`ulp_riscv_gpio_pullup_disable`/`ulp_riscv_gpio_pulldown_disable`（全部 `static inline`，直写 RTC_IO） |
| GPIO 内部中断 | `ulp_riscv_gpio_isr_register(gpio_num_t, ulp_riscv_gpio_int_type_t, handler, arg)` / `isr_deregister`（`ulp_riscv_gpio.h:147/156`；类型 0-5 = DISABLE/POSEDGE/NEGEDGE/ANYEDGE/LOW/HIGH） |
| I2C（**S3**） | `ulp_riscv_i2c_master_init(cfg)`、`set_slave_addr`、`set_slave_reg_addr`、`read_from_device`、`write_to_device`（`ulp_riscv_i2c.h:97-137`；SDA 仅 GPIO1/3、SCL 仅 GPIO0/2） |
| UART | `ulp_riscv_uart_init(&uart, &cfg)` + `ulp_riscv_uart_putc`（仅 TX） |
| print | `ulp_riscv_print_install(putc_fn, arg)`、`print_str/print_hex/print_hex_with_number_of_digits`（无 newlib，`printf` 链接失败） |
| touch | `ulp_riscv_touch_pad_read_raw_data/read_benchmark/filter_read_smooth/...`（`ulp_riscv_touch_ulp_core.h:25-92`；sleep_channel_* 变体） |
| 停机/唤醒主核 | `ulp_riscv_wakeup_main_processor()`（SW 中断）；`ulp_riscv_halt()`（`noreturn`）；`ulp_riscv_timer_stop()` / `ulp_riscv_timer_resume()`；`ulp_riscv_gpio_wakeup_clear()` |
| 延时 | `ulp_riscv_delay_cycles(n)`（rdcycle 忙等）；`ULP_RISCV_CYCLES_PER_US/_PER_MS`（**没有 `delay_ns`**） |
| 中断 | `ulp_riscv_intr_alloc(source, handler, arg)`；RTCCIO 状态由框架写 `RTC_GPIO_STATUS_W1TC_REG` 清 |

**两套「GPIO 中断」不要混淆**：`ulp_riscv_gpio_isr_register` 是 ULP 内部 ISR（事件进 ULP）；`ULP_RISCV_WAKEUP_SOURCE_GPIO` 是唤醒整个协处理器（触发条件在主核 `gpio_wakeup_enable` 里配）。

## 5. 主核侧相关 API

- `esp_sleep_enable_ulp_wakeup()`（`esp_sleep.h:169`）；`esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON)`（:556，注释含 "RTC IO, sensors and ULP"）；`esp_deep_sleep_start()`（:579）；`esp_sleep_get_wakeup_cause()`（:659）→ `ESP_SLEEP_WAKEUP_ULP`（:114）。
- ULP 运行期控制：`ulp_riscv_timer_stop`（`:113`）、`ulp_riscv_timer_resume`（`:121`）、`ulp_riscv_halt`（`:129`）、`ulp_riscv_reset`（`:138`），都在 `ulp_riscv.h`。
- 主核收 ULP 中断：`ulp_riscv_isr_register(fn, arg, mask)`（:59），mask 用 `ULP_RISCV_SW_INT` / `TRAP_INT`。

## 6. 构建与配置

- `CONFIG_ULP_COPROC_ENABLED` 默认 **n**（`Kconfig:4-6`）——不开就编译不出 ULP 工程。
- `CONFIG_ULP_COPROC_RESERVE_MEM`：默认 512（ESP32）/ 4096（非 ESP32）；range 32-8176（S2/S3）、32-16352（C5/C6）、32-31088（P4）。**S2/S3 的 8176B 是硬上限**。
- `ULP_RISCV_INTERRUPT_ENABLE` 默认 **n**（不开 `gpio_isr_register` 不编译，坑 #347）；`ULP_RISCV_I2C_RW_TIMEOUT` 默认 500。
- `sdkconfig.defaults` 三行：`CONFIG_ULP_COPROC_ENABLED=y`、`CONFIG_ULP_COPROC_TYPE_RISCV=y`（默认值，显式保险）、`CONFIG_ULP_COPROC_RESERVE_MEM=4096`。
- 烧录：bin 已嵌入主 app，随 `idf.py flash` 一起烧；无独立烧录步骤。

## 7. 坑位索引（完整条目见 `known-pitfalls.md` #336–348）

| # | 症状一句话 |
|---|---|
| 336 | 主核读 ULP 变量恒 0（非 volatile） |
| 337 | `load_binary` 返回 ESP_ERR_INVALID_SIZE |
| 338 | 改 ULP 代码不生效（只烧主核没重编） |
| 339 | 深睡中 ULP 访问 SPI/UART 挂死 |
| 340 | ULP 里 `printf` 链接失败 |
| 341 | GPIO 唤醒重复触发/睡不下去 |
| 342 | ULP 栈被踩（保留区尾部即栈顶） |
| 343 | 触摸唤醒无效（枚举没有 touch 源） |
| 344 | S3 首次 `ulp_riscv_run` 挂死（IDF-4510 COCPU_SEL） |
| 345 | 深睡电流不降（ULP 没停机） |
| 346 | C6 抄 `ulp_riscv_*` 编译失败（LP core API 不同） |
| 347 | ULP 内部中断不触发（`INTERRUPT_ENABLE` 默认 n） |
| 348 | RTC ADC 读恒 0（未 `ulp_adc_init` / 非 ADC1） |

## 8. C6 LP core（差异速查）

| 项 | 说明 |
|---|---|
| 入口 | `ulp_lp_core_run()` / `ulp_lp_core_load_binary()` / `ulp_lp_core_stop()`（`ulp_lp_core.h:46/57/64`） |
| 唤醒源 | 位掩码 5 种：`HP_CPU` / `LP_UART` / `LP_IO` / `ETM` / `LP_TIMER`（`ulp_lp_core.h:20-24`） |
| 保留区 | `CONFIG_ULP_COPROC_RESERVE_MEM` 上限 16352B |
| 迁移 | 概念对应（都叫 ULP 协处理器，但 `ulp_riscv_*` 在 C6 不可用）；共享内存同样是 RTC_SLOW_MEM 直读模式 |

## 9. 版本差异（4.x → 5.x）与验证路线

- ULP 侧 ADC：4.4.6 底层 `adc_ll_rtc_*`；5.3.1 同名同签名改 `adc_oneshot_ll_*`；5.3.1 里 `ulp_riscv_adc_init` 只是 `ulp_adc_init` 的 `#define` 别名（`ulp_riscv_adc.h:20`）；**没有 `ulp_riscv_adc_read` 这个名字**，读通道用 `ulp_riscv_adc_read_channel(adc_n, channel)`（`ulp_riscv_adc_ulp_core.h:29`）。
- 主核配置：5.x 新增 `ulp_adc_cfg_t{adc_n,channel,atten,width,ulp_mode}`（`ulp_common.h:16-22`），`.ulp_mode = ADC_ULP_MODE_RISCV` 建议显式写。
- 示例路径：`examples/system/ulp_riscv/`（4.x）→ `examples/system/ulp/ulp_riscv/`（5.x）。
- 验证路线：① `idf.py set-target esp32s3 build` 编过 ULP-RISC-V 的 adc、gpio_interrupt 两个示例；② 烧录后确认唤醒来源打印 `ESP_SLEEP_WAKEUP_ULP`（或 GPIO）；③ 万用表测深睡电流（合理量级 10-100µA，随外设）；④ 改 ULP 变量阈值验证主核侧读值更新。
