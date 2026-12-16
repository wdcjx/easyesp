# 量产安全四件套：Secure Boot V2 / Flash Encryption / NVS 加密 / eFuse 密钥

> **来源**：esp-idf `examples/security`（master + release/v5.3）+ `esp-secure_cert_mgr`（main 分支）官方仓库逐文件精读。
> **覆盖芯片**：ESP32 / S2 / S3 / C2 / C3 / C6 / H2 / C5 / P4（Key Manager 与部分特性见各节芯片门槛）。
> **适用场景**：产品出厂前的安全配置、产线烧录流程、RMA 返厂维修、出厂预配证书、量产前自查清单。

---

## 1. 攻击者模型：四件套各防什么

| 机制 | 防护目标 | 不防什么 |
|---|---|---|
| Secure Boot V2 | 非授权固件刷入/篡改 bootloader 或 app（ROM 验签 RSA-PSS / ECDSA / Ed25519） | 已授权固件的逻辑漏洞；物理侧信道 |
| Flash Encryption | 直接从 flash 芯片读固件/数据（密文落盘） | 拿到运行中芯片内存；自定义未加密分区 |
| NVS 加密 | 从 flash dump 提取 NVS 明文（Wi-Fi 密码、token） | 调试器读 RAM；密钥本身泄漏 |
| JTAG 禁用 + Secure Download Mode | 调试口刷写/读取 | 已知密钥的合法 RMA 流程 |

**组合纪律**：量产设备应同时启用 SB V2 + FE(RELEASE) + NVS 加密 + JTAG 软禁 + Secure Download Mode。任何单独一项都可被绕过（例：只开 SB 不开 FE → 攻击者改 NVS 里的 Wi-Fi 凭据让设备连自己的热点）。

---

## 2. Secure Boot V2

### 2.1 密钥层级与签名链

```
secure_boot_signing_key.pem (RSA 3072 / ECDSA / Ed25519, 主机保管)
   ├─ idf.py secure-generate-signing-key -v2 --scheme rsa3072
   ├─ idf.py secure-generate-key-digest → digest.bin (公钥摘要)
   │     espefuse.py burn_key BLOCK_KEY0 digest.bin SECURE_BOOT_DIGEST0
   └─ 构建期: CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES=y 自动对 bootloader+app 签名
         ROM → 二级 bootloader（RSA-PSS 验签）→ app 分区验签 → OTA 验签
```

- **ROM 只认摘要**：私钥永不进设备；eFuse 里存的是公钥摘要（DIGEST0-2 三个槽位）。
- **签名失败症状**：`image signature: 0x1` / `Secure Boot V2 signature verification failed` → 私钥与烧录的 digest 不匹配。
- **RSA 密钥必须 RSA-3072 起步**（2048 会被构建系统拒绝）；`--scheme` 可选 `rsa3072 | ecdsa256 | ed25519`。

### 2.2 多密钥与自动撤销（revoke）

```
espefuse.py burn_key BLOCK_KEY0 digest0.bin SECURE_BOOT_DIGEST0
espefuse.py burn_key BLOCK_KEY1 digest1.bin SECURE_BOOT_DIGEST1   # 备用密钥
```

- 首启时固件自动烧 `SECURE_BOOT_DIGEST1/2` 的 revoke 位（日志 `unused SECURE_BOOT_DIGEST1 will be Revoked`）——**没备份 PEM 而丢了私钥，设备即变砖**：eFuse 撤销不可逆。
- 产线推荐多密钥：主密钥泄漏后可用备用密钥签名新固件（用 `idf.py secure-sign-data --version 2 -a` 附加签名，工作目录必须是 `build/`）。

### 2.3 固件自烧 release 模式（量产 app 内嵌逻辑）

```c
bool sb_release = esp_secure_boot_cfg_verify_release_mode();
if (!sb_release) {
    esp_efuse_batch_write_begin();
    if (esp_secure_boot_enable_secure_features() == ESP_OK) {
        esp_efuse_batch_write_commit();      // 原子提交一批 eFuse
    } else {
        esp_efuse_batch_write_cancel();
    }
    esp_restart();                           // 烧完必须重启才生效
}
```

