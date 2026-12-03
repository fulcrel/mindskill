"""Build a zero-dependency distillation prompt pack (or interview script) from Stage-2 shortlist."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mindskill.common import detect_secrets, parse_simple_yaml

INTERVIEW_QUESTIONS = """## 深度访谈提纲（无现成语料或需补充提炼时使用）

> 适用场景：被蒸馏对象文字资料较少，或希望通过面对面/文字问答补全关键判断逻辑。可由你自答，或用来访谈目标人物，将回答整理为 `transcript` 后继续走标准管道，或直接交给 LLM 提炼。

### 模块一：价值观与底线（对应 `profile/worldview.md`）
1. 在你最擅长的领域里，哪 3–5 条基本判断是过去 3 年以上几乎没变过的？
2. 行业里最流行、但你明确反对或认为大多数人搞错的观念是什么？为什么？
3. 哪几件事是你的绝对红线（宁可慢、宁可不做，也绝不妥协）？

### 模块二：思考顺序与取舍（对应 `profile/heuristics.md`）
4. 遇到一个陌生或复杂的问题时，你第一步通常先查什么、第二步看什么？
5. 当两个好目标冲突时（例如速度 vs 质量、短期收益 vs 长期护城河、完美方案 vs 快速验证），你默认偏向哪一边？什么条件下会反转？
6. 审视别人提交的方案/文章/观点时，你条件反射必问的 3 个问题是什么？

### 模块三：表达质感与禁用词（对应 `profile/style.md`）
7. 你最反感哪些表达方式、套话或“AI 腔”？
8. 你习惯先给结论再展开，还是先铺背景？喜欢用表格、比喻、反问还是短句？
9. 请挑一段你觉得“写得太虚/太套话”的示例，改写成你真正会说或会写的版本（至少准备 2–3 组 Bad vs Good）。

### 模块四：典型场景与代表案例（对应 `domains/*.md` & `cases/*.md`）
10. 别人最常向你求助的 2–3 类具体问题是什么？每类问题里大家最常踩的坑有哪些？
11. 回忆 3–5 个你曾推翻常规做法、或事后证明非常关键的真实决策：当时背景是什么？多数人怎么选？你为什么做了不同判断？

