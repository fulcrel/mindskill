# 纠偏日志（Corrections）

日常使用分身时，每当发现回答“不像这个人”，记录到 `corrections/log.jsonl`，定期归并回 `profile/`、`domains/` 并转化为 `evals/cases.jsonl` 回归题。

```json
{
  "id": "corr-001",
  "domain": "decision-making",
  "trigger_prompt": "当时的问题摘要",
  "bot_output_excerpt": "分身哪里偏了",
  "expected_response": "目标人物真正会怎么判/怎么说",
  "root_principle": "提炼出的通用原则",
  "status": "pending"
}
```
