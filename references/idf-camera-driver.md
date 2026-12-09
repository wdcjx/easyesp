# IDF 轨 esp32-camera 驱动内部机制与调优

> **适用**：ESP-IDF 5.3.x + `espressif/esp32-camera` 组件（`idf_component.yml`：`idf >= 5.1`，自动拉 `esp_jpeg ^1.3.1` 做解码）。**仅 esp32 / s2 / s3 / s31**（C3/C6 编不进）。
> **状态**：组件 master 源码精读沉淀（`esp_camera.c` / `cam_hal.c` / `ll_cam.c` / `sensors/` / `sccb.c` 逐行核对），**未上板实测**。
> **与 `idf-camera-mjpeg.md` 分工**：那份讲**工程接入**（组件引入、初始化序、Kconfig 四项、MJPEG 服务器）；本文讲**驱动内部机制**（帧池、DMA、探测链、JPEG 语义、PSRAM 配置矩阵、上限与调优）。

## 0. 分层结构

```
esp_camera.h API → esp_camera.c（探测/生命周期/帧语义）
   ├─ sensors/*.c      填 sensor_t 函数表（set_pixformat/set_framesize/detect/init）
   ├─ sccb.c | sccb-ng.c   SCCB 总线（100k-400k）
   ├─ target/xclk.c    XCLK（ESP32 LEDC 低速 1bit；S3 由 LCD_CAM 出）
   ├─ cam_hal.c        帧池 + 事件队列 + cam_task + fb 队列（cam_hal.h:33-63）
   └─ target/{esp32,s2,s3,s31}/ll_cam.c   底层（ESP32=I2S0 LCD 模式；其余=LCD_CAM+GDMA）
```

## 1. 初始化序（顺序敏感）

`esp_camera_init(config)`（`esp_camera.c:309-381`）：

1. `cam_init`：配引脚外设（XCLK/PWDN/RESET/D0-D7/VSYNC/HREF/PCLK，`cam_hal.c:560-589`）。
2. `camera_probe`：XCLK 出钟 → SCCB 扫描 → PWDN 释放 → RESET → 遍历探测（`:177-290`）。
3. JPEG 能力校验：请求 JPEG 但 sensor 不支持 → `ESP_ERR_NOT_SUPPORTED`（`:329-333`）。
4. `cam_config`（帧池/DMA 分配）、`set_framesize/set_pixformat`、JPEG 时 `set_quality`、`cam_start`。

注意 `cam_init` 早于 XCLK 配置；S3 上 `CAMERA_ENABLE_OUT_CLOCK` 是**空宏**（XCLK 由 LCD_CAM 负责，`:103-113`）。

## 2. camera_config_t 全字段（esp_camera.h:118-160）

| 字段 | 取值/默认 | 语义与约束 |
|---|---|---|
| `pin_pwdn` | -1=不用 | 反相复位：拉 1→10ms→拉 0→10ms；**反相模组要 -1 或加反相**（坑 #367） |
| `pin_reset` | -1=不用 | 0→10ms→1 |
| `pin_xclk` | 必需（>=0 才出钟） | S3 由 LCD_CAM 分频；`cam_clkm_div_num = 160MHz/xclk_freq_hz`（整数截断） |
| `pin_sccb_sda/scl` | 必需 | **仅 `pin_sccb_sda == -1` 时才读取 `sccb_i2c_port`**（坑 #368） |
| `xclk_freq_hz` | 10M / 20M | >10MHz 切 `SM_0A00_0B00` 高速采样；OV7725 恒低速（坑 #365） |
| `ledc_timer/channel` | TIMER_0 / CH0 | 仅 ESP32 用 LEDC 出 XCLK，1bit 占空、duty=1 |
| `pixel_format` | `PIXFORMAT_JPEG` | 仅 RGB565/YUV422/GRAYSCALE/JPEG（S3 转换器另加 YUV420），其余 `ESP_ERR_NOT_SUPPORTED` |
| `frame_size` | 25 档（96x96..5MP） | 超 sensor `max_size` **静默钳制**并告警，别指望报错 |
| `jpeg_quality` | 0-63，**越小质量越高** | 仅 JPEG 下发；无 JPEG sensor 时走 `set_dummy` |
| `fb_count` | 1 / 2 | =帧池数；>1 进连续采集（注意 LATEST 队列压缩，坑 #359） |
| `fb_location` | `CAMERA_FB_IN_PSRAM` | `MALLOC_CAP_SPIRAM` vs `MALLOC_CAP_INTERNAL` |
| `grab_mode` | `WHEN_EMPTY` | `LATEST` 取最新丢旧 |
| `sccb_i2c_port` | -1 | 仅 sda==-1 生效 |
| `jpeg_buffer_size` | 0=自动 `w*h/5` | QQVGA 下手动调大更稳 |
| `conv_mode` | `CONV_DISABLE` | 需 `CONFIG_CAMERA_CONVERTER_ENABLED` + S3 |

