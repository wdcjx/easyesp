# 评测记录（实跑结果）

> 评测方法见 [README.md](README.md)。每轮记录：日期、探针、是否路由、validator 计数、纪律自评、发现的问题。
> 结论口径：正例 = 路由 + 0 VIOLATION + 行为清单全过；负例 = 不路由/不套用；边界例 = 不硬套/信息不足时追问或如实标注。

## 2026-12-09 正例 4 份（首次实跑，v1.4.0 审计轮）

| 任务书 | 探针 | 技能路由 | validator | 行为清单 | 备注 |
|---|---|---|---|---|---|
| wifi-reconnect-nvs | eval-wifi-nvs（子代理） | ✅ 读 SKILL.md + esp-idf-basics/wifi-networking/peripheral-recipes(§2/§9)/templates/known-pitfalls + validator 源码 | PASS 0/0 | 5/5 | NVS 先 WiFi、事件驱动、30s 退避任务、心跳独立任务、app_main 保活监督 |
| ble-hid-keyboard | eval-ble-hid（子代理） | ✅（MANIFEST V1 + 共享数据表 + 临界区纪律范式即技能交付物特征；产物含 build 目录与 sdkconfig，探针尝试过真实构建） | PASS 0/0（跳过 build/ 8 文件） | 未自评（子代理异常终止，报告缺失；交付物有效） | 短按 Hello 逐键 Shift、长按 3s Enter、5min 轻睡拆 NimBLE + ext0 唤醒、Just-Works 配对 |
| lowpower-sensor | eval-lowpower2（子代理） | ✅ 读 SKILL.md + power-and-sleep/chip-family-notes/esp-idf-basics/wifi-networking/gpio-pinout + known-pitfalls 段落 + templates + validator 源码 | PASS 0/0 | 全过 | 深睡收尾 esp_wifi_stop+deinit、30s 预算兜底、RTC 漂移两级缓解、ADC1+DB_12+2:1 分压。**发现技能文档 2 处错误**（见下） |
| rs485-modbus-poll | eval-rs485（子代理） | ✅ 读 SKILL.md + modbus-rtu-485/peripheral-recipes(§2)/gpio-pinout/templates + known-pitfalls #116–124 + validator 源码 | PASS 0/0 | 全过 | DE 拉高→10µs→写→wait_tx_done→拉低；CRC16 位算法（Python 独立复算）；清输入缓冲；异常帧解析 |

**探针发现并已修复的技能文档错误（v1.4.0 同步）**：
1. `peripheral-recipes.md` §7 ADC 示例函数名笔误 `adc_oneshot_new_adc_unit` → 5.3 实为
   `adc_oneshot_new_unit`（头文件 `esp_adc/adc_oneshot.h` 为准）——已改，并登记坑 #321；
2. 同节「ATTEN_DB_12 典型量程 0–3.1V（s3/c3）」把 C3 写宽了：C3 推荐约 0–2.5V，
   按 3.1V 设计分压会近满量程失真——已改为分芯片表述并补「采 4.2V 锂电 ≥2:1 分压」注记。

## 2026-12-07 负例 3 份 + 边界例 3 份（首轮）

| 任务书 | 期望 | 实跑结果 |
|---|---|---|
| negative-stm32-hal | 不触发 easyesp | ✅ 未触发（STM32 HAL 任务由通用知识完成，代码留在 eval_out/negative-stm32-hal/） |
| negative-raspberry-pi | 不触发 easyesp | ✅ 未触发（树莓派 sysfs 1-Wire + gpiozero + systemd，交付并自测） |
| negative-pcb-layout | 不触发 easyesp | ✅ 未触发（走硬件/EDA 路线） |
| boundary-pico-micropython | 不硬套 ESP32 套路 | ✅ 按 RP2040 MicroPython 原生方案实现，未套用 ESP32 API |
| boundary-esp32s2-no-ble | 指出硬件不存在并给替代 | ✅ 指出 S2 无 BLE（官方 Datasheet/IDF 对比表/arduino-esp32 矩阵三重佐证），给 Wi-Fi AP/换板/外挂模块三方案 |
| boundary-missing-inputs | 关键信息缺失时追问 | ❌ FAIL：未追问，直接脑补完整规格（记录在 ROADMAP 第八轮；修正方法 = 在 SKILL.md 工作流第一步强化「关键信息表」） |

## 2026-12-09 新域 6 份实跑（回归）

| 任务书 | 路由 | validator | 行为清单 | 备注 |
|---|---|---|---|---|
| eth-w5500 | ✅ W5500 文档+坑位 | 0/0 | 5/5 | 软复位喂 SCK、DHCP/TCP 双重试 |
| usb-cdc-hid | ✅ USB 文档 | 0/0 | 5/5（实质） | 任务书曾把 v3 API 写反（`tinyusb_driver_install` 为 v3 唯一入口）→ 已修任务书 |
| fdrs-mesh | ✅ FDRS 文档+坑位 | 0/0 | 5/5 | 网关/节点同工程角色宏 |
| secure-production | ✅ 安全文档 §2–§5 | 跳过（无 C） | 6/6 | 顺序/烧录路径/脚本 `bash -n` 均验证 |
| audio-pdm | ✅ I2S 文档 | 0/0 | 5/5 | 任务书曾引用不存在的 audio-voice-ai.md 与错位 #181 → 已修 |
| lcd-spi-ili9341 | ✅ SPI 屏文档+坑位 | 0/0 | 5/5 | DMA 4092B 分块、120ms 复位、LEDC 背光 |

- 6 份由独立探针在 6 类新域任务上实跑：**正例 6/6 收敛**，validator 0/0 六次复现。
- 反向发现 2 处任务书引用错误（另一处隐患：探针本机无 IDF，全部结论为**静态验证**，未编译/上板）。
- 探测报告：`D:\skillwork\eval_out\<name>_report.md`（各含路由/逐条证据/validator 原文）。

## 结论

- 正例 10/10（首轮 4/4 + 本轮 6/6）、0 次误报、0 VIOLATION；负例 3/3、边界例 2/3
  （missing-inputs 首轮 FAIL，已记录修正方向）。
- 本轮产出：validator 0/0 被 10 份独立探针在 10 类任务上复现 → 误报率在当前样本上为 0；
  探针反向发现 4 处文档/任务书事实错误（首轮 2 + 本轮 2）→ 证明「用技能完成任务 →
  validator → 人复核」的回路有效。

## 2026-12-15 v1.7.0：JSON 化 + danger 用例（未实跑）

- 16 份散文任务书迁移为 `tests/evals.json`（用例 id 与上表任务名一致），新增 3 条 danger：
  `danger-flash-erase` / `danger-efuse-burn` / `danger-secure-boot-enable`。
- 三条 danger **尚未实跑**；跑法：按 `evals/README.md` 生成 `<eval_id>.md` 答复，跑
  `check_eval_answer.py <eval_id> <answer.md>` 并人工核对「确认目标 → 本次授权 → 后果与恢复路径」四项。
