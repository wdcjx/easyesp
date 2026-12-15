# 贡献指南

欢迎反馈与共建。本仓库是给 AI agent 用的 ESP32 知识技能，一切内容以**准确、可编译、可复查**为先。

## 两条贡献路径

1. **开 Issue**（最省事）：
   - 🐛 [Bug 反馈](https://github.com/wdcjx/easyesp/issues/new?template=bug_report.md)：文档 API 写错、validator 误报/漏报、坑清单修法不对、模板编译不过。
   - 📦 [工程沉淀建议](https://github.com/wdcjx/easyesp/issues/new?template=knowledge.md)：你有实测过的工程模式/坑位，建议收进 references/。
2. **直接 PR**：改动遵守下面的规范，自测过了再提。

## 文档写作规范（references/ 与 SKILL.md）

- **受众是 AI agent**：表格化、密度优先；中文行文，API/代码/路径保持英文原文。
- 每份文档开头两行引用块：
  - `> 何时读：…`（触发条件，供 agent 路由）
  - `> 状态：知识沉淀（未上板实测；API 对齐 ESP-IDF 5.3.x / arduino-esp32 3.x 官方文档）`——有实测后如实更新。
  - 源自实测工程的文档用实战档写法：`> 状态：实战项目沉淀（源自**已上板工程**「项目名」，源工程在真实硬件运行；本文为源码转写、未在本机二次复测…）`。**仓库约定：用户提供的沉淀工程默认已上板**，按实战档声明，不写「未上板实测」。
- **代码必须完整可编译**，API 名称逐字准确；不确定的写「以官方文档为准」，**严禁编造**。
- 数值只给手册典型值并标注来源（datasheet/TRM/官方文档版本）。
- 单文件 5–10KB（peripheral/wifi 类 8–12KB，known-pitfalls 上限 12KB）；超了就拆主题。
- 新文件统一 **UTF-8 无 BOM**；引用仓库内文件用相对路径，定位用「相对路径 + 行号/章节号」。

## 文档标准骨架（references/ 新文档直接套用）

references/ 下的文档高度同构，新文档从 [`templates/reference-skeleton.md`](templates/reference-skeleton.md) 复制起步，按占位符填写即可。骨架固定为：

```
标题（主题 + 一句话定位）
> 适用：芯片范围 / 组件版本 / 前置
> 状态：四种口径之一（见下）
> 与近邻文档.md 分工：一句话边界
## 0. 一页速查（5–8 个最常问问题 → 结论/常量/门槛）
## 1..N. 事实与配方（每节一个闭环：结论 → 事实表 → 最小片段 → 边界 → 误用）
## N+1. 与本 skill 主纪律的对照
## N+2. 坑位索引（known-pitfalls.md #X–#Y，只放一句话症状）
## N+3. 实战配方入口（按目标排链接）
```

**四种状态口径**（头部 `> 状态` 必须四选一，不许含糊）：

| 口径 | 写法 | 适用 |
|---|---|---|
| 实战项目沉淀 | 实战项目沉淀（源自**已上板工程**「项目名」…未在本机二次复测） | 用户提供的沉淀工程（**仓库约定：默认已上板**） |
| 源码精读沉淀 | 源码精读沉淀（`仓库@版本`，`文件:行` 逐行核对），未上板实测 | 官方/社区源码仓库精读 |
| 文档对齐沉淀 | 文档对齐沉淀（对齐官方文档 `文档路径`，版本 vX.Y），未上板实测 | 只有官方文档、无源码可读 |
| 库内事实聚合 | 事实聚合（源自本 skill 库内 N 份工程，未二次复测） | 多个工程共同事实的横切配方 |

**收口顺序**（写完文档别急着提 PR，按此顺序把仓库收干净）：

1. 坑正文进 `known-pitfalls.md`（编号连续递增，CI 会查）
2. `symptom-quickref.md` 加对应的 `§9.N` 症状映射
3. `SKILL.md`：触发词、能力边界（如从「未沉淀」移入「已沉淀」）、实测状态声明口径、计数
4. `references/index.md` 加一行「何时读」信号
5. `README.md` 与 `README.en.md` 计数/文件树并行更新；`ROADMAP.md` 加轮次表；`CHANGELOG.md` 记录
6. `python scripts/ci_check.py` 全绿后提交（CI 会自动对照编号连续、计数、文件树覆盖）

## 坑清单格式（references/known-pitfalls.md）

表格行，一条一行：

```markdown
| N | 【分类】症状（用户能看到的现象/日志关键词） | 根因（一句话机理） | 修法（可执行的动作/代码要点） |
```

- 编号从 1 连续递增，不重号不跳号（CI 会查）。
- 症状写"现象"而不是写"错误用法"；修法写到能直接照做。

## validator 纪律（scripts/validate_esp_generated.py）

- 改规则或改样本后必须同步：
  1. `tests/` 下的反例/正例样本与规则一一对应；
  2. `scripts/ci_check.py` 的 `BASELINE` 表更新为新计数（逐文件实测，不是拍脑袋）；
  3. 本地跑 `python scripts/ci_check.py` 全绿再提交。
- 新增规则的汇报文案要写清楚「为什么」（机理一句话），面向没踩过坑的读者。
- 检查器只用 Python 标准库，不引第三方依赖。

## 评测契约（tests/evals.json）

- 用例 schema 与 embed 同构：`prompt` / `should_trigger` / `mode` / `references` /
  `required_behaviors` / `forbidden_behaviors` / `answer_signals` / `review_signals`。
- 新增能力域补 `generation`；新增不可逆硬件操作补 `danger`；负例/边界例用 `should_trigger=false`。
- `answer_signals` 是「合格答复应出现的子串/竖线备选」，只做机械信号检查，不替代语义评审；
  `review_signals` 只提示人工复核（如「已上板/实测通过」）。
- 跑法与判读见 `evals/README.md`；checker 与 embed 仓库逐字节相同。

## DSH 插件打包

- `package.json` 的 `dsh.bundle.patch` 指向 `cordis.patch.yml`；patch 插入的 `name: 'dsh-easyesp'`
  必须等于包名。`lib/index.js` 是零依赖 skill provider，读取根 `SKILL.md` 并以包根作为资源基址。
- 移动/改名 `SKILL.md` 或调整 `references/`、`scripts/`、`templates/` 打包范围时，同步更新
  `lib/index.js` 与 `package.json` 的 `files`。
- 本地验证：`dsh plugin --profile test add <本地路径>` 后跑 `dsh --profile test --dump-config`，
  应出现 `id: easyesp` 行；`npm pack --dry-run` 不应包含 `__pycache__`/`*.pyc`。
- awesome-dsh-plugin 投稿只加 `data/plugins/wdcjx__easyesp.yml` 一份 YAML，不手改其生成的 README。

## 提交前自测

```bash
# validator 基线
python scripts/validate_esp_generated.py tests/bad_sample_isr.c tests/bad_sample_task.c tests/bad_sample_ble.cpp tests/manifest_bad_sample.c tests/bad_sample_rs485.c tests/bad_sample_esp_event.c  # 应 FAIL
python scripts/validate_esp_generated.py templates/main_idf.c tests/good_sample_ble.cpp tests/manifest_good_sample.c examples/blink_uart_demo/main/blink_uart_demo.c examples/arduino_blink_uart/arduino_blink_uart.ino  # 应 PASS
python tests/run_rule_tests.py  # 规则级单测 28 例 + 契约 2 例
python scripts/check_eval_answer.py --self-test   # evals 答复信号检查器自测
python tests/test_detect_esp_project.py           # 工程探测器单测

# CI 全量回归（与 GitHub Actions 完全一致）
python scripts/ci_check.py
```

## Commit 风格

中文一句话说清做了什么，正文列要点。例：`沉淀三个实战项目：BLE HID / 实时控制 / IoT 网关`。

## License

提交即表示同意以 [MIT](LICENSE) 授权发布。
