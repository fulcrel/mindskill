# MindSkill

<p align="center">
  <strong>Distill anyone's real writings, interviews, notes, or chat logs into an auditable, evaluable, portable AI persona and Agent Skill.</strong>
</p>

<p align="center">
  <strong>English</strong> | <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="https://github.com/heyudev/mindskill/actions/workflows/ci.yml"><img src="https://github.com/heyudev/mindskill/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero Dependencies">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
</p>

Whether you are distilling **yourself** (a personal second brain / work twin) or **someone else** (a mentor, domain expert, writer, founder, or public thinker), `MindSkill` solves the same two root failures of persona prompting:

1. **Corpus pollution & attribution drift**: strictly extracts high-signal words actually authored or spoken by the target person (articles, essays, books, interview/podcast transcripts, `.srt`/`.vtt` subtitles, Obsidian vaults, Git repos, Feishu/Lark docs & chats). Clippings, filler acknowledgements, duplicates, and secrets are stripped automatically; other speakers are strictly isolated as `context_only`.
2. **Black-box drift & platform lock-in**: no fine-tuning and no vendor lock-in. Plain Markdown files are the single source of truth, compiled with zero hardcoded persona rules into progressive-disclosure **Agent Skill `.zip`**, **System Prompts** (full & compact), **Knowledge Manuals**, and **`bundle.json`**, backed by offline regression evals and a correction loop.

---

## Before vs. After (What Distillation Actually Changes)

> **Question**: *"We interviewed 15 target users about our prototype and everyone said it looks great and they'd try it. Should we start building?"*

| Generic LLM Reply | MindSkill Persona (`examples/product-strategist`) |
|---|---|
| *"That's very encouraging feedback! User validation is a great first step. You can proceed to MVP development while continuing to gather iterative feedback and refine your product roadmap."* | *"Polite praise in interviews is not demand evidence. What makeshift workaround (spreadsheets, chat groups, outsourcing) are they using today, and how much pain does it actually cost them? Before writing code, test one real commitment—workflow swap, pilot fee, or pre-order—for a single high-frequency pain point."* |

---

## Why MindSkill vs. Other Approaches

