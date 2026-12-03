<p align="center">
  <img src="docs/assets/social-preview.png" alt="MindSkill — 可审计、可测试的人格蒸馏编译器" width="100%" />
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

**MindSkill** 是一个零第三方依赖的**可审计、可测试人格蒸馏编译器**：无论是蒸馏**你自己**还是**某个人**（导师、领域专家、作家、创始人），都可以从已核实的文章、访谈逐字稿、字幕、Obsidian、Git 仓或聊天记录出发，**像维护代码一样构建、回归测试和演进一个人的思维分身**。

---

## 设计理念（Design Philosophy）

现有开源人格蒸馏项目大多走两条路：**重型模型微调**（权重黑盒、绑定单一基座模型）或**纯 Prompt 技能**（把文件夹直接丢给大模型，寄希望于它不会混进剪藏和他人发言、修改后也不会跑偏）。MindSkill 坚持三条工程原则：

1. **人格蒸馏首先是上下文工程，不是微调炼丹**：基座模型每季度都在免费变强，把一个人的价值观、推理顺序、表达质感与边界沉淀为**纯 Markdown + Git 源码**，才能跨模型、跨平台长期复利。
2. **归属纯净性优先（确定性清洗 > 盲目召回）**：个人笔记和群聊里 80% 是噪音、剪藏和他人的话。MindSkill 在大模型介入前先用确定性代码做作者/说话人校验、剪藏剔除、密钥扫描，并把对话中他人发言严格锁进 `context_only`。
3. **Persona-as-Code（可编译、可校验、可回归测试）**：每次改动 `profile/` 或 `domains/` 都应该能跑回归验证。MindSkill 内置 `validate` 自检、`eval`（确定性反 AI 腔检查 + 原生模型 vs 分身 A/B 对比 + 回归 Diff）、`correct` 纠偏升级闭环与零依赖本地 Web `studio`。

---

## 本地可视化预览台（MindSkill Studio · 零依赖）

运行 `python3 -m mindskill studio --workspace examples/senior-architect`，即可在浏览器中查看 4 层源码、Stage-1 归属筛选漏斗、自检状态、回归评测与一键复制/下载产物：

<p align="center">
  <img src="docs/assets/studio-overview.png" alt="MindSkill Studio 界面预览" width="100%" />
</p>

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
| **纯 Prompt 技能** | 靠大模型自觉分辨，易混入剪藏/他人观点 | 纯文本，但输入源难审计 | 通常绑定单一 Agent | 缺少自动化回归，越改越漂 |
| **全量塞进 RAG** | 低（剪藏与他人发言混杂） | 低（黑盒召回不可解释） | 绑定向量库/平台 | 难定位漂移根因 |
| **模型微调（LoRA/SFT）** | 清洗成本高 | 权重黑盒不可读 | 绑定单一基座模型 | 每次更新都要重训 |
| **MindSkill** | **Stage-1 确定性归属校验 + `context_only` 隔离** | **100% 纯 Markdown + Git + Studio** | **一次编译 -> Agent Skill ZIP / GPT·Claude·Gemini / 工作伙伴 / JSON** | **内置 `validate` + `eval`（A/B 与回归 Diff）+ `correct` 闭环** |

---

## 核心流程

```mermaid
flowchart LR
    subgraph Local["离线蒸馏面（本地受控 · 默认 .gitignore）"]
        S["多源语料<br/>文章/笔记 · 访谈/对话 · SRT/VTT<br/>Obsidian · Git · 飞书/Lark"] --> F["Stage 1 归属校验与清洗<br/>作者/说话人 · 去噪 · 密钥扫描"]
        F --> R["Stage 2 信号密度排序<br/>mindskill rank"]
        R --> P["Stage 3 提炼任务包 / 访谈提纲<br/>mindskill prepare-distill"]
        P --> M["纯 Markdown 分身资产<br/>profile/ · domains/ · cases/ · evals/"]
        M --> V["mindskill validate & eval<br/>自检 · 密钥守卫 · A/B 回归评测"]
        V --> C["mindskill compile & studio<br/>零硬编码 · 中英双语 · 本地预览台"]
    end

    C --> E1["Agent Skill ZIP<br/>Claude Code · Cursor · Codex · Antigravity"]
    C --> E2["System / Compact Prompt<br/>ChatGPT · Claude · Gemini · 豆包工作伙伴"]
    C --> E3["bundle.json & 场景 Prompt<br/>自建机器人 · 私有 API · Promptfoo"]
```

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

