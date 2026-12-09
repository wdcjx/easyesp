# 自更新（更新 easyesp 技能）

> **何时读**：用户说「更新 easyesp / 更新技能 / 自更新 / 检查更新」时。本页是 SKILL.md「自更新」节的完整操作手册；只动本技能目录，不碰用户工程与其它配置。

## 0. 版本语义

本技能的"版本"是内容版本：文档份数 + 坑条数 + validator 规则数，记录在 README.md 头部与 `CHANGELOG.md` / `ROADMAP.md`。更新后按这三项对比前后差异，不要只看 git tag。

## 1. 定位技能目录（按宿主优先级）

| 宿主 | 默认目录 |
|---|---|
| Codex | `~/.codex/skills/easyesp` |
| Claude Code | `~/.claude/skills/easyesp` |
| DeepSeek Harness | `~/.dsh/skills/easyesp` |
| 其它/本地开发 | 当前 SKILL.md 所在目录 |

- 都没有时退到当前 SKILL.md 所在目录。
- junction/符号链接先解析真实目标（`Get-Item <path> | Select-Object Target` 或 `realpath`），更新源检出，链接自动跟随。
- 多宿主共存（如 Claude 与 Codex 各装一份）时只更新与当前环境对应的那份，避免动到其它 agent 的旧拷贝。

## 2. 三种安装形态 × 更新方式

| 形态 | 判定 | 更新命令 |
|---|---|---|
| clone（有 `.git`） | 目录内存在 `.git` | `git pull origin main`（网络抖动重试 2–3 次，每次间隔 3–5 秒） |
| skills CLI 快照（无 `.git`，有 `skills-lock.json`） | 见 lock 文件 | `npx skills update easyesp`（别名 `upgrade`；读 lock 定位来源，幂等覆盖） |
| DSH 技能库安装 | 由宿主管控，目录可能只读 | 侧边栏「技能库」→ 重新粘贴仓库 URL；或提示用户手动重装 |

幂等性说明：三种方式都可重复执行，不会产生重复内容；`npx skills update` 失败（无 lock、网络、权限）时退回 `npx skills add wdcjx/easyesp` 重装。

## 3. 更新后验证

1. 目录存在且 `SKILL.md`、`references/`、`scripts/` 三者齐全。
2. `git describe --tags --always`（clone 形态）或读 `CHANGELOG.md` 头部（快照形态）确认版本。
3. 读 `ROADMAP.md` 头部状态行或 README.md 头部声明，拿到更新后的 文档份数 / 坑条数。
4. 可选：`python scripts/ci_check.py` 全绿说明安装完整。
5. 汇报「更新前 → 更新后」：文档份数、坑条数、新增实战档；clone 形态加报新旧 commit。

## 4. 常见失败

| 症状 | 处理 |
|---|---|
| `git pull` 冲突/分叉 | 不要 reset；`git stash` 用户本地改动（若确属本技能），或改用 `npx skills update` 覆盖 |
| 目录只读/权限拒绝 | 说明由宿主管控，建议用户在 GUI 技能库重装 |
| 网络超时 | 重试 2–3 次；仍失败则告知用户稍后再试，不要跳过验证 |
| 更新后功能异常 | 用 `git log`/CHANGELOG 定位受影响文件，必要时 `git checkout <上一 tag> -- <文件>` 回退单个文件 |

## 5. 边界

- 只动本技能目录：不修改用户工程、不改宿主全局配置、不自动提交用户仓库。
- 不把"更新技能"当成升级依赖库（如 arduino-esp32 发行版）——那属于用户项目的操作，需单独确认。
