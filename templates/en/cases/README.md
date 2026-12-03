# Desensitized Case Library (`cases/`)

Store one desensitized decision case per Markdown file (e.g. `001-case-slug.md`), preserving only transferable reasoning.

```markdown
---
id: case-001
domain: decision-making         # matches domains/*.md stem
source_type: transcript         # text_doc | transcript | obsidian | git | lark_doc | lark_im | interview
tags: [tradeoff, boundaries]
---

## Context (Desensitized)
## Common Trap / Alternative View
## Subject's Actual Judgment
## Underlying Principle
```
