#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_esp_generated.py — ESP32（ESP-IDF / Arduino）生成代码工程纪律检查（启发式静态检查）

用法：
    python validate_esp_generated.py main.c bsp_sensor.c ...    # 检查指定 .c/.ino/.cpp/.h 文件
    python validate_esp_generated.py --dir output/              # 递归检查目录下全部 .c/.ino/.cpp/.h
    python validate_esp_generated.py --idf-version 6.1 main.c  # 目标为 IDF 6.x：加查被 6.x 删除/弃用的旧名（R16）

退出码：0 = 无 VIOLATION（WARNING 允许存在）
        1 = 存在 VIOLATION（必须全部修复后才能交付）
        2 = 用法错误 / 无文件可检查

说明：
  - 启发式检查：WARNING 需人工逐条确认；本工具不能替代 idf.py build 编译与上板验证。
  - 多文件工程请把应用代码全部一起传入（nvs/WiFi 顺序跨文件核对；managed_components、
    build、.pio、third_party、libraries 等厂商/产物目录自动跳过）。
  - "真 ISR"识别依据（三者之一，详见 references/isr-and-concurrency-rules.md 铁律 A）：
      1) 定义带 IRAM_ATTR；2) 名字含 isr/irq；3) 被本文件中的注册调用登记
      （gpio_isr_handler_add / attachInterrupt / uart_isr_register / gptimer .on_alarm=）。
    esp_timer 回调、esp_event 处理器、ESP-NOW 回调、BLE setCallbacks 回调、WiFi.onEvent
    按"任务上下文回调"（铁律 B）单独检查阻塞。
  - MANIFEST 声明核对（M 系列，源自 XRobot PkgKit manifest-in-header 思想的 C 轨移植）：
    源文件头部 `/* === EASYESP MANIFEST V1 === … === END MANIFEST === */` 注释块内嵌
    target/track/pins 声明——核对 target 合法性、芯片 GPIO 存在性（esp32/s3/c3 三套边界）、
    pins 重复声明、代码实际使用的 GPIO 是否都被声明覆盖。
    无 MANIFEST 的文件跳过全部 M 系列检查（向后兼容）。
  - 自测：python validate_esp_generated.py ../tests/bad_sample_isr.c ../tests/bad_sample_task.c
    应报多条 VIOLATION；../templates/main_idf.c 应 PASS。
    基线回归以 scripts/ci_check.py（十二样本）+ tests/run_rule_tests.py（规则级单测）为准。
    --format json 输出 validator_version/result/findings[{file,line,level,rule,message}]，
    规则 ID 稳定可见（R1-R16 纪律类 / M1-M6 MANIFEST 类 / R99 输入类），供 CI 与工具链消费。
  - R16 默认关闭：目标为 ESP-IDF 6.x 时传 --idf-version 6（或 6.1 / v6.1.1）才启用，查的是对
    v6.1.1 源码逐名核对过的旧名（references/idf-migration-v6.md）；json 输出带 idf_version 字段。