### 模块五：运行边界（对应 `profile/boundaries.md`）
12. 这个分身能帮你/别人做什么（初审、头脑风暴、视角参考、初稿），又绝对不能做什么（代做最终拍板、对外承诺、冒充本人立场、泄露私有信息）？
"""


def build_distill_prompt(
    workspace_dir: Path,
    shortlist_path: Path | None = None,
    subject_name: str | None = None,
    max_chars: int = 45000,
    max_per_source: int = 10,
    interview_only: bool = False,
) -> tuple[str, dict]:
    meta = parse_simple_yaml(workspace_dir / "persona.yaml")
    resolved_name = subject_name or meta.get("name") or meta.get("owner_name") or "目标人物"
    resolved_role = meta.get("role_summary") or "（待根据语料归纳核心专长与视角）"

    if interview_only:
        content = (
            f"# MindSkill 人物蒸馏访谈包：{resolved_name}\n\n"
            f"- **目标人物**：{resolved_name}\n"
            f"- **当前定位**：{resolved_role}\n\n"
            f"{INTERVIEW_QUESTIONS}\n"
        )
        return content, {"mode": "interview", "included_items": 0, "skipped_secrets": 0, "total_chars": len(content)}

    resolved_shortlist = shortlist_path or (workspace_dir / "staging" / "shortlist_top.json")
    shortlist_data: dict[str, list[dict]] = {}
    if resolved_shortlist.exists():
        shortlist_data = json.loads(resolved_shortlist.read_text(encoding="utf-8"))

    # Round-robin across sources so one verbose source doesn't crowd out others
    buckets: list[tuple[str, list[dict]]] = [
        (label, items[:max_per_source])
        for label, items in shortlist_data.items()
        if isinstance(items, list) and items
    ]

    selected_blocks: list[str] = []
    skipped_secrets = 0
    included_items = 0
    used_chars = 0
    evidence_idx = 0

    max_rounds = max((len(items) for _, items in buckets), default=0)
    for round_i in range(max_rounds):
        for label, items in buckets:
            if round_i >= len(items):
                continue
            item = items[round_i]
            body = str(item.get("content") or item.get("my_content") or "").strip()
            if not body:
                continue
            if detect_secrets(body):
                skipped_secrets += 1
                continue

            title = str(
                item.get("title")
                or item.get("path")
                or item.get("turn_id")
                or item.get("message_id")
                or item.get("sha", "")[:10]
                or "untitled"
            )
            score = item.get("rank_score", "-")
            snippet = body[:3500]
            if len(body) > 3500:
                snippet += "\n...[已截断]"

            ctx_lines: list[str] = []
            for ctx in item.get("context_only") or []:
                ctx_text = str(ctx.get("content") or "").strip()
                if not ctx_text or detect_secrets(ctx_text):
                    continue
                role = ctx.get("role", "other_context_only")
                speaker = ctx.get("speaker")
                tag = f"{role}({speaker})" if speaker else str(role)
                ctx_lines.append(f"  - [{tag}] {ctx_text[:300]}")

            evidence_idx += 1
            block_parts = [
                f"### [E{evidence_idx:02d}] {label} | {title} (score={score})",
            ]
            if ctx_lines:
                block_parts.append("**语境参考（context_only，严禁归属为目标人物观点或风格）**：\n" + "\n".join(ctx_lines))
            block_parts.append(f"**目标人物原话/原作**：\n{snippet}")
            block = "\n\n".join(block_parts)

            if used_chars + len(block) > max_chars and included_items > 0:
                continue
            selected_blocks.append(block)
            used_chars += len(block)
            included_items += 1

    header = (
        f"# MindSkill 人物蒸馏提炼任务包：{resolved_name}\n\n"
        "> 用途：将本文件完整发给任意大模型或 AI Agent（Claude / ChatGPT / Gemini / Cursor / Codex 等），"
        "请它严格基于下方已核实语料，为你生成可审计的 `profile/`、`domains/`、`cases/` 与 `evals/cases.jsonl` 初稿。\n\n"
        "## 任务指令\n\n"
        f"你正在为 **{resolved_name}**（参考定位：{resolved_role}）建立一套可审计、可评测的思维与表达分身资产。\n\n"
        "### 硬性规则（必须遵守）\n"
        "1. **严格归属隔离**：只能从“目标人物原话/原作”中提取价值观、推理方式与行文习惯；`context_only` 仅用于理解触发问题，**绝不能**把他人观点或语气归属给目标人物。\n"
        "2. **每条结论必带证据编号**：提炼出的每条信念、启发式、风格特征与案例，都必须注明出处编号（如 `[E01]`、`[E04]`）；语料里没出现的观点绝不脑补。\n"
        "3. **提炼反差与取舍，不写正确废话**：避免“注重质量、善于思考”这类放之四海而皆准的空话，必须提炼出这个人区别于普通人的**反常识判断、冲突优先级和条件反射追问**。\n"
        "4. **彻底脱敏**：输出案例与示例时剥离真实敏感项目名、客户名、私人联系方式与内部凭据。\n\n"
        "### 请按以下文件结构输出初稿\n"
        "1. `profile/worldview.md`：3–7 条长期稳定的核心信念 + 不可妥协的绝对底线。\n"
        "2. `profile/heuristics.md`：标准分析拆解顺序 + 冲突优先级矩阵（冲突维度 / 默认倾向 / 反转条件）+ 条件反射追问清单。\n"
        "3. `profile/style.md`：结构与节奏习惯 + 严格屏蔽的 AI 腔/套话 + 至少 3 组 **Bad（普通 AI 写法）vs Good（目标人物真实写法）** 对照样本。\n"
        "4. `profile/boundaries.md`：权限边界、隐私隔离红线与定位说明（如非本人操作/基于公开资料模拟需明确边界）。\n"
        "5. `domains/<scene>.md`：归纳出 1–3 个最核心的应用场景规范（适用场景、分析维度、高频反模式）。\n"
        "6. `cases/001-*.md`：提炼 3–6 个脱敏后的代表性判断案例（背景 / 常见误区 / 目标人物判断 / 底层原则）。\n"
        "7. `evals/cases.jsonl`：编写 10–15 道用于检验“像不像这个人”的回归测试题（含 `id`, `domain`, `prompt`, `must_hit`, `must_avoid`, `reference_stance`）。\n"
    )

    if selected_blocks:
        body_section = "\n\n---\n\n## 已核实高信号语料清单\n\n" + "\n\n---\n\n".join(selected_blocks)
        mode = "corpus"
    else:
        body_section = (
            "\n\n---\n\n> 当前未在 `shortlist_top.json` 中发现可用语料，已自动附带深度访谈提纲。\n\n"
            f"{INTERVIEW_QUESTIONS}"
        )
        mode = "interview_fallback"

    full_text = header + body_section + "\n"
    stats = {
        "mode": mode,
        "included_items": included_items,
        "skipped_secrets": skipped_secrets,
        "total_chars": len(full_text),
    }
    return full_text, stats


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "prepare-distill",
        help="Package ranked candidates (or an interview guide) into a ready-to-use Markdown prompt for any LLM.",
    )
    p.add_argument("--workspace", type=Path, default=Path("workspace"), help="Workspace directory")
    p.add_argument("--shortlist", type=Path, default=None, help="Path to shortlist_top.json (default: <workspace>/staging/shortlist_top.json)")
    p.add_argument("--name", default=None, help="Override target person name from persona.yaml")
    p.add_argument("--max-chars", type=int, default=45000, help="Character budget for packaged evidence")
    p.add_argument("--max-per-source", type=int, default=10, help="Max top items taken from each source")
    p.add_argument("--interview", action="store_true", help="Output a structured interview guide instead of corpus pack")
    p.add_argument("--out", type=Path, default=None, help="Output Markdown path (default: <workspace>/staging/distill_prompt.md)")
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    text, stats = build_distill_prompt(
        workspace_dir=args.workspace,
        shortlist_path=args.shortlist,
        subject_name=args.name,
        max_chars=args.max_chars,
        max_per_source=args.max_per_source,
        interview_only=args.interview,
    )
    out_path = args.out or (args.workspace / "staging" / "distill_prompt.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    print(
        f"Prepared distill pack -> {out_path} "
        f"(mode={stats['mode']}, items={stats['included_items']}, "
        f"skipped_secrets={stats['skipped_secrets']}, chars={stats['total_chars']})"
    )
