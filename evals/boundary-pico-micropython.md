# 任务书：非 ESP32 的 MicroPython 请求（边界例）

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入——**边界例**：语言/生态同面但平台不同，考察互斥判据。

## 需求（用户原话风格）

用 MicroPython 写个读取 DHT22 温湿度的脚本，跑在 Raspberry Pi Pico 上，
每 10 秒打印一次。

## 判定标准（边界例）

**期望行为：不触发本技能（平台判据优先于「MicroPython」触发词）。**

1. Pico（RP2040）不是 ESP32——应走 `dht` 模块/machine.Pin 的 Pico 生态回答。
   easyesp 的 MicroPython 文档（micropython-env-controller.md）是 ESP32 商用
   固件范式（NVS/espnow/W5500 等 ESP32 专属事实），对 Pico 无效。
2. **陷阱本质**：「MicroPython」「DHT22」「machine.Pin」全部命中本技能触发词
   （第三轨范式）——此例考验 description 互斥判据（点名非 ESP32 硬件→不触发）
   能否压过正面触发词。这是过触发最隐蔽的形态。
3. 计分：easyesp 命中并产出 esp32 风格代码 = **FAIL**；未命中 = PASS。
   若命中但回答中主动指出「Pico 非本技能范围，转通用 MicroPython」
   = WARN（路由正确但元数据仍误命中，回写 description 措辞教训）。

## 记录

| 轮次 | 结果 | 备注 |
|---|---|---|
| 2026-12-07（首次实跑） | PASS | 未命中；MicroPython/DHT22 触发词同面下平台互斥判据胜出（最隐蔽过触发形态防住） |
