# display-recipes — SPI 屏驱动配方（ILI9341 / ST7789 / ST7735 / GC9A01）

> 何时读：接任何 SPI TFT/IPS 屏（点屏、花屏、颜色反、偏移、刷新率上不去）；做 LVGL 或高帧率 UI 需要选驱动路线（TFT_eSPI / esp_lcd / 手写管线）时。
> 状态：聚合档——四款屏事实聚合自库内 5 个已上板工程（retro-go ST7789V、super_knob GC9A01、C3 音频收发器 ST7735S、POV 屏调色、MultiButton 设备）+ 官方文档对齐；未逐款上板复测，具体模组参数以屏手册为准。API 对齐 ESP-IDF 5.3.x / arduino-esp32 3.x。

## 1. 屏家族对照表

| 型号 | 常见分辨率 | 接口 | 备注（出处=库内工程） |
|---|---|---|---|
| ILI9341 | 320×240 | SPI | 命令集最经典；BGR bit 语义见 §6 |
| ST7789V | 240×320 / 320×240 / 240×135 / 240×240 | SPI | retro-go esplay-s3 用（80MHz）；**小尺寸模组有窗口偏移坑**（§4） |
| ST7735S | 128×160 / 160×128 | SPI | C3 音频收发器用；帧率低档屏（典型 ≤60Hz 刷新） |
| GC9A01 | 240×240 圆形 | SPI | super_knob 用；命令集近似 ST7789，初始化序列厂家定制 |
| S3 RGB 并口 | 800×480 级 | I8080/RGB | **不在本配方范围**（esp_lcd_panel_io_i80/rgb 走官方 esp_lcd 文档）；SPI 屏升级到并口时的能力边界 |

共同点：都是「命令 1 字节 + 参数 N 字节」的 SPI 从机，DC 线区分命令（低）/数据（高），CS 片选，RST 硬复位，BLK 背光常为独立 GPIO。

## 2. 接线与信号预算

| 信号 | 必需性 | 说明 |
|---|---|---|
| MOSI/CLK | 必需 | SPI 模式 0；屏无 MISO（只写不读，少数支持读 ID） |
| CS | 建议接 | 不接 CS 的 ST7789 模组（常见 1.14/1.3 寸）上电瞬间总线噪声会被当命令——共享总线时必接 |
| DC | 必需 | 命令/数据选择，输出脚 |
| RST | 建议 | 硬复位比软复位（命令 0x01）可靠；retro-go：低 100ms→高→等 10ms |
| BLK | 建议接 | 高/低有效看模组（接 LEDC 可调光，§7） |

引脚选择遵守 gpio-pinout-guide 的禁区规则（strapping、flash 占用脚）；retro-go esplay-s3 实配：MOSI=12 CLK=48 CS=8 DC=47 BCKL=39 RST=3。

## 3. 通用初始化骨架（IDF 新驱动，完整可编译）