- `esp_efuse_batch_write_begin/commit/cancel`：eFuse 批量写事务，避免烧一半。
- **首启日志 RELEASE/DEVELOPMENT 失配报错可忽略**：固件烧完 eFuse 重启后自然对齐。
- 注意 `esp_secure_boot_enable_secure_features()` 同时会烧 `SECURE_BOOT_AGGRESSIVE_REVOKE`（任一验签失败即撤销全部密钥）——开发板别乱用。

### 2.4 量产 sdkconfig 骨架（官方 security_features_app 实测）

```ini
CONFIG_SECURE_SIGNED_ON_BOOT=y
CONFIG_SECURE_SIGNED_ON_UPDATE=y
CONFIG_SECURE_SIGNED_APPS=y
CONFIG_SECURE_BOOT_V2_RSA_ENABLED=y
CONFIG_SECURE_SIGNED_APPS_RSA_SCHEME=y
CONFIG_SECURE_BOOT=y
CONFIG_SECURE_BOOT_V2_ENABLED=y
CONFIG_SECURE_BOOT_BUILD_SIGNED_BINARIES=y
CONFIG_SECURE_BOOT_SIGNING_KEY="secure_boot_signing_key.pem"
CONFIG_SECURE_BOOT_FLASH_BOOTLOADER_DEFAULT=y
```

---

## 3. Flash Encryption

### 3.1 开关与模式

| 项 | ESP32 | S2/S3/C3/C6/H2/C5/P4 |
|---|---|---|
| eFuse | `FLASH_CRYPT_CNT` | `SPI_BOOT_CRYPT_CNT` |
| 算法 | AES（单密钥，CRYPT_CONFIG=0xF） | AES-XTS（双密钥） |
| 开发模式 | 允许明文重烧（`encrypted-flash` 命令族） | 同左 |
| RELEASE 模式 | 强制全部密文 + 禁 UART 读写 | 同左 |

- **DEVELOPMENT vs RELEASE**：开发模式保留 `esptool` 明文烧录能力（仅加密 app/bootloader）；RELEASE 模式下 flash 全密文且 eFuse 禁用下载模式的解密/缓存能力。`CONFIG_SECURE_FLASH_ENCRYPTION_MODE_RELEASE=y`。
- **固件侧自检/自烧**：`esp_flash_encryption_cfg_verify_release_mode()` / `esp_flash_encryption_set_release_mode()`。

### 3.2 首启日志（排障定位锚）

```
Flash encryption completed
0 plaintext flashes left          ← 计数归零才说明全密文化
Disabling UART bootloader encryption capability
Disabling UART bootloader decryption capability
Disabling UART bootloader MMU cache capability
Resetting to bootloader...
```

### 3.3 分区表偏移铁律

bootloader 启用签名+加密后体积变大，**分区表偏移必须从 0x8000 前移**（官方两例分别用 0x9000 / 0xD000）：

```ini
CONFIG_PARTITION_TABLE_OFFSET=0xD000
```

不调整的症状：bootloader 与分区表重叠，烧录后 `invalid header: 0xffffffff` 或首启直接 boot loop。

分区 CSV 中需要加密的数据分区显式加 `encrypted` 标志（NVS / nvs_keys 自动加密，`storage, data, 0xff, , 0x1000, encrypted` 这种自定义分区不会自动加密）。

### 3.4 烧录命令族（加密后的唯一正确姿势）

```bash
idf.py flash                      # ✗ 首启之后明文烧不上（RELEASE 模式）
idf.py encrypted-app-flash        # ✓ 仅 app：本地用 flash 加密密钥先离线加密
idf.py encrypted-flash            # ✓ bootloader+partition-table+app 全套
esptool.py --no-stub write-flash --force 0x0 bootloader-enc.bin   # ✓ 手动路径
```

- `--no-stub` 是**必须**的：ROM 下载模式没有 stub 的地址重映射干扰，加密镜像按原样写入。
- 离线加密（产线不接主机密钥路径）：`idf.py secure-encrypt-flash-data --aes-xts --keyfile xts.bin --address 0x0 bootloader.bin`——可对 bootloader(0x0)/分区表(0xD000)/app(0x20000) 逐分区加密后 `merge-bin` 一次烧。

