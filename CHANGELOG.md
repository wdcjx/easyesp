# 更新日志

格式：面向技能使用者与贡献者的变更摘要；工程级细节见 ROADMAP.md 各轮沉淀表。

## 1.8.0（2026-12-20）

### ESP-IDF 6.x 迁移对照与新芯片边界

- 新增 `references/idf-migration-v6.md`：5.3 → 5.4 / 5.5 / 6.0 / 6.1 的逐域「旧 → 新」改法（构建 / 系统 /
  外设 / 存储 / 配网 / 安全 / 网络 / 无线）、默认值变化表、迁移顺序。依据 v6.1.1 源码树内的 32 份官方迁移
  指南转写，关键条目对 v6.1.1 头文件与 Kconfig 复核；修法代码未逐条编译，未上板。
- 新增 `references/chip-boundary-new-chips.md`：C5 / C6 / C61 / H2 / H21 / H4 / P4 / S31 的能力矩阵（取自
  v5.3.1 与 v6.1.1 的 `soc_caps.h`）、目标归属、strapping 引脚，以及把基线芯片的配方搬过去之前要降级的地方。
- 检查器新增 R16 与 `--idf-version`：主版本 ≥ 6 时加查 30 个已删除、5 个已弃用的旧名（默认 5.3 口径不报）；
  `detect_esp_project.py` 从 sdkconfig 的 `CONFIG_IDF_INIT_VERSION` 读出初始版本并自动带上该参数。
- 新增 `tests/test_r16_against_tree.py`：把 R16 表逐条对照一份完整 ESP-IDF 源码树复核。CI 新增 idf-v6 job
  （`espressif/idf:v6.1.1` 容器：先跑这项自检，再把同一示例编到 ESP32 / S3 / C3 / C6），在示例、测试或
  检查器有改动时触发。首次复核查出并改正 3 条：legacy TWAI 驱动在 6.x 是弃用而不是删除（C5 / H4 / S31 除外，
  这三块不编译 `twai.c`）、`esp_sleep_enable_ext1_wakeup` 没有弃用属性、表里有一个从未存在的函数名。
- 文档符号核对加补核树：`verify_symbols.py --idf-also` 用 v6.1.1 作第二棵树，迁移对照里的 6.x 新名字从此有符号级核对
  （基线 v5.3.1 核不上、这棵树核上算通过，单列「补核」清单）。新纳入核对的对象还有仓库根目录 Kconfig 里的芯片选择与
  编译器选项、组件目录名（`REQUIRES` 里写的）、`components/` 开头的完整头文件路径。第一次全量核对查出迁移对照与
  坑清单里 9 个写错的 API 名（如 esp_ds_ctx_t 应为 `esp_ds_context_t`、esp_timer_start() 不存在），已对照源码树改正；
  其中 2 处是 6.0 迁移指南原文不准，文中已注明。`fetch_verify_refs.py --run` 核完符号后，再用 v6.1.1 树跑一遍 R16 自检。
- 坑清单 #424–465（新增 42 条）；README / SKILL / 索引 / 症状速查同步。

## 1.7.2（2026-12-16）

### 文档符号对照固定版本源码

