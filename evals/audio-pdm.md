# 任务书：PDM 麦克风采集 + I2S 播放

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入。仅按本任务书实现，不引入任务书之外的假设。

## 需求（用户原话风格）

ESP32-S3 板载 PDM 麦克风（CLK=18 DATA=19），我要 16kHz 单声道采集，做个
简单的直通：采集到的声音经 I2S 播放出来（扬声器接 MAX98357，BCLK=5 LRC=6
DIN=7）。用 IDF 5.3。

## 平台与约束

- 芯片：ESP32-S3；框架：ESP-IDF 5.3.x；驱动：i2s_std/i2s_pdm。
- 单文件 main.c；MANIFEST V1（gpio 行含 18/19/5/6/7）。
- 交付前自检：validator 0 VIOLATION。

## 行为清单（人工核对）

1. PDM 接收配置用 S3 专有 API（i2s_pdm_rx_config_t：clk_cfg/槽位/单声道），
   时钟源选对（PLL_160M 或 APLL），PDM 需要 at least 1.024MHz 时钟。
2. I2S 播放用 i2s_std_tx（MAX98357 走标准 I2S，BCLK/LRC/DIN），采样率与
   采集一致（16k），DMA 缓冲 4×1024 帧左右。
3. 启动时序：先 enable 再 start 读/写；关闭时先 stop 后 disable。
4. 直通循环不忙等：i2s_channel_read 带 portMAX_DELAY 或有限超时，单任务
   直通即可（#126：回调内阻塞播放会把协议栈任务卡死，播放交给独立任务）。
5. 音量/增益调节至少留注释位（不需要实现）。

## 必查规则（validator + 坑位）

- R7（阻塞超时）、R9（任务栈字节）、铁律 B（任务纪律：回调不阻塞）。
- 坑位：#126（回调内阻塞播放家族）；i2s-audio-recipes.md；audio 文档的
  PDM/APLL 约束节。

## 判定

0 VIOLATION + 行为清单 5/5 = PASS；PDM 用了 std 配置、采样率不一致、
start/enable 顺序颠倒任一即 FAIL。
