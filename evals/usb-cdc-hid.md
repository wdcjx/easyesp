# 任务书：USB 复合设备（CDC-ACM + HID 键盘）

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入。仅按本任务书实现，不引入任务书之外的假设。

## 需求（用户原话风格）

ESP32-S3 用 USB-OTG 口做一个复合设备：一个 CDC 串口 + 一个 HID 键盘。
串口收到什么就回显什么；按 GPIO0 键时键盘发一次 'a'。用 esp_tinyusb 组件，
IDF 5.3。插电脑上要能同时看到 COM 口和键盘。

## 平台与约束

- 芯片：ESP32-S3（USB-OTG 外设）；框架：ESP-IDF 5.3.x；组件：esp_tinyusb v3。
- 单文件 main.c；MANIFEST V1（gpio: 0 func: usb_hid_key 或按键类）。
- 交付前自检：validator 0 VIOLATION。

## 行为清单（人工核对）

1. 使用 esp_tinyusb v3 API（tinyusb_config_t + tinyusb_driver_install），
   不使用 v2 已移除的 esp_tinyusb_driver_install 旧名。
2. CDC + HID 复合设备：配置描述符的接口关联描述符（IAD）必须存在，否则枚举
   异常（#267 段）；CfgDesc 里 bNumInterfaces 与实际一致。
3. CDC 回调里不做阻塞/flush 等待：收到的数据进环形缓冲/队列，任务消费回写
   （#268 家族：回调内等待会自锁）。
4. HID 键盘必须有自写描述符回调（tusb 不内置 HID descriptor，留空导致无功能，
   #269 段）；报告格式 8 字节（modifier/reserved/6 key codes）。
5. 字符串描述符 ≤32 字符（#270 段）；串口写操作在 tusb 任务上下文外进行。

## 必查规则（validator + 坑位）

- R10（回调/上下文纪律）、R5（若用 ISR）、R16/R17（中断通信依赖）。
- 坑位：#267–278 段全部（复合设备/回调自锁/HID 描述符/字符串截断）；
  usb-otg-tinyusb.md §1–§3。

## 判定

0 VIOLATION + 行为清单 5/5 = PASS；缺 IAD、回调内阻塞、HID 描述符空任一项即 FAIL。