| Approach | Attribution Purity | Auditability & Edits | Cross-Platform Portability | Regression Testing |
|---|---|---|---|---|
| **Hand-written Prompt** | Depends on memory | High, but shallow & drifts | Medium | Rarely tested |
| **Full-Dump RAG** | Low (mixes clippings & others' messages) | Low (black-box retrieval) | Low (tied to vector store) | Hard to diagnose |
| **Fine-Tuning (LoRA/SFT)** | Expensive to clean | Opaque weights | Locked to one base model | High cost per iteration |
| **MindSkill** | **Deterministic Stage-1 verification + `context_only` isolation** | **100% plain Markdown + Git** | **One compile -> Agent Skill ZIP, GPT/Claude/Gemini, Bots, JSON** | **Built-in `validate` + Promptfoo regression evals** |

---

## Pipeline Overview

```mermaid
flowchart LR
    subgraph Local["Offline Distillation (Local & Git-Ignored)"]
        S["Sources<br/>Texts · Transcripts · SRT/VTT<br/>Obsidian · Git · Feishu/Lark"] --> F["Stage 1: Verify & Filter<br/>Attribution · Noise · Secrets"]
        F --> R["Stage 2: Signal Ranking<br/>mindskill rank"]
        R --> P["Stage 3: LLM Prompt Pack / Interview<br/>mindskill prepare-distill"]
        P --> M["Curated Markdown Assets<br/>profile/ · domains/ · cases/ · evals/"]
        M --> V["mindskill validate<br/>Schema · Placeholders · Secrets"]
        V --> C["mindskill compile<br/>Zero Hardcoded Persona Rules"]
    end

    C --> E1["Agent Skill ZIP<br/>Claude Code · Cursor · Codex · Antigravity"]
    C --> E2["System & Compact Prompts<br/>ChatGPT · Claude · Gemini · Work Partner"]
    C --> E3["bundle.json & Domain Prompts<br/>Custom Bots · APIs · Promptfoo"]
```

- **Zero third-party Python dependencies**: runs on Python 3.10+ standard library only; brings your own LLM/Agent.
- **Zero hardcoded personas & bilingual engine**: supports both English (`en`) and Chinese (`zh`, auto-detected or pinned via `language` in `persona.yaml` / `--lang`).
- **Privacy by default**: `workspace/`, `raw/`, `staging/`, `dist/`, and `*.local.yaml` are `.gitignore`d, with secret scanning across filtering, prompt packaging, validation, and compilation.

---

## Quick Start (3 Minutes)

### 1. Clone or Install

```bash
git clone https://github.com/heyudev/mindskill.git
cd mindskill

# Optional editable CLI install (or invoke via `python3 -m mindskill`)
pip install -e . --no-build-isolation
```

Or install directly from GitHub:

```bash
pip install "git+https://github.com/heyudev/mindskill.git"
```

### 2. Try Compiling a Built-In Showcase

Two fully anonymized showcases are included out of the box:
- [examples/product-strategist/](examples/product-strategist/) — Non-engineering persona (Product Strategist)
- [examples/senior-architect/](examples/senior-architect/) — Engineering persona (Senior Systems Architect)

```bash
python3 -m mindskill compile \
  --workspace examples/product-strategist \
  --out-dir /tmp/mindskill-demo
```

Outputs are written to `/tmp/mindskill-demo/exports/`: `product-strategist-advisor.zip`, `system_prompt.md`, `persona_compact.md`, `SKILL.md`, and `full_knowledge.md`.

### 3. Zero-Code Shortcut: Let Your AI Agent Drive MindSkill

MindSkill ships with its own Agent Skill at [skills/mindskill/SKILL.md](skills/mindskill/SKILL.md). Copy `skills/mindskill/` into your Claude Code / Cursor / Codex / Antigravity skills folder and ask:

> *"Use the `mindskill` skill to distill `<Person Name>` from `<path to essays / transcripts / notes>` into `./workspace`, validate it, and compile the final exports."*

### 4. Manual Step-by-Step Pipeline

#### Step 1: Initialize a Private Workspace
```bash
# General persona template (domain-agnostic, default)
python3 -m mindskill init \
  --workspace workspace \
  --name "Target Person" \
  --skill-name "target-mindskill" \
  --role-summary "Core expertise, worldview, and primary use cases" \
  --lang en

# Optional engineering preset (architecture & technical writing domain templates)
python3 -m mindskill init --workspace workspace --preset engineering
```

#### Step 2: Filter Verified Source Material (Pick Any Combination)

Every filter supports `--preset general|engineering` and `--keywords-file <path>` for custom domain vocabulary:

```bash
# 1) Articles, essays, blog archives, book notes (.md / .txt)
python3 -m mindskill filter-texts --input "/path/to/articles" --author "Target Person"

# 2) Interviews, podcasts, chat logs, or SRT/VTT subtitles (isolates other speakers into context_only)
python3 -m mindskill filter-transcript --input "/path/to/interviews" --speaker "Target Person"
# For solo talk/lecture .srt/.vtt subtitles without speaker tags:
python3 -m mindskill filter-transcript --input "/path/to/talk.srt" --speaker "Target Person" --default-speaker "Target Person"

# 3) Obsidian Vault
python3 -m mindskill filter-obsidian --vault "/path/to/Obsidian" --author "Target Person"

# 4) Git commits & primary-authored Markdown docs
python3 -m mindskill filter-git --repo "/path/to/repos" --author "target@example.com" --since "2024-01-01"
python3 -m mindskill filter-git-docs --repo "/path/to/repos" --author "target@example.com"

# 5) Feishu / Lark docs & IM (optional: live pull via lark-cli or offline JSONL filter)
python3 -m mindskill pull-lark --target-id "ou_target_open_id" --space-id "<wiki_space_id>"
python3 -m mindskill filter-lark \
  --mode im \
  --input workspace/raw/lark_im.jsonl \
  --target-id "ou_target_open_id" \
  --out workspace/staging/lark_im_candidates.jsonl \
  --report workspace/staging/lark_im_report.json
```

#### Step 3: Rank & Package into an LLM Distillation Pack (or Interview Guide)
```bash
python3 -m mindskill rank --staging-dir workspace/staging --top 15
python3 -m mindskill prepare-distill --workspace workspace --lang en

# Sparse written corpus? Generate a 12-question structured deep interview guide instead:
python3 -m mindskill prepare-distill --workspace workspace --interview --lang en
```

Feed `workspace/staging/distill_prompt.md` to any LLM or AI Agent, review the evidence-cited drafts, and save them into `workspace/profile/`, `workspace/domains/`, `workspace/cases/`, and `workspace/evals/cases.jsonl`. (Optional: add `workspace/profile/compact.md` to hand-craft the compact prompt instead of auto-extracting it.)

#### Step 4: Validate & Compile
```bash
python3 -m mindskill validate --workspace workspace --strict
python3 -m mindskill compile --workspace workspace
```

---

## Importing Compiled Outputs Across Platforms

| Target Platform | Recommended Artifacts (`dist/exports/`) | Notes |
|---|---|---|
| **Claude Code / Cursor / Codex / Antigravity** | Unzip `<skill_name>.zip` into your local skills directory | Progressive-disclosure Agent Skill (`SKILL.md` + `references/*.md`) |
| **ChatGPT Custom GPT / Claude Project / Gemini Gem** | Paste `system_prompt.md` (or `persona_compact.md` for short boxes) + upload `full_knowledge.md` | Zero code, works immediately |
| **Feishu Work Partner / Coze / Dify** | Paste `persona_compact.md` or `system_prompt.md` + upload `<skill_name>.zip` + attach `full_knowledge.md` | Ideal for private chat or team group `@` mentions |
| **Custom Bots / APIs / Eval Pipelines** | Read `dist/bundle.json` or `dist/prompt_<domain>.md` | Structured JSON for programmatic routing |

---

## Offline Regression Evals & Correction Loop

- Maintain 10–30 realistic hard questions in `workspace/evals/cases.jsonl` (`id`, `domain`, `prompt`, `must_hit`, `must_avoid`, `reference_stance`).
- Run offline regression suites with [Promptfoo](https://github.com/promptfoo/promptfoo):
  ```bash
  npx promptfoo eval -c workspace/evals/promptfooconfig.example.yaml
  npx promptfoo view
  ```
- Whenever the persona drifts in real usage, log the miss in `workspace/corrections/log.jsonl`, merge the underlying rule back into `profile/` or `domains/`, and promote the case into `evals/cases.jsonl`.

---

## Repository Layout

```text
mindskill/                  # Zero-dependency Python standard-library package & CLI
skills/mindskill/           # Built-in Agent Skill so AI Agents can drive MindSkill end-to-end
templates/                  # Default domain-agnostic templates + presets/engineering
examples/
  product-strategist/       # Anonymized non-engineering showcase
  senior-architect/         # Anonymized engineering showcase
docs/architecture.md        # Architecture, attribution purity, trust boundaries & funnel design
tests/                      # Unit tests (`python3 -m unittest discover -s tests -v`)
workspace/                  # [.gitignored] Private subject corpus, staging & compiled dist
```

---

## Development & Verification

```bash
python3 -m unittest discover -s tests -v
python3 -m mindskill validate --workspace examples/product-strategist --strict
python3 -m mindskill validate --workspace examples/senior-architect --strict
```

## Open-Source & Ethics Notice

- This repository contains only the generic distillation engine, blank templates, and anonymized examples. Never commit personal notes, private chats, or credentials to a public repository.
- **Consent & Transparency**: Obtain explicit consent before distilling another person's non-public material. When distilling a public figure from public sources, state clearly in `profile/boundaries.md` that the persona is a perspective simulation and does not represent the real person's official stance.
- License: [MIT](LICENSE)
