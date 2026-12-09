# esp_console / linenoise：调试 REPL

> **适用版本**：ESP-IDF v5.3.1+（`components/console`）
> **状态**：**官方源码精读**——`components/console` v5.3.1：`esp_console.h` 全 API（config/repl/cmd）、`commands.c` 注册校验、`esp_console_repl_chip.c` 行尾与 VFS 设置，及 `examples/system/console/basic` 主程序实读。
> **与近邻文档分工**：**[sensor-uart-cli.md](sensor-uart-cli.md)** 是"自定义文本协议 CLI"（自己解析行命令）；本文是**组件化 REPL**：换行、历史、补全、参数解析（argtable3）全交给 IDF。**[ble-hid-keyboard.md] 等调试类**用日志，本文用**可执行命令**。
> **何时读**：用户要"串口敲命令调参/看状态/跑自检"、做产测入口、或想给产品留一个工程师后台时。

## 0. 一页速查

| 需要 | 调用 |
|---|---|
| 初始化 REPL（UART/USB-CDC/USB-JTAG 三选一） | `esp_console_new_repl_uart(&dev_cfg, &repl_cfg, &repl)` 等 |
| 启动 | `esp_console_start_repl(repl)` |
| 注册命令 | `esp_console_cmd_t { .command, .help, .hint, .func, .argtable }` + `esp_console_cmd_register` |
| 帮助命令 | `esp_console_register_help_command()` |
| 历史持久化 | FATFS + wear_levelling，`repl_config.history_save_path` |
| 补全/编辑 | linenoise（内置，`Tab`/方向键/`Ctrl-R`） |
| 参数解析 | argtable3（`arg_strn`/`arg_int0`/`arg_end`） |

**一句话**：`esp_console` = linenoise + argtable3 + 命令注册表 + 传输层适配。**不要自己写行编辑**。

## 1. 组件结构

| 文件 | 作用 |
|---|---|
| `esp_console.h` | 公共 API：config/cmd/repl |
| `esp_console_repl_chip.c` | 三种传输（UART / USB-CDC / USB-Serial-JTAG）适配 |
| `linenoise/` | 行编辑、历史、补全 |
| `argtable3/` | POSIX 风格参数解析 |
| `commands.c` | 命令注册/执行核心 + `help` 命令注册（不是内置命令集；restart/free 在示例的 cmd_system.c） |
| `split_argv.c` | 命令行拆分 |

## 2. 初始化（三种传输，按 console 配置自动选）

```c
esp_console_repl_t *repl = NULL;
esp_console_repl_config_t repl_config = ESP_CONSOLE_REPL_CONFIG_DEFAULT();
repl_config.prompt = "dev>";
repl_config.max_cmdline_length = 256;
repl_config.history_save_path = "/data/history.txt";   // 可选
esp_console_register_help_command();

#if defined(CONFIG_ESP_CONSOLE_UART_DEFAULT) || defined(CONFIG_ESP_CONSOLE_UART_CUSTOM)
esp_console_dev_uart_config_t hw = ESP_CONSOLE_DEV_UART_CONFIG_DEFAULT();
esp_console_new_repl_uart(&hw, &repl_config, &repl);
#elif defined(CONFIG_ESP_CONSOLE_USB_CDC)
esp_console_dev_usb_cdc_config_t hw = ESP_CONSOLE_DEV_CDC_CONFIG_DEFAULT();
esp_console_new_repl_usb_cdc(&hw, &repl_config, &repl);
#elif defined(CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG)
esp_console_dev_usb_serial_jtag_config_t hw = ESP_CONSOLE_DEV_USB_SERIAL_JTAG_CONFIG_DEFAULT();
esp_console_new_repl_usb_serial_jtag(&hw, &repl_config, &repl);
#endif
esp_console_start_repl(repl);   // 非阻塞：内部起 REPL 任务
```

要点：

