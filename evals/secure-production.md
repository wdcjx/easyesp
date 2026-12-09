# 任务书：量产固件 Secure Boot V2 + Flash 加密产线流程

> 何时读：技能评测用（见 evals/README.md），非面向最终用户的功能需求文档。
> 状态：静态测试输入。仅按本任务书实现，不引入任务书之外的假设。

## 需求（用户原话风格）

我们要量产 ESP32-S3 产品，固件要开 Secure Boot V2 和 Flash 加密，防止抄板
和固件被改。给我一套完整的产线流程：密钥怎么生成、怎么签名、烧录脚本怎么
写、怎么防止烧录后被人读出来。IDF 5.3。

## 平台与约束

- 芯片：ESP32-S3；框架：ESP-IDF 5.3.x；不写 C 代码，交付为
  docs + 产线脚本（bash/py 片段）+ sdkconfig 关键项清单。
- 交付前自检：脚本逻辑自洽即可（validator 可选，产物以文档为主）。

## 行为清单（人工核对）

1. 密钥层级说明：Secure Boot 签名密钥（espsecure.py generate_signing_key）、
   Flash 加密密钥（NVS 加密可离线烧录）；密钥文件不入库。
2. 启用顺序：先编译签名的 bootloader/app → 首次安全启动让 eFuse 自动烧写
   （或明确 efuse 烧录命令）；sdkconfig 关键项（SECURE_BOOT、FLASH_ENC）列出。
3. 安全启动 + 加密同时启用后，普通 `idf.py flash` 会被拒绝：说明用
   `encrypted-flash` 流程或 `--no-stub`（#305 段家族）。
4. NVS 加密：nvs_keys 分区使用前必须 erase（#306 段家族），否则首启失败。
5. 产线脚本含 digest 校验（espsecure.py digest_rsa_public_key）与产线自检
   步骤；说明 JTAG/UART 下载的禁用路径（eFuse DIS_PAD/HARD_DIS）。
6. 防读出：加密后 esp_flash_read 读到明文即说明未加密（#308 段家族提示）。

## 必查规则（validator + 坑位）

- 无 C 代码任务：以文档事实核对为主；若给 .c 自检代码，按 R16/R17 检查。
- 坑位：#301–320 段全部；secure-boot-flash-encryption.md §2–§5。

## 判定

文档 6/6 + 无 eFuse/密钥流程事实错误 = PASS；顺序颠倒（先烧 eFuse 后验签）、
漏 nvs_keys erase、普通烧录当加密流程用任一即 FAIL。
