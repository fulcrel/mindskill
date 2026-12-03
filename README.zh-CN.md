# MindSkill

<p align="center">
  <strong>通过一个人的真实语料，蒸馏可审计、可评测、跨平台的思维分身与 Agent Skill。</strong>
</p>

<p align="center">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</p>

<p align="center">
  <a href="https://github.com/heyudev/mindskill/actions/workflows/ci.yml"><img src="https://github.com/heyudev/mindskill/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero Dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
</p>

无论是蒸馏**你自己**（打造个人分身/第二大脑），还是蒸馏**某个人**（导师、领域专家、作家、创始人或历史人物的思维顾问），`MindSkill` 解决的是同一套核心难题：

1. **语料污染与归属混淆**：只收严格归属目标人物的高信号原话与原作（文章/笔记目录、访谈逐字稿/播客/对话记录、`.srt`/`.vtt` 字幕、Obsidian、Git 仓、飞书/Lark 文档与群聊），自动剔除剪藏、水词、重复与密钥，并将对话中的采访者/他人发言严格隔离为 `context_only`。
2. **黑盒不可控与平台绑定**：不依赖模型微调或特定厂商平台，以本地纯 Markdown 作为唯一事实源，支持一键打包零依赖 LLM 提炼包（含无语料访谈提纲），并编译为跨平台的 **Agent Skill `.zip`（渐进披露）**、**完整/精简 System Prompt**、**知识库手册**与通用 `bundle.json`，配套离线自检、回归评测与纠偏闭环。

---

## 蒸馏前后效果对比（Before vs. After）

> **提问**：“我们访谈了 15 个目标用户，大家看完原型都说想法很棒、上线了一定试试，是不是可以放心进入开发了？”

| 普通大模型回答 | MindSkill 蒸馏分身（`examples/product-strategist`） |
|---|---|
| *“这是非常积极的市场反馈！用户对原型认可说明方向可行，建议尽快启动 MVP 开发，同时在迭代中持续收集用户反馈、完善产品体验。”* | *“访谈里的礼貌赞美不是需求证据。他们现在没有你们是用什么土办法（Excel、微信群还是外包）凑合解决的？迁移过来到底省了多少痛？写代码前，先挑 1 个高频痛点验证真实承诺——要么替换现有流程，要么先收小额试点费。”* |

---

## 为什么选择 MindSkill（对比常见方案）

| 方案 | 归属纯净性 | 可审计与迭代 | 跨平台迁移 | 回归评测可控性 |
|---|---|---|---|---|
| **手写 Prompt** | 靠记忆拼凑，易遗漏 | 高，但浅层易漂移 | 中 | 很少系统评测 |
| **全量塞进 RAG** | 低（剪藏与他人发言混杂） | 低（黑盒召回不可解释） | 绑定向量库/平台 | 难定位漂移根因 |
| **模型微调（LoRA/SFT）** | 清洗成本高 | 权重黑盒不可读 | 绑定单一基座模型 | 每次更新都要重训 |
| **MindSkill** | **Stage-1 确定性归属校验 + `context_only` 隔离** | **100% 纯 Markdown + Git 版本化** | **一次编译 -> Agent Skill ZIP / GPT·Claude·Gemini / 工作伙伴 / JSON** | **内置 `validate` + Promptfoo 离线回归** |

---

## 核心流程

```mermaid
flowchart LR
    subgraph Local["离线蒸馏面（本地受控 · 默认 .gitignore）"]
        S["多源语料<br/>文章/笔记 · 访谈/对话 · SRT/VTT<br/>Obsidian · Git · 飞书/Lark"] --> F["Stage 1 归属校验与清洗<br/>作者/说话人 · 去噪 · 密钥扫描"]
        F --> R["Stage 2 信号密度排序<br/>mindskill rank"]
        R --> P["Stage 3 提炼任务包 / 访谈提纲<br/>mindskill prepare-distill"]
        P --> M["纯 Markdown 分身资产<br/>profile/ · domains/ · cases/ · evals/"]
        M --> V["mindskill validate<br/>完整性 · 占位符 · 密钥 · JSONL"]
        V --> C["mindskill compile<br/>零硬编码 · 中英双语组装"]
    end

    C --> E1["Agent Skill ZIP<br/>Claude Code · Cursor · Codex · Antigravity"]
    C --> E2["System / Compact Prompt<br/>ChatGPT · Claude · Gemini · 豆包工作伙伴"]
    C --> E3["bundle.json & 场景 Prompt<br/>自建机器人 · 私有 API · Promptfoo"]
```

