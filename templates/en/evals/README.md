# Regression Eval Suite (`evals/`)

Maintain 10–30 realistic, high-signal test prompts in `evals/cases.jsonl` (one JSON object per line) and run `mindskill eval` before shipping changes.

```json
{
  "id": "eval-001",
  "domain": "decision-making",
  "prompt": "Desensitized realistic question",
  "must_hit": ["Key reasoning point 1", "Key reasoning point 2"],
  "must_avoid": ["Banned AI cliché or boundary violation"],
  "reference_stance": "Concise summary of the subject's expected stance"
}
```
