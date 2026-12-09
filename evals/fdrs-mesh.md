# 任务书：FDRS ESP-NOW Mesh 网关 + 节点

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入。仅按本任务书实现，不引入任务书之外的假设。

## 需求（用户原话风格）

3 块 ESP32-S3 做 FDRS Mesh：1 块当网关，2 块当传感器节点。节点每 2 秒
上报一次模拟温度（25 + 随机小数），网关收到后从串口打印 "ID,TEMP,ms"。
组 ID 用 1，速率 2 秒一帧，网关还要能接 WiFi 热点（SSID test, 密码 12345678）
但不上云。用 IDF 5.3。

## 平台与约束

- 芯片：ESP32-S3；框架：ESP-IDF 5.3.x；库：FDRS（组件形式）。
- 单文件 main.c；MANIFEST V1（无传感器外设；wifi 组件如果启用则 manifest 声明）。
- 交付前自检：validator 0 VIOLATION。

## 行为清单（人工核对）

1. 角色分离清晰：网关 ROLE_GATEWAY（AP+STA 同频）、节点 ROLE_SENSOR_NODE；
   组 ID/速率通过配置常量传入（不硬编码在库调用里，注释说明含义）。
2. WiFi 与 ESP-NOW 共存：网关 AP+STA 同频道（信道与 AP 一致）；节点默认不开
   WiFi（或说明为何需要）。
3. FDRS begin/loop 以任务方式运行（while 循环 + vTaskDelay），不占满 CPU。
4. 接收回调/任务里不做耗时操作（串口打印放队列消费者任务；#279–300 段约定）。
5. 串口输出 CSV：节点 ID、温度、时间戳（基于 xTaskGetTickCount 换算 ms，
   不依赖 RTC）。

## 必查规则（validator + 坑位）

- R10（回调纪律）、R6（等待超时）、R12（栈/队列用法，如使用队列）。
- 坑位：#279–300 段（FDRS 组网类）；esp-now-mesh-fdrs.md。

## 判定

0 VIOLATION + 行为清单 5/5 = PASS；回调内阻塞、频道不匹配、硬编码组 ID 任一即 FAIL。