- **零第三方 Python 依赖**：仅需 Python 3.10+ 标准库即可运行，不绑定任何大模型 API。
- **零硬编码人格 + 中英双语引擎**：编译器与提炼包支持自动检测或显式指定 `language: zh | en`（`--lang`），绝不夹带任何预设人物或行业规则。
- **物理隔离隐私边界**：工作区（`workspace/`、`raw/`、`staging/`、`dist/`、`*.local.yaml`）默认 `.gitignore`，筛选、提炼打包、自检、编译全链路内置密钥扫描阻断。

---

## 快速开始（3 分钟跑通）

### 1. 克隆或安装

```bash
git clone https://github.com/heyudev/mindskill.git
cd mindskill

# 可选以可编辑模式安装 CLI 命令（或直接使用 python3 -m mindskill）
pip install -e . --no-build-isolation
```

也可以直接从 GitHub 安装：

```bash
pip install "git+https://github.com/heyudev/mindskill.git"
```

### 2. 直接编译内置匿名范本体验产物

仓库内置两份完全匿名化的参考范本（覆盖非工程与工程两类人物）：
- [examples/product-strategist/](examples/product-strategist/)：非工程人物范本（产品战略顾问）
- [examples/senior-architect/](examples/senior-architect/)：工程专家范本（资深系统架构师）

```bash
python3 -m mindskill compile \
  --workspace examples/product-strategist \
  --out-dir /tmp/mindskill-demo
```

产物生成在 `/tmp/mindskill-demo/exports/`，包含可直接上传的 `product-strategist-advisor.zip`、`system_prompt.md`、`persona_compact.md`、`SKILL.md` 与 `full_knowledge.md`。

### 3. 零敲命令捷径：让 AI Agent 直接驱动 MindSkill

仓库自带一份 Agent Skill：[skills/mindskill/SKILL.md](skills/mindskill/SKILL.md)。把 `skills/mindskill/` 放进 Claude Code / Cursor / Codex / Antigravity 的本地 skills 目录后，直接对 Agent 说：

> “请用 `mindskill` 技能，把 `<文章/访谈/笔记目录>` 里关于 `<目标人物>` 的语料蒸馏到 `./workspace`，自检通过后编译出全套分身产物。”

### 4. 手动分步执行流程

#### 步骤 1：初始化目标人物的私有工作区

```bash
# 通用人物模板（默认，不限行业/领域）
python3 -m mindskill init \
  --workspace workspace \
  --name "目标人物称呼" \
  --skill-name "target-mindskill" \
  --role-summary "一句话概括这个人的专长、视角与适用场景"

# 若蒸馏的是软件/架构工程师，可选工程预设（含架构决策与技术写作领域模板）
python3 -m mindskill init --workspace workspace --preset engineering
```

#### 步骤 2：筛选目标人物的真实语料（按需任选一种或多种）

所有筛选器均支持 `--preset general|engineering`（默认 `general`，Git 系列默认 `engineering`）以及 `--keywords-file` 自定义领域词表：

```bash
# 1) 通用文章 / 博客存档 / 书摘 / 笔记目录（Markdown / TXT）
python3 -m mindskill filter-texts \
  --input "/path/to/articles" \
  --author "目标人物名字"

# 2) 访谈逐字稿 / 播客转写 / 对话记录 / SRT·VTT 字幕（自动隔离他人发言为 context_only）
python3 -m mindskill filter-transcript \
  --input "/path/to/interviews" \
  --speaker "目标人物"

# 单人演讲/播客的无说话人标签 .srt/.vtt 字幕：
python3 -m mindskill filter-transcript \
  --input "/path/to/talk.srt" \
  --speaker "目标人物" \
  --default-speaker "目标人物"

# 3) 本地 Obsidian 笔记库（自动剔除剪藏、链接堆砌、过短碎片、他人 author 与含密钥文件）
python3 -m mindskill filter-obsidian \
  --vault "/path/to/Obsidian" \
  --author "目标人物名字"

# 4) Git 仓提交记录与主笔 Markdown 文档（按 --author 严格校验）
python3 -m mindskill filter-git --repo "/path/to/repos" --author "target@example.com" --since "2024-01-01"
python3 -m mindskill filter-git-docs --repo "/path/to/repos" --author "target@example.com"

# 5) 飞书/Lark 文档与群聊（可选：通过 lark-cli 拉取或对导出 JSONL 离线过滤）
python3 -m mindskill pull-lark --target-id "ou_target_open_id" --space-id "<wiki_space_id>"
python3 -m mindskill filter-lark \
  --mode im \
  --input workspace/raw/lark_im.jsonl \
  --target-id "ou_target_open_id" \
  --out workspace/staging/lark_im_candidates.jsonl \
  --report workspace/staging/lark_im_report.json
```