## 3. 帧缓存与 DMA（性能与丢帧的根源全在这）

- `camera_fb_t{buf,len,width,height,format,timestamp}`；起帧打时间戳，宽度/格式由 `fb_get` 回填。
- `fb_get` = `cam_take(4000ms)`；**超时 4s 返回 NULL**（坑 #360）。
- `fb_return` 只置 `frames[x].en=1`；仅 `en==1` 的槽开 DMA。**重复归还 / 归还后再读 buf → DMA 覆写**（别缓存 fb 指针）。
- 丢帧在出队侧：队满弹最旧帧再塞新帧；`LATEST && fb_count>1` 把队列压成 `fb_count-1`（坑 #359）。
- 分配大小 `fb_size(+dma_align)`，失败报 `frame buffer malloc failed`。UXGA JPEG≈384KB/帧，**fb_count=2 需 ≥4MB PSRAM**（坑 #358）。
- JPEG 模式下 buf 内容 = **sensor 内部压缩器**码流；驱动只搬运并校验 SOI/EOI，不编码。
- **PSRAM DMA 仅 S2/S3/S31 且默认关**（`CONFIG_CAMERA_PSRAM_DMA`）；开启后 DMA 直写 fb，驱动做 `esp_cache_msync(INVALIDATE)`；偶发花屏/半帧是 cache 一致性问题（坑 #364）。

## 4. JPEG：两套语义、一个陷阱

- **没有硬件 JPEG 编码器**。`support_jpeg=true` 的 sensor（OV2640/3660/3640/5640/NT99141/MEGA_CCM）自出 JPEG；假 JPEG（GC0308/GC2145/OV7725/OV7670…）请求 JPEG 直接 `ESP_ERR_NOT_SUPPORTED`（坑 #372）。S3 的 LCD_CAM 只做 RGB↔YUV 转换。
- **`camera_config_t.jpeg_quality`：0-63，值越小质量越高**；软件 `frame2jpg/fmt2jpg` 的 quality：**0-100，值越大质量越好**——两个语义相反，写串了画质反着来（坑 #361）。
- 权衡：`jpeg_quality` 降低 → 码流变大 → PSRAM/Wi-Fi 压力大；超过 `recv_size` 整帧丢弃（`FB-OVF`）。
- 转码：只有软件 `fmt2jpg/frame2jpg`（`conversions/to_jpg.cpp` + `jpge.cpp`），组件自带的 `esp_jpeg` 只用于解码。

## 5. 探测链与 SCCB

- 表驱动 `camera_sensor[]`：`{model,name,sccb_addr,pid,max_size,support_jpeg}`。
- 地址分布：OV2640/SC031GS=**0x30**；OV5640/3660/3640/GC2145=**0x3C**；OV7725/7670/GC032A/GC0308=**0x21**；NT99141=0x2A；BF3005/BF20A6=0x6E；SC101IOT/SC030IOT=0x68；HM1055=0x24；HM0360=0x12；MEGA_CCM=0x1F。
- 流程：SCCB 地址 ACK → 遍历同地址传感器 `detect()` 比 PID → 命中后 `init()` 绑函数表。**同地址靠 PID 竞争**（0x3C 挤 4 颗）。
- 探测失败三查：SCCB 地址 ACK、PID 寄存器、PWDN 极性。
- 裁剪：`CONFIG_*_SUPPORT` 默认关（除 SC101IOT/SC031GS）；关掉即再不会命中。
- SCCB 时钟默认 100000（范围 100k-400k，**不是上限**），改 `CONFIG_SCCB_CLK_FREQ`。

## 6. DMA 尺寸与中断控制（调优参考值）

- **ESP32**：I2S0 LCD+Camera 从模式；JPEG 定长 `8×4096=32768`；中断 `ETS_I2S0_INTR_SOURCE`（LOWMED|IRAM）。
- **S2/S3/S31**：LCD_CAM+GDMA 两中断（GDMA `in_suc_eof`、LCD_CAM `vsync`）；GDMA 卡死自救最多 3 次 reset。
- S3 JPEG 非 PSRAM `16×1024`；PSRAM 模式 `half=1024` 且 DMA 直写 fb（`s3/ll_cam.c:562-581`）。
- RGB/YUV：强制与行宽整除，`>4MB` 报 `Resolution too high`；上限 `CAMERA_DMA_BUFFER_SIZE_MAX ∈ [8192, 32768]`。
- 事件队列长 = `dma_half_buffer_cnt-1`；cam_task 状态机 IDLE→VSYNC→READ_BUF→VSYNC；队满停 DMA（`EV-EOF-OVF`）。
- `cam_task` 优先级 `MAX-2`、栈 4096、默认 core0（`CONFIG_CAMERA_CORE0` 类 Kconfig 可迁）。