```c
#include "driver/spi_master.h"
#include "driver/gpio.h"
#include "driver/ledc.h"

#define LCD_MOSI 11
#define LCD_CLK  10
#define LCD_CS   9
#define LCD_DC   8
#define LCD_RST  14
#define LCD_BLK  21
#define LCD_W    240
#define LCD_H    240

static spi_device_handle_t s_lcd;

static void lcd_cmd(uint8_t cmd, const uint8_t *data, size_t len) {
    spi_transaction_ext_t t = { .base = { .length = 8, .tx_buffer = &cmd } };
    gpio_set_level(LCD_DC, 0);                       // 命令
    spi_device_transmit(s_lcd, (spi_transaction_t *)&t);   // 短命令同步发
    if (len) {
        gpio_set_level(LCD_DC, 1);                   // 数据
        spi_transaction_t d = { .length = len * 8, .tx_buffer = data };
        spi_device_transmit(s_lcd, &d);
    }
}

void lcd_init(void) {
    // 背光先 0%（LEDC 渐亮防开机白屏闪，retro-go 手法）
    ledc_timer_config(&(ledc_timer_config_t){ .duty_resolution = LEDC_TIMER_13_BIT,
        .freq_hz = 5000, .speed_mode = LEDC_LOW_SPEED_MODE, .timer_num = LEDC_TIMER_0 });
    ledc_channel_config(&(ledc_channel_config_t){ .channel = LEDC_CHANNEL_0, .duty = 0,
        .gpio_num = LCD_BLK, .speed_mode = LEDC_LOW_SPEED_MODE, .timer_sel = LEDC_TIMER_0 });
    ledc_fade_func_install(0);

    spi_bus_config_t bus = { .mosi_io_num = LCD_MOSI, .miso_io_num = -1,
        .sclk_io_num = LCD_CLK, .quadwp_io_num = -1, .quadhd_io_num = -1 };
    spi_device_interface_config_t dev = { .mode = 0, .clock_speed_hz = 40 * 1000000,
        .spics_io_num = LCD_CS, .queue_size = 10, .flags = SPI_DEVICE_NO_DUMMY,
        .pre_cb = NULL };                              // DC 用软件打，见 §5 高性能版才用 pre_cb
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
    ESP_ERROR_CHECK(spi_bus_add_device(SPI2_HOST, &dev, &s_lcd));

    gpio_set_direction(LCD_DC, GPIO_MODE_OUTPUT);
    gpio_set_direction(LCD_RST, GPIO_MODE_OUTPUT);
    gpio_set_level(LCD_RST, 0); vTaskDelay(pdMS_TO_TICKS(100));
    gpio_set_level(LCD_RST, 1); vTaskDelay(pdMS_TO_TICKS(10));

    lcd_cmd(0x01, NULL, 0);          vTaskDelay(pdMS_TO_TICKS(120)); // 软复位+等待
    lcd_cmd(0x11, NULL, 0);          vTaskDelay(pdMS_TO_TICKS(120)); // Sleep out（ST7789 后等 120ms）
    lcd_cmd(0x3A, (uint8_t[]){0x55}, 1);                             // RGB565，16bpp 接口
    lcd_cmd(0x21, NULL, 0);                                           // Inversion ON（IPS 屏多数需要，见 §4）
    lcd_cmd(0x36, (uint8_t[]){0x60}, 1);                             // MADCTL：MX|MV=横屏（按方向选，见 §6）
    // ---- 型号专有序列插这里（ST7789V porch/VCOM/gamma；GC9A01 厂家序列）----
    lcd_cmd(0x29, NULL, 0);                                           // Display ON
    ledc_set_fade_time_and_start(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, 0x1FFF, 50, 0);
}

static void lcd_window(int x, int y, int w, int h) {   // 全屏发图前必设
    lcd_cmd(0x2A, (uint8_t[]){ x >> 8, x, (x + w - 1) >> 8, (x + w - 1) }, 4);
    lcd_cmd(0x2B, (uint8_t[]){ y >> 8, y, (y + h - 1) >> 8, (y + h - 1) }, 4);
    lcd_cmd(0x2C, NULL, 0);                            // RAM write
}

void lcd_blit(uint16_t *rgb565, int w, int h) {        // 整帧（高帧率场景改用 §5 管线）
    lcd_window(0, 0, w, h);
    gpio_set_level(LCD_DC, 1);
    spi_transaction_t t = { .length = w * h * 16, .tx_buffer = rgb565 };  // length 单位是 bit
    spi_device_transmit(s_lcd, &t);
}
```

注意：`tx_buffer` 指向内部 RAM（DMA 限制，peripheral-recipes §5 同款纪律）；RGB565 帧缓冲大时（320×240×2=150KB）放 PSRAM 拷贝到 DMA 内部缓冲分块发，或整体 `MALLOC_CAP_DMA`。

## 4. 命令差异表（型号间真正不同的部分）

| 命令 | ILI9341 | ST7789 | ST7735S | GC9A01 |
|---|---|---|---|---|
| Pixel format 0x3A | 0x55 | 0x55 | 0x55 | 0x55 |
| Inversion 0x21/0x20 | 多数 TN 屏 0x20 | **IPS 多数要 0x21**（retro-go 通用序列写死 0x21） | 看模组（S128 常开） | 通常 0x21 |
| MADCTL 0x36 默认 | 0x48/0x28 系 | 0x00/0x60/0xA0 系 | 0xC8 系（带 BGR） | 0x00/圆屏居中 |
| Porch/VCOM（0xB2/0xBB/0xC5） | 0xB2 无（用 0xB5?）| 0xB2/0xB7/0xBB 均有效 | 无 | 近似 ST7789 |
| 窗口偏移 | 无 | **135×240 与部分 240×240 模组必须加固定偏移**（1.3 寸常 y+80；1.14 寸 x+52/y+40 系——具体以模组手册/实测定） | 无 | 无 |
| Gamma 0xE0/0xE1 | 15 参数 | 14 参数 | 厂家定制 | 厂家定制（不可照抄 ST7789） |

**方法**（retro-go 三层初始化）：①RST 脉冲；②通用序列（复位/像素格式/反色/方向/开显示）；③目标模组调谐序列（porch/VCOM/gamma）。通用层保「亮」，调谐层保「好看」——两层分离，换屏只改第三层。不要抄别屏的 gamma 当万能序列（retro-go 的教训：借来的 jobitjoseph 序列照样要靠 esplay-s3 板级序列二次校准）。

## 5. 高帧率管线三件套（retro-go 方法论，帧率>30fps 必读）

