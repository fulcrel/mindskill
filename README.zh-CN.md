<h1 align="center">MindSkill</h1>

<p align="center">
  <strong>可审计、可测试的人格蒸馏编译器 —— 从已核实的文章、访谈、字幕、笔记或聊天记录中，蒸馏跨平台 AI 分身与 Agent Skill。</strong>
</p>

<p align="center">
  <a href="https://github.com/heyudev/mindskill/actions/workflows/ci.yml"><img src="https://github.com/heyudev/mindskill/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/heyudev/mindskill/releases"><img src="https://img.shields.io/github/v/release/heyudev/mindskill" alt="Release" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero Dependencies" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" /></a>
</p>

<p align="center">
  <a href="README.md">English</a> ·
  <strong>简体中文</strong> ·
  <a href="https://heyudev.github.io/mindskill/">在线交互式 Studio 演示</a>
</p>

<p align="center">
  <img src="docs/assets/studio-overview.png" alt="MindSkill Studio — Stage-1 归属筛选漏斗、严格自检与编译产物" width="100%" />
</p>

> 无论是蒸馏**你自己**（个人工作分身）还是蒸馏**某个人**（导师、领域专家、作家、创始人），MindSkill 让你**像维护软件代码一样构建、校验、回归测试并持续演进一个人的思维与表达分身**。

---

## 30 秒快速体验

```bash
git clone https://github.com/heyudev/mindskill.git && cd mindskill

# 1. 对内置示例语料实跑 Stage-1 归属校验与去噪漏斗
python3 -m mindskill filter-texts --input examples/product-strategist-en/sample_corpus/essays --author "Elena Vance" --out /tmp/ms_texts.jsonl --report /tmp/ms_texts_report.json

# 2. 严格自检、一键编译并打开零依赖本地可视化预览台
python3 -m mindskill validate --workspace examples/senior-architect --strict
python3 -m mindskill compile --workspace examples/senior-architect --out-dir /tmp/mindskill-demo
python3 -m mindskill studio --workspace examples/senior-architect
```

也可以直接安装 CLI（`pip install "git+https://github.com/heyudev/mindskill.git"`），或把 [skills/mindskill/](skills/mindskill/SKILL.md) 放入 **Claude Code / Cursor / Codex / Antigravity** 的 skills 目录，一句话让 AI Agent 自动跑完整个蒸馏流程。

---

## 为什么选择 MindSkill？

现有开源人格蒸馏项目大多走两条路：**重型微调**（权重黑盒、绑定单一基座模型）或**纯 Prompt 技能**（把文件夹直接丢给大模型，寄希望于它不混入剪藏/他人发言，且改完规则后没有自动化回归验证）。

| 方案 | 归属纯净性 | 可审计与迭代 | 跨平台迁移 | 回归评测可控性 |
|---|---|---|---|---|
| **纯 Prompt 技能** | 靠大模型自觉分辨，易混入剪藏/他人观点 | 纯文本，但输入源难审计 | 通常绑定单一 Agent | 缺少自动化回归，越改越漂 |
| **全量塞进 RAG** | 低（剪藏与他人发言混杂） | 黑盒召回不可解释 | 绑定向量库/平台 | 难定位漂移根因 |
| **模型微调（LoRA/SFT）** | 清洗成本高 | 权重黑盒不可读 | 绑定单一基座模型 | 每次更新都要重训 |
| **MindSkill** | **Stage-1 确定性归属校验 + `context_only` 隔离** | **纯 Markdown + Git + Studio** | **一次编译 → Skill ZIP / GPT·Claude·Gemini / 工作伙伴 / JSON** | **内置 `validate` + `eval`（A/B 与回归 Diff）+ `correct` 闭环** |

### 三条核心设计理念
1. **上下文工程 > 微调炼丹**：基座模型每季度都在免费变强，把人物的价值观、推理顺序、表达质感与边界沉淀为纯 Markdown + Git 源码，才能跨模型、跨平台长期复利。
2. **归属纯净性优先**：个人笔记和群聊里 80% 是剪藏、水词和他人的话。在大模型介入之前，先用确定性代码完成作者/说话人校验、密钥扫描与 `context_only` 隔离。
3. **Persona-as-Code**：像测代码一样测分身——每次编辑 `profile/` 或 `domains/`，都能用 `validate`、`eval` 与 `correct` 闭环验证没有退化。

---

## 蒸馏前后效果对比（Before vs. After）

> **提问**：“我们访谈了 15 个目标用户，大家看完原型都说想法很棒、上线了一定试试，是不是可以放心进入开发了？”

