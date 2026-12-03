# Drift Correction Log (`corrections/`)

Whenever the persona drifts in real usage, log it with `mindskill correct add ... --promote` to record into `corrections/log.jsonl` and upgrade into `evals/cases.jsonl`.

```json
{
  "id": "corr-001",
  "domain": "decision-making",
  "trigger_prompt": "Summary of the user question",
  "bot_output_excerpt": "Where the persona drifted",
  "expected_response": "How the subject would actually respond",
  "root_principle": "Transferable underlying rule",
  "status": "pending"
}
```