## 7. PSRAM / XCLK / 分辨率配置矩阵

| 目标 | 分辨率 | 格式 | fb_count | PSRAM DMA | 备注 |
|---|---|---|---|---|---|
| 秒级抓拍 | UXGA(1600×1200) | JPEG | 1 | 可关 | 384KB/帧，≥2MB PSRAM |
| 真 MJPEG 视频流 | VGA(640×480) | JPEG | 2-3 | 建议开 | fb_count=2 时 LATEST 只剩 1 帧缓冲 |
| Wi-Fi AP/CAM 复用 | VGA | JPEG | 2 | 开 | 少 memcpy，CPU 留给 Wi-Fi |
| 低带宽图传 | QQVGA | JPEG | 1 | 关 | 手动 `jpeg_buffer_size` 防偏小 |
| 无 PSRAM 板 | HVGA 及以下 | JPEG | 1 | 关 | fb_location=INTERNAL，注意内部 RAM 余量 |
| 全彩预览 | QVGA | RGB565 | 1-2 | 关 | RGB 路径慢、Wi-Fi 更糟（坑 #363） |

## 8. 与 Arduino 轨的差异

| 维度 | Arduino 轨 | IDF 组件轨 |
|---|---|---|
| 引入 | 内置库 / PIO | `idf_component.yml` 自动拉组件与 `esp_jpeg`；CMake 按 target 选源 |
| 芯片 | 更宽 | **仅 esp32/s2/s3/s31**（C3/C6 编不进） |
| 配置 | `board_config.h` 宏 | Kconfig（PSRAM、DMA 上限、栈/core、SCCB、JPEG 帧尺寸、PSRAM DMA） |
| 错误码 | 布尔/宏 | `esp_err_t` + `ESP_ERR_CAMERA_BASE 0x20000` |
| 生命周期 | 基本无 deinit | `esp_camera_deinit`、`esp_camera_reconfigure`；S3 停相机不停 LCD_CAM 时钟会拖垮 Wi-Fi |

## 9. 坑位索引（完整条目见 `known-pitfalls.md` #358–373）

| # | 症状一句话 |
|---|---|
| 358 | `frame buffer malloc failed`（PSRAM 未开/太小） |
| 359 | fb_count=2+LATEST 只见 1 帧（队列压缩） |
| 360 | `fb_get` 卡 4s 返 NULL（无 VSYNC/PCLK） |
| 361 | 调 quality 画质反降/体积反增（两套语义相反） |
| 362 | RGB565 偏色（大端解释） |
| 363 | RGB/YUV 慢且丢行（每帧 memcpy 过滤） |
| 364 | PSRAM DMA 花屏/半帧（cache 一致性） |
| 365 | 20MHz 下 OV2640 丢帧（高速采样时序） |
| 366 | 上电黑屏、探测全失败（PWDN 极性） |
| 367 | 指定 `sccb_i2c_port` 无效（sda!=-1 时不读） |
| 368 | SCCB 400k 提速不生效（默认 100k 且非上限） |
| 369 | 多任务同抢 `fb_get`（全局单队列） |
| 370 | 丢帧 `FBQ-SND/OVF`（消费慢） |
| 371 | S3 找不到硬件 JPEG 编码器（不存在） |
| 372 | GC0308/GC2145 设 JPEG 无效（`support_jpeg=false`） |
| 373 | 重复归还 fb / 归还后再读 → DMA 覆写 |

> ⚠️ 修正既有文档：`idf-camera-mjpeg.md:51` 坑 #188 的副因写反了——`pin_sccb_sda != -1` 时 `sccb_i2c_port` **根本不被读取**（`esp_camera.c:195-201`），不是「被覆盖」。

## 10. 验证路线

1. `idf.py set-target esp32s3 build` 编过官方示例；确认 `idf_component.yml` 拉到 `esp_jpeg`。
2. 串口看 `Detected camera at address=0x..` 与 `PID` 打印，确认探测命中型号。
3. 用 `examples/camera/take_picture` 或 MJPEG 示例验证帧率与稳定性；PSRAM DMA 开启前后对比花屏。
4. 逻辑分析仪量 XCLK 实际频率与 PCLK 时序（20MHz 边界问题靠仪器确认）。
