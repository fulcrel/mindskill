# MindSkill 架构设计说明

## 1. 核心模型、非目标与硬约束

### 核心模型
**给定一个人的真实语料，蒸馏出这个人可审计、可回归评测、跨平台复用的思维与表达分身。**

无论被蒸馏对象是运行者本人、团队导师、行业专家还是公开人物，引擎只处理统一抽象：**目标人物（Subject）**。权限边界与角色声明（例如“不代本人做审批”或“基于公开资料模拟、不代表本人立场”）由每个人物自己的 `profile/boundaries.md` 定义，而不是在引擎代码里硬编码模式分支。

### 非目标
- 不在未验证结构化上下文蒸馏上限前引入模型微调（LoRA / SFT / DPO）。
- 不把全量原始笔记、聊天记录或逐字稿直接做成黑盒 RAG 挂给对外共享机器人。
- 不在编译器中硬编码任何特定人物的价值观、行业术语或平台私有限制。

### 硬约束
1. **归属纯净性**：每个数据源必须按明确作者/说话人/ID 校验过滤；访谈与对话中的他人发言仅作为只读语境（`context_only`），绝不归属为目标人物观点或风格样本。
2. **隐私与信任边界**：原始输入源（`raw/`）与初筛中间产物（`staging/`）仅驻留本地私有工作区（默认 `.gitignore`）；筛选期、提炼打包期、编译期三处均内置密钥扫描，命中即剔除或阻断输出。
3. **版本化与可回归**：所有蒸馏资产以纯文本 Markdown 维护，更新前通过 `evals/cases.jsonl` 回归验证。

---

## 2. 离线蒸馏面与在线运行面隔离

```text
[离线蒸馏面 · 本地受控]
  文章/笔记 / 访谈逐字稿 / Obsidian / Git / Feishu(Lark)
        │
        ▼ Stage 1：确定性初筛（归属校验 + 去重 + 噪音过滤 + 密钥扫描）
  workspace/staging/*_candidates.jsonl + *_report.json
        │
        ▼ Stage 2：信号密度排序（mindskill rank，可配置通用/工程/自定义词表）
  workspace/staging/shortlist_top.json
        │
        ▼ Stage 3：提炼任务包 / 访谈提纲（mindskill prepare-distill）+ 人工审校
  workspace/{persona.yaml, profile/, domains/, cases/, evals/}
        │
        ▼ 编译期密钥守卫 + 零硬编码组装（mindskill compile）
  workspace/dist/{bundle.json, prompt_*.md, exports/*}

================ 信任边界（仅允许脱敏后的抽象资产跨越）================

[在线运行面 · 任意 AI 载体]
  Agent Skills 运行时 / ChatGPT·Claude·Gemini / 飞书豆包工作伙伴 / 自建 Bot
        │
        └─ 实战偏差 -> workspace/corrections/log.jsonl -> 定期归并升级
```

---

## 3. 多源归属校验与质量筛选漏斗

| 数据源 | 归属判定机制 | 自动剔除项 |
|---|---|---|
| **通用文章/笔记 (`filter-texts`)** | 目标目录 + frontmatter `author` 校验（混合目录可开 `--require-author`） | 外部 `clipped_from` / 无匹配作者的 `source` 剪藏、非目标 `author`、高链接占比清单、过短碎片、重复文件、含密钥文件 |
| **访谈/播客/对话 (`filter-transcript`)** | 支持 `说话人: 内容` / `[时间戳] 说话人: 内容` / JSONL，按 `--speaker` 严格抽取，前 N 轮保留为 `context_only` | 无信号寒暄/应答、纯 URL、低信号短句、重复发言、含密钥内容 |
| **Obsidian (`filter-obsidian`)** | 目录白名单/黑名单 + frontmatter `author` 校验 | 外部剪藏、非目标 `author`、高链接占比、过短碎片、重复、含密钥、`OSError` 容错记录 |
| **Git Commits (`filter-git`)** | `git log --no-merges --author=<pattern>` | Merge/格式/依赖升级/Revert 前缀、过短提交、重复提交、含密钥提交 |
| **Git Docs (`filter-git-docs`)** | `git log --no-renames --format=%an\|%ae -- <file>` 主笔提交占比 ≥ 60%（或创建者且占比 ≥ 50%） | 他人主笔文档、构建/依赖目录、过短文件、含密钥文件 |
| **Feishu / Lark (`filter-lark` / `pull-lark`)** | 严格 `owner_id == target_open_id` / `sender_id == target_open_id`，他人消息仅留 `context_only` | 他人文档、无信号应答、纯 URL 转发、低信号短句、含密钥内容 |

---

## 4. 蒸馏资产 4 层解耦结构

1. **`profile/worldview.md`**：这个人长期稳定的价值观、第一性原理与不可妥协底线。
2. **`profile/heuristics.md`**：遇事拆解顺序、冲突优先级矩阵与条件反射追问清单。
3. **`profile/style.md`**：表达节奏、禁用套话（反 AI 腔）与脱敏正反对照样本（Bad vs Good Few-Shot）。
4. **`profile/boundaries.md`**：权限边界、隐私隔离与身份透明性声明（所有场景强制注入）。
5. **`profile/compact.md`（可选）**：如需手工精修短提示词框版本，可放于此处覆盖编译器的自动摘要。
6. **`domains/*.md`**：按具体任务场景拆分（如决策评审、写作表达、产品战略、架构评审等），避免跨场景串味。
7. **`cases/*.md`**：剥离敏感信息后的可迁移代表性判断案例。

---

## 5. 零硬编码多端编译策略（渐进披露）

`mindskill compile` 从同一份 Markdown 源文件生成三类目标产物，且绝不注入任何与目标人物无关的硬编码规则：

- **标准 Agent Skill `.zip`**：根目录仅放动态路由 `SKILL.md`（从 `persona.yaml` + `profile/` 提取核心摘要），将全部画像、场景规范与案例放入 `references/*.md`，兼容渐进披露加载，防止长提示词互相稀释。
- **跨平台直用包（`exports/`）**：同时提供精简版 `persona_compact.md`（优先使用 `profile/compact.md`，否则从 `profile/` 动态提炼）、完整版 `system_prompt.md`、单文件 `SKILL.md` 与合并知识手册 `full_knowledge.md`。
- **通用 `bundle.json`**：供自建 IM 机器人、私有 API 或 Promptfoo 自定义 Provider 读取。
