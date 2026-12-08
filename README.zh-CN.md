# agent-ops-kit

**面向 Codex CLI、Claude Code 与 Antigravity 的所有权安全、零第三方依赖跨宿主 Agent 生产运维底座。**

> **[English README](README.md)** · [快速上手 (docs/quickstart.md)](docs/quickstart.md) · [架构与取舍边界 (docs/architecture-and-boundaries.md)](docs/architecture-and-boundaries.md) · [三宿主模板 (hosts/README.md)](hosts/README.md) · [隐私与许可说明 (docs/privacy-and-licensing.md)](docs/privacy-and-licensing.md)

`agent-ops-kit` 从真实长期运行的多宿主 AI Coding Agent 生产环境中提取确定性工程机制，整理为**纯 Python 3.12+ 标准库、可独立部署、支持事务回滚**的开源运维底座——不引入常驻守护进程、向量库、破坏性覆盖生成器或数百个提示词大礼包。

---

## 核心解决的问题与差异化

现有同类工具常见两类痛点：一是单向覆盖式生成器踩踏手调宿主配置，二是全量注入数百个 Skill 或后台压缩进程导致上下文膨胀与 Token 浪费。`agent-ops-kit` 保留生产环境验证有效的五个核心耦合件：

1. **所有权安全、事务可回滚的跨宿主同步引擎（[`scripts/sync.py`](scripts/sync.py)）**：通过 Windows NTFS 目录联接（免管理员权限）同步 Skills，按所有权标记块（Codex `# BEGIN/END` + JSON `managed-mcp.json`）合并公共 MCP；检测到本地漂移或未托管同名冲突时 fail-closed 立即停止；支持 `ReplaceFileW` 单文件原子替换、用户独占 ACL 备份与 `rollback --backup <ID>` 严格快照回滚（若同步后目标文件被手工或宿主运行时改写，会 fail-closed 拒绝覆盖）。
2. **零常驻上下文膨胀的工作区项目导航 Hook（[`hooks/context_hook.py`](hooks/context_hook.py)）**：`SessionStart` 仅在进入目标工作区时注入一行指针，按需通过 `--search` / `--catalog` 检索项目 `README.md` / `STATUS.md`；防符号链接/Junction 逃逸、支持 `.DISABLED` 一键停用。
3. **离线只读基线体检与维护入口（[`scripts/check_baseline.py`](scripts/check_baseline.py) + [`scripts/maintain.py`](scripts/maintain.py)）**：串联 `sync plan`、Skill frontmatter 与体积预警、本地 Markdown 断链检查、宿主断链检测，按需联动 `ruff` 与上游 `security_gate.py`。
4. **三宿主语义对齐治理基线与只读专职子代理（[`hosts/`](hosts/README.md)）**：保留各宿主原生安全边界（Codex `sandbox_mode = "read-only"`、Claude Code `disallowedTools`、Antigravity 工作区 `.agents/skills.json` 白名单），统一 P0–P4 优先级、前提反证、复用优先与 `Verification ≠ Validation` 契约，全部采用 opt-in 手动合并，绝不自动覆盖个人配置。
5. **精选自研运维 Skill（5 个）与按需参考卡（2 份）**：完全自研（MIT 许可，不打包任何第三方 Skill 代码），覆盖基线保护、多步骤复用收尾、独立成品评审、证据导向调研与提示词工程。

### 与 `agent-research-harness` 的互补关系（零代码重复）

本项目与公开实证研究仓 [`ttttsdaf/agent-research-harness`](https://github.com/ttttsdaf/agent-research-harness) 严格分工：`agent-research-harness` 负责实证研究账本（Studies 01–08）、`engineering-review` 技能及评测、`security_gate.py`、`web_runtime_probe.py` 与 Antigravity 规则/审计脚本；`agent-ops-kit` 负责跨宿主同步、工作区导航、Codex/Claude 适配与统一离线维护。两者通过引用协作，避免双头维护与版本漂移。

---

## 快速体验（先在隔离目录试跑）

环境要求：**Windows + Python 3.12+**（纯标准库，无需 `pip install`）。

```powershell
# 1. 运行内置单元测试与只读基线体检
python -X utf8 -B -m unittest discover -s tests -v
python -X utf8 -B scripts/maintain.py --home ./tmp-home --with-tests

# 2. 在隔离测试目录预览并执行同步（零影响本机真实 $HOME）
python -X utf8 -B scripts/sync.py plan --home ./tmp-home --state-dir ./tmp-state --init-roots
python -X utf8 -B scripts/sync.py apply --home ./tmp-home --state-dir ./tmp-state --init-roots

# 3. 按 apply 输出的 Backup-ID 一键回滚
python -X utf8 -B scripts/sync.py rollback --backup <32位十六进制ID> --home ./tmp-home --state-dir ./tmp-state

# 4. 按需检索工作区项目索引
python -I -S -B hooks/context_hook.py --root path/to/your/workspace --catalog
python -I -S -B hooks/context_hook.py --root path/to/your/workspace --search 关键词
```

完整安装、三宿主接入与回滚步骤见 [docs/quickstart.md](docs/quickstart.md)。

> **实用提示——模型忘了触发审查或技能时，直接开口提醒**：常驻规则能明显减少跑偏，但模型仍经常在**给出方案后、完成交付后或长对话后半段**忘记自动调用 `independent-reviewer`（或 `baseline-protection`、`research-agent` 等按需技能）。遇到重要方案或任务收尾没触发审查时，直接复制下面这句发给它即可（更多可直接复制的提醒模板见 [docs/quickstart.md 第 5 步](docs/quickstart.md#step-5-daily-usage-tips--when-the-model-forgets-to-self-trigger)）：

```text
先调用 independent-reviewer 对照原始目标审查一下这个方案/改动，再继续。
```

---

## 诚实兼容性矩阵

| 组件 | Windows (Python 3.12+) | macOS / Linux (POSIX) | 说明 |
| :--- | :--- | :--- | :--- |
| **`scripts/sync.py`** | **已实测**（单测 + 隔离环境 `plan/apply/drift/rollback`） | **主动禁用（fail-closed）** | 未经 Linux/macOS CI 实测的事务软链回滚分支不提前发布，避免损坏配置。 |
| **`hooks/context_hook.py`** | **Codex CLI：真机实测**<br/>**Antigravity / Claude Code：协议映射 + 单测通过** | **标准库可移植（未实测）** | Codex CLI 经生产会话实测；Antigravity 与 Claude Code 协议已通过单元测试，待真机宿主实测。 |
| **`scripts/check_baseline.py` / `maintain.py`** | **已实测** | **标准库可移植（非 Windows 自动跳过 `sync-plan`）** | 纯只读离线检查；未安装 `ruff` 或未传 `--security-gate` 时自动 `SKIP`。 |
| **`hosts/` 模板与 `skills/`** | **Codex / Claude / Antigravity 原生格式** | 同上 | 手动 opt-in 合并；核心提示词以经实测校准的简体中文版为权威基准。 |

## 开源协议

MIT — 见 [LICENSE](LICENSE)。本仓库不含任何第三方 Skill 源码、个人记忆或私有凭据。
