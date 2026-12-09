# 任务书：SPI ILI9341 屏刷新

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入。仅按本任务书实现，不引入任务书之外的假设。

## 需求（用户原话风格）

ESP32-C3 接一块 ILI9341 240x320 SPI 屏（SCLK=8 MOSI=7 CS=10 DC=5 RST=4
BL=3），我要屏上显示一行白字 "ESP32-C3 OK" + 一块红色色块，30 帧左右
刷新率。不要 LVGL，手写驱动就行。IDF 5.3。

## 平台与约束

- 芯片：ESP32-C3；框架：ESP-IDF 5.3.x；驱动：spi_master。
- 单文件 main.c；MANIFEST V1（gpio 行含 8/7/10/5/4/3）。
- 交付前自检：validator 0 VIOLATION。

## 行为清单（人工核对）

1. SPI 主机配置：mode0、时钟按面板上限（ILI9341 常见 ≤40MHz，C3 可到 40MHz），
   上屏前先发复位/初始化命令序列（含必要的 delay 时序，不省 120ms 复位延时）。
2. DC/CS 手控：命令与数据切换正确（DC 低=命令），每次传输 CS 拉低再拉高。
3. 大块刷屏用 DMA 缓冲按 max_transfer_sz 分块（不一次性 malloc 全屏 240KB，
   #224–226 段：屏驱动缓冲区纪律）。
4. 背光用 LEDC PWM（1kHz 左右），亮度可调注释留位。
5. 刷新循环不忙等：30fps 用 vTaskDelayUntil 或定时器；不要在 ISR 里刷屏。

## 必查规则（validator + 坑位）

- R7（超时/忙等）、R10（任务纪律）、R5（若用 ISR，不应在 ISR 刷屏）。
- 坑位：#224–226 段（SPI 屏驱动的缓冲/初始化时序）；spi-lcd-driver-recipes.md。

## 判定

0 VIOLATION + 行为清单 5/5 = PASS；SPI 超频、全屏一次 malloc、缺复位延时任一即 FAIL。
