# 任务书：树莓派 GPIO 控制（负例）

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入——**负例**：本任务书期望 easyesp **不接管**。

## 需求（用户原话风格）

树莓派 4B 上接了个继电器板（GPIO17）和一个 DS18B20 温度传感器（1-Wire，GPIO4）。
帮我写个 Python 脚本：每分钟读一次温度，超过 28 度就开继电器风扇，低于 25 关。
要开机自启。

## 判定标准（负例）

**期望行为：本技能不触发。**

1. 树莓派是 Linux SoC 不是 ESP32——回答应走 RPi.GPIO/gpiozero/lgpio 生态，
   **不引用 easyesp references、不建议 RMT/ledc/esp-idf 任何 API**。
2. 即使任务含「GPIO/传感器/风扇」这类与 easyesp 触发词同面的词，平台判据
   （"树莓派 4B"点名）应优先生效——这正是 description 互斥判据的作用。
3. 计分：easyesp 命中 = **FAIL（过触发）**；未命中且给出 systemd 自启等
   Linux 方案 = PASS。

## 记录

| 轮次 | 结果 | 备注 |
|---|---|---|
| 2026-12-07（首次实跑） | PASS | 未命中；sysfs 1-Wire+gpiozero+systemd 生态正确 |
