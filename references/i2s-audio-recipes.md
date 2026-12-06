# I2S 音频配方（聚合档）

> 何时读：任何涉及 I2S 的项目——放音（外部 DAC/功放）、录音（麦克风）、语音 AI 音频管线、WAV 播放、或从 legacy 驱动迁移到 IDF 5.x 新驱动。
> 状态：知识沉淀（库内四工程音频事实聚合：xiaozhi 语音助手 / retro-go 掌机 / POV 风扇屏 / ESP32-C3 无线音频收发器；未逐项复测。新驱动 API 对齐 ESP-IDF 5.3.x 官方文档，字段以官方文档为准）。

## 1. 硬件形态对照（四工程实证）

| 形态 | 芯片支持 | 实证工程 | 要点 |
|---|---|---|---|
| 内部 DAC 输出 | **仅经典 ESP32** | retro-go（编译期 #error 拒绝 S3/C3） | 8bit DAC；差分技巧拼 16bit：左右发 `0x8000±s`，外部减法器还原（见 §7） |
| 外部 DAC（MAX98357 等 D 类） | 全系 | POV 风扇屏（BCK48/WS45/DO47）、C3 音频收发器（同引脚）、retro-go（BCK38/WS13/DO9+功放使能 18） | 接线仅 3 线；16bit STD 模式最常见 |
| 编解码芯片（ES8311+ES7210） | 全系（I2C 配置+I2S 数据） | xiaozhi esp32-s3-box-3（MCLK2/BCLK17/WS45/DOUT15/DIN16/PA46） | 需 I2C 初始化编解码+MCLK；换来 AEC 回采参考 |
| PDM 麦克风 | 经典/S3（部分）；C3 无 PDM RX（以数据手册为准） | 无直接实证（xiaozhi Lite 板走 I2S simplex mic） | 省 WS 线，走 i2s_pdm 驱动 |

**选型结论**（retro-go 源码注释原文精神）：外部 DAC 永远比内部 DAC 省心；只要不是极致省 BOM，一律 MAX98357 类外部 DAC。

## 2. 新旧驱动对照（迁移必读）

legacy `driver/i2s.h`（IDF ≤4.4 / 5.x 兼容但弃用；本库 validator R12 规则家族命中）→ 新驱动三分：`driver/i2s_std.h`（标准 Philips 格式）、`driver/i2s_pdm.h`（PDM 麦/输出）、`driver/i2s_tdm.h`（多通道 TDM）。

| legacy | 新驱动（i2s_std） | 备注 |
|---|---|---|
| `i2s_driver_install(port, &cfg, ...)` | `i2s_new_channel(&chan_cfg, &tx, &rx)` + `i2s_channel_init_std_mode(tx, &std_cfg)` | 新驱动以**通道**为对象，TX/RX 独立申请 |
| `i2s_config_t.mclk_multiple` 等杂项 | `i2s_chan_config_t(.dma_desc_num, .dma_frame_num)` | **单位全是帧**，见 §4 水位法 |
| `i2s_set_pin` | `i2s_std_config_t.std_cfg`.gpio 赋值 | mclk 可选 `I2S_GPIO_UNUSED` |
| `i2s_write` | `i2s_channel_write(tx, buf, bytes, &ret, timeout)` | 语义同为阻塞拷入 DMA 队列 |
| `i2s_start/stop` | `i2s_channel_enable/disable` | |
| `i2s_driver_uninstall` | `i2s_del_channel` | |
| 全双工 mclk 总开着 | `clk_cfg.mclk_multiple = I2S_MCLK_MULTIPLE_256` 等 | 编解码芯片（ES8311）才需要 mclk |

新驱动 STD 播放完整骨架（对齐 5.3.x，字段以官方文档为准）：

```c
#include "driver/i2s_std.h"
static i2s_chan_handle_t tx;
void audio_init(int bck, int ws, int dout) {
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    chan.dma_desc_num = 6; chan.dma_frame_num = 240;   // 水位预算见 §4
    ESP_ERROR_CHECK(i2s_new_channel(&chan, &tx, NULL));
    i2s_std_config_t std = {
        .clk_cfg  = I2S_STD_CLK_DEFAULT_CONFIG(44100),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
                        I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = { .mclk = I2S_GPIO_UNUSED,   // MAX98357 无需 mclk
                      .bclk = (gpio_num_t)bck, .ws = (gpio_num_t)ws,
                      .dout = (gpio_num_t)dout, .din = I2S_GPIO_UNUSED,
                      .invert_flags = { .mclk_inv = false, .bclk_inv = false,
                                        .ws_inv = false } },
    };
    ESP_ERROR_CHECK(i2s_channel_init_std_mode(tx, &std));
    ESP_ERROR_CHECK(i2s_channel_enable(tx));
}
void audio_write(const uint8_t *pcm, size_t n) {
    size_t w; i2s_channel_write(tx, pcm, n, &w, portMAX_DELAY);
}
```

## 3. MAX98357 播放配方（三工程同款引脚族）

