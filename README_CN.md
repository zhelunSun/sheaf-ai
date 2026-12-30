<p align="center">
  <a href="README.md">English</a> | <b>中文</b>
</p>

<p align="center">
  <img src="assets/logo.png" alt="Sheaf Logo" width="360">
</p>

<h1 align="center">Sheaf</h1>

<p align="center"><b>放心放下没想完的事。下次带着原话、反例和改过的看法接着想。</b></p>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="License: Apache 2.0"></a>
  <a href="https://github.com/zhelunSun/sheaf-ai/actions/workflows/ci.yml"><img src="https://github.com/zhelunSun/sheaf-ai/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://pypi.org/project/sheaf-ai/"><img src="https://img.shields.io/pypi/v/sheaf-ai.svg" alt="PyPI"></a>
</p>

---

你记得上次决定了什么，还记得当时差点让你改主意的那个反例吗？

**Sheaf** 把你选中的片段保存在本机。带着问题回来，可以看到一段原话、它可能相关的理由、类比可能失效的条件。你可以留下这条联系、修正判断，或把选定的部分交给另一个助手。

> “the privilege of forgetting” — Vannevar Bush，[《As We May Think》第八节](https://www.w3.org/History/1945/vbush/vbush8.shtml)，1945 年。能放心忘掉眼下用不上的事，前提是需要时还有办法找回来。

## 试一次 Idea Threads（0.8 Alpha 候选）

Idea Threads 需要安装 [Alpha 分支源码](https://github.com/zhelunSun/sheaf-ai/tree/codex/idea-threads)。[已发布的 v0.7.0](https://github.com/zhelunSun/sheaf-ai/releases/tag/v0.7.0) 没有 `thread` 命令。请在新的 Python 3.10+ 虚拟环境中运行下列命令。如果已经在该分支的源码目录里，从安装步骤开始。

```bash
git clone --branch codex/idea-threads https://github.com/zhelunSun/sheaf-ai.git
cd sheaf-ai
python -m pip install -e .
sheaf --version
sheaf thread desk
```

演示用虚构资料，离线运行，无需模型密钥。点「换个例子」切到第 4 题，再点「也查全部收藏」。试用台会提示没找到配送延误的原文，同时展示一条网页加载的类比，说明它为什么不能直接解释快递延误。

选「只摘录这段」或「摘录并保留联系」，再搜「最慢的那 1%」。两种操作都能让你从手记和摘录里直接找回原话，后者还保留了原问题和类比理由。保留不代表认可，也不会给其他助手新增权限。按 Ctrl+C 停止服务后清空演示库。

**想在下一次打开时接着用**，请运行 `sheaf thread desk --library`，点击「查看资料库位置」确认目录。在不同目录间工作时，可将 `SHEAF_DATA_DIR` 固定为同一个绝对路径。[私人库与授权](docs/idea-threads.md) · [产品方向](docs/PRODUCT-DESIGN-INDEX.md)

### 哪些搜索会用到向量？

| Alpha 命令 | 查什么 | 怎么查 |
| --- | --- | --- |
| `sheaf thread desk` | 手记和摘录，本次可扩大到已索引的本机收藏 | 先查连续原文片段。没找到时，本地规则最多推荐一条类比。两种范围都不调用向量或大模型服务。 |
| `sheaf search "关键词" --json` | 已收藏的文章和笔记（Entry） | 关键词排序可结合向量分数。输出的 `semantic_backend`、`degraded` 和 `reason` 分别说明后端、是否降级和原因。 |
| `sheaf crystallize --semantic "问题"` | 知识卡片 | 使用单独的卡片向量索引。 |

试用台容易漏掉换了说法的问题。在[一组独立合成题](evals/idea-threads/README.md)中，它找到了 4/4 条逐字原文，未选中 18 道跨领域类比题的指定答案。重建 Entry 向量索引不会改变试用台的结果。

需要 Entry 向量搜索时，先[配置向量服务](.env.example)，再运行 `sheaf search-index --rebuild`。向量客户端默认读取 `OPENAI_API_KEY`。换用其他服务时，请核对 `EMBEDDING_API_KEY_ENV`、`EMBEDDING_BASE_URL` 和 `EMBEDDING_MODEL`。建索引和语义查询可能将文本发送给相应提供商并产生费用。

## 使用 v0.7.0 的收藏与检索工具

建议给已发布版本单独建一个环境。如果已安装 Alpha 并打算继续用它，请跳过下面的包安装步骤。

**1 · 安装并配置模型提供商**

```bash
python -m pip install sheaf-ai==0.7.0
sheaf config setup     # 配置分类和摘要使用的模型提供商
```

**2 · 按需接入助手，以 Codex 为例**

```bash
sheaf setup --target codex --dry-run  # 预览客户端配置
sheaf setup --target codex            # 写入配置
```

**3 · 保存并查找笔记**

```bash
sheaf collect --text "撤掉提示以后，再测一次能否独立完成。"
sheaf search "独立完成"   # v0.7.0 的全文搜索
sheaf list                # 查看已保存的条目
```

无需 Sheaf 账号或托管存储。收藏保存在本地，模型请求发送给你配置的提供商。下文以 Alpha 分支为准。

> **使用 uvx 接入 Claude Code（已发布版本）**
> ```bash
> claude mcp add sheaf -- uvx --from sheaf-ai sheaf-mcp
> ```
> `uvx` 是 npm 风格的运行器（`brew install uv` / `winget install astral-sh.uv`）。随后用 `uvx --from sheaf-ai sheaf config setup` 配置 Key。

## 为什么需要 Sheaf？

收藏的文章、论文、仓库和教程很难直接进入 Agent 工作流。书签能告诉你网页在哪里，
却不能告诉 Agent 哪个来源支持某个结论，也不能解释这个结论后来为什么改变。

当前 Alpha 已有采集、检索和生成带来源链接的卡片等基础。下一步要验证它们能否帮助完成真实任务、减少重复查找，并保留来源观点与用户判断的区别。开始使用已有来源不需要先攒够收藏或生成卡片。

## 核心功能

| | 它做什么 |
|---|---|
| 🌾 **保存资料** | 粘贴链接或笔记，完成抓取、清洗、分类并保留来源。已有质量与来源判断是启发式线索，不是事实核查。 |
| 🔎 **找回资料** | 关键词和可选语义检索；索引过期或不可用会明确提示。 |
| 🤖 **接入已有 Agent** | 支持 MCP 的客户端可检索资料并读取原文；是否正确使用仍需在具体任务中检查。 |
| ✨ **按需生成卡片** | 把相关条目整理为带来源链接的卡片；原始条目可以直接使用。 |
| 🧭 **实验性版本治理** | 受约束的知识变更与不可变历史，和普通卡片生成分开；证据强度是启发式信号，不是概率。 |
| 🔒 **本地优先** | 知识文件保存在本地，无 Sheaf 账号和遥测；模型处理步骤使用你配置的提供商。 |

### 结晶 —— 把精选来源变成可复用主张

`sheaf crystallize` 把相关来源整理为可复用、可返回原文检查的卡片。
生成结果仍需按具体用途核查。以下是输出示例：

```
$ sheaf crystallize AI
✨ 5 张知识卡片已结晶:
  📌 RAG 面临检索相关性挑战
     RAG 系统高度依赖检索质量；错误会降低输出可靠性。
  📌 CRAG 框架提升 RAG 鲁棒性
     CRAG 引入检索评估器、网页搜索增强和文档分解。
```

每张 batch 卡片含 **证据溯源**（哪些来源贡献了它）、**主题归属**、**标签**。用 `sheaf crystallize --semantic "查询"` 跨所有卡片做向量语义搜索。

<details>
<summary>技术保证与实验依据</summary>

实验性的证据账本使用 schema 4，记录算法版本、治理版本与证据使用标识，核验原文引用或字符区间，并能重放旧账本。`evidence-rule-v3` 只按相同 `source_key`、可信的完整 SHA-256
evidence digest、或已持久化的 `exact` / `near_duplicate` 关系形成 non-duplicate
group；普通自声明 provenance 绝不能覆盖去重。这些 group 还不等于可信的独立确认：
`independent_source_count` 最高记为 `1`，corroboration bonus 关闭。已有本地追加式
provenance registry，将管理员声明绑定到具体 Entry、来源与完整 evidence digest；
缺失、冲突、损坏或撤销记录时降到 tier `U`。有效记录可授予来源等级、primary/authority
范围和纠正关系；SHA-256 链提供完整性线索，不构成身份认证。v1/v2 历史评分按原算法重放。
它不宣称 LLM 决策策略或置信概率已经校准：

```bash
sheaf memory apply --request transition.json
sheaf memory snapshot --topic "Agent memory"
sheaf memory history --topic "Agent memory"
```

已实现能力与拟议能力的边界见[产品与评测提案](docs/EVIDENCE-GOVERNED-MEMORY-PROPOSAL.md)及冻结的 [G0-G3 协议](evals/evidence-governed-memory/PROTOCOL.md)。
可用 `python evals/evidence-governed-memory/run_executor_acceptance.py` 独立复现
确定性执行器验收；它验证来源约束、幂等、冲突保留、官方更正与审计历史，但不冒充
LLM 策略质量 benchmark。

SPLIT 和 NOOP 已有 preview-first 的可审计 decision trace。生产 evidence-ledger
adapter 通过一次文件替换提交 SPLIT 的 UPDATE + CREATE、receipt 和 head 检查；
执行 manifest 绑定具体操作、证据、目标 head、策略版本与幂等身份，防止重试换计划。
decision 与 evidence ledger 仍是独立文件，可通过 receipt-first 对账恢复，不是跨文件事务。

[架构与评测约定](docs/ARCHITECTURE-AND-EVALUATION.md)说明支撑算法、成熟度和比较性
结论仍需完成的实验。产品开发顺序以[当前计划](docs/NEXT-PHASE-PLAN.md)为准。

### 检索证据快照

首份冻结检索实验包含 22 条 Entry 和 36 个 query。manifest 锁定 corpus、query 与
evaluator-only qrels 的 hash，并在加载 qrels 前产生 ranking。已入库的 local-LSA 是
经典 TF-IDF/SVD 基线，不是神经 embedding 结果。dev 选中
`linear-0.25 @ 0.4`；held-out Recall@5 为 `0.9375`、MRR `1.0`、nDCG@5 `0.9498`、
no-answer FPR `1.0`。它没有优于关键词检索，两道无答案题均误报。后来的 query-support-v3 在已知标签上达到 Recall@5 `1.0`、nDCG@5 `0.9698` 和 FPR `0.0`，这次复测只能说明回归表现。该实验快照因缺少凭据未运行在线向量检索。详见[冻结检索报告](evals/retrieval-frozen/README.md)。

当前 relevance gate 是 backend/version-specific 实验信号，不是概率或通用阈值；
语义检索降级时，生产路径回到 keyword coverage 标尺。

</details>

## 接入你的 Agent

`sheaf setup` 接入普通收藏库的 MCP 服务。请指定 Claude Code、Codex、Cursor、Windsurf 或 WorkBuddy 作为目标。Claude Code 和 Codex 还会安装使用说明。

```bash
sheaf setup --target claude          # ~/.claude.json + ~/.claude/skills/sheaf-guide.md
sheaf setup --target codex           # ~/.codex/config.toml + ~/.codex/AGENTS.sheaf.md
sheaf setup --target cursor          # .cursor/mcp.json
sheaf setup --target windsurf        # .windsurf/mcp.json
sheaf setup --target workbuddy       # ~/.workbuddy/mcp.json
sheaf setup --target codex --dry-run # 预览但不写入
```

只想让另一个助手读取一条获准的联系时，使用 [Idea Threads 专用只读服务](docs/idea-threads.md#give-a-second-assistant-access)。需要在宿主侧隔离该客户端对普通收藏库、命令行和本地文件的访问。

普通收藏库的 MCP 服务默认列出 **4 个核心工具** —— `sheaf_collect`、`sheaf_search`、`sheaf_crystallize`、`sheaf_get_card` —— 刻意保持默认上下文精简。其余 10 个（含 3 个 evidence-memory 工具）仍可通过 CLI 或显式 MCP `tools/call` 调用；设 `SHEAF_MCP_TOOLS=all` 可暴露全部 14 个。完整工具矩阵与设计理由见 [Issue #91](https://github.com/zhelunSun/sheaf-ai/issues/91)，接入细节见 [docs/mcp-setup.md](docs/mcp-setup.md)。

Agent 还可经 **MCP Resources** 只读**浏览**知识库 —— `sheaf://entries/recent`、`sheaf://entries/{id}`、`sheaf://entries/{id}/raw`、`sheaf://stats`、`sheaf://tags`（`resources/list` / `resources/read`）。规范见 [docs/agent-query-spec.md](docs/agent-query-spec.md)。

## 命令一览

```bash
sheaf help                       # 分组命令总览
sheaf thread desk                # 临时演示库
sheaf thread desk --library      # 本机持久保存的手记和摘录
sheaf collect <url> | --text "…" # 收藏链接，或保存笔记（标记为 note）
sheaf search <query>             # Entry 混合搜索（显示 id 与降级诊断）
sheaf search-index --rebuild     # 显式构建或重建 Entry 向量索引
sheaf list [--page N]            # 浏览条目，分页
sheaf get <id>                   # 查看一条条目完整详情
sheaf crystallize <topic>        # 从主题结晶知识卡片
sheaf memory apply --request FILE # 应用经过校验的证据转移
sheaf memory snapshot            # 查看 active / contested 状态
sheaf memory history             # 审计不可变转移历史
sheaf stats | tags | weekly | insights | urgent
sheaf mcp                        # 启动 MCP 服务器（stdio）
```

每个命令的参数见 `sheaf <命令> --help`。

<details>
<summary><b>Agent 友好：语义化退出码</b></summary>

Sheaf 返回带类型的退出码，让 Agent 可按错误类型编程式分支处理，无需解析 stderr：

| 码 | 名称 | 含义 |
|----|------|------|
| 0 | `SUCCESS` | 操作成功完成 |
| 1 | `PARTIAL` | 部分成功（如批量操作有跳过） |
| 2 | `DUPLICATE` | 条目已存在（去重跳过） |
| 3 | `QUALITY` | 内容质量门禁未通过 |
| 4 | `NETWORK` | 网络连接或 API 调用失败 |
| 5 | `CONFIG` | API key 缺失、URL 无效或配置错误 |
| 6 | `LLM` | LLM API 失败（限流、响应异常） |
| 7 | `STORAGE` | 文件 I/O 或存储故障 |

结构化 CLI 错误包含 `exit_code` 和 `exit_code_name`，`error_type` 和 `hint` 为可选字段。
</details>

## 隐私 & 本地优先

**Sheaf 在本机保存资料，模型请求发送给所配置的提供商。**

- `SHEAF_DATA_DIR` 优先。未设置时，若当前目录有 `.git`、`.env` 或 `.sheaf` 标记，则使用 `./data/`。否则使用 `~/.sheaf/data`。
- LLM 调用发送到**你选择的** API 提供商 —— 不经 Sheaf 中转
- 无遥测、无分析、无账号
- 收藏保存为本地文本、Markdown 和 JSON/JSONL。Idea Threads 在同一目录使用 `idea-threads.sqlite3`。参见[导出与恢复计划](docs/PRODUCT-FEATURES.md#pf-06--export-and-restore-a-minimal-local-library)。

## 配置

`sheaf config setup` 将对话模型的配置和密钥保存在 `~/.sheaf/config.json`，请妥善保管该文件。下表列出[提供商配置](sheaf_ai/providers.py)中的默认对话模型。

| 提供商 | Key 环境变量 | 默认模型 |
|---|---|---|
| OpenAI | `OPENAI_API_KEY` | `gpt-4o` |
| DeepSeek | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| SiliconFlow | `SILICONFLOW_API_KEY` | `deepseek-ai/DeepSeek-V3.2` |
| Together AI | `TOGETHER_API_KEY` | `meta-llama/Llama-3.3-70B-Instruct-Turbo` |
| Groq | `GROQ_API_KEY` | `llama-3.3-70b-versatile` |

```bash
sheaf config use --provider deepseek  # 将默认提供商写入 config.json
sheaf config list                    # 查看已配置的提供商
```

仅保存默认提供商，运行时仍可能选到另一家。启动 Sheaf 前请在进程环境中显式指定 `DEFAULT_PROVIDER`，例如 `DEFAULT_PROVIDER=deepseek`。向量服务需要单独配置。

<details>
<summary><b>高级：环境变量 / <code>.env</code>（CI 或临时使用）</b></summary>

Sheaf 会自动读取工作目录下的 `.env` 文件（见 [.env.example](.env.example)）。也可在 shell 中设置 —— 唯一的 OS 差异只是语法：

```bash
# macOS / Linux
export OPENAI_API_KEY=sk-...
# Windows PowerShell:   $env:OPENAI_API_KEY="sk-..."
# Windows CMD:          set OPENAI_API_KEY=sk-...
export OPENAI_BASE_URL=https://api.openai.com/v1   # 可选 —— 非 OpenAI 端点用
```
</details>

## 架构

```
手记或摘录 → Idea Threads → 本人查找 → 按需授权单条读取
来源 → 收藏与规范化 → Entry → 检索 → Agent
                         ↓
                  来源集合 → 结晶 → KnowledgeCard
                         ↓
新证据 → 受约束状态转移 → 事件账本 → 当前卡片版本
```

| 模块 | 职责 |
|---|---|
| `sheaf_ai/` | 核心 — 管道、存储、搜索、CLI、MCP 服务器、结晶引擎 |
| `sheaf_cards/` | 知识卡片引擎 — 基础类型、向量嵌入、生成 |
| `prompts/` | LLM 提示模板（分类、摘要、结晶） |
| `sheaf_ai/threads/` | 本机试用台、原文核验、思路存储与单条授权读取 |
| `data/` | 项目内默认知识库（已 gitignore） |

应用层、领域层、基础设施边界和分阶段开发计划见
[架构与评测约定](docs/ARCHITECTURE-AND-EVALUATION.md)。

## 系统要求

- **Python 3.10+**
- 调用模型整理或生成向量时需要相应提供商的密钥
- Playwright Chromium *（可选，用于 JS 重度网站）*：`pip install -e ".[browser]" && playwright install chromium`

## 开发

```bash
git clone --branch codex/idea-threads https://github.com/zhelunSun/sheaf-ai.git
cd sheaf-ai
python -m pip install -e ".[dev]"
python -m pytest tests/ -q
python evals/core-algorithms/run_offline_eval.py --compact
python evals/idea-threads/review_analogies.py
python -m ruff check sheaf_ai/ tests/ sheaf_cards/
```

依赖通过 extras 管理：`.[dev]` 本地开发、`.[server]` HTTP API、`.[browser]` Playwright 抓取。

## 当前状态 & 浏览器扩展

Sheaf 处于早期 Alpha。当前在验证一段旧思考能否帮助人继续眼前的任务，以及什么情况下应该留空。[推进计划](docs/NEXT-PHASE-PLAN.md)

[实验性 Chrome 扩展](extension/README.md)支持收藏 HTTP(S) 网页和搜索普通收藏库。扩展和 Python 包分别管理版本号。本地试用建议从同一份源码安装两者。在源码目录运行 `python -m pip install -e ".[server]"`，再用 `sheaf serve` 启动本机 API。在 Chrome 开发者模式中加载 `extension/`，可从弹窗或按 `Alt+Shift+S` 收藏。

**试试看**：选一个正在处理的问题，保存几份相关来源，让 Agent 据此做一次比较或解释，检查返回的出处和结论是否有用。欢迎通过 Issue 或 Discussion 告诉我们阻碍和实际收益。

> ⭐ 如果 Sheaf 帮到了你，在 [GitHub](https://github.com/zhelunSun/sheaf-ai) 点个 Star 能帮更多人发现它。

## 许可证

[Apache 2.0](LICENSE)

---

<p align="center">
  <b>Sheaf</b> — 一束收获的麦穗，农人带到集市的基本单位。<br>
  数学中，<a href="https://en.wikipedia.org/wiki/Sheaf_(mathematics)">Sheaf</a> 将局部数据粘合为全局图景。<br>
  Sheaf 这个工具做的是同样的事：把精选来源聚拢成束，让你的 Agent 能够找回、核验和复用。
</p>