### 3.5 XTS 双密钥限制（离线加密排障）

`espsecure` 的 AES-XTS 实现不接受对称密钥（key_twin == key 用作加解密密钥相同）；ESP32 旧 AES 单密钥则可以全零：

```python
# 官方 pytest 的产线预备密钥
esp32:  key = b'\x00' * 32                      # 单密钥全零可用
esp32c3+: key = b'\xff' + b'\x00' * 31          # XTS 双密钥必须不对称
```

自制产线密钥若两半相同，`espsecure encrypt_flash_data` 与芯片行为将不一致（本地加密结果 ≠ 芯片运行时加密结果）。

### 3.6 密文验证（读回三元对照）

```c
esp_partition_write(p, 0, plain, 32);      // 明文 API 写（硬件透明加密）
esp_partition_read(p, 0, buf, 32);         // → 读回明文 ✓
esp_flash_read(NULL, buf, p->address, 32); // → 读回密文（NULL=默认芯片对象）
```

**验证加密是否生效必须用 `esp_flash_read`**：`esp_partition_read` 走 MMU 解密路径永远给你明文，用它验证等于没验。

### 3.7 只加密镜像长度

`CONFIG_SECURE_FLASH_ENCRYPT_ONLY_IMAGE_LEN_IN_APP_PART=y`：app 分区只加密实际镜像长度（剩余区域可存非敏感数据），配合 `CONFIG_SECURE_FLASH_CHECK_ENC_EN_IN_APP=y` 运行时校验。

---

## 4. NVS 加密：两条路线

| 路线 | 密钥存哪 | 依赖 | 适用 |
|---|---|---|---|
| **flash-encryption 保护** | `nvs_keys` 分区（本身被 FE 加密） | Flash Encryption 必须开 | S2/S3 通用 |
| **HMAC 派生**（v5.1+） | eFuse HMAC 块（`HMAC_UP` purpose） | 仅 HMAC 外设芯片（C3/C6/H2/S3 等） | 不想开 FE 也要 NVS 加密 |

### 4.1 HMAC 路线（推荐，无 nvs_keys 分区）

```bash
# 主机：生成并烧 HMAC 密钥（块空时固件首启也会自己生成）
espefuse.py burn_key BLOCK_KEY0 hmac_key.bin HMAC_UP
```

```c
nvs_sec_cfg_t cfg = {};
nvs_sec_scheme_t *handle = NULL;
nvs_sec_config_hmac_t scheme_cfg = NVS_SEC_PROVIDER_CFG_HMAC_DEFAULT();
nvs_sec_provider_register_hmac(&scheme_cfg, &handle);
nvs_flash_read_security_cfg_v2(handle, &cfg);        // 从 eFuse 派生 XTS 密钥
nvs_flash_secure_init_partition("custom_nvs", &cfg);  // 加密挂载自定义分区
memset(&cfg, 0, sizeof(cfg));                        // 用完即擦栈上密钥
```

menuconfig：`NVS Security Provider → eFuse key ID` 必须显式设置（`CONFIG_NVS_SEC_HMAC_EFUSE_KEY_ID`），默认 0 常与实际烧录块错位。

### 4.2 两条铁律（官方例的注释原文）

1. **密钥生成只发生在默认 NVS 分区初始化**：`nvs_flash_init()`（内部走默认 scheme）负责生成/读取 HMAC 密钥；自定义分区走 `nvs_flash_read_security_cfg_v2` 只读不生成——顺序必须先默认后自定义。
2. **挂载前擦净**：`nvs_flash_erase_partition(label)` → init 失败（`ESP_ERR_NVS_NO_FREE_PAGES` / `NEW_VERSION_FOUND`）→ 再擦一次重试。`nvs_keys` 分区带脏数据会报 `ESP_ERR_NVS_CORRUPT_KEY_PART` 且**不可恢复**（密钥对不上旧密文）。

### 4.3 量产加密 NVS 镜像（离线）

```bash
idf.py secure-generate-nvs-partition-key --hmac-keyfile hmac.bin
espefuse.py burn_key BLOCK_KEY0 hmac.bin HMAC_UP
idf.py secure-encrypt-nvs-partition nvs_partition.bin nvs_partition_encr.bin
```