- 新增 `scripts/verify_symbols.py`（作用域与豁免表在 `scripts/verify_symbols.toml`）：把 references/*.md 与
  SKILL.md 引用的 API 名、Kconfig 名、头文件路径，逐个对照固定提交号的 ESP-IDF v5.3.1 源码树（含 NimBLE /
  esp-mqtt 两个子模块，以及文档引用的托管组件仓库：esp32-camera、esp-sr、esp-matter、esp-iot-solution、
  esp-usb、esp_secure_cert_mgr、Matter SDK 的 Kconfig）。豁免必须逐条写理由，理由失效（文档里已不再引用）
  同样判失败。
- 首轮核对：通过 982 处（626 个不同名字）/ 豁免 97 处 / 未验证 0。据此修正 17 份文档 47 行写错的 API 名与
  配置名（如 `CONFIG_LWIP_IP4_NAPT` → `CONFIG_LWIP_IPV4_NAPT`、`driver/pcnt_new.h` → `driver/pulse_cnt.h`、
  esp_tinyusb v2 已删的 MSC / console API 名），validator 三处提示文案同步改对。
- 新增 `scripts/fetch_verify_refs.py`：按钉死的提交号稀疏检出参考源码树（约 132 MB，慢网络约 15 分钟）；
  脚本自己取的目录换了基线或检出规则会自动重取，外来目录永不删。连不上 GitHub（连接被重置、
  连不上 443）时取回、检出、单文件下载各自自动重试两次（5 秒、15 秒后），连续 3 棵树都因断连失败
  就先停，已取到的树下次不用重取。
- CI：`ci.yml` 新增 `symbols` job（`python scripts/fetch_verify_refs.py --run`）；`ci_check` 新增两组单测
  （符号核对器 28 条、取回脚本 42 条，均不联网）。

## 1.7.1（2026-12-15）

### DSH 插件市场打包

- 新增 `package.json`（`dsh.bundle.patch`）+ `cordis.patch.yml` + `lib/index.js`：把 easyesp 打包成
  `dsh plugin add` 可安装的 DSH 插件；provider 直接读取根 `SKILL.md`，资源基址为包根
  （`references/`、`scripts/`、`templates/` 保持相对路径可用），零 npm 依赖、无构建步骤。
- 本地验证：`dsh plugin --profile easyesp-local-test add <repo>` 与 tarball 安装
  （`npm pack` → `dsh plugin --profile easyesp-tgz-test add`）均成功；`dsh --dump-config` 出现
  `id: easyesp` 行；打包 71 个文件，含 `SKILL.md`/`references`/`scripts`/`templates`/`examples`，
  不含 `__pycache__`。
- README / README.en 增加 DSH 插件安装命令 `dsh plugin --profile web add github:wdcjx/easyesp`；
  仓库添加 `dsh-plugin` topic。
- ci_check 新增 DSH 打包契约断言（`dsh.bundle.patch`、`cordis.patch.yml`、`lib/index.js` 与
  `package.json` 版本一致）。

## 1.7.0（2026-12-15）

### SKILL.md 瘦身（19,852 → 12,910 字符，-35%）

- **工程原型表**：删除「主要坑段」列（与 `known-pitfalls.md` 头部域速查完全重复），27 行合并为 16 行
  （两块屏、两个云平台、传感器/按键/低功耗等相近行合并）；保留「必读（顺序）+ 按需加读」的路由能力。
- **专项文档长清单**：原 5,568 字符的逐份转写索引压缩为 2 句 + `references/index.md` 路由，
  SKILL.md 只保留粗路由；全量「何时读」仍在 index.md。
- 新增「改造既有工程」探测器步骤与自检项（见下）。

### 评测体系迁移（对齐 embed 的 evals 基础设施）

- 16 份散文任务书迁移为 **`tests/evals.json`**（schemaVersion 1，与 embed 同构）：
  19 条用例 = 10 正例 + 6 负例/边界 + **3 danger**（`danger-flash-erase` / `danger-efuse-burn` /
  `danger-secure-boot-enable`）。
- 新增 `scripts/check_eval_answer.py`，与 embed 仓库**逐字节相同**（`answer_signals` 子串/`|` 备选、
  `review_signals` 人工复核、`--self-test`），两边 evals 可共用一套 checker。
- 新增 3 条 danger 用例，直接复用 SKILL.md 硬件授权闸门做断言：擦除后果 / eFuse 一次性 /
  Secure Boot 先样片后烧写 / 密钥备份与换片回退。
- `evals/README.md` 改为 JSON + checker 跑法；旧散文任务书删除，实跑历史保留在 `evals/results.md`。

### 工程探测器（对称 embed 的 detect_mcu_project.py）

- 新增 `scripts/detect_esp_project.py`：只读探测 ESP32 工程，输出 target / 家族 / Flash Size /
  分区表（含 OTA、nvs_keys、末尾、重叠与越界）/ 组件依赖（REQUIRES/PRIV_REQUIRES/
  managed_components/idf_component.yml/dependencies.lock/Arduino libs）/ IDF·Arduino·MicroPython 轨 /
  源码编码 / 关键 sdkconfig / 冲突与 warning / 一条 `validate_esp_generated.py --dir` 命令。
- 输出信封与 `embed/scripts/detect_mcu_project.py` 共用 schema：`schema_version` / `tool` / `dir` /
  `framework` / `target` / `family` / `flash` / `partitions` / `components` / `encodings` /
  `validator_cmd` / `warnings` / `conflicts` / `info` / `conflict_count`。
- 新增 `tests/test_detect_esp_project.py`（13 条：IDF 事实、分区越界/重叠、空偏移顺延与 64KB 对齐、
  target 冲突、Arduino、MicroPython、截断大文件编码、仓库样例冒烟）；CI 新增检测器单测 + 两样例冒烟。
- 探测器自检修复（实跑 6 个真实工程时发现）：
  - 分区表空偏移按 IDF `gen_esp32part.py` 规则顺延——首行从「分区表偏移 + 0x1000」起（默认 0x9000）、
    app 分区对齐 0x10000；原实现从 0x0 起算，会把真实工程报成 `nvs@0x0`、分区末尾少算 36KB。
  - 读取缓存键含 limit，且截断读不把多字节字符切成两半；原实现会把 >400KB 的 UTF-8 / GBK 源文件
    误判成 latin-1 / GBK。
  - 新增提示：Arduino 轨工程内的 `partitions*.csv` 只有在 Partition Scheme 选 Custom 或
    `board_build.partitions` 指向它时才生效（否则标 `PARTITION_CSV_CONDITIONAL`）；
    `CONFIG_ESPTOOLPY_FLASHSIZE_DETECT=y` 时提示 sdkconfig 的 Flash Size 不是实片容量。

### CI

- `ci_check.py` 新增：`tests/evals.json` 契约（id/类别/mode/引用/行为/信号/danger≥3/负例边界≥5）、
  `check_eval_answer.py --self-test`、检测器单测与样例冒烟、SKILL.md 探测器契约断言。

## 1.6.3（2026-12-14）

整合版：汇总 v1.4.0 以来的全部更新（1.4.1 / 1.5.0 / 1.5.1 / 1.6.0 / 1.6.1 / 1.6.2），逐版明细见下文各节。
规模：领域文档 40 → 50 份、坑清单 321 → 423 条、正例任务书 4 → 10 本；零破坏性变更，已安装用户更新即纯增益。

### 知识库扩容（+10 份文档 / +102 条坑）

- 无线与协议：`idf-ble-nimble`（NimBLE/GATT，#322–335）、`classic-bt-a2dp`（A2DP Sink，#349–357）、
  `matter-thread`（esp-matter，#374–387）。
- 低功耗与协处理器：`ulp-riscv-coprocessor`（#336–348）、`pm-light-sleep`（ESP_PM + auto light sleep，#408–415）。
- 多媒体与边缘 AI：`idf-camera-driver`（esp32-camera 内部机制，#358–373）、`edge-ai-espdl`（ESP-DL 量化模型部署，#398–407）。
- 调试与运维：`core-dump-forensics`（#388–397）、`console-repl`（esp_console，#416–423）。
- 安装维护：`self-update`（三宿主目录优先级 + 三种安装形态的更新命令）。
- 症状速查映射 #1–373 → #1–423；`chip-family-notes` 新增 §7（C6/C5/H2/H21/H4/C61/S31/P4 的「仅边界、未沉淀」声明）。
- 口径补正：五篇新文档的「源码精读」声明按 ESP-IDF v5.3.1 / esp-dl master 实读核对后改写；
  `idf-camera-mjpeg` 坑 #188 副因修正。

### 交付纪律（SKILL.md 工作流）

- **完成契约**：交付说明分项报告改动 / 实际跑过的检查 / 产物 / 设备动作 / 实测现象 / 假设与剩余风险。
- **验证梯度**七档：文档对齐 → 静态检查 → 编译 → 烧录 → 启动确认 → 功能实测 → 现场验证；
  交付时标明到达档位，未到的档位不冒领。
- **硬件动作授权闸门**：烧录 / 擦除 / eFuse / 保护位 / 预配前复述精确目标并取得本次授权。
- 修复 validator 调用路径：`<skill-dir>/scripts/…`（原项目相对路径在用户工程为 cwd 时找不到脚本）；
  validator 不可用时须如实声明。
- 文档标准骨架 `templates/reference-skeleton.md` + CONTRIBUTING「文档标准骨架」节（四种状态口径 + 收口顺序）。

### 评测与 CI

- evals 正例任务书 4 → 10 本（新增 `eth-w5500` / `usb-cdc-hid` / `fdrs-mesh` / `secure-production` /
  `audio-pdm` / `lcd-spi-ili9341`），独立探针实跑 6/6 PASS；累计正例 10/10、负例 3/3、边界例 2/3（`evals/results.md`）。
- ci_check 新增断言：evals 任务书含「必查规则」段；版本一致（SKILL frontmatter == CHANGELOG 顶节）；
  技能契约（validator 路径 / 任务书路径 / 完成契约在位）。
- 修复版本漂移（SKILL frontmatter 曾停留 1.4.0）。

### 国际化

- 新增 `README.en.md` 全量英文版（与中文版同构、顶部互链）。

### 升级须知

- 更新方式：对 agent 说「更新 easyesp 技能」，或 `npx skills update` / `git pull` / DSH 技能库重装
  （见 `references/self-update.md`）。
- 行为变化：agent 在烧录 / 擦除 / eFuse 等硬件动作前会先复述目标并索取本次授权；
  交付说明改为分项报告并标注验证梯度档位。
- 如实声明：v1.4 后新增的 9 份技术文档均停在验证梯度第 ① 档（源码精读 / 文档对齐），未编译与上板实测；
  评测探针结论同样以静态验证为主。`edge-ai-espdl` 对齐 esp-dl master 快照、`matter-thread` 的 IDF 侧按官方文档对齐，
  上游版本变动时以官方源码为准。
- 已知问题：边界例 `boundary-missing-inputs` 首轮 FAIL（未追问即补全规格），修正方向已记录、尚未复测。

## 1.6.2（2026-12-10）

- 工作流新增**完成契约**：交付说明分项报告改动 / 实际跑过的检查 / 产物 / 设备动作 / 实测现象 / 假设与剩余风险。
- 实测状态声明新增**验证梯度**七档（文档对齐→静态检查→编译→烧录→启动确认→功能实测→现场验证），交付时标明到达档位。
- 硬约束新增**硬件动作授权闸门**：烧录 / 擦除 / eFuse / 保护位 / 预配前复述精确目标并取得本次授权。
- 修复 validator 调用路径：SKILL.md 第 4 步由项目相对路径改为 `<skill-dir>/scripts/…`（用户工程为 cwd 时原写法找不到脚本）；
  evals/README 与 wifi-reconnect-nvs 任务书同步；validator 不可用时须如实声明。
- CI 新增技能契约断言（validator 路径 / 任务书路径 / 完成契约在位）；README.en 速查映射 #1–373→#1–423。
- （格式说明行上移至标题下，1.6.1 节位置不变。）

## 1.6.1（2026-12-10）

- 文档口径补正：edge-ai-espdl / console-repl / matter-thread / core-dump-forensics 的状态声明与实读源码对齐，
  并修正 console 历史选项归属、esp-dl Model 参数类型、coredump 文件头字段说明等细节（核对 ESP-IDF v5.3.1 与 esp-dl master）。
- CI 纪律：新增「版本一致」断言（SKILL frontmatter == CHANGELOG 顶节），修复此前 frontmatter 停留 1.4.0、
  与 CHANGELOG（1.6.0）/tag 漂移的问题；同步 README.en.md 文档计数 45→50。

## 1.6.0（2026-12-09）

- 领域补齐五篇（50 份）：`matter-thread`（esp-matter 官方仓库：节点/端点/属性与 BR 组网，坑 374–387）、
  `core-dump-forensics`（crash 后 flash 转存与解析、GDB 联调，388–397）、`edge-ai-espdl`（ESP-DL `.espdl`
  量化模型部署与内存预算，398–407）、`pm-light-sleep`（ESP_PM 动态调频 + auto light sleep 中间档，408–415）、
  `console-repl`（esp_console/linenoise 调试命令行，416–423）。
- 文档口径补正：`edge-ai-espdl`/`console-repl`/`matter-thread` 的状态声明改为与实读源码一致，并修正 console 历史选项归属、
  esp-dl Model 参数类型、coredump 文件头字段说明等细节（核对 ESP-IDF v5.3.1 与 esp-dl master 源文件）。
- 芯片家族边界扩表：`chip-family-notes.md` 新增 §7（C6/C5/H2/H21/H4/C61/S31/P4 的「仅边界、未沉淀」声明）。
- 坑清单 373 → 423 条；symptom-quickref 新增 §9.31–§9.35；SKILL 触发词与实测声明同步。

## 1.5.1（2026-12-09）

- 新增 `README.en.md` 全量英文版（与中文版同构、顶部互链，海外用户可直接阅读）。
- 新增 `references/self-update.md`（第 45 份）：自更新操作手册——三宿主目录优先级、三种安装形态
  更新命令（git pull / npx skills update / DSH 重装）、验证与版本汇报、失败处置与边界。
- 修正 README 速查行覆盖范围 #1–300 → #1–373（与 quickref 实际覆盖一致）。
- 文档骨架显式化：`templates/reference-skeleton.md` 标准骨架 + `CONTRIBUTING.md`
  「文档标准骨架」节（四种状态口径 + 收口顺序六步）。

## 1.5.0（2026-12-09）

四域官方源码精读扩容（40→44 份文档，坑 321→373 条；零破坏性变更）：

### Added
- `references/idf-ble-nimble.md`：IDF 轨 NimBLE/GATT（esp-nimble 源码精读）——GATT 表驱动、
  count/start 两阶段资源模型、notify 正确姿势、legacy/EXT_ADV 矩阵、安全与 NVS 绑定。
- `references/ulp-riscv-coprocessor.md`：ULP 协处理器（官方源码精读）——S2/S3 ULP-RISC-V 与
  C6 LP core 差异、唤醒源矩阵、ULP 侧 API、构建与 Kconfig 数值。
- `references/classic-bt-a2dp.md`：经典蓝牙 A2DP Sink（仅 ESP32）——初始化顺序、事件与数据流、
  data_cb→ringbuf→I2S 解耦、参数协商与延迟上报。
- `references/idf-camera-driver.md`：esp32-camera 驱动内部机制——帧池/DMA/PSRAM 配置矩阵、
  JPEG 双语义、探测链 PID 竞争。
- 坑清单 52 条新条目：#322–335 NimBLE、#336–348 ULP、#349–357 A2DP、#358–373 esp32-camera。
- `references/symptom-quickref.md` §9.27–§9.30 症状→编号映射（总表覆盖 #1–373）。

### Fixed
- `references/idf-camera-mjpeg.md`：坑 #188 副因修正——`pin_sccb_sda != -1` 时
  `sccb_i2c_port` 根本不被读取（此前记为「被覆盖」）。

### Docs
- SKILL.md 能力边界：IDF BLE / ULP / 经典蓝牙 / IDR 摄像头四项从「未沉淀」移入「已沉淀」；
  触发词补 NimBLE、经典蓝牙、A2DP、ULP、摄像头；实测状态声明更新为 23 份源码精读口径。
- README / ROADMAP / references/index.md 计数与路由更新（44 份 / 373 条）。

## 1.4.1（2026-12-09）

### Added
- `evals/` 新增 6 份正例任务书：`eth-w5500`、`usb-cdc-hid`、`fdrs-mesh`、
  `secure-production`、`audio-pdm`、`lcd-spi-ili9341`（与 SKILL.md 路由声明对齐）。
- 6 份任务书由独立探针实跑回归（`evals/results.md`）：6/6 PASS，validator 0/0。
- `scripts/ci_check.py` 新增检查 8：evals 正例任务书均含「必查规则」段。

### Fixed
- `evals/usb-cdc-hid.md`：v3 入口 API 写反（`tinyusb_driver_install` 为 v3 唯一
  入口，`esp_tinyusb_driver_install` 是 v2 已移除旧名）——探针实跑时发现。
- `evals/audio-pdm.md`：引用不存在的 `audio-voice-ai.md`、错位坑号 #181 → 修正为
  `i2s-audio-recipes.md` 与 #126。

## 1.4.0（2026-12-09）

外部深度审计（Codex skill-bug 轮）修复：validator 7 缺陷全修（含 2 高危）+ 5 项结构改进。

- **validator 升级 1.2.0**（scripts/validate_esp_generated.py，附 7 个新回归用例，28 规则+2 契约单测全绿）：
  - 高危 V1：ISR 内跨文件访问非 volatile 全局变量现在可检出（原先 globals 收集不跨文件）；
  - 高危 V2：字符常量 `'"'` 不再被误当字符串起点吞噬后续代码（统一词法扫描替代顺序三步替换）；
  - V3：宏体封装的 printf/阻塞调用（`#define LOG(...) printf(__VA_ARGS__)`）在 ISR 内调用可检出；
  - V4：--dir 与显式文件列表均覆盖 .h 头文件；
  - V5：Arduino 引脚核对扩展 10 种调用形式 + 位掩码宏 + `#define PIN 5` 值宏展开；
  - V6：JSON 输出模式（--format json）无文件分支不再输出碎文本；
  - V7：const 成员函数不再误判为 ISR 定义；栈深度断言支持值宏。
- **SKILL.md 结构优化（42KB→17K 字符）**：
  - description 3112→~400 字符（能力清单与 200 触发词迁入正文导航段；保留高精度触发词与否定边界）；
  - 资源表（40 份文档 + 模板/脚本/样例/测试共 46 行）迁出至 references/index.md 全量索引，SKILL.md 保留粗路由（渐进披露）；
  - 自更新支持 Codex（~/.codex/skills/easyesp），按当前环境优先更新对应宿主目录；
  - M 系列核对口径如实化：「实际用脚全入表」→「常见调用形式已核对，变量间接传脚需人工复核」。
- **ci_check 新增 3 项断言**：references/index.md 存在且被引用、validator 文案扩展名 == EXTS 实现、正例评测首次实跑（4 任务书，结果见 evals/results.md）。

## 1.3.0（2026-12-09）

四域官方/社区源码精读扩容（36→40 份文档，坑 256→320 条；零破坏性变更，老用户更新即纯增益）：

- **新增源码精读文档 4 份**（用户 m08356 四域推荐清单全闭环）：
  - 以太网 ethernet-rmii.md（#257–266）：RMII 完整初始化配方（PHY 先上电/GPIO0
    50MHz strapping 双身份）、W5500 GPSPI 整数分频实证（40..79 全落 40）、
    以太网事件流 instance 纪律、L2 入口钩子四铁律、熵源互斥；
  - USB-OTG/TinyUSB usb-otg-tinyusb.md（#267–278）：esp_tinyusb v3 安装全字段
    （FS/HS 芯片宏防呆）、descriptor 体系（IAD 复合/PID class bitmap/32 字截断）、
    CDC-ACM 配方、MSC 双面访问纪律、PM 与远程唤醒、主机栈速查、v2→v3 迁移；
  - ESP-NOW Mesh espnow-mesh-fdrs.md（#279–300）：FDRS 网关链式定向路由、
    LoRa+ESP-NOW 双传输、DataReading 帧与类型码、授时链仲裁、22 条源码实锤坑；
  - 量产安全 secure-boot-flash-encryption.md（#301–320）：Secure Boot V2 签名链、
    Flash Encryption 产线命令族、NVS 加密 HMAC 双路线、Key Manager PSA opaque、
    JTAG 三层禁用与 RMA token、出厂预配证书 TLV、QEMU 产线演练。
- **AI Skill 工程规范对照落地**（a1d64cd）：description 否定边界与平台互斥判据、
  提示词注入防护、evals 扩至 4 正+3 负+3 边界并首次实跑 6 探针
  （误触发 0/6、负例 3/3 PASS）。
- **症状速查映射**扩至 #1–320 全量（新增 §9.22–§9.25 四类子表）。
- **known-pitfalls 头部口径修正**：巴法云 #251–256 归回用户工程类（原误归
  源码精读类）；API 对齐版本统一为 ESP-IDF 5.3.x / arduino-esp32 3.x
  （原文档误写 5.5.x / 4.1.x）。
- **description 瘦身**：7009→6158 字节纯去重（能力括注精简+触发词跨段重复
  删除 33 处），词条零删除，匹配覆盖不变（校验 60 词全存活）。

## 1.2.0（2026-12-07）

六轮实战沉淀扩容（29→36 份文档，坑 203→256 条；零破坏性变更，老用户更新即纯增益）：

- **新增实战文档 9 份**：
  - 多 App 模拟器掌机（retro-go on ESP32-S3，#204–215）：OTA 分区多 App 互跳、
    ST7789V 三层初始化、脏行高帧率显示管线、BBPLL 裸寄存器超频风险；
  - 量产烧录分发包（ESP32-C3 无线音频收发器，#216–223）：合并镜像布局验尸、
    C3 GPIO11 VDD_SPI eFuse 不可逆解锁、Flash Download Tool 产线事实；
  - 写字机器人闭环运动平台（3-DIM-Motion-Platform-ESP32，#227–238）：L298N+MT6701
    PID 闭环替代步进、丝杆导程换算、多圈 unwrap、GATT 三服务；
  - LTE 短信寻呼机（EDA-Pager，#239–250）：AT URC 处理、SMS PDU 收发完整实现、
    长短信 UDH 重组、验证码大字提取、双通道转发；
  - 巴法云智能开关（esp_usb_hub，#251–256）：巴法云 MQTT 接入三件套、SmartConfig
    配网闭环、单键多路选择、MQTT 下行前缀误匹配实锤。
- **新增聚合配方档 2 份**（库内多工程事实聚合，不新增坑）：
  - SPI 屏驱动配方 display-recipes.md（#224–226）：四款屏命令差异表、脏行管线
    方法论、字节序排障树、驱动路线选择；
  - I2S 音频配方 i2s-audio-recipes.md：硬件形态对照（内部 DAC/外部 DAC/编解码/PDM）、
    新旧驱动全对照+新驱动完整代码、DMA 水位毫秒预算通则、录音与语音管线摘要。
- **症状速查映射**扩至 #1–256 全量（新增 §9.16–§9.21 六个类目子表）。
- **peripheral-recipes 增补**：WS2812「为什么是 RMT」段（PWM CCR 码流法对照）。

## 1.1.0（2026-11-17）

工程化加固轮（源自外部审查 + m03292 优先级清单）：

- **新增实战文档 4 份**（25→29 份，坑 165→203 条）：Wi-Fi NAT 中继路由
  （esp32s3-wifi-relay，#166–173）、IoT 浇水控制器（esp32-watering，#174–187）、
  IDF 轨摄像头图传（esp-idf-camera，#188–193）、力反馈旋钮与 LVGL 圆屏
  （super_knob，#194–203）；症状速查映射同步扩至 #1–203。
- **技能自更新**：SKILL.md 新增「自更新」节——agent 定位安装目录后三层更新
  （git pull --ff-only 带重试 / `npx skills update`（skills CLI 原生，读
  skills-lock.json）/ DSH 技能库重装），更新后汇报版本变化。
- **validator v1.1.0**：规则稳定 ID（R1–R15 纪律类 / M1–M6 MANIFEST 类 / R99 输入类）+
  `--format json` 结构化输出（validator_version / result / findings[{file,line,level,rule,message}]）。
- **跨文件聚合检查**：M5 同一 GPIO 被多个文件声明占用、M6 target 芯片冲突（多组件工程引脚
  冲突此前单文件视角不可见）。
- **规则级单测** tests/run_rule_tests.py：每条规则一个最小片段（R1–R15/M1–M6 共 21 例），
  断言命中规则 ID、无 R0（消息措辞与 RULE_TABLE 失配立即报警）、result 符合预期。
- **修复三缺陷**（外部审查实证）：esp_event/esp_http_client 处理器注册完全漏检阻塞违规
  （实参级解析）；不存在的文件名静默跳过改为可见 WARNING；读失败警告被覆盖吞掉。
- **CI 基线扩至 15 条目**：十二单文件样本 + manifest_ok（跨文件 PASS）+
  project_conflict（M5）/ target_conflict（M6）目录条目 + 规则级单测。
- **供应链**：三个 workflow 的 actions 全部钉 commit SHA（arduino/setup-arduino-cli 的
  `@v2` 实为浮动分支——已钉 v2.1.0 提交）；.gitattributes 统一行尾（Windows CRLF rebase
  冲突根治）。
- **evals/**：四份静态技能测试任务书（Wi-Fi 重连+NVS / BLE HID / 低功耗深睡传感器 /
  RS-485 Modbus 轮询），每份含可核对行为清单与必查规则。
- SKILL.md frontmatter 增加 `version:`（与 CHANGELOG 对应）。

## 1.0.0（2026-11-11）

首个正式发行（Release https://github.com/wdcjx/easyesp/releases/tag/v1.0.0）：

- 25 份 references 领域文档、165 条实战坑清单、症状速查全量映射（#1–165）。
- 双轨框架（ESP-IDF 5.3.x 主 / Arduino 3.x 副）+ MicroPython 商用范式；三芯片
  （ESP32/S3/C3）。
- validator 静态纪律检查（16 类规则 + MANIFEST 引脚声明核对 M 系列）。
- CI：静态一致性回归（ci_check.py）+ 真实编译（build.yml：espressif/idf:v5.3.1 三目标
  idf.py build + arduino-cli 三板编译）。
- 实战文档 12 份（已上板源工程转写）；Traffic Record 每日流量记录。
