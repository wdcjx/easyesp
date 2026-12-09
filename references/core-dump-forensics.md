# Core Dump 远程取证：崩溃现场回捞

> **适用版本**：ESP-IDF v5.3.1+
> **状态**：**官方源码精读**——`components/espcoredump` v5.3.1：`esp_core_dump.h` 公共 API、`core_dump_flash.c` 写入路径、`core_dump_common.c` 任务快照逻辑、`Kconfig` 默认值逐项核对、`espcoredump.py` 子命令（info_corefile / dbg_corefile）。
> **与近邻文档分工**：[symptom-quickref.md](symptom-quickref.md) §3 讲 Guru Meditation 现场解码（addr2line/backtrace），本文讲**事后取证**：设备重启后从 flash 把整个崩溃现场（所有任务栈）捞出来分析。**[production-readiness.md](production-readiness.md)** 讲故障注入与现场日志，本文是"偶发重启"类问题的**兜底手段**。
> **何时读**：用户报"跑几小时就重启/找不到复现路径/量产设备在客户手里重启"，或者需要"设备死了也能查"的取证链路时。

## 0. 一页速查

| 目标 | 配置 | 命令 |
|---|---|---|
| 崩溃现场存 flash，重启后回捞 | `CONFIG_ESP_COREDUMP_ENABLE_TO_FLASH=y`（默认 **None**！）+ 分区表加 `coredump` | `idf.py coredump-info --port COMx` |
| 同固件下 GDB 复盘 | 同上 + `coredump` 分区 ≥ 固件栈总量 | `idf.py coredump-debug -c core.dump` |
| 现场通过串口实时吐 | `ESP_COREDUMP_ENABLE_TO_UART=y`（base64 包裹） | 串口日志里 `CORE DUMP` 段 |
| 只需要"摘要"（任务名/PC/backtrace） | `ESP_COREDUMP_DATA_FORMAT_ELF=y`（默认） | `esp_core_dump_get_summary()` |
| 抓取整机 .bss/.data/heap | `ESP_COREDUMP_CAPTURE_DRAM=y` | 体积暴涨，慎用 |
| 防止第二次崩溃覆盖现场 | `ESP_COREDUMP_FLASH_NO_OVERWRITE=y` | — |

**铁律：core dump 必须与产生它的固件（同一份 .elf，SHA256 一致）配套分析。** 换固件后旧 core 只是天书。

## 1. Kconfig 全量（v5.3.1）

| 配置 | 默认 | 说明 |
|---|---|---|
| `ESP_COREDUMP_TO_FLASH_OR_UART` | **None** | 三选一：Flash / UART / None。默认关！量产必须显式开 |
| `ESP_COREDUMP_DATA_FORMAT` | **ELF** | ELF（可被 GDB 读）或 Binary（更小，`espcoredump.py` 自己解析） |
| `ESP_COREDUMP_CHECKSUM` | **CRC32** | 可选 SHA256（仅 ELF 格式） |
| `ESP_COREDUMP_CAPTURE_DRAM` | n | 把 .bss/.data/heap 也写进去（除 C5 外可用）——全内存快照 |
| `ESP_COREDUMP_CHECK_BOOT` | **y** | 启动时校验 core 完整性（损坏会报 `ESP_ERR_INVALID_CRC`） |
| `ESP_COREDUMP_MAX_TASKS_NUM` | **64** | 存的 TCB 数上限；任务多要调大（否则丢任务栈） |
| `ESP_COREDUMP_FLASH_NO_OVERWRITE` | n | 已有一份 core 时不再覆盖（抓第一现场） |
| `ESP_COREDUMP_STACK_SIZE` | 0 / 1792 | 为 coredump 保留的栈（SPIRAM 栈场景） |
| `ESP_COREDUMP_DECODE` | INFO | UART 模式下是否自动解析 |

> **前置注意**：Kconfig 明示「任务栈放在 PSRAM 时 flash core dump 不可用」——SPIRAM 任务栈场景要么把任务栈留内部 RAM，要么改走 UART 转存。

分区表（关键，缺了它 `esp_core_dump_init` 直接 "No core dump partition found"）：

```
# Name,    Type, SubType,  Offset,   Size
coredump, data, coredump, 0x3F0000, 0x10000
```

**分区大小经验值**：ELF + 全任务栈 ≈ 每任务 4–8KB × 任务数 + 头。IDF 默认 `coredump` 分区 64KB 只够 ~4 个任务；Wi-Fi/BLE 场景任务多（12–20 个），建议 **128–256KB**。空间不足时崩溃写入会 assert（`ESP_COREDUMP_ASSERT`），等于二次崩溃。

## 2. flash 写入实现要点（core_dump_flash.c 精读）

