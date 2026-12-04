<h1 align="center">MindSkill</h1>

<p align="center">
  <strong>The auditable, testable persona compiler for AI agents — distill anyone's verified writings, transcripts &amp; chats into portable Agent Skills.</strong>
</p>

<p align="center">
  <a href="https://github.com/fulcrel/mindskill/actions/workflows/ci.yml"><img src="https://github.com/fulcrel/mindskill/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/fulcrel/mindskill/releases"><img src="https://img.shields.io/github/v/release/fulcrel/mindskill" alt="Release" /></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-blue" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/dependencies-zero-brightgreen" alt="Zero Dependencies" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License" /></a>
</p>

<p align="center">
  <strong>English</strong> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="https://fulcrel.github.io/mindskill/">Live Interactive Studio Demo</a>
</p>

<p align="center">
  <img src="docs/assets/studio-overview.png" alt="MindSkill Studio — Stage-1 Attribution & Purity Funnel, Strict Validation, and Compiled Exports" width="100%" />
</p>

> Distill **yourself** (a personal work twin) or **someone else** (a mentor, writer, founder, or domain expert) from verified Markdown, transcripts, `.srt`/`.vtt` subtitles, Obsidian vaults, Git repos, or Feishu/Lark logs — and **build, validate, and regression-test the persona like code**.

---

## 30-Second Quick Start

```bash
git clone https://github.com/fulcrel/mindskill.git && cd mindskill

# 1. Run real Stage-1 attribution filtering on the built-in English sample corpus
python3 -m mindskill filter-texts --input examples/product-strategist-en/sample_corpus/essays --author "Elena Vance" --out /tmp/ms_texts.jsonl --report /tmp/ms_texts_report.json

# 2. Validate, compile, and launch the zero-dependency local Studio
python3 -m mindskill validate --workspace examples/product-strategist-en --strict
python3 -m mindskill compile --workspace examples/product-strategist-en --out-dir /tmp/mindskill-demo
python3 -m mindskill studio --workspace examples/product-strategist-en
```

Or install directly as a CLI (`pip install "git+https://github.com/fulcrel/mindskill.git"`), or drop [skills/mindskill/](skills/mindskill/SKILL.md) into **Claude Code / Cursor / Codex / Antigravity** and let your AI agent run the entire pipeline from a single prompt.

---

## Why MindSkill?