---

## 5. Key Manager（仅 C5 / P4 / S31）

硬件密钥管理外设：密钥以密文部署进外设，**任何时刻主机/flash 都拿不到明文**。

### 5.1 AES 模式部署三元组

| 参数 | 尺寸 | 说明 |
|---|---|---|
| `init_key` | 32B | 部署用软件初始密钥 |
| `k2_info` | 64B | `AES_ECB(init_key, AES_ECB(rand, k2) || rand)` |
| `k1_encrypted` | 32B | 密钥倒序后 `AES_ECB(K2)` 加密 |
| `key_recovery_info` | — | 恢复信息，**存 NVS**（`key_mgr` 命名空间）实现重启复用 |

### 5.2 PSA Crypto opaque key（重点范式）

```c
esp_ecdsa_opaque_key_t opaque_key = {
    .curve = ESP_ECDSA_CURVE_SECP256R1,
    .key_recovery_info = key_recovery_info,     // 指针链
};
psa_set_key_lifetime(&attr, PSA_KEY_LIFETIME_ESP_ECDSA_VOLATILE);
psa_import_key(&attr, (uint8_t *)&opaque_key, sizeof(opaque_key), &id);
psa_sign_hash(id, PSA_ALG_ECDSA(PSA_ALG_SHA_256), hash, 32, sig, 64, &sig_len);
psa_destroy_key(id);                            // 只销毁 PSA 句柄
free(key_recovery_info);                        // 结构体内存要手动回收
```

- RSA-DS 路线：`PSA_KEY_LIFETIME_ESP_RSA_DS_VOLATILE` + `esp_rsa_ds_opaque_key_t{ds_data_ctx, key_recovery_info}`；`ds_data`（iv/c/rsa_length）用完手动 `free`。**版本提醒**：上面的 ECDSA 代码块和这里的 RSA-DS 写法只见于 master 示例——5.3.1 的 components 树里搜不到 `esp_ecdsa_opaque_key_t`、`esp_rsa_ds_opaque_key_t`、`PSA_KEY_LIFETIME_ESP_RSA_DS_VOLATILE`；用之前按所用 IDF 版本的头文件核对。
- RSA 位宽随目标：C5 = 3072（384B 签名）、P4 = 4096（512B），`SOC_RSA_MAX_BIT_LEN` 决定，移植固件时签名缓冲 `RSA_KEY_BYTES` 必须跟宏走。
- NVS 恢复信息 blob 尺寸校验：`required_size != sizeof(esp_key_mgr_key_recovery_info_t)` → `ESP_ERR_INVALID_SIZE`（固件升级跨芯片会踩）。

---

## 6. JTAG 三层禁用与 RMA

### 6.1 三层等级（从重到轻）

| 层 | eFuse | 可逆性 |
|---|---|---|
| 硬禁 | `HARD_DIS_JTAG` | **不可逆**，物理报废 |
| pad 禁 | `DIS_PAD_JTAG` | 不可逆（烧断 JTAG 引脚功能） |
| 软禁 | `SOFT_DIS_JTAG`（计数 0-7） | **可逆**：HMAC token 认证恢复；奇数值=禁用、偶数值=启用 |

官方 `check_jtag_status` 判定顺序：先查硬禁/pad 禁 → 再数 `SOFT_DIS_JTAG` 置位数奇偶。**烧 7 = 最大软禁**（留满撤销余量）。

### 6.2 RMA 流程（返厂维修）

```bash
# 产线（出厂前）：
python jtag_example_helper.py generate_hmac_key hmac_key.bin     # 32B 随机
espefuse.py burn_key BLOCK_KEY3 hmac_key.bin HMAC_DOWN_JTAG
espefuse.py burn_efuse SOFT_DIS_JTAG 7
python jtag_example_helper.py generate_token hmac_key.bin        # 离线算 token

# 返厂（维修）：
enable_jtag <token_hex>      # 设备端命令 / 固件调 API；重启后失效需重新 enable
disable_jtag                 # 维修完再软禁
```

```c
esp_hmac_jtag_enable(efuse_key_block, token);   // token: 32B HMAC-SHA256(key, 32×0x00)
esp_hmac_jtag_disable();
```

