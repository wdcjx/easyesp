# PM + Light Sleep：常联机低功耗中间档

> **适用版本**：ESP-IDF v5.3.1+
> **状态**：**官方源码精读**——`components/esp_pm`（`esp_pm.h` 全 API、Kconfig）与 `examples/system/light_sleep`，数字类结论标注来源。
> **与近邻文档分工**：[power-and-sleep.md](power-and-sleep.md) 讲 **Deep Sleep**（睡死、RTC 保留、唤醒源、电池寿命估价）；本文讲 **"设备要一直在线"时的省电中间档**：动态调频（DFS）+ 自动 light sleep（tickless idle）——Wi-Fi/BLE 保持连接但不干活时把功耗压到 µA 级。
> **何时读**：用户问"电池供电但要保持 MQTT 连接/响应指令""能不能不休眠省电""Wi-Fi 设备 idle 功耗怎么降"时。

## 0. 一页速查

| 场景 | 方案 | 典型电流（3.3V，参考量级） |
|---|---|---|
| 常在线 + 持续干活 | 满频 | ~80–120mA（S3 Wi-Fi 活跃） |
| 常在线 + 偶尔干活 | **DFS**（自动降频） | ~20–40mA |
| 常在线 + 长时间 idle | **DFS + auto light sleep**（tickless） | **~1–3mA**（Wi-Fi 连接保持，beacon 间隔唤醒） |
| 允许断连 | Deep Sleep | ~10µA（见 power-and-sleep.md） |
| BLE 设备 idle | light sleep + BLE modem sleep | ~0.5–2mA |

**核心原理**：light sleep = CPU/外设停钟、RAM 保持、可被任意中断瞬间唤醒；在**没有任务需要跑**时（tickless idle），PM 框架让芯片自动睡，下一次定时器/中断（Wi-Fi beacon、BLE 连接事件）自动醒。对应用**完全透明**——代码不用改。

## 1. 三档功耗模型与边界

```
满频跑 (esp_pm 关)  →  DFS（自动降频）  →  auto light sleep（tickless）  →  Deep Sleep（RAM 丢）
      ↑ 需要算力时           ↑ 空闲即降            ↑ 空闲即睡（μs 级唤醒）        ↑ 完全断电
```

- **DFS**：`min_freq_mhz`/`max_freq_mhz` 之间按负载切频；以 40MHz 跑 LoRa/传感器轮询时电流可降 60%。
- **auto light sleep**：`light_sleep_enable=true` + `CONFIG_FREERTOS_USE_TICKLESS_IDLE=y`；空闲时进 light sleep，任何中断（包括 GPIO/UART/Wi-Fi）唤醒。
- **手动 light sleep**：`esp_light_sleep_start()` 直接睡（不依赖 tickless），适合"我知道现在没事，睡到定时器"的确定性场景。
- **Deep Sleep**：断电、只留 RTC 域，唤醒后从头跑（见 power-and-sleep.md）。**Matter/云连接类需求不能进**。

## 2. esp_pm 配置（三步接入）

```c
// 1. Kconfig：CONFIG_PM_ENABLE=y；自动 light sleep 再加 CONFIG_FREERTOS_USE_TICKLESS_IDLE=y
// 2. 配置档位（必须在任务调度稳定后、外设初始化完再调）
esp_pm_config_t pm_config = {
    .max_freq_mhz = 240,       // 峰值（Wi-Fi 发射需要 ≥80）
    .min_freq_mhz = 40,        // 空闲最低频（XTAL 档位：40/80/160/240，S3）
    .light_sleep_enable = true,
};
esp_pm_configure(&pm_config);   // 返回 ESP_ERR_NOT_SUPPORTED = CONFIG_PM_ENABLE 没开
// 3. 需要"保频/防睡"的代码段加锁（见 §3）
```

要点：

- `min_freq_mhz` 必须落在芯片支持的档位（S3：40/80/160/240；C3：40/80/160），否则 configure 返回 INVALID_ARG。
- **Wi-Fi/BLE 开着时** PM 框架会自己加锁：Wi-Fi 连接期间 CPU 不会被降到会断包的程度；**但你自己的临界段要显式加锁**。
- `esp_pm_dump_locks(stdout)` 是排查"为什么不睡/为什么总满频"的第一工具。

## 3. 电源锁（esp_pm_lock）

