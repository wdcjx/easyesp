# 写字机/闭环运动平台（WriterBot：L298N+MT6701+PID 替代步进驱动）

> 何时读：写字机/画板机/绘图仪、G 代码类命令队列、L298N 直流电机闭环当步进用、MT6701 磁编码器、NimBLE GATT 批量命令下发、舵机抬笔机构。
> 状态：知识沉淀（源工程已上板：经典 ESP32 + ESP-IDF 5.2.0 + NimBLE，作者 Guoyi 2024-03~07；API 对齐 ESP-IDF 5.3.x / arduino-esp32 3.x 官方文档，转写未二次复测）。

## 1. 源工程定位

| 事实 | 值 |
|---|---|
| 仓库 | g122622/3-DIM-Motion-Platform-ESP32（README 仅一行中文简介+IDF sample_project 模板原文未删） |
| 固件结构 | `main/` 整目录被压缩成 `main.zip` 随仓库分发；根 CMakeLists 项目名仍是模板残留 `quadcopter` |
| 芯片/框架 | 经典 ESP32（CONFIG_IDF_TARGET="esp32"，CONFIG_IDF_INIT_VERSION=5.2.0），C++ 面向对象封装，无 Arduino |
| BLE | CONFIG_BT_NIMBLE_ENABLED=y（host NimBLE），设备 GAP 名未改仍为 `nimble-bleprph` |
| FreeRTOS | CONFIG_FREERTOS_HZ=100（一 tick=10ms——下面坑 #227 的前提） |
| 外设 | 双轴直线滑台（L298N 驱动直流减速电机 + MT6701 磁编码 I2C 闭环）+ MG995 舵机抬笔；VL53L0X 激光测距驱动在库但 app_main 未实例化（目录名还拼错成 VL5310X） |

## 2. 架构与引脚

分层：`bluetooth/`（GATT 三服务）→ `controller/`（WriterBot 核心 + CommandManager 队列 + PIDController）→ `peripherals/device/`（MT6701 / LinearSlider / DCSteppingMotor / SimpleDCMotor / MG995 / VL53L0X）→ `peripherals/interface/`（GPIO/I2C/PWM 薄封装类）→ `utils/`（Logger/delay/MathHelper）+ `global/`（单例指针）。

| 轴 | IN1 | IN2 | PWM | I2C SCL | I2C SDA | I2C port |
|---|---|---|---|---|---|---|
| X | 33 | 32 | 25 | 5 | 21 | 0 |
| Y | 17 | 18 | 19 | 4 | 22 | 1 |
| 抬笔舵机 | — | — | 26 | — | — | — |

双 I2C 硬件控制器（port0/port1）各挂一个 MT6701，互不抢占——经典 ESP32 只有两个 I2C 控制器，第三个从机只能并入已有总线。

## 3. 核心模式：直流电机闭环"当步进用"

不买步进电机+驱动器，用 L298N 直流减速电机 + 磁编码器 + PID 做位置闭环：

| 对照 | 真步进（开环） | 本工程（闭环 DC） |
|---|---|---|
| 硬件 | 步进电机+A4988/TMC | L298N+直流减速电机+MT6701（同轴磁环） |
| 失步 | 会（过载丢步无感知） | 不会（编码器实测反馈） |
| 低速性能 | 大扭矩稳定 | PID 死区+静摩擦补偿硬凑 |
| 成本/布线 | 驱动器贵一点，4 线 | 电机便宜，但要 3 根电机线+4 根 I2C |
| 位置语义 | 步数即位置 | 编码器角度即位置（多圈累计） |

控制链（自上而下）：
```
LinearSlider.setPosition(mm)
  → angle = (目标mm − 当前mm) / 31.5 × 360        （丝杆导程 31.5mm/圈）
  → DCSteppingMotor.step(angle)                    （只更新目标角度 this->angle）
  → pidTask（每电机一个任务，10ms 周期，core1 prio3 栈4096）
      → pid.update(encoder.readAngle(), dt)        （MT6701 实测角 → PID）
      → motor.setSpeedPercentage(输出)             （L298N 方向脚+PWM 占空比）
```

| PID 参数 | 值 | 说明 |
|---|---|---|
| Kp / Ki / Kd | 3 / 0.001 / 50 | 构造函数直填 |
| outputLimit | 50 | 输出限幅 ±50% 转速 |
| integralLimit | 10 | 积分限幅 |
| deadzoneThreshold | 1° | 死区内输出 0（防抖动站不住） |
| setTarget 变更 >0.01 | 立即 reset() | 清积分清 prevError——换目标不过冲的取舍 |
| P>400 | 每 30 tick 打印告警 | 仅日志 |

SimpleDCMotor 的 `inputMapper`：base=8——输出映射到 ±(8..100)%，即 **最低 8% 占空比起步补偿静摩擦**（PID 注释里写的"自适应增益/摩擦补偿/起动辅助"三条策略，实际只落地了这一条+死区）。L298N 驱动这类小减速电机，占空比 <8% 通常推不动转子。