Most persona projects either rely on **heavy fine-tuning** (opaque weights locked to one base model) or **prompt-only skills** (dumping raw folders into an LLM and hoping it separates clippings, other speakers, and doesn't drift when you edit a line).

| Approach | Attribution Purity | Auditability & Edits | Cross-Platform Portability | Regression Testing |
|---|---|---|---|---|
| **Prompt-Only Skills** | Relies on LLM attentiveness | Markdown, noisy inputs | Usually tied to one agent | Rarely tested; drifts on edits |
| **Full-Dump RAG** | Low (mixes clippings & others' words) | Black-box retrieval | Tied to vector store | Hard to diagnose |
| **Fine-Tuning (LoRA/SFT)** | Expensive to clean | Opaque weights | Locked to one base model | Re-train per update |
| **MindSkill** | **Deterministic Stage-1 filter + `context_only` isolation** | **Plain Markdown + Git + Studio** | **One compile → Skill ZIP, GPT/Claude/Gemini, Bots, JSON** | **Built-in `validate` + `eval` (A/B & diff) + `correct` loop** |

### Three Design Principles
1. **Context Engineering > Fine-Tuning** — Base models improve for free every quarter; plain Markdown + Git persona source compounds across every future model.
2. **Deterministic Attribution Purity First** — Personal folders and group chats are 80% clippings, filler, and other people's words. Code filters authorship, removes secrets, and isolates other speakers as `context_only` *before* any LLM sees the text.
3. **Persona-as-Code** — Every change to `profile/` or `domains/` is verified with `validate`, deterministic + LLM A/B `eval`, and a `correct` drift-to-regression loop.

---

## Before vs. After (What Distillation Changes)

> **Question**: *"We showed our prototype to 15 target users and everyone said it looks awesome and they'd try it. Ready to build?"*

| Generic LLM Reply | MindSkill Persona (`examples/product-strategist-en`) |
|---|---|
| *"That's very promising and a great first step! You can proceed to MVP development while iterating on user feedback."* | *"Polite praise in interviews is not demand evidence. What workaround are they using today, and will they commit behaviorally—a workflow swap or paid pilot fee—before you write code?"* |

---

## Built-in Regression Evals & Drift Loop

MindSkill treats persona drift like a software bug: check banned clichés (`must_avoid`), concept coverage (`must_hit`), secret hygiene, and optional live A/B baseline diffs against any OpenAI-compatible API or local Ollama.

<p align="center">
  <img src="docs/assets/studio-evals.png" alt="MindSkill Studio — Regression Evals & Corrections Panel" width="100%" />
</p>
<p align="center"><sub>Screenshot generated from the reproducible offline fixture demo in <a href="https://fulcrel.github.io/mindskill/#evals">Live Studio Demo (#evals)</a>.</sub></p>

```bash
# Dry-run eval coverage check (zero API calls, CI-friendly)
python3 -m mindskill eval --workspace workspace --dry-run

# Live A/B eval against any OpenAI-compatible endpoint or local Ollama
python3 -m mindskill eval --workspace workspace \
  --model gpt-4.1 --compare-baseline \
  --prev-report workspace/evals/last_report.json --fail-on-regression

# Log real-world drift and promote directly into evals/cases.jsonl
python3 -m mindskill correct add --workspace workspace --domain product-strategy \
  --prompt "Should we match all 12 competitor features first?" \
  --got "Yes, feature parity helps build an ecosystem." \
  --expected "Cut scope to one painful workaround and validate paid demand first." \
  --principle "Validate willingness to pay before matching feature checklists" \
  --must-avoid "ecosystem" --promote
```

---

## Pipeline & Full CLI Reference

```mermaid
flowchart LR
    subgraph Local["Offline Distillation (Local & Git-Ignored)"]
        S["Sources<br/>Texts · Transcripts · SRT/VTT<br/>Obsidian · Git · Feishu/Lark"] --> F["Stage 1: Verify & Filter<br/>Attribution · Noise · Secrets"]
        F --> R["Stage 2: Signal Ranking<br/>mindskill rank"]
        R --> P["Stage 3: LLM Prompt Pack / Interview<br/>mindskill prepare-distill"]
        P --> M["Curated Markdown Source<br/>profile/ · domains/ · cases/ · evals/"]
        M --> V["mindskill validate & eval<br/>Schema · Secrets · A/B Regression"]
        V --> C["mindskill compile & studio<br/>Zero Hardcode · Local Web UI"]
    end

    C --> E1["Agent Skill ZIP<br/>Claude Code · Cursor · Codex · Antigravity"]
    C --> E2["System & Compact Prompts<br/>ChatGPT · Claude · Gemini · Work Partner"]
    C --> E3["bundle.json & Domain Prompts<br/>Custom Bots · APIs · Promptfoo"]
```

<details>
<summary><strong>Full Step-by-Step CLI Reference (All 5 Source Types, Ranking, Prompt Pack &amp; Platform Imports)</strong></summary>

### 1. Initialize a Private Workspace
```bash
# English general template (default presets: general | engineering)
python3 -m mindskill init --workspace workspace --name "Target Person" --lang en

# Engineering preset (architecture & technical writing domains)
python3 -m mindskill init --workspace workspace --preset engineering --lang en
```

### 2. Filter Verified Source Material
All filters support `--preset general|engineering` and `--keywords-file <path>`:
```bash
# Articles, essays, blog archives, book notes (.md / .txt)
python3 -m mindskill filter-texts --input "/path/to/articles" --author "Target Person"

# Interviews, podcasts, chat logs, or .srt / .vtt subtitles (isolates other speakers as context_only)
python3 -m mindskill filter-transcript --input "/path/to/interviews" --speaker "Target Person"
python3 -m mindskill filter-transcript --input "/path/to/talk.srt" --speaker "Target Person" --default-speaker "Target Person"

# Obsidian vault
python3 -m mindskill filter-obsidian --vault "/path/to/Obsidian" --author "Target Person"

# Git commits & primary-authored Markdown docs
python3 -m mindskill filter-git --repo "/path/to/repos" --author "target@example.com" --since "2024-01-01"
python3 -m mindskill filter-git-docs --repo "/path/to/repos" --author "target@example.com"

# Feishu / Lark docs & IM (via lark-cli or offline JSONL)
python3 -m mindskill pull-lark --target-id "ou_target_open_id" --space-id "<wiki_space_id>"
python3 -m mindskill filter-lark --mode im --input workspace/raw/lark_im.jsonl --target-id "ou_target_open_id" \
  --out workspace/staging/lark_im_candidates.jsonl --report workspace/staging/lark_im_report.json
```

### 3. Rank & Package into an LLM Prompt Pack (or 12-Question Interview Guide)
```bash
python3 -m mindskill rank --staging-dir workspace/staging --top 15
python3 -m mindskill prepare-distill --workspace workspace --lang en

# Sparse written corpus? Generate a structured deep interview guide instead:
python3 -m mindskill prepare-distill --workspace workspace --interview --lang en
```

### 4. Importing Compiled Outputs (`dist/exports/`)
| Target Platform | Recommended Artifacts | Notes |
|---|---|---|
| **Claude Code / Cursor / Codex / Antigravity** | Unzip `<skill_name>.zip` into your local skills directory | Progressive-disclosure Agent Skill (`SKILL.md` + `references/*.md`) |
| **ChatGPT Custom GPT / Claude Project / Gemini Gem** | Paste `system_prompt.md` (or `persona_compact.md`) + upload `full_knowledge.md` | Zero code, ready immediately |
| **Feishu Work Partner / Coze / Dify** | Paste `persona_compact.md` + upload `<skill_name>.zip` + attach `full_knowledge.md` | Private chat or team group `@` mentions |
| **Custom Bots / APIs / Promptfoo** | Read `dist/bundle.json` or `dist/prompt_<domain>.md` | Programmatic routing & external eval pipelines |

</details>

---

## Built-In Showcases

- [examples/product-strategist-en/](examples/product-strategist-en/) — **English non-engineering showcase** (with reproducible `sample_corpus/` essays & WebVTT interview)
- [examples/product-strategist/](examples/product-strategist/) — Chinese non-engineering showcase
- [examples/senior-architect/](examples/senior-architect/) — Chinese engineering showcase (6 cases, 15 evals)

---

## Current Limitations & Trade-Offs

- **Bring your own LLM for Stage-3 synthesis**: MindSkill intentionally has zero runtime SDK dependencies; `prepare-distill` outputs an evidence-cited Markdown pack for whatever LLM/Agent you already use.
- **No authenticated web scraping**: MindSkill operates on local files, exports, Git repos, or authorized CLI tools (`lark-cli`). It does not scrape login-walled platforms.
- **Audio/video needs transcripts or subtitles**: Feed `.srt`, `.vtt`, `.txt`, or `.jsonl` outputs from Whisper/YouTube/podcast tools directly into `filter-transcript`.
- **Offline deterministic scoring is a floor, not a ceiling**: Pair deterministic `must_hit`/`must_avoid` checks with `--model` LLM-as-Judge or Promptfoo for nuanced tone grading.

---

## Roadmap

- [x] Deterministic Stage-1 filters (`texts`, `transcript`/`SRT`/`VTT`, `obsidian`, `git`, `git-docs`, `lark`)
- [x] Zero-hardcoding bilingual (`en` / `zh`) templates, compiler, and built-in Agent Skill
- [x] Built-in `validate`, `eval` (deterministic + live A/B & regression diff), `correct` loop, and local Web `studio`
- [ ] PyPI release (`pip install mindskill` / `uvx mindskill`)
- [ ] One-command `mindskill run --config sources.local.yaml` pipeline runner
- [ ] Community connectors (Notion export, X/Twitter archive, WeChat export, Substack/RSS)
- [ ] Public thinker showcases backed by reproducible public-source audit trails

## Contributing & Ethics

- Contributions (especially new data-source connectors and anonymized showcases) are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
- **Consent & Transparency**: Obtain explicit consent before distilling another person's non-public material. When distilling public figures from public sources, state clearly in `profile/boundaries.md` that the persona is a perspective simulation and never impersonate real individuals.

## Related Projects

- [aqueduct](https://github.com/heyudev/aqueduct) — OpenAI-compatible LLM inference gateway backed by vLLM with unified API keys, routing, and quotas
- [keyward](https://github.com/heyudev/keyward) — Local-first zero-knowledge password manager with client-side PBKDF2-SHA256 + AES-256-GCM encryption

## License

[MIT](LICENSE)
