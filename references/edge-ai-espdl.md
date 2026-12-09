# 边缘 AI：ESP-DL / TFLite-Micro 量化部署

> **适用版本**：ESP-IDF v5.3+；ESP-DL v3.x（组件 `espressif/esp-dl`）；ESP-PPQ 量化工具
> **状态**：**源码精读（API 层）**——esp-dl master（2026-12 快照）README 实读 + `dl_model_base.hpp`/`dl_define.hpp`/`dl_memory_manager.hpp` 实读（Model 构造/run/profile/quant_type）；量化工具与模型动物园细节来自官方文档与调研报告，未逐条源码核对（文中已标「经验值/文档说法」）。
> **与近邻文档分工**：**[xiaozhi-voice-assistant.md](xiaozhi-voice-assistant.md)** 是完整的语音应用（ASR/LLM/TTS 云链路）；本文是**模型侧通用范式**：训练成品 → 量化 → `.espdl` → 固件内推理 → 内存预算。**cam-ov2640.md** 是"取图"，本文是"理解图"。
> **何时读**：用户要把自己的模型（分类/检测/OCR/关键点/语音唤醒）跑在 S3/P4 上，或在问"能不能在 ESP32 上跑 YOLO/人脸识别/离线语音"时。

## 0. 一页速查

| 步骤 | 工具 | 产物 |
|---|---|---|
| 训练/导出 | PyTorch/TensorFlow → ONNX | `model.onnx` |
| 校准量化 | `pip install esp-ppq`（ESP-PPQ） | `.espdl`（FlatBuffers） |
| 嵌入工程 | 把 `.espdl` 放进 components（或 SPIFFS/分区/sdcard） | `dl::Model` 可加载 |
| 推理 | `dl::Model::run()` | Tensor |
| 压内存 | `dl::memory_manager` 自动规划（greedy） | — |
| 生产裁剪 | 按需剥离算子（2026-11 起支持） | 固件缩小 |

**选型一句话**：能导成 ONNX 且算子被支持 → ESP-DL；已有 TFLite 模型/生态 → esp-tflite-micro（功能少、更通用）；两个都别指望在 C2/C3 上跑检测——**S3/P4 起步**（PSRAM + 向量指令）。

## 1. 生态定位

| 框架 | 定位 | 模型格式 | 硬件 |
|---|---|---|---|
| **ESP-DL v3.x** | Espressif 自研推理框架，官方 README 定位 ESP32/S3/P4 | `.espdl`（FlatBuffers，零拷贝） | S3/P4；C3/经典 ESP32 仅小模型，以实测为准 |
| ESP-PPQ | 基于 ppq 的量化器（2025-07 改名，`ppq`→`esp-ppq`） | ONNX → `.espdl` | 主机侧 |
| esp-tflite-micro | Google TFLite Micro 的 IDF 移植 | `.tflite`（int8） | 全系（性能一般） |
| esp-detection | YOLO 系检测训练/部署脚手架 | — | S3/P4 |
| ESP-DL Model Zoo | 现成量化模型（`models/` 目录，含检测/分类/人脸/OCR/姿态等，以仓库为准） | `.espdl` | S3/P4 |

**模型动物园**（`esp-dl/models/`）覆盖：cat/dog/person/hand/gesture/face 检测与识别、YOLO11 检测/姿态/分割、PP-OCR v6、说话人验证、motion detect、LTDETR v2。**优先用现成模型**——量化调参比训练本身更耗时。

## 2. 量化方案（`.espdl` 的核心）

| 精度 | 含义 | 用途 |
|---|---|---|
| w8a8 | 权重/激活均 8-bit | 默认，最快 |
| w16a16 | 全 16-bit | 精度敏感层 |
| w8a16 | 混合（权重 8、激活 16） | 精度/速度折中 |

- 同一模型内**逐层混用**（如 Conv 用 w8a8、最后几层 w16a16）保精度。
- 激活函数除 ReLU/PReLU 外走 **8-bit LUT**（查表；官方文档说法），任意激活复杂度恒定——这是 ESP-DL 敢用复杂激活的原因。
- **先查算子支持表**（`operator_support_state.md`）：不支持的算子会在量化阶段直接失败或 fallback 成 float（S3/P4 无 FPU 优势，性能崩）。
- 训练量化阈值（TQT）：较新版本支持 `TrainedQuantizedThresholdPass`（以 esp-ppq release notes 为准），精度回归时优先试它。

## 3. 部署 API（dl_model_base.hpp 实读）