"""

import argparse
import json
import re
import sys
from pathlib import Path

VIOL = "VIOLATION"
WARN = "WARNING "

KEYWORDS = {
    "if", "else", "for", "while", "do", "switch", "case", "default", "break",
    "continue", "return", "goto", "sizeof", "static", "volatile", "const",
    "void", "int", "char", "long", "short", "unsigned", "signed", "float",
    "double", "struct", "union", "enum", "typedef", "extern", "register",
    "bool", "true", "false", "NULL", "inline",
}

FUNC_RE = re.compile(
    r"(?m)^[ \t]*(?:static\s+)?(?:virtual\s+)?(?:inline\s+)?(?:[A-Za-z_]\w*[\s\*]+)+"
    r"(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^;{}]*)\)\s*(?:(?:const|override|noexcept|final)\s*)*\{"
)  # 返回类型与 IRAM_ATTR 等属性可任意多 token，函数名=最后一个 token；
# 允许行首缩进与 C++ 方法尾部 const/override/noexcept/final 限定符（BLE 回调方法常带 const）
DECL_RE = re.compile(
    r"(?m)^(?:static\s+)?(?:const\s+)?(?P<vol>volatile\s+)?"
    r"(?:unsigned\s+|signed\s+)?(?:[A-Za-z_]\w*[\s\*]+)+"
    r"(?P<name>[A-Za-z_]\w*)\s*(?:\[[^\]]*\])?\s*(?:=[^;\n]*)?;"
)

# 真 ISR 注册调用：捕获被登记的函数名（铁律 A 证据）
REGISTRATION_RES = [
    re.compile(r"\bgpio_isr_handler_add\s*\(\s*[A-Za-z_]\w*\s*,\s*(?:&\s*)?([A-Za-z_]\w*)"),
    re.compile(r"\battachInterrupt\s*\([^,]+,\s*(?:&\s*)?([A-Za-z_]\w*)\s*,"),
    re.compile(r"\buart_isr_register\s*\(\s*[A-Za-z_]\w*\s*,\s*(?:&\s*)?([A-Za-z_]\w*)"),
    re.compile(r"\.on_alarm\s*=\s*(?:&\s*)?([A-Za-z_]\w*)"),          # gptimer_event_callbacks_t
    re.compile(r"\btimer_isr_callback_add\s*\([^,]+,[^,]+,\s*(?:&\s*)?([A-Za-z_]\w*)"),  # 旧 timer group
    re.compile(r"\btimerAttachInterrupt\s*\([^,]+,\s*(?:&\s*)?([A-Za-z_]\w*)"),          # Arduino 3.x hw timer
]
# 任务上下文回调（铁律 B）：esp_timer / esp_event / ESP-NOW / BLE 回调
TASKCB_REGISTRATION_RES = [
    re.compile(r"\.callback\s*=\s*(?:&\s*)?([A-Za-z_]\w*)"),          # esp_timer_create_args_t
    re.compile(r"\besp_timer_start_(?:once|periodic)\s*\(\s*[A-Za-z_]\w*\s*,\s*(?:&\s*)?([A-Za-z_]\w*)"),
    re.compile(r"\besp_now_register_(?:recv|send)_cb\s*\(\s*(?:&\s*)?([A-Za-z_]\w*)"),
    # esp_event_handler_register(_with) 的 handler 是第 3/4 个实参，正则抓不到——见 collect_esp_event_handlers()
    re.compile(r"\.handler\s*=\s*(?:&\s*)?([A-Za-z_]\w*)"),      # esp_http_client_event_t 等结构体初始化器/赋值
    re.compile(r"\bsetCallbacks\s*\(\s*(?:&\s*)?([A-Za-z_]\w*)\s*\)"),                # 经典 BLE/NimBLE server/characteristic
    re.compile(r"\bWiFi\s*\.\s*onEvent\s*\(\s*&?([A-Za-z_]\w*)"),                     # Arduino WiFi 事件
]

# 任务级 FreeRTOS API → FromISR 版本；None = 无 FromISR 版本，中断内绝对禁止
# （ESP-IDF 的 FreeRTOS API 名与 STM32 移植版一致）
RTOS_TASK_API_MAP = {
    "xQueueSend": "xQueueSendFromISR",
    "xQueueSendToFront": "xQueueSendToFrontFromISR",
    "xQueuePeek": "xQueuePeekFromISR",
    "xQueueReceive": "xQueueReceiveFromISR",
    "xQueueGenericSend": "xQueueGenericSendFromISR",
    "xSemaphoreGive": "xSemaphoreGiveFromISR",
    "xSemaphoreTake": "xSemaphoreTakeFromISR",
    "xTaskNotify": "xTaskNotifyFromISR",
    "xTaskNotifyAndQuery": "xTaskNotifyAndQueryFromISR",
    "xTaskNotifyGive": "vTaskNotifyGiveFromISR",
    "xEventGroupSetBits": "xEventGroupSetBitsFromISR",
    "xEventGroupClearBits": None,          # 无 FromISR 版本
    "xStreamBufferSend": "xStreamBufferSendFromISR",
    "xMessageBufferSend": "xMessageBufferSendFromISR",
    "vTaskResume": "xTaskResumeFromISR",
    "vTaskPrioritySet": None,
    "vTaskDelete": None,                    # 中断内禁删任务（无 FromISR 版本）
    "vTaskDelay": None,
    "vTaskDelayUntil": None,
    "vTaskSuspend": None,
    "xTaskCreate": None,
    "xTaskCreatePinnedToCore": None,
}

# ---- 规则 ID（消息正则 → 稳定 ID；失配返回 R0 由单测抓住，消息措辞不许随手改）----
VALIDATOR_VERSION = "1.3.0"
RULE_TABLE = [
    (r"ICACHE_RAM_ATTR|loop\(\) 内出现|loop\(\) 有 while|ledcSetup",        "R11"),
    (r"缺少 IRAM_ATTR",                                                       "R1"),
    (r"访问了非 volatile",                                                    "R2"),
    (r"无 FromISR 版本|FromISR API 只能在中断上下文",                        "R3"),
    (r"必须改用 '",                                                           "R4"),
    (r"中断内禁止延时|中断内禁止堆操作|内写 NVS|不可在中断内调用"
     r"|中断内禁调|_CRITICAL",                                                 "R5"),
    (r"portYIELD_FROM_ISR|portEND_SWITCHING_ISR",                             "R6"),
    (r"硬件等待循环未见超时",                                                  "R7"),
    (r"只允许初始化期一次性分配",                                              "R8"),
    (r"栈深度",                                                               "R9"),
    (r"未见 nvs_flash_init|未见 nvs_commit",                                   "R10"),
    (r"legacy 驱动 API",                                                      "R12"),
    (r"后未 uart_wait_tx_done",                                                "R13"),
    (r"内阻塞 '",                                                             "R14"),
    (r"回调路径禁止堆操作",                                                    "R15"),
    (r"IDF 6\.x 已删除|IDF 6\.x 已弃用",                                       "R16"),
    (r"MANIFEST target",                                                      "M1"),
    (r"上不存在（编号上限|属 flash/USB 专用或受限",                           "M2"),
    (r"MANIFEST pins 中",                                                     "M3"),
    (r"但未在 MANIFEST pins 声明",                                            "M4"),
    (r"被多个文件声明占用",                                                    "M5"),
    (r"target 冲突",                                                          "M6"),
    (r"文件不存在|无法读取",                                                  "R99"),
]
_RULE_COMPILED = [(re.compile(p), rid) for p, rid in RULE_TABLE]


def rule_of(msg):
    """消息 → 规则 ID。失配返回 R0（消息措辞被改动时单测立刻报警）。"""
    for rx, rid in _RULE_COMPILED:
        if rx.search(msg):
            return rid
    return "R0"


def cross_check(manifests, findings):
    """跨文件聚合（≥2 个 manifest 才跑）：
    - M5: 同一 GPIO 被多个文件声明占用（多组件工程的引脚冲突，单文件视角看不到）
    - M6: target 芯片互相冲突（一个工程只能面向一种目标芯片）"""
    if len(manifests) < 2:
        return
    pin_owner = {}
    targets = {}
    for p, mf in manifests.items():
        name = str(p)
        for n, _func in mf["pins"]:
            pin_owner.setdefault(n, set()).add(name)
        if mf.get("target"):
            targets.setdefault(mf["target"], set()).add(name)
    for n in sorted(pin_owner):
        owners = pin_owner[n]
        if len(owners) > 1:
            findings.append(("PROJECT(聚合)", 0, VIOL, "M5",
                             f"GPIO{n} 被多个文件声明占用 -> "
                             + "、".join(sorted(owners))
                             + "：复用引脚必须只在一个模块声明与初始化，其余模块仅引用"))
    if len(targets) > 1:
        findings.append(("PROJECT(聚合)", 0, VIOL, "M6",
                         "MANIFEST target 冲突: " + "、".join(
                             f"{t}（{'、'.join(sorted(ns))}）" for t, ns in sorted(targets.items()))
                         + "——同一工程只能面向一种目标芯片"))

# FromISR API（反向：任务上下文禁止）
FROMISR_API_RE = re.compile(r"\b([A-Za-z_]\w*FromISR)\s*\(")

# 真 ISR 内的阻塞/违规调用（调用形态：避免误伤同名的标识符/变量）
ISR_BLOCK_CALL_RE = re.compile(
    r"(?i)\b(vTaskDelay|vTaskDelayUntil|ets_delay_us|delay|delayMicroseconds|"
    r"printf|puts|sprintf|snprintf|scanf|gets|ESP_LOG[EWIDV])\s*\("
)
ISR_HEAP_RE = re.compile(r"\b(malloc|calloc|realloc|free)\s*\(")
ISR_NVS_RE = re.compile(r"\b(nvs_set_\w+|nvs_commit|nvs_erase(?:_key|_all)?)\s*\(")
ISR_WIFI_RE = re.compile(r"\besp_wifi_\w+\s*\(")
# BLE 协议栈调用：明确 BLE 命名（VIOL）与裸 ->notify（WARN，可能误伤自定义类）
ISR_BLE_RE = re.compile(
    r"\b(?:(?:Nim)?BLE\w+::|getAdvertising\s*\(|setBatteryLevel\s*\(|startServices\s*\()"
)
ISR_BLE_NOTIFY_RE = re.compile(r"(?:->|\.)\s*notify\s*\(")

TASKCB_BLOCK_RE = re.compile(
    r"(?i)\b(vTaskDelay|ets_delay_us|delay|delayMicroseconds)\s*\("
)

ARDUINO_BAN_CALL_RE = re.compile(r"(?i)\b(delay|delayMicroseconds|yield|vTaskDelay)\s*\(")

# ---- R12: legacy 驱动 API 弃用线（IDF 5.2+ 新驱动已定稳；坑 #101 家族）----
# 注意：#include "driver/i2c.h" 的引号字符串已被 neutralize 抹掉，角括号形式才可见；
# 调用点才是主证据（真实 legacy 用法必然出现这些调用）。
LEGACY_INCLUDE_RE = re.compile(
    r"#\s*include\s*<\s*(driver/(?:i2c|mcpwm|timer|rmt)\.h)\s*>"
)
LEGACY_CALL_RES = [
    re.compile(r"\bi2c_(?:param_config|driver_install|cmd_link_create|cmd_link_delete|"
               r"master_cmd_begin|master_write_to_device|master_read_from_device)\b"),
    re.compile(r"\bmcpwm_(?:gpio_setup|init)\b"),
    re.compile(r"\bpcnt_(?:unit_config|set_filter_value\w*)\b"),
    re.compile(r"\btimer_(?:init|start|stop|pause|set_alarm\w*|get_counter_value\w*)\b"),
    re.compile(r"\brmt_config\b"),
    re.compile(r"\badc[12]_config_(?:channel_atten|width)\b"),
]
# 新驱动对照：i2c→driver/i2c_master.h、timer→driver/gptimer.h、rmt→driver/rmt_tx.h、
# mcpwm→driver/mcpwm_prelude.h、pcnt→driver/pulse_cnt.h（pcnt_new_unit）、adc→esp_adc/adc_oneshot.h

# ---- R16: ESP-IDF 6.x 删除 / 弃用的旧名（仅 --idf-version 主版本 ≥ 6 时启用；坑 #424-#447、#465）----
# 取证口径（v6.1.1 源码树，头文件 + Kconfig）：
#   已删除 = 旧名在头文件里 0 命中 / 头文件不存在 / Kconfig 无定义（编译或链接必失败）；
#   已弃用 = 声明带 deprecated 属性，或整份头文件 #warning 弃用（v6.1.1 默认只告警）。
# 只收「5.3 常用」且逐名核对过的名字；改法只写同样核对过的新名，没核实的只给文档指针。
# 扩表前先查目标版本头文件：官方迁移指南里也有「列为改名但源码仍保留」的项——
# vTaskDelayUntil、esp_hmac_calculate、CONFIG_ESP_TASK_WDT_TIMEOUT_S 在 v6.1.1 都还在，不许收。
# 改完表跑 tests/test_r16_against_tree.py（拿完整源码树逐条复核；build.yml 的 idf-v6 job 每次都跑）。
# 它查出过的错：esp_sleep_enable_ext1_wakeup（6.1.1 没有 deprecated 属性，只是注释说将弃用）、
# legacy TWAI（没删，见下表「已弃用」）、twai_driver_delete（从来不存在，5.x 叫 twai_driver_uninstall）。
IDF6_REMOVED = [      # (正则, 改法) → VIOLATION
    (r"#\s*include\s*<\s*(driver/(?:adc|mcpwm|timer|i2s|pcnt|rmt|dac|temp_sensor|sigmadelta)\.h)",
     "6.0 拆分驱动，按外设换新头文件（references/idf-migration-v6.md §4.1）"),
    (r"#\s*include\s*<\s*((?:esp_spiram|esp_spi_flash|esp_log_internal)\.h)",
     "头文件搬家：esp_spiram.h→esp_psram.h、esp_spi_flash.h→spi_flash_mmap.h"),
    (r"#\s*include\s*<\s*((?:soc/)?soc_memory_types\.h)", "改 esp_memory_utils.h"),
    (r"#\s*include\s*<\s*(?:[\w/]+/)?intr_types\.h", "改 esp_intr_types.h"),
    (r"\besp_deep_sleep_enable_gpio_wakeup\b",
     "改 esp_sleep_enable_gpio_wakeup()（references/idf-migration-v6.md §3.6）"),
    (r"\bgpio_deep_sleep_wakeup_(?:enable|disable)\b",
     "改 esp_sleep_enable_gpio_wakeup()（references/idf-migration-v6.md §3.6）"),
    (r"\bxTaskGetAffinity\b", "改 xTaskGetCoreID()"),
    (r"\bxTaskGet(?:Idle|Current)TaskHandleForCPU\b", "改 …HandleForCore()"),
    (r"\bxQueueGenericReceive\b", "直接用 xQueueReceive / xQueuePeek / xQueueSemaphoreTake"),
    (r"\besp_log_buffer_(?:hex|char)\b", "改 ESP_LOG_BUFFER_HEX() / ESP_LOG_BUFFER_CHAR() 宏"),
    (r"\bledc_timer_set\b", "改 ledc_timer_config()"),
    (r"\buart_write_data\b", "改 uart_write_bytes()"),
    (r"\btcpip_adapter_\w+", "tcpip_adapter 组件已删除，改 esp_netif_init() / esp_netif_create_default_wifi_sta()"),
    (r"\bEXT_RAM_ATTR\b", "零初始化数据改 EXT_RAM_BSS_ATTR，其余用 heap_caps_malloc(SPIRAM)"),
    (r"\bUART_FIFO_LEN\b", "改 UART_HW_FIFO_LEN"),
    (r"\besp_wifi_config_espnow_rate\b", "改 esp_now_set_peer_rate_config()"),
    (r"\besp_wifi_(?:set|get)_ant(?:_gpio)?\b", "改 esp_phy_set_ant_gpio()"),
    (r"\besp_spp_init\b", "改 esp_spp_enhanced_init()"),
    (r"\besp_bt_dev_(?:set|get)_device_name\b",
     "已删除，按 references/idf-migration-v6.md §3.8 改"),
    (r"\besp_wifi_nan_(?:start|stop)\b", "已删除，按 references/idf-migration-v6.md §10 改"),
    (r"\besp_supp_dpp_event(?:_cb)?_t\b", "已删除，按 references/idf-migration-v6.md §10 改"),
    (r"\bWIFI_REASON_ASSOC_EXPIRE\b", "改 WIFI_REASON_AUTH_EXPIRE"),
    (r"\bWIFI_REASON_NOT_AUTHED\b", "改 WIFI_REASON_CLASS2_FRAME_FROM_NONAUTH_STA"),
    (r"\bWIFI_BW_HT(?:20|40)\b", "改 WIFI_BW20 / WIFI_BW40"),
    (r"\bgpio_iomux_(?:in|out)\b", "改 gpio_iomux_input() / gpio_iomux_output()"),
    (r"\b[sp]?sram_trans_align\b", "改 dma_burst_size（references/idf-migration-v6.md §4.4）"),
    (r"\bgdma_new_channel\b", "改 gdma_new_ahb_channel() / gdma_new_axi_channel()"),
    (r"\bi2s_port_t\b", "新 I2S 用 i2s_chan_handle_t（references/idf-migration-v6.md §4.3）"),
    (r"\besp_lcd_panel_disp_off\b", "已删除，按 references/idf-migration-v6.md §4.8 改"),
    (r"\bCONFIG_(?:FREERTOS|RINGBUF)_PLACE_FUNCTIONS_INTO_FLASH\b",
     "选项已删除，改开 CONFIG_FREERTOS_IN_IRAM（references/idf-migration-v6.md §3.5）"),
]
IDF6_DEPRECATED = [   # (正则, 改法) → WARNING（带 deprecated 属性，或整份头文件 #warning 弃用）
    (r"\besp_sleep_get_wakeup_cause\b", "改 esp_sleep_get_wakeup_causes()"),
    (r"\buart_(?:set|get)_wakeup_threshold\b", "改 uart_wakeup_setup()"),
    (r"\bpxTaskGetStackStart\b", "改 xTaskGetStackStart()"),
    (r"\bIP_EVENT_AP_STAIPASSIGNED\b", "改 IP_EVENT_ASSIGNED_IP_TO_CLIENT"),
    (r"\btwai_(?:driver_install|driver_uninstall|start|stop|transmit|receive|read_alerts|"
     r"reconfigure_alerts|initiate_recovery|get_status_info|clear_transmit_queue|clear_receive_queue)\b",
     "legacy 驱动带 #warning（CONFIG_TWAI_SUPPRESS_DEPRECATE_WARN 可压掉）；C5 / H4 / S31 "
     "不编译 twai.c，会链接失败，改 esp_twai.h 节点驱动（references/idf-migration-v6.md §4.6）"),
]
_IDF6_TABLES = ([(re.compile(p), h) for p, h in IDF6_REMOVED],
                [(re.compile(p), h) for p, h in IDF6_DEPRECATED])

# ---- R13: RS-485 手动 DE 方向控制时序（坑 #120 家族）----
# DE 引脚命名启发（token 匹配，大小写不敏感）：rs485_de_pin / DE_PIN / dir_pin 等
RS485_DE_TOKENS = {"rs485", "de", "dir"}
RS485_HW_MODE_MARK = "UART_MODE_RS485_HALF_DUPLEX"  # 硬件自动方向，无需手动 DE

# ---- EASYESP MANIFEST V1（C 注释内嵌声明块；stdlib 手解析，不引 PyYAML）----
MANIFEST_HEAD_RE = re.compile(
    r"/\*\s*===\s*EASYESP MANIFEST V1\s*===\s*(.*?)===\s*END MANIFEST\s*===\s*\*/", re.S
)
VALID_TARGETS = ("esp32", "esp32s3", "esp32c3")
# 芯片 GPIO 存在性（只查"存在/不引出"，strapping 与复用禁区由 gpio-pinout-guide.md 负责）：
#   esp32   经典: 0-19,21-23,25-27,32-39（20/24/28-31 物理不存在）
#   esp32s3: 0-21,26-48（22-25 flash/PSRAM 占用不引出 → WARN）
#   esp32c3: 0-21（11-17 flash、18/19 USB-JTAG → WARN）
TARGET_GPIO_RULES = {
    "esp32":   {"max": 39, "missing": {20, 24, 28, 29, 30, 31}, "warn": set()},
    "esp32s3": {"max": 48, "missing": set(), "warn": {22, 23, 24, 25}},
    "esp32c3": {"max": 21, "missing": set(), "warn": set(range(11, 20))},
}
# 代码侧 GPIO 使用证据：IDF 的 GPIO_NUM_n 枚举 + Arduino 首参为数字/引脚宏的调用
GPIO_NUM_RE = re.compile(r"\bGPIO_NUM_(\d+)\b")
ARDUINO_PIN_CALL_RES = [
    re.compile(r"\bpinMode\s*\(\s*(\w+)\s*,"),
    re.compile(r"\bdigitalWrite\s*\(\s*(\w+)\s*,"),
    re.compile(r"\bdigitalRead\s*\(\s*(\w+)\s*\)"),
    re.compile(r"\banalogRead\s*\(\s*(\w+)\s*\)"),
    re.compile(r"\banalogWrite\s*\(\s*(\w+)\s*,"),
    re.compile(r"\bledcAttach\s*\(\s*(\w+)\s*,"),
    re.compile(r"\bledcAttachPin\s*\(\s*(\w+)\s*,"),
    re.compile(r"\bledcWrite\s*\(\s*(?:\w+\s*,\s*)?(\w+)\s*\)"),
    re.compile(r"\btouchRead\s*\(\s*(\w+)\s*\)"),
    re.compile(r"\bdigitalPinToInterrupt\s*\(\s*(\w+)\s*\)"),
]
# GPIO 置位掩码证据：1ULL << n / 1UL << n / 1 << n（gpio_config/pin_bit_mask 惯用式）。
# 仅用于 M2 存在性核对：通用位标志也用 1<<n，进 M4 会误报"未声明"。
GPIO_BITMASK_RE = re.compile(r"\b1[Uu]?[Ll]{0,2}\s*<<\s*(\d+)\b")
# 值宏表：#define NAME 数字（引脚宏/栈深宏共用；用于把 pinMode(LED_PIN,..) 解析到编号）
DEFINE_RE = re.compile(r"(?m)^\s*#\s*define\s+([A-Za-z_]\w*)(?:\([^)\n]*\))?[ \t]+(.+?)(?=\n|$)")


def parse_manifest(raw_text):
    """从原始文本（neutralize 之前）解析 EASYESP MANIFEST V1 块；无则返回 None。"""
    m = MANIFEST_HEAD_RE.search(raw_text)
    if not m:
        return None
    info = {"line": raw_text.count("\n", 0, m.start()) + 1,
            "target": None, "track": None, "pins": [], "pins_lines": {}}
    for raw_line in m.group(1).splitlines():
        s = raw_line.strip()
        t = re.match(r"target:\s*(\S+)", s)
        if t:
            info["target"] = t.group(1)
            continue
        t = re.match(r"track:\s*(\S+)", s)
        if t:
            info["track"] = t.group(1)
            continue
        if s.startswith("- "):
            g = re.search(r"gpio:\s*(\d+)", s)
            if g:
                n = int(g.group(1))
                f = re.search(r"func:\s*([A-Za-z_][\w-]*)", s)
                info["pins"].append((n, f.group(1) if f else ""))
                info["pins_lines"].setdefault(n, []).append(s)
    return info


def blank_keep_newlines(match):
    return re.sub(r"[^\n]", " ", match.group(0))


# 统一词法扫描：注释/字符串/字符在同一遍内按最左优先交替匹配。
# 顺序处理（先字符串后字符）时 char c='"' 的引号会被当成字符串起点，与后续
# ESP_LOGI("t" 的开引号配成假字符串，把中间的 vTaskDelay/ESP_LOGI 全部抹白
# （实锤：R3/R4/R5 同时静默）。交替匹配让每个 token 从其真实起点消费。
NEUTRALIZE_TOKEN_RE = re.compile(
    r"/\*.*?\*/"                     # /* ... */ 块注释
    r"|//[^\n]*"                     # // 行注释
    r"|\"(?:\\.|[^\"\\\n])*\""       # "..." 字符串（\续行经 \\. 消费）
    r"|'(?:\\.|[^'\\\n])*'",         # '...' 字符字面量
    re.S,
)


def neutralize(text):
    """注释/字符串/字符字面量统一替换为等长空白，保留行号与偏移。"""
    return NEUTRALIZE_TOKEN_RE.sub(blank_keep_newlines, text)


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def match_brace(s, open_idx):
    depth = 0
    for i in range(open_idx, len(s)):
        if s[i] == "{":
            depth += 1
        elif s[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    return len(s) - 1


def match_paren(s, open_idx):
    depth = 0
    for i in range(open_idx, len(s)):
        if s[i] == "(":
            depth += 1
        elif s[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return len(s) - 1


def split_top_args(s):
    """按顶层逗号拆分实参列表文本。"""
    args, depth, cur = [], 0, []
    for ch in s:
        if ch in "(<[":
            depth += 1
        elif ch in ")>]":
            depth -= 1
        if ch == "," and depth == 0:
            args.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if cur:
        args.append("".join(cur))
    return args


def collect_esp_event_handlers(text):
    """esp_event_handler_register(base, id, handler, arg) 与
    esp_event_handler_register_with(loop, base, id, handler, arg) 的 handler
    分别是第 3/4 个实参。旧正则 `[^;]*?,\\s*&?(ident)` 抓到的是第一个逗号后的
    事件 ID（如 WIFI_EVENT_STA_START），导致铁律 B 对 esp_event 处理器完全空转。"""
    out = set()
    for m in re.finditer(r"\besp_event_handler_register(?:_with)?\s*\(", text):
        op = m.end() - 1
        cp = match_paren(text, op)
        args = split_top_args(text[op + 1: cp])
        idx = 3 if "_with" in m.group(0) else 2
        if len(args) > idx:
            h = re.fullmatch(r"\s*&?\s*([A-Za-z_]\w*)\s*", args[idx])
            if h and h.group(1) != "NULL":
                out.add(h.group(1))
    return out


def in_spans(pos, spans):
    return any(a <= pos <= b for a, b in spans)


def collect_globals(text):
    """收集本文件非 extern 的文件级全局定义：[(name, is_volatile, line)]。
    只扫函数体之外的区间（避免误收形参/局部变量）；main() 用它建全工程表，
    analyze() 用它取本文件定义——跨文件 ISR/全局配对由此可行（V1）。"""
    spans = sorted((m.start(), match_brace(text, m.end() - 1))
                   for m in FUNC_RE.finditer(text))
    out = []
    prev = 0
    for s, e in spans:
        seg = text[prev:s]
        for dm in DECL_RE.finditer(seg):
            if dm.group(0).lstrip().startswith("extern"):
                continue
            out.append((dm.group("name"), bool(dm.group("vol")),
                        line_of(text, prev + dm.start("name"))))
        prev = e + 1
    for dm in DECL_RE.finditer(text[prev:]):
        if dm.group(0).lstrip().startswith("extern"):
            continue
        out.append((dm.group("name"), bool(dm.group("vol")),
                    line_of(text, prev + dm.start("name"))))
    return out


def analyze(path, text, findings, project):
    fname = path.name

    def add(line, level, msg):
        findings.append((fname, line, level, rule_of(msg), msg))

    # ---- 函数与全局变量收集 ----
    funcs = []
    for m in FUNC_RE.finditer(text):
        open_idx = m.end() - 1
        close_idx = match_brace(text, open_idx)
        funcs.append({
            "name": m.group("name"),
            "params": m.group("params"),
            "sig": text[m.start(): open_idx],
            "start": m.start(),
            "open": open_idx,
            "close": close_idx,
            "body": text[open_idx + 1: close_idx],
        })

    spans = sorted((f["start"], f["close"]) for f in funcs)
    globals_list = collect_globals(text)  # 本文件定义；跨文件查 project["globals"]
    # 值宏表（本文件）：#define NAME 数字 —— 引脚宏（V5）与栈深宏（R9）解析
    num_macros = {}
    for dm in DEFINE_RE.finditer(text):
        nv = dm.group(2).strip()
        if re.fullmatch(r"\d+", nv):
            num_macros[dm.group(1)] = int(nv)

    # ---- ISR / 任务回调分类 ----
    reg_gpio = set()
    reg_attach = set()
    reg_uart = set()
    reg_gptimer = set()
    for r in REGISTRATION_RES[:1]:
        reg_gpio |= set(r.findall(text))
    for r in REGISTRATION_RES[1:2]:
        reg_attach |= set(r.findall(text))
    for r in REGISTRATION_RES[2:3]:
        reg_uart |= set(r.findall(text))
    for r in REGISTRATION_RES[3:]:
        reg_gptimer |= set(r.findall(text))
    registered = reg_gpio | reg_attach | reg_uart | reg_gptimer
    task_cbs = set()
    for r in TASKCB_REGISTRATION_RES:
        task_cbs |= set(r.findall(text))
    task_cbs |= collect_esp_event_handlers(text)

    def is_true_isr(f):
        n = f["name"]
        if "IRAM_ATTR" in f["sig"]:
            return True
        if re.search(r"(?i)(isr|irq)", n):
            # 排除初始化/管理类函数（button_isr_init、gpio_isr_service_install 等不是中断处理函数）
            if re.search(r"(?i)(_init|_install|_setup|_register|_enable|_disable|_config|_add|_remove|_create|_attach)$", n):
                pass
            else:
                return True
        if n in registered:
            return True
        return False

    isr_funcs = [f for f in funcs if is_true_isr(f)]
    # BLE 回调类方法（经典 BLE/NimBLE 的 onConnect/onDisconnect/onWrite 等）按名字识别：
    # C++ 里 setCallbacks(&obj) 注册的是对象，回调函数名在类定义中，注册点不可见。
    # 并入 task_cbs，使 R3 反向豁免与 R7/R8 任务检查与其余任务回调一致。
    TASKCB_NAME_RE = re.compile(
        r"(?i)^on_(?:connect|disconnect|write|read|notify)$|^on(?:Connect|Disconnect|Write|Read|Notify)$")
    task_cbs |= {f["name"] for f in funcs if TASKCB_NAME_RE.match(f["name"])}
    cb_funcs = [f for f in funcs if f["name"] in task_cbs and not is_true_isr(f)]
    isr_spans = [(f["open"], f["close"]) for f in isr_funcs]
    isr_names = {f["name"] for f in isr_funcs}

    # 去重（同函数可能既 IRAM_ATTR 又被注册）
    seen = set()
    isr_funcs = [f for f in isr_funcs if not (f["name"] in seen or seen.add(f["name"]))]

    # ---- R1: 注册 ISR 的 IRAM_ATTR ----
    iram_service = re.search(r"\bgpio_install_isr_service\s*\(\s*[^)]*ESP_INTR_FLAG_IRAM", text)
    attach_reg = bool(re.search(r"\battachInterrupt\s*\(", text))
    for f in isr_funcs:
        if "IRAM_ATTR" in f["sig"]:
            continue
        line = line_of(text, f["start"])
        if f["name"] in reg_attach and attach_reg:
            add(line, VIOL,
                f"attachInterrupt 注册的 ISR '{f['name']}' 缺少 IRAM_ATTR：Arduino core 运行期"
                "会断言崩溃（Cache disabled but cached memory region access），ISR 必须 IRAM_ATTR")
        elif f["name"] in reg_gpio and iram_service:
            add(line, VIOL,
                f"gpio_install_isr_service(ESP_INTR_FLAG_IRAM) 下注册的 ISR '{f['name']}' "
                "缺少 IRAM_ATTR：flash 写期间 cache 被禁用，非 IRAM ISR 触发即 crash")
        elif f["name"] in registered or any("IRAM" in fl for fl in project["flags"]):
            add(line, WARN,
                f"ISR '{f['name']}' 缺少 IRAM_ATTR：若可能挂 ESP_INTR_FLAG_IRAM 或在 flash "
                "操作窗口触发，必须放 IRAM；确认过不会的才可接受")

    # ---- R2/R3/R4/R5: 真 ISR 纪律 ----
    for f in isr_funcs:
        body = f["body"]
        line0 = line_of(text, f["start"])
        calls = set(re.findall(r"([A-Za-z_]\w*)\s*\(", body))
        used = set(re.findall(r"[A-Za-z_]\w*", body)) - calls - KEYWORDS
        # R2 volatile（调用点行号）
        local_g = {g_name for g_name, _, _ in globals_list}
        for g_name, g_vol, g_line in globals_list:
            if g_name in used and not g_vol:
                um = re.search(r"\b%s\b" % re.escape(g_name), body)
                uline = line_of(text, f["open"] + 1 + um.start()) if um else line0
                add(uline, VIOL,
                    f"ISR '{f['name']}' 访问了非 volatile 全局变量 '{g_name}'"
                    f"（声明于本文件第 {g_line} 行）：与中断共享的变量必须 volatile")
        # R2 跨文件：定义在其他文件、本文件 ISR 访问的非 volatile 全局（V1 修复）
        proj_globals = project.get("globals", {})
        for g_name in sorted(used - local_g):
            hits = proj_globals.get(g_name)
            if hits and not all(gv for _, _, gv in hits):
                um = re.search(r"\b%s\b" % re.escape(g_name), body)
                uline = line_of(text, f["open"] + 1 + um.start()) if um else line0
                src = "、".join(f"{fn}:{ln}" for fn, ln, _ in hits)
                add(uline, VIOL,
                    f"ISR '{f['name']}' 访问了非 volatile 全局变量 '{g_name}'"
                    f"（定义于 {src}，跨文件）：与中断共享的变量必须 volatile")
        # R3 FromISR（调用点行号）
        for cm in re.finditer(r"\b([A-Za-z_]\w*)\s*\(", body):
            cname = cm.group(1)
            if cname not in RTOS_TASK_API_MAP:
                continue
            cline = line_of(text, f["open"] + 1 + cm.start())
            repl = RTOS_TASK_API_MAP[cname]
            if repl is None:
                add(cline, VIOL,
                    f"ISR '{f['name']}' 调用 '{cname}()'：无 FromISR 版本，"
                    "中断内禁止延时/阻塞/建任务，应置标志由任务处理")
            else:
                add(cline, VIOL,
                    f"ISR '{f['name']}' 调用了任务级 API '{cname}()'："
                    f"必须改用 '{repl}()'，并配合 portYIELD_FROM_ISR(woken)")
        # R4/R5 阻塞/堆/NVS/WiFi
        for cm in ISR_BLOCK_CALL_RE.finditer(body):
            add(line_of(text, f["open"] + 1 + cm.start()), VIOL,
                f"ISR '{f['name']}' 内调用阻塞/打印 '{cm.group(1)}'：中断内禁止延时/printf/ESP_LOG/忙等")
        # V3 修复：宏封装的阻塞调用（#define LOG_IT(x) printf(x) 绕过字面匹配）
        for cm in re.finditer(r"\b([A-Za-z_]\w*)\s*\(", body):
            if cm.group(1) in project.get("blocking_macros", set()):
                add(line_of(text, f["open"] + 1 + cm.start()), VIOL,
                    f"ISR '{f['name']}' 调用宏 '{cm.group(1)}'（宏体含阻塞/打印调用）："
                    "中断内禁止延时/printf/忙等——请展开核对宏定义")
        for hm in ISR_HEAP_RE.finditer(body):
            add(line_of(text, f["open"] + 1 + hm.start()), VIOL,
                f"ISR '{f['name']}' 内使用动态内存 '{hm.group(1)}()'：中断内禁止堆操作")
        for nm in ISR_NVS_RE.finditer(body):
            add(line_of(text, f["open"] + 1 + nm.start()), VIOL,
                f"ISR '{f['name']}' 内写 NVS '{nm.group(1)}()'：flash 写会禁用 cache，"
                "与 IRAM ISR 互斥，必须置标志由任务处理")
        for wm in ISR_WIFI_RE.finditer(body):
            add(line_of(text, f["open"] + 1 + wm.start()), VIOL,
                f"ISR '{f['name']}' 内调用 '{wm.group(0).rstrip('(')}'：esp_wifi API 不可在中断内调用")
        # R4 BLE：协议栈跑在 BLE/主机任务，中断内禁调
        for bm in ISR_BLE_RE.finditer(body):
            add(line_of(text, f["open"] + 1 + bm.start()), VIOL,
                f"ISR '{f['name']}' 内调用 BLE API '{bm.group(0).rstrip('(')}'："
                "BLE 协议栈运行在任务上下文，中断内禁调——置标志由任务处理")
        for bn in ISR_BLE_NOTIFY_RE.finditer(body):
            add(line_of(text, f["open"] + 1 + bn.start()), WARN,
                f"ISR '{f['name']}' 内出现 '->notify('：若是 BLE 特征通知，中断内禁调；"
                "自定义类请确认无阻塞")
        # R5 临界区变体
        for pm in re.finditer(r"\bport(ENTER|EXIT)_CRITICAL\s*\(", body):
            add(line_of(text, f["open"] + 1 + pm.start()), VIOL,
                f"ISR '{f['name']}' 内用了 port{pm.group(1)}_CRITICAL：中断侧必须用 "
                f"port{pm.group(1)}_CRITICAL_ISR")
        # while 轮询
        for wm in re.finditer(r"\bwhile\s*\(", body):
            op2 = wm.end() - 1
            cp2 = match_paren(body, op2)
            cond2 = body[op2 + 1: cp2].strip()
            if cond2 in ("1", "0", "!0", "true"):
                continue
            add(line_of(text, f["open"] + 1 + wm.start()), WARN,
                f"ISR '{f['name']}' 内存在 while 轮询：请确认为事件驱动或有时限保证")

    # ---- R5 反向: 任务上下文用 _ISR 临界区 ----
    for f in funcs:
        if f["name"] in isr_names:
            continue
        for pm in re.finditer(r"\bport(ENTER|EXIT)_CRITICAL_ISR\s*\(", f["body"]):
            add(line_of(text, f["open"] + 1 + pm.start()), VIOL,
                f"任务函数 '{f['name']}' 内用了 port{pm.group(1)}_CRITICAL_ISR：任务侧必须用 "
                f"port{pm.group(1)}_CRITICAL")

    # ---- R3 反向: 任务上下文用 FromISR ----
    for f in funcs:
        if f["name"] in isr_names or f["name"] in task_cbs:
            continue
        for fm in FROMISR_API_RE.finditer(f["body"]):
            add(line_of(text, f["open"] + 1 + fm.start()), VIOL,
                f"任务函数 '{f['name']}' 调用 '{fm.group(1)}()'：FromISR API 只能在中断上下文调用")

    # ---- R6: portYIELD_FROM_ISR 用法 ----
    for m in re.finditer(r"\bportYIELD_FROM_ISR\s*\(\s*\)", text):
        add(line_of(text, m.start()), VIOL,
            "portYIELD_FROM_ISR() 缺参数：ESP32 上必须传入 woken 变量——"
            "portYIELD_FROM_ISR(xHigherPriorityTaskWoken)")
    for m in re.finditer(r"\bportEND_SWITCHING_ISR\s*\(", text):
        add(line_of(text, m.start()), WARN,
            "portEND_SWITCHING_ISR 是其他移植层的写法：ESP32 惯用 portYIELD_FROM_ISR(woken)")

    # ---- R7: 硬件等待循环必须带超时（任务上下文）----
    for m in re.finditer(r"\bwhile\s*\(", text):
        if in_spans(m.start(), isr_spans):
            continue
        op = m.end() - 1
        cp = match_paren(text, op)
        cond = text[op + 1: cp]
        if re.fullmatch(r"\s*(1|0|!0|true)\s*", cond):
            continue  # 主循环 while(1) 属正常设计
        if not re.search(r"\w+\s*\(", cond):
            continue  # 条件不含函数调用（如 while(!done)）交给人判断，弱提示
        j = cp + 1
        while j < len(text) and text[j].isspace():
            j += 1
        if j < len(text) and text[j] == "{":
            body = text[j: match_brace(text, j) + 1]
        else:
            se = text.find(";", j)
            body = text[j: se + 1] if se != -1 else ""
        timeout_evidence = ("--" in cond + body or "-=" in cond + body
                            or "esp_timer_get_time" in cond + body
                            or "vTaskDelay" in body or "timeout" in cond.lower())
        if not timeout_evidence:
            add(line_of(text, m.start()), WARN,
                "硬件等待循环未见超时退出：每个等待必须有超时与失败分支"
                "（esp_timer_get_time 界限 / i2c xfer_timeout_ms / uart timeout_ms）")

    # ---- R8: 任务代码动态内存（ESP32 允许初始化期分配；ISR/周期路径禁止）----
    for f in funcs:
        if f["name"] in isr_names:
            continue  # ISR 内已按 VIOLATION 报过
        if f["name"] in task_cbs:
            continue  # 回调内在下面 B 规则报
        for hm in ISR_HEAP_RE.finditer(f["body"]):
            add(line_of(text, f["open"] + 1 + hm.start()), WARN,
                f"'{f['name']}' 内使用动态内存 '{hm.group(1)}()'：只允许初始化期一次性分配；"
                "周期路径/DMA 缓冲必须静态或 heap_caps_malloc 指定 caps")

    # ---- R9: 任务栈深度（单位是字节！STM32 words 惯性高危）----
    for m in re.finditer(r"\bxTaskCreate(?:PinnedToCore)?\s*\(", text):
        op = m.end() - 1
        cp = match_paren(text, op)
        args = split_top_args(text[op + 1: cp])
        if len(args) < 3:
            continue
        stack_txt = args[2].strip()
        # 宏名解析：#define STACK_SIZE 4096 → 4096（V5 值宏表复用）
        macro_hit = re.fullmatch(r"([A-Za-z_]\w*)", stack_txt)
        resolved = str(num_macros[macro_hit.group(1)]) if (
            macro_hit and macro_hit.group(1) in num_macros) else stack_txt
        num = re.fullmatch(r"(\d+)U?L?", resolved)
        line = line_of(text, m.start())
        if num:
            n = int(num.group(1))
            if n < 512:
                add(line, VIOL,
                    f"xTaskCreate* 栈深度 {n}：ESP32 栈单位是字节（STM32 是字，迁移惯性会溢出）——"
                    "最小 2048 字节起步，printf/ESP_LOG 路径 3072+")
            elif n < 2048:
                add(line, WARN,
                    f"xTaskCreate* 栈深度 {n} 字节偏小：建议 2048 起步；"
                    "交付前用 uxTaskGetStackHighWaterMark 复核并说明")
        elif not re.fullmatch(r"[+\-*/()\d\sUuLl]+", stack_txt):
            # 非字面量（变量/函数调用/复杂表达式）：无法静态核对，显式要求人工
            add(line, WARN,
                f"xTaskCreate* 栈深度参数 '{stack_txt}' 非字面量：静态检查无法核对字节数，"
                "请人工确认 ≥2048 字节（ESP32 栈单位是字节）")

    # ---- R10: NVS 先于 WiFi（工程级）----
    for m in re.finditer(r"\besp_wifi_init\s*\(", text):
        if not project["has_nvs_init"]:
            add(line_of(text, m.start()), VIOL,
                "调用 esp_wifi_init 但全工程未见 nvs_flash_init()：WiFi 的校准/配置数据存 NVS，"
                "必须先初始化（含 NO_FREE_PAGES erase→retry 范式，见 peripheral-recipes.md §9）")
    # NVS 写后 commit
    if re.search(r"\bnvs_set_\w+\s*\(", text) and not re.search(r"\bnvs_commit\s*\(", text):
        add(1, WARN, "本文件有 nvs_set_* 写入但未见 nvs_commit()：NVS 写必须 commit 才落盘")

    # ---- R11: Arduino 轨专项 ----
    for m in re.finditer(r"\bICACHE_RAM_ATTR\b", text):
        add(line_of(text, m.start()), VIOL,
            "ICACHE_RAM_ATTR 是废弃写法（IDF 亦无此宏）：改用 IRAM_ATTR")
    is_arduino = path.suffix == ".ino" or any(f["name"] in ("setup", "loop") for f in funcs)
    if is_arduino:
        loop_fn = next((f for f in funcs if f["name"] == "loop"), None)
        if loop_fn:
            if re.search(r"\bwhile\s*\(\s*(1|true)\s*\)|\bfor\s*\(\s*;;\s*\)", loop_fn["body"]):
                add(line_of(text, loop_fn["start"]), VIOL,
                    "loop() 内出现 while(1)/for(;;)：loop() 本身就是循环体，内层死循环会饿死 "
                    "IDLE 触发 Task WDT；长忙等至少要 delay(1)/yield() 让出")
            has_block_call = bool(re.search(r"\bwhile\s*\(", loop_fn["body"])) and \
                not ARDUINO_BAN_CALL_RE.search(loop_fn["body"])
            if has_block_call:
                add(line_of(text, loop_fn["start"]), WARN,
                    "loop() 有 while 轮询但未见 delay/yield/vTaskDelay：必须让出，"
                    "防 loopTask 触发看门狗")
        if re.search(r"\bledcSetup\s*\(|\bledcAttachPin\s*\(", text):
            add(1, WARN,
                "检测到 ledcSetup/ledcAttachPin（core 2.x API）：arduino-esp32 3.x 已改为 "
                "ledcAttach(pin,freq,res)+ledcWrite(pin,duty)，按已装 core 大版本核对"
                "（见 references/arduino-track.md 迁移表）")

    # ---- R12: legacy 驱动 API（坑 #101 家族；WARN 按文件汇总一条）----
    legacy_hits = []
    im = LEGACY_INCLUDE_RE.search(text)
    if im:
        legacy_hits.append((im.start(), im.group(1)))
    for lr in LEGACY_CALL_RES:
        for cm in lr.finditer(text):
            legacy_hits.append((cm.start(), cm.group(0)))
    if legacy_hits:
        legacy_hits.sort()
        names = []
        for _, n in legacy_hits:
            if n not in names:
                names.append(n)
        add(line_of(text, legacy_hits[0][0]), WARN,
            "检测到 legacy 驱动 API：" + "、".join(names[:6])
            + (" 等" if len(names) > 6 else "")
            + "——IDF 5.2+ 新驱动已定稳（i2c→driver/i2c_master.h、timer→gptimer.h、"
              "rmt→rmt_tx.h、mcpwm→mcpwm_prelude.h、pcnt→pulse_cnt.h、"
              "adc→esp_adc/adc_oneshot.h）：新代码一律用新 API（坑 #101，对照 "
              "references/peripheral-recipes.md / esp-idf-basics.md）")

    # ---- R16: ESP-IDF 6.x 删除 / 弃用的旧名（默认关闭；--idf-version 主版本 ≥ 6 才查）----
    # 同一名字一处一处地报没有信息量：每个名字只报首次出现，两档（删除=VIOLATION，弃用=WARNING）。
    if project.get("idf_major", 0) >= 6:
        for level, table in zip((VIOL, WARN), _IDF6_TABLES):
            hits = {}                      # 名字 -> (首次位置, 改法)
            for rx, hint in table:
                for m in rx.finditer(text):
                    # include 类的正则带捕获组（头文件路径），其余用整个匹配
                    name = re.sub(r"\s+", "", m.group(1) if m.lastindex else m.group(0))
                    if name not in hits:
                        hits[name] = (m.start(), hint)
            for name, (pos, hint) in sorted(hits.items(), key=lambda kv: kv[1][0]):
                add(line_of(text, pos), level,
                    ("IDF 6.x 已删除" if level == VIOL else "IDF 6.x 已弃用")
                    + f" `{name}`：{hint}"
                    + ("（v6.1.1 默认只告警，不中断编译）" if level == WARN else ""))

    # ---- R13: RS-485 手动 DE 时序（坑 #120：write_bytes 只入队，DE 早拉低截尾）----
    if RS485_HW_MODE_MARK not in text:
        for f in funcs:
            body = f["body"]
            wr = re.search(r"\buart_write_bytes\s*\(", body)
            if not wr or "uart_wait_tx_done" in body:
                continue
            for dm in re.finditer(r"\bgpio_set_level\s*\(", body):
                if dm.start() < wr.start():
                    continue
                op = dm.end() - 1
                cp = match_paren(body, op)
                args = split_top_args(body[op + 1: cp])
                if len(args) < 2 or args[1].strip() != "0":
                    continue
                tokens = {t.lower() for t in re.split(r"[^A-Za-z0-9]+", args[0]) if t}
                if tokens & RS485_DE_TOKENS:
                    add(line_of(text, f["open"] + 1 + dm.start()), VIOL,
                        f"'{f['name']}' 中 uart_write_bytes 后未 uart_wait_tx_done 就把 DE"
                        f"（{args[0].strip()}）拉低：uart_write_bytes 只是把数据入队就返回，"
                        "末尾字节还没移出移位寄存器，DE 一低接收方读到截断帧（坑 #120）。"
                        "先 uart_wait_tx_done(UART_NUM_x, pdMS_TO_TICKS(100)) 再拉低 DE，"
                        "或改 UART_MODE_RS485_HALF_DUPLEX 由硬件自动控制方向")
                    break

    # ---- 铁律 B: 任务上下文回调禁阻塞 ----
    for f in cb_funcs:
        for bm in TASKCB_BLOCK_RE.finditer(f["body"]):
            add(line_of(text, f["open"] + 1 + bm.start()), VIOL,
                f"回调 '{f['name']}'（esp_timer/esp_event/ESP-NOW/BLE setCallbacks/WiFi.onEvent "
                f"等任务上下文）内阻塞 '{bm.group(1)}()'：回调只做短处理，长活置标志/发通知转任务处理")
        for hm in ISR_HEAP_RE.finditer(f["body"]):
            add(line_of(text, f["open"] + 1 + hm.start()), VIOL,
                f"回调 '{f['name']}' 内使用动态内存：回调路径禁止堆操作")

    # ---- M 系列: EASYESP MANIFEST V1 声明核对（无 manifest 则跳过）----
    mf = project.get("manifests", {}).get(path)
    if mf:
        if mf["target"] not in VALID_TARGETS:
            add(mf["line"], VIOL,
                f"MANIFEST target '{mf['target']}' 非法：必须是 esp32/esp32s3/esp32c3 之一"
                "（target 必须与 idf.py set-target / 实际芯片一致）")
        # 代码侧实际使用的 GPIO 集合：枚举 + Arduino 调用（数字/引脚宏均解析）
        used = {int(x) for x in GPIO_NUM_RE.findall(text)}
        for pin_re in ARDUINO_PIN_CALL_RES:
            for tok in pin_re.findall(text):
                if tok.isdigit():
                    used.add(int(tok))
                elif tok in num_macros:
                    used.add(num_macros[tok])
        # 1ULL<<n 位掩码证据：仅用于 M2 存在性（通用位标志也用 1<<n，进 M4 会误报）
        mask_pins = {int(x) for x in GPIO_BITMASK_RE.findall(text)}
        if mf["target"] in TARGET_GPIO_RULES:
            rule = TARGET_GPIO_RULES[mf["target"]]
            for n in sorted(used | mask_pins):
                pm = (re.search(r"\bGPIO_NUM_%d\b" % n, text)
                      or re.search(r"\b1[Uu]?[Ll]{0,2}\s*<<\s*%d\b" % n, text))
                line = line_of(text, pm.start()) if pm else mf["line"]
                if n > rule["max"] or n in rule["missing"]:
                    add(line, VIOL,
                        f"GPIO{n} 在 {mf['target']} 上不存在（编号上限 GPIO{rule['max']}，"
                        "各芯片编号集不同）：核对照 chip-family-notes.md / gpio-pinout-guide.md")
                elif n in rule["warn"]:
                    add(line, WARN,
                        f"GPIO{n} 在 {mf['target']} 上属 flash/USB 专用或受限引脚"
                        "（如 C3 11-17 flash、18/19 USB-JTAG；S3 22-25 不引出）：核对引脚禁区表后再用")
        dup = sorted(n for n, ls in mf["pins_lines"].items() if len(ls) > 1)
        if dup:
            add(mf["line"], VIOL,
                f"MANIFEST pins 中 GPIO {', '.join(map(str, dup))} 被声明多次："
                "一个引脚一个功能，冲突分配先改设计再改表")
        if mf["pins"]:
            declared = {n for n, _ in mf["pins"]}
            undeclared = sorted(used - declared)
            if undeclared:
                add(mf["line"], WARN,
                    f"代码使用 GPIO {', '.join(map(str, undeclared))} 但未在 MANIFEST pins 声明："
                    "常见调用形式（GPIO_NUM_n/Arduino 引脚 API/引脚宏）已核对；"
                    "经变量间接传脚或非常规 API 的用法请人工复核，分配表应是单一事实源")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(description="ESP32 生成代码工程纪律检查（启发式）")
    ap.add_argument("files", nargs="*", help="要检查的 .c/.ino/.cpp/.h 文件（多文件工程请一起传入）")
    ap.add_argument("--dir", help="递归检查该目录下所有 .c/.ino/.cpp/.h")
    ap.add_argument("--format", choices=("text", "json"), default="text",
                    help="text=人读（默认）；json=机器读（规则 ID/行号/级别结构化输出）")
    ap.add_argument("--idf-version", default="5.3",
                    help="目标 ESP-IDF 版本（5.3 / 6.1 / v6.1.1）。主版本 ≥ 6 时加查 R16：被 6.x "
                         "删除或弃用的旧名（默认 5.3 = 不查，与既有基线一致）")
    args = ap.parse_args(argv)
    vm = re.match(r"\s*[vV]?(\d+)(?:\.(\d+))?", args.idf_version)
    if not vm:
        ap.error("--idf-version 格式不对，示例：5.3 / 6.1 / v6.1.1")
    idf_major = int(vm.group(1))
    idf_version = args.idf_version.strip()

    exts = (".c", ".ino", ".cpp", ".h")
    paths = [Path(p) for p in args.files]
    if args.dir:
        paths.extend(sorted(p for p in Path(args.dir).rglob("*") if p.suffix in exts))
    if not paths:
        ap.error("请提供至少一个 .c/.ino/.cpp/.h 文件或 --dir 目录")

    SKIP_DIR_PARTS = ("build", "managed_components", ".pio", "third_party",
                      "middlewares", "libraries", "dependencies")
    to_check = []
    skipped = 0
    missing = []                       # (显示名, 提示) —— 打错的文件名必须可见，不能静默丢弃
    for p in paths:
        if args.dir and any(part.lower() in SKIP_DIR_PARTS for part in p.parts):
            skipped += 1
            continue
        if not p.is_file():
            missing.append((str(p), f"文件不存在，已跳过：{p}"))
            continue
        to_check.append(p)
    if not to_check:
        # V6 修复：json 模式下"无文件"也必须输出 JSON（机器契约不能碎成纯文本）
        if args.format == "json":
            print(json.dumps({
                "validator_version": VALIDATOR_VERSION,
                "idf_version": idf_version,
                "files_checked": 0, "skipped": skipped, "violations": 0,
                "warnings": len(missing), "result": "NOFILES",
                "findings": [{"file": f, "line": 0, "level": WARN, "rule": "R99", "message": msg}
                             for f, msg in missing],
            }, ensure_ascii=False, indent=2))
        else:
            print("结果: 无可检查文件")
            for f, msg in missing:
                print(f"  行0     [{WARN}] [R99] {msg}")
        return 2

    texts = {}
    manifests = {}
    findings = []                      # 逐文件累积：读失败警告不得被后续文件覆盖或吞掉
    for p in to_check:
        try:
            raw = p.read_text(encoding="utf-8", errors="replace")
            mf = parse_manifest(raw)  # 必须在 neutralize 之前：manifest 位于注释内，抹白后不可见
            if mf:
                manifests[p] = mf
            texts[p] = neutralize(raw)
        except OSError as exc:
            findings.append((str(p), 0, WARN, "R99", f"无法读取：{exc}"))
            texts[p] = ""

    # 工程级事实：NVS 初始化是否存在于任意被检查文件
    combined = "\n".join(texts.values())
    # 全工程全局定义表（V1）：name -> [(文件名, 行号, is_volatile)]
    project_globals = {}
    for p, t in texts.items():
        for name, vol, ln in collect_globals(t):
            project_globals.setdefault(name, []).append((p.name, ln, vol))
    # 全工程阻塞宏表（V3）：#define 宏体含阻塞/打印调用 → 宏名
    blocking_macros = set()
    for t in texts.values():
        for dm in DEFINE_RE.finditer(t):
            if ISR_BLOCK_CALL_RE.search(dm.group(2)):
                blocking_macros.add(dm.group(1))
    project = {
        "has_nvs_init": bool(re.search(r"\bnvs_flash_init\s*\(", combined)),
        "flags": set(re.findall(r"\bESP_INTR_FLAG_\w+", combined)),
        "manifests": manifests,
        "globals": project_globals,
        "blocking_macros": blocking_macros,
        "idf_major": idf_major,
    }

    for fname, msg in missing:
        findings.append((fname, 0, WARN, "R99", msg))
    checked = 0
    for p, text in texts.items():
        checked += 1
        analyze(p, text, findings, project)
    cross_check(manifests, findings)

    n_v = sum(1 for x in findings if x[2] == VIOL)
    n_w = sum(1 for x in findings if x[2] == WARN)
    result = "FAIL" if n_v else ("NOFILES" if checked == 0 else "PASS")

    if args.format == "json":
        print(json.dumps({
            "validator_version": VALIDATOR_VERSION,
            "idf_version": idf_version,
            "files_checked": checked,
            "skipped": skipped,
            "violations": n_v,
            "warnings": n_w,
            "result": result,
            "findings": [{"file": f, "line": line, "level": level, "rule": rid, "message": msg}
                         for f, line, level, rid, msg in findings],
        }, ensure_ascii=False, indent=2))
        return {"FAIL": 1, "PASS": 0}.get(result, 2)

    by_file = {}
    for f, line, level, rid, msg in findings:
        by_file.setdefault(f, []).append((line, level, rid, msg))
    for f in sorted(by_file):
        print(f"[{f}]")
        for line, level, rid, msg in sorted(by_file[f]):
            print(f"  行{line:<5} [{level}] [{rid}] {msg}")
    print(f"-- 检查文件: {checked}  违规(VIOLATION): {n_v}  警告(WARNING): {n_w} --")
    if idf_major >= 6:
        print(f"-- 目标 ESP-IDF {idf_version}：已按 6.x 口径加查 R16（被删除 / 弃用的旧名）--")
    if skipped:
        print(f"-- 已跳过厂商/产物目录文件: {skipped}（不参与纪律检查）--")
    if checked == 0:
        print("结果: 无可检查文件")
        return 2
    if n_v:
        print("结果: FAIL —— 存在 VIOLATION，全部修复后才能交付")
        return 1
    print("结果: PASS —— 无 VIOLATION（WARNING 需逐条给出接受理由）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
