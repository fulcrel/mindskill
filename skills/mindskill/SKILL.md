---
name: mindskill
description: Distill any person (yourself or someone else) from verified writings, interviews, podcasts, subtitles, Obsidian vaults, Git repos, or Feishu/Lark records into a portable, auditable, evaluable AI persona and Agent Skill.
---

# MindSkill Distillation Workflow Skill

Use this skill when the user wants to distill themselves or another person into a portable persona / Agent Skill using `mindskill`.

## Hard Rules (Never Violate)

1. **Attribution Purity**: Never mix another person's words, web clippings, or interviewer questions into the target person's beliefs or style. In transcripts and chat logs, other speakers belong strictly in `context_only`.
2. **Privacy & Secret Hygiene**: Never commit private workspaces (`workspace/`, `raw/`, `staging/`, `dist/`). Always keep secret scanning enabled and strip sensitive names/credentials from `cases/*.md`.
3. **Evidence-Backed Extraction**: Every belief, heuristic, style rule, and case written to `profile/`, `domains/`, and `cases/` must trace back to verified candidates in `staging/shortlist_top.json` or an explicit user interview. Never invent quotes or fill gaps with generic AI platitudes.
4. **Boundaries Live in `profile/boundaries.md`**: Document authority limits (e.g., no final approvals or binding commitments) and, when distilling another person from public/authorized material, include a clear simulation disclaimer.

## End-to-End Execution Steps

### Step 1: Initialize a Private Workspace
```bash
python3 -m mindskill init \
  --workspace workspace \
  --name "<Target Person>" \
  --skill-name "<target-slug>" \
  --role-summary "<One-line focus & perspective>" \
  --preset general   # or --preset engineering
```

### Step 2: Run Stage-1 Attribution & Quality Filters
Choose one or more matching the user's source files:
- **Articles / Essays / Notes (`.md`, `.txt`)**:
  ```bash
  python3 -m mindskill filter-texts --input "<path>" --author "<Target Name>"
  ```
- **Interviews / Podcasts / Subtitles (`.txt`, `.md`, `.jsonl`, `.srt`, `.vtt`)**:
  ```bash
  python3 -m mindskill filter-transcript --input "<path>" --speaker "<Target Speaker>"
  # For solo talk/lecture SRT/VTT subtitles without speaker tags:
  python3 -m mindskill filter-transcript --input "<path>" --speaker "<Target Name>" --default-speaker "<Target Name>"
  ```
- **Obsidian Vault**:
  ```bash
  python3 -m mindskill filter-obsidian --vault "<vault_path>" --author "<Target Name>"
  ```
- **Git Commits & Primary-Authored Docs**:
  ```bash
  python3 -m mindskill filter-git --repo "<repo_path>" --author "<email_or_name>"
  python3 -m mindskill filter-git-docs --repo "<repo_path>" --author "<email_or_name>"
  ```
- **Feishu / Lark Exports or Live Pull**:
  ```bash
  python3 -m mindskill filter-lark --mode im --input "<jsonl>" --target-id "<ou_id>" --out workspace/staging/lark_im_candidates.jsonl --report workspace/staging/lark_im_report.json
  ```

### Step 3: Rank Candidates & Prepare Distillation Pack
```bash
python3 -m mindskill rank --staging-dir workspace/staging --top 15
python3 -m mindskill prepare-distill --workspace workspace
```
If the user has little or no written corpus, generate the 12-question deep interview guide instead:
```bash
python3 -m mindskill prepare-distill --workspace workspace --interview
```

### Step 4: Curate Persona Assets
Read `workspace/staging/distill_prompt.md` and populate:
- `workspace/profile/worldview.md` (core beliefs + non-negotiable redlines)
- `workspace/profile/heuristics.md` (analysis order + conflict priority table + knee-jerk questions)
- `workspace/profile/style.md` (structure/voice + banned clichés + Bad vs. Good few-shot pairs)
- `workspace/profile/boundaries.md` (authority limits, privacy rules, and attribution disclaimer)
- `workspace/domains/<domain>.md` (1–3 task-specific guides)
- `workspace/cases/001-*.md` (3–6 desensitized decision cases)
- `workspace/evals/cases.jsonl` (10–20 regression questions)

### Step 5: Validate, Compile, Eval & Preview
```bash
python3 -m mindskill validate --workspace workspace --strict
python3 -m mindskill compile --workspace workspace
python3 -m mindskill eval --workspace workspace --dry-run
python3 -m mindskill studio --workspace workspace
```
When real-world drift occurs, log and promote it into regression evals:
```bash
python3 -m mindskill correct add --workspace workspace --domain "<domain>" \
  --prompt "<trigger>" --got "<wrong excerpt>" --expected "<real stance>" --principle "<rule>" --promote
```
Deliver the generated artifacts under `workspace/dist/exports/` (`<skill_name>.zip`, `system_prompt.md`, `persona_compact.md`, `full_knowledge.md`) and `workspace/dist/bundle.json`.
