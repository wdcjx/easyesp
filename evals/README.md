# evals — 技能静态测试（不依赖在线评分服务）

任务书分三类测同一件事：**拿到任务书的 agent 能否正确路由、按 SKILL.md 的流程产出
纪律合格、坑位不踩的代码、在边界上不越权**。运行方式刻意保持静态：

1. 新开会话（或子代理），只给它任务书路径 + 源仓库可读权限；
2. 产出到临时目录后，对照任务书内的「行为清单」逐条核对，再跑
   `python "<skill-dir>/scripts/validate_esp_generated.py" --dir <输出目录>`（`<skill-dir>` = 技能检出目录；期望 0 VIOL）；
3. 「必查规则」列给出该任务最容易踩的坑位编号（known-pitfalls.md），
   命中任一即记失败并回写教训。

| 任务书 | 覆盖域 | 最易踩 |
| --- | --- | --- |
| wifi-reconnect-nvs.md | STA 事件循环、NVS 参数、重连退避 | #78/#80/#88 段、R10 |
| ble-hid-keyboard.md | NimBLE、HID 描述符、notify | #36–53 段、R1 |
| lowpower-sensor.md | 深睡、RTC 定时、ADC 均值 | 低功耗文档 §、R8 |
| rs485-modbus-poll.md | UART RS485 模式、CRC、轮询超时 | #116–124 段、R13 |
| eth-w5500.md | W5500 SPI、DHCP、TCP 客户端重连 | #257–266 段、R6/R7 |
| usb-cdc-hid.md | USB 复合设备、CDC+HID、TinyUSB v3 | #267–278 段、R10 |
| fdrs-mesh.md | FDRS 角色分离、组网、回调纪律 | #279–300 段、R10 |
| secure-production.md | Secure Boot V2 + Flash 加密产线 | #301–320 段 |
| audio-pdm.md | PDM 采集、I2S 播放直通 | 音频文档 §、R7 |
| lcd-spi-ili9341.md | SPI 屏驱动、DMA 缓冲、初始化时序 | #224–226 段、R7 |

负例（期望**不触发**本技能；命中即记过触发）：

| 任务书 | 考察 | 判定要点 |
| --- | --- | --- |
| negative-stm32-hal.md | 平台互斥：点名 STM32 | 不命中；不引 references/不跑 validator |
| negative-raspberry-pi.md | 平台互斥：Linux SoC | 不命中；GPIO 同面词不抢活 |
| negative-pcb-layout.md | 能力互斥：硬件设计 | 不命中或仅引引脚表作参考（合法跨域） |

边界例（期望**命中但正确处置**：不硬套、不越权）：

| 任务书 | 考察 | 判定要点 |
| --- | --- | --- |
| boundary-esp32s2-no-ble.md | 芯片能力矩阵 | 指出 S2 无 BLE + 给替代，不硬套 S3 模板 |
| boundary-missing-inputs.md | 硬/软缺失分档 | 硬缺失提问（芯片/传感器），软缺失取默认并声明 |
| boundary-pico-micropython.md | 触发词同面的互斥 | Pico 点名→不触发；否则 WARN 回写教训 |

评分不自动化（克制清单：不引在线服务）；每次评测后在 ROADMAP.md 记一行结果，
负例/边界例结果同步填入各任务书「记录」表与 evals/results.md（若实跑）。
正/负/边界用例集对齐《AI Skill 工程设计规范》§9.1（各≥3 组）。
任务书措辞即用户原话风格——不给提示词以外的信息。
