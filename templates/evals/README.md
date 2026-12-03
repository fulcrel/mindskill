# 离线回归评测集（Evals）

在 `evals/cases.jsonl` 中维护 10–30 道典型难题（每行一个 JSON 对象），每次更新画像、场景规范或案例后运行回归验证，防止提示词漂移。

```json
{
  "id": "eval-001",
  "domain": "decision-making",
  "prompt": "脱敏后的真实问题或典型场景",
  "must_hit": ["关键命中点 1", "关键命中点 2"],
  "must_avoid": ["必须避免的 AI 腔、错误立场或越权行为"],
  "reference_stance": "核心判断立场摘要"
}
```
