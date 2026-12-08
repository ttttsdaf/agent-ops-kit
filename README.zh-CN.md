# agent-ops-kit

[![Release](https://img.shields.io/github/v/release/ttttsdaf/agent-ops-kit?style=flat-square&color=0969da)](https://github.com/ttttsdaf/agent-ops-kit/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/ttttsdaf/agent-ops-kit/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/ttttsdaf/agent-ops-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-1a7f37?style=flat-square)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B_stdlib-3776ab?style=flat-square)](#快速体验先在隔离目录试跑)
[![Windows-first](https://img.shields.io/badge/Platform-Windows_Tested-0078d4?style=flat-square)](#诚实兼容性矩阵)
[![Companion: agent-research-harness](https://img.shields.io/badge/Companion-agent--research--harness-8250df?style=flat-square)](https://github.com/ttttsdaf/agent-research-harness)

**面向 Codex CLI、Claude Code 与 Antigravity 的所有权安全、零第三方依赖跨宿主 Agent 生产运维底座。**

> **[English README](README.md)** · [核心能力](#核心解决的问题与差异化) · [双仓选型](#两个仓库怎么选) · [快速体验](#快速体验先在隔离目录试跑) · [兼容性矩阵](#诚实兼容性矩阵) · [目录结构](#仓库目录结构) · [快速上手 (EN)](docs/quickstart.md) · [架构与边界 (EN)](docs/architecture-and-boundaries.md) · [三宿主模板 (EN)](hosts/README.md) · [隐私与许可 (EN)](docs/privacy-and-licensing.md)

`agent-ops-kit` 从真实长期运行的多宿主 AI Coding Agent 生产环境中提取确定性工程机制，整理为**纯 Python 3.12+ 标准库、可独立部署、支持事务回滚**的开源运维底座——不引入常驻守护进程、向量库、破坏性覆盖生成器或数百个提示词大礼包。

---

## 核心解决的问题与差异化

现有同类工具常见两类痛点：一是单向覆盖式生成器踩踏手调宿主配置，二是全量注入数百个 Skill 或后台压缩进程导致上下文膨胀与 Token 浪费。`agent-ops-kit` 保留生产环境验证有效的五个核心耦合件：

1. **所有权安全、事务可回滚的跨宿主同步引擎（[`scripts/sync.py`](scripts/sync.py)）**：通过 Windows NTFS 目录联接（免管理员权限）同步 Skills，按所有权标记块（Codex `# BEGIN/END` + JSON `managed-mcp.json`）合并公共 MCP；检测到本地漂移或未托管同名冲突时 fail-closed 立即停止；支持 `ReplaceFileW` 单文件原子替换、用户独占 ACL 备份与 `rollback --backup <ID>` 严格快照回滚（若同步后目标文件被手工或宿主运行时改写，会 fail-closed 拒绝覆盖）。
2. **零常驻上下文膨胀的工作区项目导航 Hook（[`hooks/context_hook.py`](hooks/context_hook.py)）**：`SessionStart` 仅在进入目标工作区时注入一行指针，按需通过 `--search` / `--catalog` 检索项目 `README.md` / `STATUS.md`；防符号链接/Junction 逃逸、支持 `.DISABLED` 一键停用。
3. **离线只读基线体检与维护入口（[`scripts/check_baseline.py`](scripts/check_baseline.py) + [`scripts/maintain.py`](scripts/maintain.py)）**：串联 `sync plan`、Skill frontmatter 与体积预警、本地 Markdown 断链检查、宿主断链检测，按需联动 `ruff` 与上游 `security_gate.py`。
4. **三宿主语义对齐治理基线与只读专职子代理（[`hosts/`](hosts/README.md)）**：保留各宿主原生安全边界（Codex `sandbox_mode = "read-only"`、Claude Code `disallowedTools`、Antigravity 工作区 `.agents/skills.json` 白名单），统一 P0–P4 优先级、前提反证、复用优先与 `Verification ≠ Validation` 契约，全部采用 opt-in 手动合并，绝不自动覆盖个人配置。
5. **精选自研运维 Skill（5 个）与按需参考卡（2 份）**：完全自研（MIT 许可，不打包任何第三方 Skill 代码），包含 `baseline-protection`（基线保护）、`project-reuse-closeout`（多步骤复用与收尾）、`independent-review`（通用成品独立评审）、`research-agent`（证据导向调研）与 `prompt-craft-core`（提示词编写与评估），另附 `exploratory-review-playbook.md` 与 `incremental-spec-guide.md`。

### 两个仓库怎么选？

本项目与公开实证研究仓 [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness) 严格互补、零代码重复，可单独使用也可组合使用：

| 如果你的主要需求是…… | 优先看 | 包含内容 |
| :--- | :--- | :--- |
| **日常多宿主部署与运维**（Codex/Claude 同步 Skills 与 MCP、工作区上下文导航 Hook、Codex/Claude 规则与子代理模板、离线基线维护） | **`agent-ops-kit`** *（本仓库）* | `sync.py`、`context_hook.py`、`check_baseline.py`、`maintain.py`、Codex/Claude 模板、5 个自研运维 Skill |
| **实证研究与可移植校验工具**（研究 01–08、`engineering-review` 技能及评测、`security_gate.py`、`web_runtime_probe.py`、Antigravity `always_on` 规则与 `audit_config.py`） | **[`agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness)** | 分级实证账本、`engineering-review`、有界校验 CLI、Antigravity 参考适配层 |

- **两个审查 Skill 的分工**：本仓库的 `skills/independent-review` 面向**跨媒介通用成品**的手动独立评审（代码、文稿、视觉与完整项目）；`agent-research-harness` 的 [`engineering-review`](https://github.com/ttttsdaf/agent-research-harness/blob/main/skills/engineering-review/SKILL.md) 面向**代码/测试/CI 回归与工程边界**的只读审查并配套自动化评测。两者互补，无内容重叠。

---

## 快速体验（先在隔离目录试跑）

环境要求：**Windows + Python 3.12+**（纯标准库，无需 `pip install`）。

```powershell
# 1. 克隆仓库并运行内置单元测试与只读基线体检
git clone https://github.com/ttttsdaf/agent-ops-kit.git
cd agent-ops-kit
python -X utf8 -B -m unittest discover -s tests -v
python -X utf8 -B scripts/maintain.py --home ./tmp-home --with-tests

# 2. 在隔离测试目录预览并执行同步（零影响本机真实 $HOME）
python -X utf8 -B scripts/sync.py plan --home ./tmp-home --state-dir ./tmp-state --init-roots
python -X utf8 -B scripts/sync.py apply --home ./tmp-home --state-dir ./tmp-state --init-roots

# 3. 按 apply 输出的 Backup-ID 一键回滚（若同步后目标文件被改写会 fail-closed 拒绝覆盖）
python -X utf8 -B scripts/sync.py rollback --backup <32位十六进制ID> --home ./tmp-home --state-dir ./tmp-state

# 4. 按需检索工作区项目索引
python -I -S -B hooks/context_hook.py --root path/to/your/workspace --catalog
python -I -S -B hooks/context_hook.py --root path/to/your/workspace --search 关键词
```

试跑完成后可删除 `./tmp-home` 与 `./tmp-state`（两者均已列入 `.gitignore`）。完整安装、三宿主接入与回滚步骤见 [docs/quickstart.md (EN)](docs/quickstart.md)。

> **实用提示——模型忘了触发审查或技能时，直接开口提醒**：常驻规则能明显减少跑偏，但模型仍经常在**给出方案后、完成交付后或长对话后半段**忘记自动调用 `independent-reviewer`（或 `baseline-protection`、`research-agent` 等按需技能）。遇到重要方案或任务收尾没触发审查时，直接补一句即可（例如：“**先调用 `independent-reviewer` 审查一下这个方案/改动，再继续**”）。更多常用提醒句式见 [docs/quickstart.md 第 5 步](docs/quickstart.md#step-5-daily-usage-tips--when-the-model-forgets-to-self-trigger)。

---

## 诚实兼容性矩阵

| 组件 | Windows (Python 3.12+) | macOS / Linux (POSIX) | 说明 |
| :--- | :--- | :--- | :--- |
| **`scripts/sync.py`** | **已实测**（单测 + 隔离环境 `plan/apply/drift/rollback`） | **主动禁用（fail-closed）** | 未经 Linux/macOS CI 实测的事务软链回滚分支不提前发布，避免损坏配置。 |
| **`hooks/context_hook.py`** | **Codex CLI：真机实测**<br/>**Antigravity / Claude Code：协议映射 + 单测通过** | **标准库可移植（未实测）** | Codex CLI 经生产会话实测；Antigravity 与 Claude Code 协议已通过单元测试，待真机宿主实测。 |
| **`scripts/check_baseline.py` / `maintain.py`** | **已实测** | **标准库可移植（非 Windows 自动跳过 `sync-plan`）** | 纯只读离线检查；未安装 `ruff` 或未传 `--security-gate` 时自动 `SKIP`。 |
| **`hosts/` 模板与 `skills/`** | **Codex / Claude / Antigravity 原生格式** | 同上 | 手动 opt-in 合并；核心提示词以经实测校准的简体中文版为权威基准。 |

---

## 仓库目录结构

```text
agent-ops-kit/
├── scripts/
│   ├── sync.py                 # 所有权安全、事务可回滚的跨宿主 Skills/MCP 同步引擎
│   ├── check_baseline.py       # L0 静态基线护栏（Skill、frontmatter、体积、本地链接）
│   └── maintain.py             # 只读离线统一维护入口
├── hooks/
│   └── context_hook.py         # 零膨胀 SessionStart 工作区项目导航 Hook
├── hosts/
│   ├── README.md               # 三宿主 opt-in 接入说明
│   ├── codex/                  # AGENTS.md、只读 .toml 子代理、hooks.example.json
│   ├── claude/                 # CLAUDE.md、只读 .md 子代理、settings.hooks.example.json
│   └── antigravity/            # skills.example.json、hooks.example.json（规则指向 harness）
├── skills/                     # 5 个自研运维 Skill（agentskills.io 规范）
├── references/                 # 2 份按需读取参考卡（零常驻上下文消耗）
├── templates/workspace/        # 极简工作区 AGENTS.md / README.md / STATUS.md 模板
├── tests/                      # 标准库 unittest 套件（含故障恢复、漂移与锁竞争测试）
├── docs/                       # 快速上手、架构边界、隐私与许可说明
├── mcp.json                    # 默认为空 {}（按需启用，参考 mcp.example.json）
├── mcp.example.json            # 公共 HTTPS MCP 示例配置
└── LICENSE                     # MIT
```

## 开源协议

MIT — 见 [LICENSE](LICENSE)。本仓库不含任何第三方 Skill 源码、个人记忆或私有凭据。