### 2. 直接编译并预览内置匿名范本

仓库内置两份完全匿名化的参考范本（覆盖非工程与工程两类人物）：
- [examples/product-strategist/](examples/product-strategist/)：非工程人物范本（产品战略顾问）
- [examples/senior-architect/](examples/senior-architect/)：工程专家范本（资深系统架构师）

```bash
python3 -m mindskill compile --workspace examples/product-strategist --out-dir /tmp/mindskill-demo
python3 -m mindskill studio --workspace examples/senior-architect
```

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
python3 -m mindskill filter-texts --input "/path/to/articles" --author "目标人物名字"

# 2) 访谈逐字稿 / 播客转写 / 对话记录 / SRT·VTT 字幕（自动隔离他人发言为 context_only）
python3 -m mindskill filter-transcript --input "/path/to/interviews" --speaker "目标人物"
# 单人演讲/播客的无说话人标签 .srt/.vtt 字幕：
python3 -m mindskill filter-transcript --input "/path/to/talk.srt" --speaker "目标人物" --default-speaker "目标人物"

# 3) 本地 Obsidian 笔记库（自动剔除剪藏、链接堆砌、过短碎片、他人 author 与含密钥文件）
python3 -m mindskill filter-obsidian --vault "/path/to/Obsidian" --author "目标人物名字"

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
python3 -m mindskill rank --staging-dir workspace/staging --top 15
python3 -m mindskill prepare-distill --workspace workspace

# 若目标人物现成文字较少，可直接生成 12 题深度访谈提纲：
python3 -m mindskill prepare-distill --workspace workspace --interview
```

将 `workspace/staging/distill_prompt.md` 发给手头的任意大模型或 Agent，把审校后的结果写入 `workspace/profile/`、`workspace/domains/`、`workspace/cases/` 与 `workspace/evals/cases.jsonl`。（可选在 `workspace/profile/compact.md` 编写手工精修短提示词。）

#### 步骤 4：自检、编译、回归评测与纠偏演进

```bash
# 1) 编译前一键自检缺失文件、残留占位符、密钥与 evals/cases.jsonl 格式
python3 -m mindskill validate --workspace workspace --strict

# 2) 编译多端产物（支持 --lang zh|en，默认自动检测或读取 persona.yaml）
python3 -m mindskill compile --workspace workspace

# 3) 内置回归评测（支持任意 OpenAI 兼容接口或本地 Ollama，支持原生基座 A/B 对比与回归 Diff）
python3 -m mindskill eval --workspace workspace --dry-run
python3 -m mindskill eval --workspace workspace \
  --model gpt-4.1 \
  --compare-baseline \
  --prev-report workspace/evals/last_report.json \
  --fail-on-regression

# 4) 实战中发现回答“不像这个人”，一条命令记录并升级为回归测试题
python3 -m mindskill correct add --workspace workspace \
  --domain decision-making \
  --prompt "竞品有 12 个功能，我们要不要先花半年全补齐？" \
  --got "建议尽快补齐功能矩阵，打造全链路生态。" \
  --expected "反对补齐功能表，先锁 1 个高频痛点验证付费意愿。" \
  --principle "先验证付费痛点再扩功能边界" \
  --must-avoid "全链路生态" \
  --promote