- **token 消息是 32 字节全 0x00**（`jtag_example_helper.py` 的 `generate_token` 实现即 `hmac.HMAC(key, bytes([0]*32), sha256)`），自造消息/换 salt 会得到永远无效的 token。
- token 以 TEXT 形式嵌固件：`target_add_binary_data(${CMAKE_PROJECT_NAME}.elf "${TOKEN_PATH}" TEXT)` + `extern const uint8_t _binary_secure_jtag_token_bin_start[]`。
- `HMAC_DOWN_JTAG` vs `HMAC_DOWN_ALL`：后者允许同一密钥同时用于 JTAG + 其他下行用途；`esp_hmac_jtag_enable(block=-1)` 表示自动找第一个匹配 purpose 的块。

### 6.3 purpose 方向纪律

`HMAC_UP`（上行：软件读 HMAC 结果——NVS 密钥派生、ECDSA 派生用）与 `HMAC_DOWN`（下行：外设锁——JTAG 用）**方向烧错两边全失效**，且 eFuse purpose 不可改。

---

## 7. 产线全流程（security_features_app 主工作流）

```bash
# 0. 生成产线密钥（离线保险柜保管）
idf.py secure-generate-signing-key -v2 --scheme rsa3072 sb_key.pem
idf.py secure-generate-flash-encryption-key xts_key.bin
idf.py secure-generate-nvs-partition-key --hmac-keyfile hmac_key.bin

# 1. 烧 eFuse（每台一次性）
espefuse.py --port PORT burn_key BLOCK_KEY0 sb_digest.bin SECURE_BOOT_DIGEST0
espefuse.py --port PORT burn_key BLOCK_KEY1 xts_key.bin XTS_AES_128_KEY
espefuse.py --port PORT burn_key BLOCK_KEY2 hmac_key.bin HMAC_UP
espefuse.py --port PORT burn_efuse SPI_BOOT_CRYPT_CNT 7
espefuse.py --port PORT burn_efuse SOFT_DIS_JTAG 7

# 2. 离线加密三个分区 → 合并 → 一次烧
idf.py secure-encrypt-flash-data --aes-xts --keyfile xts_key.bin --address 0x0 bootloader.bin
idf.py secure-encrypt-flash-data --aes-xts --keyfile xts_key.bin --address 0xD000 partition-table.bin
idf.py secure-encrypt-flash-data --aes-xts --keyfile xts_key.bin --address 0x20000 app.bin
esptool.py --no-stub write-flash --force @qemu_flash_args   # 或 merge-bin 后单镜像

# 3. 首启：固件自动烧齐 SECURE_BOOT_EN / DIS_* / AGGRESSIVE_REVOKE / Secure download mode
#    日志出现 "0 plaintext flashes left" + esp_restart()
```

### 7.1 QEMU 免硬件演练

```bash
idf.py qemu monitor --efuse-file qemu_efuse.bin      # eFuse 状态存文件而非真芯片
# qemu_flash_args: 0x0 bootloader-enc.bin / 0xd000 partition-table-enc.bin / 0x20000 app-enc.bin
```

QEMU 的 eFuse hex 镜像（34 行纯文本）可直接编辑预演各种 eFuse 组合——量产前把 release/development 各分支都跑一遍。

### 7.2 固件首启自检（自查清单）

| 检查 | API / 日志锚 |
|---|---|
| SB 已启用且 RELEASE | `esp_secure_boot_cfg_verify_release_mode()` |
| FE 已启用且 RELEASE | `esp_flash_encryption_cfg_verify_release_mode()` |
| NVS 加密生效 | `NVS partition "nvs" is encrypted.` ×2（默认+自定义） |
| 全密文化 | `0 plaintext flashes left` |
| JTAG 状态 | `espefuse summary` → SOFT_DIS_JTAG 奇偶 |

---

## 8. esp_secure_cert_mgr（出厂预配证书）

Espressif 预配服务在工厂把 RSA 私钥 + X509 设备证书 + CA 证书写入 `esp_secure_cert` 分区（TLV 格式）。

### 8.1 DS 芯片上的分区内容（天然安全）

