"""Manage real-world persona drift corrections and promote them into regression eval cases."""

from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from mindskill.common import detect_secrets, load_jsonl, write_jsonl


def _next_id(prefix: str, existing_ids: set[str]) -> str:
    idx = 1
    while f"{prefix}-{idx:03d}" in existing_ids:
        idx += 1
    return f"{prefix}-{idx:03d}"


def add_correction(
    workspace_dir: Path,
    domain: str,
    trigger_prompt: str,
    got_excerpt: str,
    expected_response: str,
    root_principle: str,
    must_hit: list[str] | None = None,
    must_avoid: list[str] | None = None,
    promote: bool = False,
) -> dict:
    for field_name, val in (
        ("prompt", trigger_prompt),
        ("got", got_excerpt),
        ("expected", expected_response),
        ("principle", root_principle),
    ):
        hits = detect_secrets(val)
        if hits:
            raise ValueError(f"Secret detected in correction field '{field_name}': {hits}")

    log_path = workspace_dir / "corrections" / "log.jsonl"
    existing = load_jsonl(log_path)
    existing_ids = {str(item.get("id") or "") for item in existing}
    corr_id = _next_id("corr", existing_ids)

    entry = {
        "id": corr_id,
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "domain": domain,
        "trigger_prompt": trigger_prompt.strip(),
        "bot_output_excerpt": got_excerpt.strip(),
        "expected_response": expected_response.strip(),
        "root_principle": root_principle.strip(),
        "must_hit": [m.strip() for m in (must_hit or []) if m.strip()],
        "must_avoid": [m.strip() for m in (must_avoid or []) if m.strip()],
        "status": "pending",
    }
    existing.append(entry)
    write_jsonl(log_path, existing)

    if promote:
        promote_corrections(workspace_dir, correction_ids=[corr_id])
        entry["status"] = "promoted"
    return entry


def promote_corrections(
    workspace_dir: Path,
    correction_ids: list[str] | None = None,
) -> list[dict]:
    log_path = workspace_dir / "corrections" / "log.jsonl"
    eval_path = workspace_dir / "evals" / "cases.jsonl"

    corrections = load_jsonl(log_path)
    eval_cases = load_jsonl(eval_path)
    existing_eval_ids = {str(c.get("id") or "") for c in eval_cases}
    existing_prompts = {str(c.get("prompt") or "").strip() for c in eval_cases}

    target_set = set(correction_ids) if correction_ids else None
    promoted: list[dict] = []

    for item in corrections:
        cid = str(item.get("id") or "")
        if target_set is not None and cid not in target_set:
            continue
        if target_set is None and item.get("status") == "promoted":
            continue

        prompt_text = str(item.get("trigger_prompt") or "").strip()
        if not prompt_text:
            continue

        if prompt_text not in existing_prompts:
            eval_id = _next_id("eval-corr", existing_eval_ids)
            existing_eval_ids.add(eval_id)
            existing_prompts.add(prompt_text)

            must_hit = list(item.get("must_hit") or [])
            if not must_hit and item.get("root_principle"):
                must_hit = [str(item["root_principle"])]
            must_avoid = list(item.get("must_avoid") or [])

            new_case = {
                "id": eval_id,
                "domain": item.get("domain") or "general",
                "source_correction_id": cid,
                "prompt": prompt_text,
                "must_hit": must_hit,
                "must_avoid": must_avoid,
                "reference_stance": item.get("expected_response") or item.get("root_principle") or "",
            }
            eval_cases.append(new_case)
            promoted.append(new_case)

        item["status"] = "promoted"

    if corrections:
        write_jsonl(log_path, corrections)
    if promoted:
        write_jsonl(eval_path, eval_cases)
    return promoted


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "correct",
        help="Log real-world persona drift corrections and promote them into evals/cases.jsonl.",
    )
    sub = p.add_subparsers(dest="correct_action", required=True)

    p_add = sub.add_parser("add", help="Record a new correction entry in corrections/log.jsonl")
    p_add.add_argument("--workspace", type=Path, default=Path("workspace"))
    p_add.add_argument("--domain", required=True, help="Relevant domain name")
    p_add.add_argument("--prompt", required=True, help="User prompt that triggered drift")
    p_add.add_argument("--got", required=True, help="Excerpt of what the persona got wrong")
    p_add.add_argument("--expected", required=True, help="How the target person would actually respond")
    p_add.add_argument("--principle", required=True, help="Underlying reusable rule/principle")
    p_add.add_argument("--must-hit", action="append", default=None, help="Required hit point for regression eval (repeatable)")
    p_add.add_argument("--must-avoid", action="append", default=None, help="Forbidden cliché/mistake for regression eval (repeatable)")
    p_add.add_argument("--promote", action="store_true", help="Immediately promote this correction into evals/cases.jsonl")
    p_add.set_defaults(func=_run_add)

    p_promote = sub.add_parser("promote", help="Promote pending corrections into evals/cases.jsonl")
    p_promote.add_argument("--workspace", type=Path, default=Path("workspace"))
    p_promote.add_argument("--id", dest="ids", action="append", default=None, help="Specific correction ID(s) to promote")
    p_promote.set_defaults(func=_run_promote)

    p_list = sub.add_parser("list", help="List recorded corrections and their promotion status")
    p_list.add_argument("--workspace", type=Path, default=Path("workspace"))
    p_list.set_defaults(func=_run_list)


def _run_add(args: argparse.Namespace) -> None:
    entry = add_correction(
        workspace_dir=args.workspace,
        domain=args.domain,
        trigger_prompt=args.prompt,
        got_excerpt=args.got,
        expected_response=args.expected,
        root_principle=args.principle,
        must_hit=args.must_hit,
        must_avoid=args.must_avoid,
        promote=args.promote,
    )
    print(f"Recorded correction {entry['id']} (status={entry['status']}) -> {args.workspace / 'corrections' / 'log.jsonl'}")


def _run_promote(args: argparse.Namespace) -> None:
    promoted = promote_corrections(args.workspace, correction_ids=args.ids)
    print(f"Promoted {len(promoted)} correction(s) into {args.workspace / 'evals' / 'cases.jsonl'}")


def _run_list(args: argparse.Namespace) -> None:
    rows = load_jsonl(args.workspace / "corrections" / "log.jsonl")
    if not rows:
        print("No corrections logged yet.")
        return
    for row in rows:
        print(
            f"[{row.get('status', 'pending'):8s}] {row.get('id')} ({row.get('domain')}) | "
            f"{str(row.get('root_principle') or '')[:80]}"
        )