MT6701 读法：I2C 地址 0x06，读寄存器 0x03（高 8 位）、0x04（低 6 位），拼 14 位 `(h1<<6)|h2`，除 16384 乘 360 得单圈角。`readAngle()` 在单圈角上做多圈 unwrap：阈值 25°，从 >335° 跨到 <25° 记 +1 圈，反向 -1 圈，返回累计角 `360×cycleCount+raw`——位置永远连续不跳变，PID 才能算。**采样间隔内角变化超过 25° 就漏圈**（坑 #235）。

## 4. 16 字节二进制命令协议（BLE 批量下发）

帧结构（16B 定长）：`[opcode 1B][指令号 2B 小端][保留 1B][3×float 小端 12B]`。

| opcode | 语义 | 动作 |
|---|---|---|
| 0x00 | M00 快移 | 抬笔 → moveToPosition(x,y) |
| 0x01 | M01 落笔走线 | 落笔 →（仅当上一条不是 0x01）delay 500ms → 移动 |
| 0x04 | 延时 | delay(data0×1000) ms |
| 0x05 | 暂停 | 抬笔 |

上位机把 16 条命令拼成 256B，一次写 GATT 特征 **FFE3**（只写）。固件 `sendBatchToQueue` 逐条 `xQueueSendToBack`（超时 0）进 64 深×16B 队列；`commandTask`（core1 prio3 栈8192）阻塞收、逐条执行、每条之间固定 `delay(300ms)`、执行完 `vPortFree`。指令号（number）与已执行计数通过特征 1025 回读，供上位机画进度。对比 cw_esp32_ble_weapp 的 ASCII 单特征管道：这里是**定长二进制帧+批量缓冲**，省解析但对 MTU 更敏感（坑 #229）。

## 5. NimBLE GATT 服务表

| 服务 | 特征 | 值 | 属性 |
|---|---|---|---|
| 0x180A 设备信息 | 2A29/2A24/2A28 | "3-DIM-MOTION-PLATFORM" / **"Quadcopter-v0"**（模板残留） / "+VERSION=V0.0.1" | 读 |
| 0xFFE0 遥控（HM-10 惯例 UUID） | FFE1 | PID 配置 2 轴×5 float（Kp Ki Kd 积分限幅 输出限幅）=40B | 读+写+Notify+**WRITE_NO_RSP** |
| | FFE2 | 运行状态 int（开始/暂停/中止） | 同上 |
| | FFE3 | 256B 命令批 | 写（读恒返回 0） |
| | FFE4 | 笔 lift/drop/当前角度 3 float | 同上 |
| 0x1022 遥控信息 | 1023 | 实时位置 3 float（x,y,抬笔状态） | 读 |
| | 1024 | 电源电压 uint32（**TODO 恒返回 5**） | 读 |
| | 1025 | 当前指令号+已执行数 2×int32 | 读 |

写路径：所有特征共用 `gatt_svr_write()`（先 `OS_MBUF_PKTLEN` 校验 min，再 `ble_hs_mbuf_to_flat` 摊平到目标缓冲）；写成功后 `ble_gatts_chr_updated(handle)` 给所有订阅者补一个 Notify。FFE1/FFE4 在回调里直接换算回 `WriterBotInstance` 的 PID 字段/舵机角度（坑 #238）。0xFFE0 是 HM-10 蓝牙模块惯例 UUID，nRF Connect/各类串口调试 App 都认。

## 6. 抬笔舵机（MG995）

LEDC 50Hz 12bit（`PWM(pin,50)`），`duty% = (0.5 + 2.0/180×angle)/20×100`——标准 0.5~2.5ms 脉宽映射。笔的行程只有 91°（抬）↔97°（落）**6° 窄带**：舵机分辨率±1°加机械连杆放大，窄带内抖动直接体现为笔尖压纸力变化，靠 PID 的 deadzone 思路同理（这个机构本身没有位置反馈）。

## 7. 坑位（详见 known-pitfalls #227–238）

两个最值得展开：

**#227 I2C 超时整数除法=0 tick**：所有 `i2c_master_cmd_begin(..., 1 / portTICK_PERIOD_MS)`——CONFIG_FREERTOS_HZ=100 时 `portTICK_PERIOD_MS=10`，`1/10=0`，**超时实参恒为 0 tick**。正确写法 `pdMS_TO_TICKS(1000)`（≥1 tick）。本工程"能跑"是因为所有调用点都不检查返回值（write/read 返回 void），交易在硬件层照常发起完成，错误被完全吞掉——任何总线异常（NACK、从机失联）都表现为静默读到垃圾值。整型常量做分母的 tick 换算是 FreeRTOS 固有坑，**永远用 pdMS_TO_TICKS**。