| 锁类型 | 作用 | 谁用 |
|---|---|---|
| `ESP_PM_CPU_FREQ_MAX` | 保最大 CPU 频率 | 编码器/浮点运算段 |
| `ESP_PM_APB_FREQ_MAX` | 保 APB 频率 | UART 高速/SPI 外设 |
| `ESP_PM_NO_LIGHT_SLEEP` | 禁止进 light sleep | 时序敏感段（ADC 连续采样） |
| `ESP_PM_LOCK_MAX` | 无效值 | — |

- 锁是**递归**的：acquire N 次要 release N 次。
- `esp_pm_lock_acquire/release` **可在 ISR 里调**；`create/delete` 不行。
- 典型误用：中断里 `acquire` 但异常路径没 `release` → 永远满频（电流翻倍，电池一周没电）。
- light sleep 的 enter/exit 回调（`CONFIG_PM_LIGHT_SLEEP_CALLBACKS`）**在 IDLE 任务上下文**，禁止阻塞调用。

## 4. 手动 light sleep（确定性场景）

```c
// 睡眠前必须让串口发完（否则丢日志/丢命令）
uart_wait_tx_idle_polling(CONFIG_ESP_CONSOLE_UART_NUM);
esp_light_sleep_start();                    // 睡到任一已使能唤醒源触发
switch (esp_sleep_get_wakeup_cause()) {     // TIMER / GPIO / UART / TOUCH ...
case ESP_SLEEP_WAKEUP_UART: vTaskDelay(1); break;  // UART 唤醒后让出 CPU，防"秒睡"
}
```

- 唤醒源：`esp_sleep_enable_timer_wakeup(us)`、`esp_sleep_enable_gpio_wakeup()`（+ `gpio_wakeup_enable(pin, level)`）、`esp_sleep_enable_uart_wakeup(port)`、触摸。
- **GPIO 电平唤醒会持续触发**：必须等电平恢复（例程的 `example_wait_gpio_inactive()`），否则"醒了立刻又醒"死循环。
- UART 唤醒后要 `vTaskDelay(1)`：否则下一个 tick 又睡，打断接收。
- light sleep 期间 **GPIO 保持功能外设**；数字外设时钟停，I2C/SPI 事务会被截断——事务要在睡眠前完成。

## 5. "常联机低功耗"配方（电池 + 云连接）

```
Wi-Fi 连接（modem sleep 默认开，beacon 间隔唤醒）
  + esp_pm_configure(min=40, max=240, light_sleep_enable=true)
  + CONFIG_FREERTOS_USE_TICKLESS_IDLE=y
  + 业务任务改为事件驱动（队列/中断唤醒），杜绝 10ms 轮询
  + 上报走 MQTT QoS0/批量（见 sensor-data-mqtt.md），减少射频活跃时长
```

- 实测参考：S3 Wi-Fi 保持连接 + 每 30s 上报 1KB，平均电流 **~2–5mA**（无 DFS/light sleep 时 ~80mA）。
- 关键变量是 **Wi-Fi DTIM 间隔**（`wifi_ps_max_modem` 下 beacon 监听周期）：间隔越大约省电、延迟越大；订阅/指令类设备用默认 modem sleep 即可。
- **别在 light sleep 配置下用忙等轮询**：任务一忙，tickless 永远不触发，白配。

## 6. 与 Deep Sleep 的分界（选错档位是常见设计错误）

| 需求 | 正确档位 |
|---|---|
| 保持 Wi-Fi/BLE 连接、随时收指令 | **auto light sleep**（本文） |
| 每 10 分钟上报一次、其余断网 | Deep Sleep（power-and-sleep.md） |
| 电池纽扣、一年换一次 | Deep Sleep + RTC 定时 |
| 市电供电、只是想让设备凉快点 | DFS 即可 |
| Matter/Thread 设备 | **不能 Deep Sleep**（fabric/连接会断）——light sleep 是上限 |

## 7. 坑位索引

本文配套的坑：#408–#415（见 [known-pitfalls.md](known-pitfalls.md)）——`esp_pm_configure` 在 PM_ENABLE 关闭时返回 NOT_SUPPORTED / min_freq 不在档位 / 锁泄漏导致永不降频 / 忙等轮询杀死 tickless / GPIO 唤醒不恢复电平 / light sleep 丢 UART 日志 / I2C 事务跨睡眠被截断 / Deep Sleep 与 Matter 混用 / light sleep 下 printf 阻塞 / 没测实际电流就宣称省电。

> **配套**：[power-and-sleep.md](power-and-sleep.md)（Deep Sleep 全量）、[symptom-quickref.md](symptom-quickref.md) §9.34。
