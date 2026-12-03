# Contributing to MindSkill

Thanks for your interest in contributing to **MindSkill**! We especially welcome:

1. **New Stage-1 Data Source Connectors** (e.g., Notion exports, X/Twitter archives, WeChat exports, Substack/RSS, Slack exports).
2. **Anonymized / Public-Source Showcase Personas** under `examples/` with full `evals/cases.jsonl` suites.
3. **Improvements to Validation, Regression Evals, and Studio UI**.

## Core Engineering Constraints

- **Zero third-party Python dependencies**: keep `mindskill/` strictly on the Python 3.10+ standard library.
- **Strict attribution purity**: every connector must isolate non-target speakers/authors into `context_only` (or drop them) and emit a `*_report.json` with `kept`, `rejected`, and `rejected_samples`.
- **Secret hygiene**: run `detect_secrets()` on every ingested text and compiled output; never commit real personal data, private notes, or real credentials.
- **No hardcoded personas**: compiler outputs must derive purely from `persona.yaml`, `profile/`, `domains/`, and `cases/`.

## Local Development & Verification

```bash
python3 -m unittest discover -s tests -v
python3 -m mindskill validate --workspace examples/product-strategist-en --strict
python3 -m mindskill validate --workspace examples/product-strategist --strict
python3 -m mindskill validate --workspace examples/senior-architect --strict
python3 -m mindskill eval --workspace examples/product-strategist-en --dry-run
```

Open a Pull Request against `main` with unit tests covering both normal paths and rejection/attribution edge cases.