| TLV 项 | 内容 |
|---|---|
| device cert | 设备公钥证书（TLS 认证用） |
| CA cert | 签发链 |
| ciphertext | **DS 外设加密后的私钥**——flash 上只有密文，无需再叠加加密 |

### 8.2 读 API（`esp_secure_cert_read.h`）

```c
esp_secure_cert_get_device_cert(&cert, &len);   // 设备证书（PEM/DER，按分区格式）
esp_secure_cert_get_ca_cert(&cert, &len);
esp_secure_cert_get_priv_key(&priv_key, &len);  // DS: 取 ds_ctx → mbedtls 走 DS 解密
```

### 8.3 写 API（`esp_secure_cert_write.h`，IDF ≥ 5.3）

| API | 用途 |
|---|---|
| `esp_secure_cert_erase_partition()` | 整区擦除（**不可逆**） |
| `esp_secure_cert_append_tlv(&tlv, NULL)` | 写单条 TLV |
| `esp_secure_cert_append_tlv_batch(arr, n, NULL)` | 批量写 |
| `esp_secure_cert_append_tlv_with_hmac_encryption(...)` | AES-GCM 加密后写入（需 eFuse `HMAC_UP` 密钥） |
| `esp_secure_cert_append_tlv_with_hmac_ecdsa_derivation(salt, 32, SUBTYPE_0, cfg)` | **只存 salt**：私钥读取时 PBKDF2-HMAC-SHA256(2048 迭代) 现场派生 121B DER（P-256） |

- 双模式：`WRITE_MODE_FLASH`（设备运行时写）/ `WRITE_MODE_BUFFER`（**宿主机生成镜像**——产线预生成整分区镜像）。
- 自定义数据槽：`ESP_SECURE_CERT_USER_DATA_1..5`（type 51-55），每型 subtype 0-254 可存多条。
- 典型错误码：`TLV_ALREADY_EXISTS`（先 erase）/ `FLASH_NOT_ERASED`（check_erase=true 时）/ `HMAC_KEY_NOT_FOUND`（eFuse 无 HMAC_UP 块）。

### 8.4 HMAC-ECDSA 派生范式（私钥永不落盘）

```c
uint8_t salt[32];
esp_fill_random(salt, sizeof(salt));
esp_secure_cert_append_tlv_with_hmac_ecdsa_derivation(salt, 32, ESP_SECURE_CERT_SUBTYPE_0, NULL);
// 之后 esp_secure_cert_get_priv_key() 自动派生，固件代码零改动
```

### 8.5 版本与分支门槛

- Write API 与 `CONFIG_ESP_SECURE_CERT_SECURE_VERIFICATION` 都要 **IDF ≥ 5.3**（CMake FATAL_ERROR 硬门槛，非运行时判断）。
- 仓库默认分支是 **main**（不是 master）；组件管理器地址 `components.espressif.com/component/espressif/esp_secure_cert_mgr`。
- 工具 `tools/configure_esp_secure_cert.py` 可在宿主机从 CSV 配置生成分区镜像，并支持 QEMU 先行验证。

---

## 9. 纪律对照（与技能其他章的一致性）

| 纪律 | 本章位置 | 相关既有坑 |
|---|---|---|
| 分区表偏移随 bootloader 体积调整 | §3.3 | #5 分区表超容量/偏移越界、#220 量产分区表取舍 |
| 一次性写入介质（eFuse）先演练后烧录 | §7.1 QEMU | #82-93 量产手册章 |
| NVS 容器先擦净再挂载 | §4.2 | #26 esp_wifi_init 0x1101 兜底重试 |
| 密钥不出设备（Key Manager / DS / HMAC 派生） | §5/§8.4 | 本章 #301-320（安全域自成体系） |
| 产线离线加密 + 合并镜像单次烧录 | §7 | #218 合并镜像头部参数一致性 |

---

## 10. 坑位索引（#301–#320）