# 5) 打开本地可视化预览台查看全部资产、漏斗与评测报告
python3 -m mindskill studio --workspace workspace
```

---

## 如何导入不同 AI 平台与运行载体

| 目标载体 | 推荐使用的编译产物（位于 `dist/exports/`） | 说明 |
|---|---|---|
| **Claude Code / Cursor / Codex / Antigravity** | 解压 `<skill_name>.zip` 到本地 skills 目录 | 符合 Agent Skills 渐进披露结构（`SKILL.md` + `references/*.md`），避免长提示词稀释 |
| **ChatGPT Custom GPT / Claude Project / Gemini Gem** | Instructions 贴 `system_prompt.md`（字数受限时贴 `persona_compact.md`）+ Knowledge 上传 `full_knowledge.md` | 无需部署代码，开箱即用 |
| **飞书豆包工作伙伴 / Coze / Dify** | 提示词框贴 `persona_compact.md` 或 `system_prompt.md` + 技能上传 `<skill_name>.zip` + 知识库挂载 `full_knowledge.md` | 适合个人或团队群内 `@` 协同使用 |
| **自建机器人 / 私有 API / Promptfoo** | 读取 `dist/bundle.json` 或 `dist/prompt_<domain>.md` | 结构化 JSON，便于程序化路由与外部评测集成 |

---

## 仓库结构

```text
mindskill/                  # 零依赖 Python 标准库包与 CLI
skills/mindskill/           # 仓库自带 Agent Skill，让 AI Agent 一句话驱动蒸馏全流程
templates/                  # `mindskill init` 使用的通用脚手架与领域预设（presets/engineering）
examples/
  product-strategist/       # 匿名非工程范本（产品战略顾问）
  senior-architect/         # 匿名工程专家范本（资深系统架构师）
docs/
  architecture.md           # 架构设计、归属纯净性、信任边界与筛选漏斗说明
  assets/                   # Studio UI 真实截图与 1280x640 Social Preview 封面图
tests/                      # 单元测试（python3 -m unittest discover -s tests -v）
workspace/                  # [.gitignored] 私有个人/目标人物语料、staging 与 dist 产物
```

---

## Roadmap

- [x] Stage-1 确定性归属筛选器（`texts`、`transcript`/`SRT`/`VTT`、`obsidian`、`git`、`git-docs`、`lark`）
- [x] 零硬编码中英双语多端编译器（`Agent Skill ZIP`、多端提示词、`bundle.json`）
- [x] 内置 `validate` 自检、`eval`（确定性 + 在线 A/B 与回归 Diff）、`correct` 纠偏闭环与本地 `studio` UI
- [ ] 一键流水线命令 `mindskill run --config sources.local.yaml`
- [ ] 发布至 PyPI（支持 `pip install mindskill` / `uvx mindskill` 一行运行）
- [ ] 更多数据源适配器（Notion 导出、X/Twitter 存档、微信导出、Substack/RSS）
- [ ] 严格基于公开资料的高辨识度公开思想家蒸馏范本（附完整归属过滤报告）

---

## 验证与开发

```bash
python3 -m unittest discover -s tests -v
python3 -m mindskill validate --workspace examples/product-strategist --strict
python3 -m mindskill validate --workspace examples/senior-architect --strict
python3 -m mindskill eval --workspace examples/senior-architect --dry-run
```

## 开源与伦理边界声明

- 本仓库仅包含通用蒸馏框架、空白模板与完全匿名化范本；任何人的原始笔记、代码提交、聊天导出与私密资料均**不应**提交进公开仓库。
- **授权与透明性**：蒸馏他人的非公开语料（私人聊天、内部文档等）前请确保已获本人明确同意；基于公开资料蒸馏某个人时，请在 `profile/boundaries.md` 明确注明“仅用于视角参考与思维模拟，不代表本人官方立场”，不得用于冒充真人。
- License: [MIT](LICENSE)