```cpp
#include "dl_model_base.hpp"
// 三种加载位置（构造函数第一参）：
//   MODEL_LOCATION_IN_FLASH_RODATA   → 传 rodata 地址（EMBED_FILES）
//   MODEL_LOCATION_IN_FLASH_PARTITION→ 传分区 label（适合大模型/OTA 更新模型）
//   MODEL_LOCATION_IN_SDCARD         → 传路径（SD 卡/SDMMC）
dl::Model *model = new dl::Model(
    model_path_or_label,
    fbs::MODEL_LOCATION_IN_FLASH_PARTITION,
    /*max_internal_size=*/300 * 1024,   // 内部 RAM 上限，其余进 PSRAM
    /*mm_type=*/dl::MEMORY_MANAGER_GREEDY,
    /*key=*/nullptr,                     // 加密模型 key（const uint8_t*，非字符串）
    /*param_copy=*/true);                // false=参数留 flash 省 PSRAM，牺牲速度（仅 rodata/partition 生效）

model->run();                        // 整图推理（单核）
model->run(model->get_input(), dl::RUNTIME_MODE_MULTI_CORE);  // 双核（Conv 类）
dl::TensorBase *out = model->get_output();   // 或 get_output("name")
```

关键权衡：

| 参数 | 取 true/false 的代价 |
|---|---|
| `max_internal_size` | 太小 → 层全排进 PSRAM（慢 2–4 倍）；太大 → 内部 RAM 被占，Wi-Fi/BLE 崩 |
| `param_copy=false` | 省 PSRAM，但每次推理从 flash 读参数（QIO 速度）——小模型不明显，大模型明显慢 |
| `RUNTIME_MODE_MULTI_CORE` | Conv2D/DepthwiseConv2D 支持双核；其他算子单核 |
| 静态内存规划 | 自动把层分配到"内部 RAM / PSRAM"最优位置，**不要手写 tensor 分配** |

调试 API：`profile()`（内存+逐层耗时）、`profile_memory()`、`profile_module()`、`get_inputs()/get_outputs()`。

## 4. 内存预算（经验值，非源码承诺）

- **PSRAM 是前提**：YOLO11n 输入 640×640 需 ~4–6MB（权重+激活）；S3 8MB PSRAM 的模组（N8R8）是甜点。
- 内部 RAM 只留给"首层卷积 + 输出层 + 流水线缓冲"（几百 KB）；`max_internal_size` 设 256–512KB。
- 与 Wi-Fi 共存：推理峰值期间 Wi-Fi 需要 ~40–60KB 内部 DMA 缓冲——**在 PSRAM 里给模型留够，内部 RAM 给 Wi-Fi 留够**。冲突时先崩的是 Wi-Fi（`no mem` 重启）。
- 每帧推理后 `dl::memory_manager` 复用缓冲，**不要每帧新建 Model**（初始化 200–500ms）。

## 5. 落地流程（从训练成品到固件）

1. 导出 ONNX（`torch.onnx.export`，固定 batch=1、静态 shape）。
2. 查算子支持 → 不支持则改结构（如把 `SiLU` 换 `ReLU`、去掉 `Resize` 外的特殊算子）。
3. ESP-PPQ 量化：校准集 100–500 张（覆盖分布）；看逐层误差，必要时混合精度。
4. 输出 `.espdl`，用 netron 打开核对（README 明示支持 `.espdl` 可视化）。
5. 放进工程：`components/model/` 作为 IDF 组件（`.espdl` + CMake 的 `EMBED_FILES`），或烧到独立分区。
6. 前处理/后处理按模型约定写（归一化、NMS）——**前处理错误是 90% "模型在板子上不准"的原因**。
7. `profile()` 确认单帧耗时；超预算就降分辨率/换小模型，别硬调。

## 6. 常见误用

| 误用 | 后果 | 正解 |
|---|---|---|
| C3/C2 跑 YOLO | OOM/秒级延迟 | S3/P4 起步 |
| 没 PSRAM 跑检测 | 分配失败重启 | N8R8 以上模组 |
| 不查算子表就量化 | 量化失败/性能崩 | 先查 `operator_support_state.md` |
| 校准集只用一个场景 | 实机精度差 | 覆盖光照/角度/背景 |
| 每帧 new Model | 卡顿 | 一次加载常驻 |
| `max_internal_size` 全给内部 RAM | Wi-Fi 崩 | 内部 256–512KB 封顶 |
| 忽略前处理 | 推理正常但结果错 | 与训练脚本逐位对齐 |
| 用 float 模型 | S3 无 FPU 优势 | 必须量化 |

## 7. 坑位索引

本文配套的坑：#398–#407（见 [known-pitfalls.md](known-pitfalls.md)）——芯片选型错 / PSRAM 不足 / 算子不支持 / 校准分布偏差 / 内部 RAM 抢占 Wi-Fi / 每帧重建模型 / 前处理不一致 / `.espdl` 版本不兼容 / 忘开 `SPIRAM_RODATA` / 模型文件塞满 flash。

> **配套**：[symptom-quickref.md](symptom-quickref.md) §9.33；模型动物园与 benchmark 见 esp-dl 仓库 README。