| # | 症状 | 根因 | 解法 |
|---|---|---|---|
| 301 | 加密后烧不进 / invalid header 0xffffffff | bootloader 签名+加密后变大，仍用 0x8000 分区表偏移重叠 | `CONFIG_PARTITION_TABLE_OFFSET=0x9000/0xD000` |
| 302 | `ESP_ERR_NVS_CORRUPT_KEY_PART` | nvs_keys 分区带脏数据（旧密文对不上新密钥） | 烧前 `erase_partition('nvs_key')` 整区擦净 |
| 303 | RELEASE 模式烧录失败 | 用 `idf.py flash`（明文路径 + stub 干扰密文） | `encrypted-app-flash` / `encrypted-flash` / `esptool --no-stub` |
| 304 | 以为没加密（读回是明文） | 用 `esp_partition_read` 验证（走 MMU 解密路径） | 验证必须 `esp_flash_read(NULL,...)` 读原始密文 |
| 305 | 离线加密结果与芯片不一致 | XTS 双密钥两半相同（espsecure 不接受对称密钥） | 两半必须不对称；全零密钥仅 ESP32 旧 AES 可用 |
| 306 | 烧错 JTAG 禁用等级变砖 | 混淆 HARD_DIS / DIS_PAD / SOFT_DIS | 产线一律 SOFT_DIS_JTAG=7 留 RMA 余量 |
| 307 | JTAG 判定与预期不符 | SOFT_DIS_JTAG 是奇偶计数（奇=禁，偶=启），非布尔 | 置位数取模判断；check_jtag_status 三层顺序 |
| 308 | enable_jtag 后重启 JTAG 又没了 | token 使能是会话级的 | 每次上电重新 enable；固件内嵌 token 自动重放 |
| 309 | token 永远验证失败 | 自造 HMAC 消息 | 消息固定 32×0x00（jtag_example_helper.py 实现） |
| 310 | 多 purpose 块时第二块结果被吞 | 官方例把 esp_err_t 当布尔 `&&`（OK=0 为假短路） | 逐块判断或用 `if (ret != ESP_OK)` 串联 |
| 311 | 倒计时日志瞬间刷完 | `vTaskDelay(1/portTICK_PERIOD_MS)` 整除得 0 | `vTaskDelay(pdMS_TO_TICKS(1))` |
| 312 | 密钥丢失设备变砖 | 未用 digest 槽被固件首启自动 revoke（eFuse 不可逆） | 备份 PEM；用 DIGEST1/2 多密钥机制 |
| 313 | 首启报 SB/FE 模式不匹配错误 | 固件烧 eFuse 前后的 RELEASE/DEVELOPMENT 过渡态 | 属预期，esp_restart 后消失，不要当场刷机 |
| 314 | 自定义 NVS 分区拿不到派生密钥 | read_security_cfg_v2 只读不生成；生成只在默认分区 init | 先 `nvs_flash_init()` 再初始化自定义分区 |
| 315 | HMAC 派生读密文失败 | NVS_SEC_HMAC_EFUSE_KEY_ID 默认 0 与实际烧录块错位 | menuconfig 显式指定与 burn_key 相同块号 |
| 316 | Key Manager 工程编译失败/签名溢出 | 仅 C5/P4/S31；RSA 位宽随 SOC_RSA_MAX_BIT_LEN（3072/4096） | 签名缓冲用宏推导，跨芯片重算 |
| 317 | psa_destroy_key 后泄漏 | opaque key 的结构体/恢复信息是普通堆内存 | destroy 只销毁 PSA 句柄，手动 free 结构体 |
| 318 | 给 esp_secure_cert 分区再叠加密 | DS 预配密文本身安全，双保险是误解 | 只需保护非 DS 设备或 USER_DATA 明文槽 |
| 319 | certmgr 写 API 编译报错 | Write/secure verification 需 IDF ≥ 5.3 | 升级或关闭相应 CONFIG |
| 320 | clone/trees 拉取 404 | esp_secure_cert_mgr 默认分支是 main | API 用 main；本地分支命名对齐 |

---

**关联文档**：[esp-usb-tinyusb.md](usb-otg-tinyusb.md)（JTAG 口烧死后的 USB-CDC 通道）、[production-readiness.md](production-readiness.md)（量产自查清单）、[espnow-mesh-fdrs.md](espnow-mesh-fdrs.md)（安全域之外的组网章）、[known-pitfalls.md](known-pitfalls.md)（总坑表）。