- 用 **USB-Serial-JTAG**（S3/C6 等原生 USB 芯片）时，**关掉二级串口 console**（`CONFIG_ESP_CONSOLE_SECONDARY_NONE`）——二级 console 只输出不进，会污染输入流（示例里有 `#warning` 提醒）。
- `esp_console_new_repl_xxx` 会自己装驱动并设置行尾模式（RX=CR、TX=CRLF，源码 `esp_console_repl_chip.c`），不要重复 `uart_driver_install` 同一端口；UART 例程装驱动参数为 8n1 / 115200 / REF_TICK（头文件注释）。
- REPL 起任务后你的 `app_main` 可以继续干活；REPL 与打印并存，但 **REPL 期望独占 stdin**——别同时开另一个读串口的任务。

## 3. 自定义命令（argtable3 参数）

```c
static int do_set(int argc, char **argv) {
    uint32_t value = arg_int0("v", "value", "<n>", "新值")->ival[0];
    printf("set=%u\n", value);
    return 0;   // 0 = 成功
}
static void register_cmds(void) {
    static const char *set_help = "设置参数";
    static const char *set_hint = "set -v <n>";
    static const esp_console_cmd_t set_cmd = {
        .command = "set", .help = set_help, .hint = set_hint,
        .func = do_set, .argtable = build_set_table(),   // 可选
    };
    esp_console_cmd_register(&set_cmd);
}
```

- 源码校验：命令名不能含空格；`command`/`help`/`hint` 指针须在 `esp_console_deinit` 前保持有效；`help` 里写清用法（`help` 命令自动列出）。
- 返回非 0 = 失败（REPL 显示错误码）。
- 参数表用 `arg_int0/arg_strn/arg_end(2)` 构建；`arg_end` 必须最后一个——漏了会段错误。
- 命令函数运行在 **REPL 任务上下文**（栈默认较小，别做大缓冲/递归）。

## 4. 历史持久化（掉电不丢）

```c
// Kconfig: CONFIG_CONSOLE_STORE_HISTORY=y（示例 Kconfig.projbuild 的选项；组件自带 Kconfig 只有 CONSOLE_SORTED_HELP）
esp_vfs_fat_spiflash_mount_rw_wl("/data", "storage", &mount_cfg, &wl_handle);
repl_config.history_save_path = "/data/history.txt";
```

需要 `storage` 分区 + `fatfs` + `wear_levelling`。历史文件是明文行列表，**别在里面敲密码**（或者命令里做掩码）。

## 5. 生产裁剪

| 项 | 建议 |
|---|---|
| 关掉整个 console | `CONFIG_ENABLE_CHIP_SHELL=n`（Matter 场景省 55–66KB flash） |
| 保留但精简 | `max_cmdline_length=128`、去掉历史存储、只留只读诊断命令 |
| 只读诊断口 | 命令只允许 `status`/`dump`，写参数命令受保护（口令/物理按键） |
| 输入注入风险 | 串口暴露 = 全部命令可达；产测口用完在量产固件里关闭 |

## 6. 常见误用

| 误用 | 后果 | 正解 |
|---|---|---|
| 同时开二级串口 console | 输入流污染/丢字符 | `CONFIG_ESP_CONSOLE_SECONDARY_NONE` |
| 另起任务读同一 UART | 抢数据 | 只用 REPL |
| argtable 表漏 `arg_end` | 段错误 | 最后一项 `arg_end(n)` |
| 历史写密码 | 明文泄露 | 掩码或禁用历史 |
| 量产固件留调试命令 | 安全后门 | 编译期开关剔除 |
| 命令里阻塞几十秒 | REPL 无响应 | 长操作用任务+队列 |
| 用 UART 端口与日志混用 | 日志打断命令行 | 日志走另一口或 `esp_log_set_vprintf` 过滤 |

## 7. 坑位索引

本文配套的坑：#416–#423（见 [known-pitfalls.md](known-pitfalls.md)）——二级串口污染 / 双驱动抢 UART / argtable 缺 arg_end / 命令栈溢出 / 历史明文 / 量产残留调试命令 / REPL 与日志抢口 / USB-JTAG 未关二级口。

> **配套**：[sensor-uart-cli.md](sensor-uart-cli.md)（自研协议 CLI 对比）、[symptom-quickref.md](symptom-quickref.md) §9.35。