| 普通大模型回答 | MindSkill 蒸馏分身（`examples/product-strategist`） |
|---|---|
| *“这是非常积极的市场反馈！用户对原型认可说明方向可行，建议尽快启动 MVP 开发，同时在迭代中持续收集用户反馈。”* | *“访谈里的礼貌赞美不是需求证据。他们现在没有你们是用什么土办法（Excel、微信群还是外包）凑合解决的？写代码前，先挑 1 个高频痛点验证真实承诺——要么替换现有流程，要么先收小额试点费。”* |

---

## 内置回归评测与纠偏闭环

把分身“回答跑偏”当成软件 Bug 来治：确定性检查违禁 AI 腔（`must_avoid`）、关键立场覆盖（`must_hit`）、密钥泄漏，并支持接入任意 OpenAI 兼容接口或本地 Ollama 跑原生基座 A/B 对比与跨版本回归 Diff。

<p align="center">
  <img src="docs/assets/studio-evals.png" alt="MindSkill Studio — 回归评测与纠偏面板" width="100%" />
</p>
<p align="center"><sub>截图来自可复现的离线样本评测演示，可直接在 <a href="https://heyudev.github.io/mindskill/#evals">在线 Studio 演示 (#evals)</a> 中交互查看。</sub></p>

```bash
# 零 API 调用自检题库覆盖率（适合放进 CI）
python3 -m mindskill eval --workspace workspace --dry-run

# 接入任意 OpenAI 兼容接口或本地 Ollama 跑原生模型 A/B 对比与回归 Diff
python3 -m mindskill eval --workspace workspace \
  --model gpt-4.1 --compare-baseline \
  --prev-report workspace/evals/last_report.json --fail-on-regression

# 实战中发现回答“不像这个人”，一条命令记录并升级为回归测试题
python3 -m mindskill correct add --workspace workspace --domain decision-making \
  --prompt "竞品有 12 个功能，我们要不要先花半年全补齐？" \
  --got "建议尽快补齐功能矩阵，打造全链路生态。" \
  --expected "反对补齐功能表，先锁 1 个高频痛点验证付费意愿。" \
  --principle "先验证付费痛点再扩功能边界" \
  --must-avoid "全链路生态" --promote
```

---

## 核心流程与完整命令参考

```mermaid
flowchart LR
    subgraph Local["离线蒸馏面（本地受控 · 默认 .gitignore）"]
        S["多源语料<br/>文章/笔记 · 访谈/对话 · SRT/VTT<br/>Obsidian · Git · 飞书/Lark"] --> F["Stage 1 归属校验与清洗<br/>作者/说话人 · 去噪 · 密钥扫描"]
        F --> R["Stage 2 信号密度排序<br/>mindskill rank"]
        R --> P["Stage 3 提炼任务包 / 访谈提纲<br/>mindskill prepare-distill"]
        P --> M["纯 Markdown 分身源码<br/>profile/ · domains/ · cases/ · evals/"]
        M --> V["mindskill validate & eval<br/>自检 · 密钥守卫 · A/B 回归评测"]
        V --> C["mindskill compile & studio<br/>零硬编码 · 本地预览台"]
    end

    C --> E1["Agent Skill ZIP<br/>Claude Code · Cursor · Codex · Antigravity"]
    C --> E2["System / Compact Prompt<br/>ChatGPT · Claude · Gemini · 豆包工作伙伴"]
    C --> E3["bundle.json & 场景 Prompt<br/>自建机器人 · 私有 API · Promptfoo"]
```

<details>
<summary><strong>展开完整分步 CLI 命令（5 类数据源、排序、提炼包与多平台导入表）</strong></summary>

### 1. 初始化私有工作区
```bash
# 通用人物模板（支持 --lang zh|en，默认中文）
python3 -m mindskill init --workspace workspace --name "目标人物" --role-summary "一句话概括核心专长与视角"

# 工程专家预设（架构决策与技术写作领域模板）
python3 -m mindskill init --workspace workspace --preset engineering
```

### 2. 筛选目标人物的真实语料
所有筛选器均支持 `--preset general|engineering` 与 `--keywords-file` 自定义词表：
```bash
# 通用文章 / 博客存档 / 书摘 / 笔记目录（Markdown / TXT）
python3 -m mindskill filter-texts --input "/path/to/articles" --author "目标人物"

# 访谈逐字稿 / 播客转写 / 对话记录 / .srt·.vtt 字幕（自动隔离他人为 context_only）
python3 -m mindskill filter-transcript --input "/path/to/interviews" --speaker "目标人物"
python3 -m mindskill filter-transcript --input "/path/to/talk.srt" --speaker "目标人物" --default-speaker "目标人物"

# 本地 Obsidian 笔记库
python3 -m mindskill filter-obsidian --vault "/path/to/Obsidian" --author "目标人物"

# Git 仓提交记录与主笔 Markdown 文档
python3 -m mindskill filter-git --repo "/path/to/repos" --author "target@example.com" --since "2024-01-01"
python3 -m mindskill filter-git-docs --repo "/path/to/repos" --author "target@example.com"

# 飞书 / Lark 文档与群聊（通过 lark-cli 拉取或离线 JSONL 过滤）
python3 -m mindskill pull-lark --target-id "ou_target_open_id" --space-id "<wiki_space_id>"
python3 -m mindskill filter-lark --mode im --input workspace/raw/lark_im.jsonl --target-id "ou_target_open_id" \
  --out workspace/staging/lark_im_candidates.jsonl --report workspace/staging/lark_im_report.json
```

### 3. 排序并生成提炼任务包（或 12 题访谈提纲）
```bash
python3 -m mindskill rank --staging-dir workspace/staging --top 15
python3 -m mindskill prepare-distill --workspace workspace

# 现成文字较少时，直接生成结构化深度访谈提纲：
python3 -m mindskill prepare-distill --workspace workspace --interview
```

### 4. 编译产物导入不同平台（`dist/exports/`）
| 目标载体 | 推荐产物 | 说明 |
|---|---|---|
| **Claude Code / Cursor / Codex / Antigravity** | 解压 `<skill_name>.zip` 到本地 skills 目录 | 符合 Agent Skills 渐进披露结构（`SKILL.md` + `references/*.md`） |
| **ChatGPT Custom GPT / Claude Project / Gemini Gem** | 贴 `system_prompt.md`（或 `persona_compact.md`）+ 上传 `full_knowledge.md` | 零代码开箱即用 |
| **飞书豆包工作伙伴 / Coze / Dify** | 贴 `persona_compact.md` + 上传 `<skill_name>.zip` + 挂载 `full_knowledge.md` | 支持私聊与团队群 `@` 协同 |
| **自建机器人 / 私有 API / Promptfoo** | 读取 `dist/bundle.json` 或 `dist/prompt_<domain>.md` | 便于程序化路由与外部评测 |

</details>

---

## 内置参考范本

- [examples/product-strategist-en/](examples/product-strategist-en/)：英文非工程范本（附可复现的 `sample_corpus/` 文章与 WebVTT 字幕）
- [examples/product-strategist/](examples/product-strategist/)：中文非工程范本（产品战略顾问）
- [examples/senior-architect/](examples/senior-architect/)：中文工程专家范本（资深架构师，含 6 个案例与 15 道回归题）

---

## 当前边界与取舍（Limitations）

- **Stage-3 提炼需自带大模型/Agent**：为保持零第三方依赖与厂商中立，`prepare-distill` 产出带证据编号的提示词包，交由你手头任意 LLM/Agent 提炼并经人工审校。
- **不做登录态平台爬虫**：所有数据源限定于本地文件、用户导出、Git 仓或已授权 CLI（如 `lark-cli`）。
- **音视频需先转字幕/逐字稿**：支持直接吞入 Whisper / YouTube / 播客导出的 `.srt` / `.vtt` / `.txt` / `.jsonl`。
- **离线确定性打分是底线不是上限**：精细的语气还原建议配合 `--model` 开启 LLM-as-Judge 或 Promptfoo 联合评测。

---

## Roadmap

- [x] Stage-1 确定性归属筛选器（`texts`、`transcript`/`SRT`/`VTT`、`obsidian`、`git`、`git-docs`、`lark`）
- [x] 零硬编码中英双语模板、多端编译器与内置 Agent Skill
- [x] 内置 `validate`、`eval`（确定性 + 在线 A/B 与回归 Diff）、`correct` 闭环与本地 `studio` UI
- [ ] 发布至 PyPI（支持 `pip install mindskill` / `uvx mindskill` 一行运行）
- [ ] 一键流水线命令 `mindskill run --config sources.local.yaml`
- [ ] 更多数据源适配器（Notion 导出、X/Twitter 存档、微信导出、Substack/RSS）
- [ ] 严格基于公开资料的高辨识度公开思想家蒸馏范本（附完整归属过滤报告）

## 贡献与伦理边界

- 欢迎提 PR 贡献新的数据源适配器或脱敏范本，详见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- **授权与透明性**：蒸馏他人的非公开语料前须获本人明确同意；基于公开资料蒸馏某个人时，须在 `profile/boundaries.md` 注明“视角模拟、不代表本人官方立场”，不得用于冒充真人。

## 相关开源项目（Related Projects）

- [aqueduct](https://github.com/heyudev/aqueduct) — OpenAI 兼容的大模型推理网关（基于 vLLM，统一签发 Key、路由与配额）
- [keyward](https://github.com/heyudev/keyward) — 本地运行的零知识密码管理器（浏览器端 PBKDF2-SHA256 + AES-256-GCM 加解密）

## License

[MIT](LICENSE)