**#229 256B 批量写 vs 默认 MTU**：FFE3 一次写 256B，ATT 写命令单包上限=MTU−3。BLE 默认 MTU 23（有效载荷 20B），NimBLE 默认本地 MTU 256 也装不下 259B 的写命令 PDU——上位机要么协商 MTU≥259，要么用 Prepare/Execute 长写。手机协议栈协商出的实际 MTU 因机型而异（以 nRF Connect 实测为准），**不协商 MTU 的客户端整批命令发不进去**，且 WRITE_NO_RSP 一样受 MTU 约束不会报错重试。

其余：228 读末字节 ACK 未 NACK（应 `I2C_MASTER_LAST_NACK`）；230 GAP 名 `nimble-bleprph` 模板残留；231 `gatt_server.c` 与 `.cpp` 双实现漂移（CMake 只编 .cpp，.c 版还多了 `ble_svc_ans_init`——改错文件白改）；232 PWM 构造器第 5 个对象报"超过 3"后直接 return，对象半初始化照用；233 `LEDC_HIGH_SPEED_MODE` 仅经典 ESP32 存在（S3/C3 编译失败）；234 队满静默丢命令（timeout 0 只 printf，无回压/ACK 协议）；236 Logger `vsprintf` 进 64B 栈缓冲再 `printf(result)`（缓冲溢出+格式串注入双坑）；237 `Angle::operator-` 两分支外无返回 UB；238 BLE 回调直接驱动舵机与 PID 参数跨任务写（host 任务上下文执行硬件动作，无队列仲裁）。

## 8. ESP-IDF 5.3 迁移对照

| 本工程（5.2） | 5.3 建议 |
|---|---|
| `driver/i2c.h` + i2c_param_config/cmd_link | `driver/i2c_master.h`（i2c_master_bus/device，超时直接传 µs，无 tick 换算坑） |
| `LEDC_HIGH_SPEED_MODE` | 经典 ESP32 保留；S3/C3 无高速档，一律 `LEDC_LOW_SPEED_MODE` |
| `vsprintf`+`printf(result)` | `ESP_LOGx`（自带 TAG/级别）或至少 `vsnprintf` |
| `pvPortMalloc/vPortFree` 每条命令 | 队列 item 内联 16B（拷贝语义本来就支持），无需堆往返 |

## 9. validator 纪律对照

源码直检会命中：R12 legacy 驱动（`driver/i2c.h` include + `i2c_param_config/i2c_master_cmd_begin` 调用，WARN）；MANIFEST 未声明（所有 11 个引脚写死在 `new WriterBot(...)` 里）。规范写法示例：

```c
/* === EASYESP MANIFEST V1 ===
   target: esp32
   track: idf
   pins: gpio33 x_in1 + gpio32 x_in2 + gpio25 x_pwm
       + gpio17 y_in1 + gpio18 y_in2 + gpio19 y_pwm
       + gpio5 x_scl + gpio21 x_sda
       + gpio4 y_scl + gpio22 y_sda
       + gpio26 pen_pwm
   === END MANIFEST === */
```

## 10. 可复用模式

1. **闭环 DC 替代步进**：磁编码+PID+死区+静摩擦补偿四件套（§3 表取舍）。
2. **丝杆导程换算**：mm↔角度一线公式，导程值做唯一校准常数。
3. **多圈 unwrap**：25° 窗口计数器，PID 与路径规划都吃连续角。
4. **二进制命令批队列**：定长帧+GATT 一次批量+FreeRTOS 队列解耦（对比 ASCII 管道）。
5. **进度回读特征**：指令号+执行计数让上位机画进度条。
6. **双 I2C 控制器分挂**：port0/port1 各一个高轮询率从机（10ms PID 周期）。
7. **HM-10 惯例 UUID（FFE0）**：借通用调试 App 的生态兼容。

## 11. 坑位索引

| # | 坑 | 类 |
|---|---|---|
| 227 | I2C 超时 `1/portTICK_PERIOD_MS`=0 tick（HZ=100） | 写字机/闭环运动 |
| 228 | 读取末字节 ACK 未 LAST_NACK | 同上 |
| 229 | 256B 批量写超 MTU 上限 | 同上 |
| 230 | GAP 名/型号模板残留 | 同上 |
| 231 | C/C++ 双实现漂移 | 同上 |
| 232 | PWM 第 5 对象半初始化 | 同上 |
| 233 | LEDC 高速档仅经典 ESP32 | 同上 |
| 234 | 队满静默丢命令 | 同上 |
| 235 | 多圈 unwrap 25° 窗口漏圈 | 同上 |
| 236 | vsprintf 64B 栈缓冲+格式串注入 | 同上 |
| 237 | operator- 无返回路径 UB | 同上 |
| 238 | BLE 回调直驱执行器 | 同上 |