- 启动时 `esp_core_dump_init()` 用 `esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_COREDUMP)` 找分区，缓存 address/size/encrypted；分区表结构体算 CRC（**分区表被改动后旧 core 不可用**——config CRC 不匹配会拒绝）。
- 写入按 **32 字节缓存**（`COREDUMP_CACHE_SIZE`）累积后刷 flash，同时更新 CRC32；结束时写 checksum 收尾。
- `esp_flash_encryption_enabled() && !partition->encrypted` 会打警告：**加密 flash 但 coredump 分区明文 = 内存内容（含密钥）泄露**。
- `ESP_COREDUMP_FLASH_NO_OVERWRITE=y` 时读首个 4 字节判空，非空就不写。
- 写入前会**擦除**目标扇区（`esp_flash_erase_region` 对齐到扇区），所以现场一旦写入就是整段擦写；掉电可能留半份（checksum 会拒）。

## 3. 文件结构（header 4 字段 + 任务数据）

```
[文件头：总长/版本/任务数/TCB 尺寸/内存段数/芯片版本 等字段]
[task0: TCB 地址 + 栈边界 + TCB 数据 + 栈数据]
[task1 ...]
[checksum]
```

> 字段顺序与宽度随 IDF 版本变化——核对时以 v5.3.1 `include_core_dump/` 与 `espcoredump.py` 解析器为准，不要硬编码偏移。

- ELF 格式：用 ELF 子集承载（PT_NOTE + NT_PRSTATUS），GDB 可直接读；`esp_core_dump_summary_t`（任务名 16B/PC/backtrace）只在 **ELF+Flash** 组合下可用。
- UART 格式：base64 包裹加起止标记，`espcoredump.py` 可解。
- `APP_ELF_SHA256_SZ`：固件 SHA256 随 core 存——`espcoredump.py` 用它校验 .elf 是否配套，**不匹配直接拒**。

## 4. 回捞命令链

```powershell
# 从设备抓 core（自动从 flash 读出并解析）
idf.py coredump-info --port COM5

# 已经拿到 core 文件（raw/b64/elf 任一）
espcoredump.py info_corefile -c core.dump -t raw -p build/app.elf
espcoredump.py dbg_corefile  -c core.dump -p build/app.elf   # 直接拉 GDB

# 现场辅助信息
idf.py monitor  # 崩溃瞬间的 backtrace + 寄存器
```

`dbg_corefile` 起 GDB 后：`bt`（每任务栈回溯）、`info registers`、`p <变量>`、`x/32x <地址>`。**前提**：`build/` 里的 .elf 与烧录固件同源（`espcoredump.py` 会校验 SHA256 并给出 mismatch 错误）。

量产固件把 `CONFIG_APP_RETRIEVE_LEN_ELF_SHA` 设大点（默认 8），保证 SHA 前缀足够判身份。

## 5. 远程取证方案（设备不在手边）

1. **OTA 回传型**：设备崩溃重启后，在 `app_main` 开头 `esp_core_dump_image_get(&addr,&size)` 检测到有效 core → 分块 HTTP POST 到服务器 → 校验通过后 `esp_core_dump_image_erase()`。
2. **维护口型**：串口 console 加 `dump` 命令（`esp_core_dump_image_get` + base64 输出），工程师拿 USB-TTL 即可。
3. **HA/云平台型**：把 summary（任务名/PC/backtrace/reason）精简成 200 字节上报（`esp_core_dump_get_panic_reason()` + summary），完整 core 走后续拉取。
4. **必须做的**：core 里含 RAM 明文（Wi-Fi 密码/密钥）——**上报前要么 flash 加密 + 分区加密，要么只传 summary**。

## 6. 常见误用

| 误用 | 后果 | 正解 |
|---|---|---|
| 没开 `ENABLE_TO_FLASH`（默认 None） | 重启后什么都捞不到 | 量产前显式开 |
| 分区表漏 `coredump` | init 报错，写入 assert | 补 `data,coredump` 分区 |
| 分区 64KB 装 20 任务 | 写入 assert 二次崩溃 | 128–256KB |
| 换固件后用旧 core 分析 | 栈帧全错 | SHA256 校验，同固件配套 |
| 加密 flash 但分区明文 | 内存密钥泄露 | 分区 flags `encrypted` |
| 改分区表后读旧 core | config CRC 拒绝 | 清空 core 重新抓 |
| UART 模式核心数据混在日志里 | 漏抓/截断 | 用 base64 起止标记解析 |
| 以为 core 能替代日志 | 只有 RAM 快照，无时间线 | core + 环形日志（见 production-readiness §日志） |

## 7. 坑位索引

本文配套的坑：#388–#397（见 [known-pitfalls.md](known-pitfalls.md)）——默认关 / 分区缺失 / 分区太小 / 固件不配套 / 明文分区 / config CRC / 任务上限 / 二次崩溃覆盖 / DRAM 全抓体积 / UART 截断。

> **配套**：[symptom-quickref.md](symptom-quickref.md) §3（Guru 解码）与 §9.32（core dump 症状映射）。