#### 步骤 3：信号密度排序并生成提炼任务包

```bash
# 按判断、取舍与观点信号密度排序
python3 -m mindskill rank --staging-dir workspace/staging --top 15

# 一键打包成可直接发给任意 LLM / AI Agent 的结构化提炼提示词（自动做密钥守卫）
python3 -m mindskill prepare-distill --workspace workspace
```

- 如果目标人物现成文字较少，也可以直接生成 12 题结构化访谈提纲：
  ```bash
  python3 -m mindskill prepare-distill --workspace workspace --interview
  ```
- 将 `workspace/staging/distill_prompt.md` 发给手头的任意大模型或 Agent，把审校后的结果写入 `workspace/profile/`、`workspace/domains/`、`workspace/cases/` 与 `workspace/evals/cases.jsonl`。
- 如希望完全手工定制短提示词，可在 `workspace/profile/compact.md` 编写精简版，编译时会自动优先使用；未提供时由编译器从 `profile/` 动态提炼生成。

#### 步骤 4：自检并编译为多端可用产物

```bash
# 编译前一键检查缺失文件、残留占位符、密钥与 evals/cases.jsonl 格式
python3 -m mindskill validate --workspace workspace --strict

# 编译为多平台产物（支持 --lang zh|en，默认自动检测或读取 persona.yaml）
python3 -m mindskill compile --workspace workspace
```

---

## 如何导入不同 AI 平台与运行载体

| 目标载体 | 推荐使用的编译产物（位于 `dist/exports/`） | 说明 |
|---|---|---|
| **Claude Code / Cursor / Codex / Antigravity** | 解压 `<skill_name>.zip` 到本地 skills 目录 | 符合 Agent Skills 渐进披露结构（`SKILL.md` + `references/*.md`），避免长提示词稀释 |
| **ChatGPT Custom GPT / Claude Project / Gemini Gem** | Instructions 贴 `system_prompt.md`（字数受限时贴 `persona_compact.md`）+ Knowledge 上传 `full_knowledge.md` | 无需部署代码，开箱即用 |
| **飞书豆包工作伙伴 / Coze / Dify** | 提示词框贴 `persona_compact.md` 或 `system_prompt.md` + 技能上传 `<skill_name>.zip` + 知识库挂载 `full_knowledge.md` | 适合个人或团队群内 `@` 协同使用 |
| **自建机器人 / 私有 API / 评测流水线** | 读取 `dist/bundle.json` 或 `dist/prompt_<domain>.md` | 结构化 JSON，便于程序化路由与回归评测 |

---

## 离线回归评测与纠偏闭环

- 在 `workspace/evals/cases.jsonl` 中维护 10–30 道最能体现“这个人怎么想”的难题。
- 可配合开源 [Promptfoo](https://github.com/promptfoo/promptfoo) 跑回归对比：
  ```bash
  npx promptfoo eval -c workspace/evals/promptfooconfig.example.yaml
  npx promptfoo view
  ```
- 实战中每发现一次“不像这个人”的回答，记入 `workspace/corrections/log.jsonl`，定期归并回 `profile/`、`domains/` 并升级为回归题。

---

## 仓库结构

```text
mindskill/                  # 零依赖 Python 标准库包与 CLI
skills/mindskill/           # 仓库自带 Agent Skill，让 AI Agent 一句话驱动蒸馏全流程
templates/                  # `mindskill init` 使用的通用脚手架与领域预设（presets/engineering）
examples/
  product-strategist/       # 匿名非工程范本（产品战略顾问）
  senior-architect/         # 匿名工程专家范本（资深系统架构师）
docs/architecture.md        # 架构设计、归属纯净性、信任边界与筛选漏斗说明
tests/                      # 单元测试（python3 -m unittest discover -s tests -v）
workspace/                  # [.gitignored] 私有个人/目标人物语料、staging 与 dist 产物
```

---

## 验证与开发

```bash
python3 -m unittest discover -s tests -v
python3 -m mindskill validate --workspace examples/product-strategist --strict
python3 -m mindskill validate --workspace examples/senior-architect --strict
```

## 开源与伦理边界声明

- 本仓库仅包含通用蒸馏框架、空白模板与完全匿名化范本；任何人的原始笔记、代码提交、聊天导出与私密资料均**不应**提交进公开仓库。
- **授权与透明性**：蒸馏他人的非公开语料（私人聊天、内部文档等）前请确保已获本人明确同意；基于公开资料蒸馏某个人时，请在 `profile/boundaries.md` 明确注明“仅用于视角参考与思维模拟，不代表本人官方立场”，不得用于冒充真人。
- License: [MIT](LICENSE)