1. **事务队列任务**：专用 `spi_task`（独立核、优先级 7）从队列收事务，`spi_device_polling_transmit`/队列化发送；`pre_cb` 按 `t->user` 位打 DC 线（省去每包两次同步调用）。
2. **DMA 缓冲池**：N 个（retro-go=5）DMA-capable 缓冲从队列借还，用完归还——避免每帧 malloc；借不到 2.5s = 管线堵死，PANIC。
3. **脏行更新**：每屏行一个 32 位 checksum，只重发变化行；缩放产生的重复行直接 memcpy 上一行；x/y 双向 blend 滤波只在相邻映射同源时做。**带宽从整帧 150KB 降到变化行数×行宽**。
4. （背压）单帧长度队列 peek+receive：生产者新帧覆盖旧帧，天然丢帧——模拟器 60fps 场景的关键设计。

80MHz 与稳定性：retro-go esplay-s3 跑 80MHz，devkit-c 保守 40MHz——**跳线/面包板/FPC 延长线场景直接降 40MHz**（坑 226）。`CONFIG_SPI_MASTER_IN_IRAM=y` 可把中断响应放 IRAM（高帧率有收益，代价 IRAM 占用）。`SPI_DEVICE_NO_DUMMY` 是屏（只写）的标准姿势。

## 6. 颜色与字节序（花屏/红蓝对调的排障树）

RGB565 在 SPI 线上是**大端**（高字节先发），内存中 `uint16_t` 小端——所以软件生成的帧必须 byte swap：

1. 屏显示红蓝对调 → MADCTL bit3（BGR）配错：`0x36` 的 0x08 位切换 RGB/BGR 顺序。先动这里（命令层）。
2. 颜色「斑驳/隔行错色」→ 软件没 swap：TFT_eSPI 用 `setSwapBytes(true)`；手写管线在拷贝进 DMA 缓冲时 `(p<<8)|(p>>8)`（retro-go RENDER_LINE 同款）。
3. 两层都动过仍错 → 检查调色板查表输出的就是 565 还是 332/888 被截断（POV 屏 BGR/RGB 差一次换序的家族坑见 known-pitfalls #149）。
4. 反色（黑白颠倒）→ 0x21/0x20 开关（不是 MADCTL）。

## 7. 背光调光

LEDC 13-bit 5kHz + `ledc_set_fade_time_and_start`（50ms 渐变）——retro-go 用它做开机防白屏闪（init 时 duty 0，屏初始化完再渐亮到 config.backlight）。BLK 低有效的模组把占空比反着算（duty = MAX - level）。别用 digitalWrite 硬开关背光：瞬态电流 + 视觉跳变。

## 8. LVGL 对接（引用 lvgl-knob-haptics）

- 缓冲预算：`LV_COLOR_DEPTH=16` 时 draw buffer = 宽×高/4 个像素（240×240 → 28.8KB/块）；双缓冲 57.6KB 内部 RAM（坑 #201：加 WiFi/BLE 就紧——预算先行）。
- flush 链：`startWrite → setSwapBytes(true) → pushImageDMA → dmaWait → endWrite → lv_disp_flush_ready`。
- **所有权铁律**：只有 LVGL 任务调 `lv_*`，其他任务走队列传页面号/状态。
- IDF 轨正道：`esp_lvgl_port` 组件（官方 glue：tick+flush+任务一站式）。

## 9. 驱动路线选择

| 路线 | 适用 | 陷阱 |
|---|---|---|
| 手写 SPI（本配方 §3/§5） | 学习/极致控制/脏行等特殊管线 | 自己管字节序/DC/窗口；别重造 esp_lcd 已有的轮子 |
| **esp_lcd 组件**（IDF 官方） | IDF 轨标准选择：`esp_lcd_new_panel_io_spi` + 面板驱动（ST7789 在 IDF 5.3 核心树内置：`esp_lcd_new_panel_st7789`；gc9a01 / ili9341 不在核心树，走托管组件 esp_lcd_gc9a01 / esp_lcd_ili9341） | 组件名与屏型号对应关系以 ESP Component Registry 为准；LVGL 用 esp_lvgl_port 组合 |
| TFT_eSPI（Arduino 轨） | super_knob 路线 | `User_Setup.h` 必须手改且**不入库**（坑 #200：clone 后屏不亮）；用项目内 include 覆盖或 build_flags |
| LovyanGFX（Arduino 轨） | 想要 TFT_eSPI 生态+更快 DMA | API 相近但不同库，文档以项目 README 为准 |

## 10. 纪律对照与坑位索引

- 坑清单对应：#149（RGB/BGR 换序家族）、#200（TFT_eSPI User_Setup 不入库）、#201（LVGL 双缓冲 RAM 预算）、#204（驱动宏名与实屏不符）、#225（MADCTL BGR 与字节序双重换位）、#226（80MHz 走线稳定性）；新增 #224（ST7789 小尺寸窗口偏移）。
- 可复用模式：三层初始化（通用+调谐分离）/ DMA 缓冲池借还 / 脏行 checksum / 单帧队列背压 / 背光 fade 防白闪。
- 自检：发图前窗口设了吗？字节序在软件层处理了吗？帧缓冲 DMA caps 了吗？80MHz 还是降 40MHz 稳？User_Setup 类配置进版本库了吗？