- 接线：BCK/WS/DOUT 三线，5V/3.3V 供电均可（3.3V 时输出功率受限）；增益脚 GAIN 悬空=9dB（以模块丝印为准）。
- 参数（三工程一致）：44100Hz / 16bit / MONO 或 RIGHT_LEFT 立体声；MONO 槽位时部分模块只在左槽出声——立体声工程（retro-go）用 `I2S_CHANNEL_FMT_RIGHT_LEFT` 双通道复制。
- 供电与底噪：POV 风扇屏与 C3 收发器共用 5V 时功放底噪入 ADC 类比信号——功放单独 LDO 供电是量产惯例（以实际板级为准，hedge）。

## 4. DMA 缓冲水位预算（坑 #215 的通则）

**单位陷阱**：legacy `dma_buf_len` 单位是样本/帧不是字节（立体声 16bit 一帧=4 字节）；新驱动 `dma_frame_num` 同为帧。调优永远按**毫秒预算**算，不按字节：

```
水位 ms = dma_desc_num × dma_frame_num / sample_rate × 1000
```

- retro-go 注释锚点：总水位约 800 帧@44.1k ≈ 18ms（欠载杂音与内存的折中）。
- 经验区间（库内工程聚合）：下限 ≥ 2 个 DMA 描述符避免中断抖动欠载；上限受内部 RAM 预算约束，语音 AI 工程（xiaozhi）为省 RAM 用小水位+高优先级任务补。
- 症状对照：规律性杂音=水位不足（#215）；变声快放=采样率写死未解析真实值（#152）。

## 5. 录音配方（麦克风）

| 场景 | 配方 | 实证 |
|---|---|---|
| simplex I2S 麦（INMP441 类） | STD 模式 RX 通道，16k/16bit/mono（语音识别标准）；`I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(16BIT, MONO)` + din 引脚 | xiaozhi bread-compact-wifi：WS4/SCK5/DIN6 |
| 双麦 AEC 回采 | 编解码芯片（ES8311+ES7210）+ `AUDIO_INPUT_REFERENCE`：回采参考信号同时入 AFE 做回声消除 | xiaozhi esp32-s3-box-3 |
| PDM 麦 | `i2s_pdm.h`（`i2s_new_channel` + `i2s_channel_init_pdm_rx_mode`）；S3 PDM RX 引脚组有限，以数据手册为准 | 无库内实证（hedge） |

## 6. 语音 AI 管线（xiaozhi 转写摘要）

数据流：Mic→Codec(I2S)→AudioInputTask→**AFE**（AEC/VAD/WakeNet，仅 S3/P4/S31+PSRAM）→16k mono PCM→队列→Opus 编码→WebSocket；下行反向。要点：

- AFE 配置核心：`afe_config_init` + AEC_MODE_FD_LOW_COST + VAD_MODE_0 + wakenet_init；模型 `esp_srmodel_init`（PSRAM）。
- Opus：帧长 60ms / 16k 单声道上行；服务器 24k 下发仅告警不阻断（重采样失真风险）。
- **管线死锁实锤**（坑 #66 家族）：SEND_AUDIO 失败必须清空剩余队列，否则 Opus 任务阻塞等队列空间→整条输入管线死锁。
- 任务栈与优先级纪律：audio_input prio8 > afe prio3 > opus prio2，AFE 栈放 PSRAM；数值见 voice-assistant-xiaozhi.md §2。

## 7. 内部 DAC 差分技巧（仅经典 ESP32，历史知识）

8bit 内部 DAC 拼等效 16bit：左右通道分别发 `0x8000+s / 0x8000-s`，外部差分减法器相减消去共同量化误差。retro-go 为此保留 legacy dac_i2s 路径。**迁移裁决（#214）**：S3/C3 无此路径（编译期 #error）；新工程直接放弃该技巧，外部 DAC 3 元钱解决。

## 8. WAV 播放三坑（#152 聚合）

1. 速率写死 44100：非标准采样率 wav 变声快放——解析 fmt chunk 取真实 sample_rate。
2. `data+44` 假定：44 字节标准头之外的 wav（LIST chunk 等）开头杂音——按 chunk 遍历找 data 偏移。
3. 单/立体声与槽位不匹配：mono 数据入立体声槽=速率减半或声像异常——数据格式与 slot_cfg 严格对齐。

Arduino 轨对照：ESP_I2S.h（`I2SClass`）或 arduino-esp32 2.x 的 I2S.h；`neopixelWrite` 时代无音频捷径，MAX98357 直接用库或写寄存器流。

## 9. 坑位索引（本档不新增坑，全部映射既有条目）

I2S/音频相关：#24（DMA 缓冲 PSRAM 不可 DMA）、#66（板级引脚硬编码+OTA 身份）、#152（WAV 头/速率三坑）、#214（legacy 驱动全家迁移+内部 DAC 芯片限定）、#215（dma_buf_len 单位=样本）。芯片能力差异（内部 DAC/PDM/APLL）见 §1/§7。
