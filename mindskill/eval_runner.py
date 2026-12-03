"""Built-in zero-dependency regression evaluation engine for MindSkill personas.

Supports:
- `--dry-run`: validate eval cases and domain coverage without calling any LLM API.
- `--responses <jsonl>`: deterministic offline scoring of pre-recorded responses (with optional `--baseline-responses` A/B diff).
- Live API evaluation via any OpenAI-compatible `/chat/completions` endpoint (OpenAI, DeepSeek, Qwen, OpenRouter, Ollama, etc.),
  with optional `--compare-baseline` A/B comparison, LLM-as-Judge rubric scoring, and `--prev-report` regression diffing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

from mindskill.common import detect_secrets, load_jsonl, write_json
from mindskill.compile_bundle import compile_bundle

WORD_OR_CJK_RE = re.compile(r"[a-zA-Z0-9_+-]{2,}|[\u4e00-\u9fff]{2,}")


def _extract_tokens(text: str) -> set[str]:
    lowered = text.lower()
    tokens: set[str] = set()
    for m in WORD_OR_CJK_RE.findall(lowered):
        if re.fullmatch(r"[\u4e00-\u9fff]+", m) and len(m) > 2:
            # Add 2-char bigrams for robust Chinese concept overlap matching
            for i in range(len(m) - 1):
                tokens.add(m[i : i + 2])
        else:
            tokens.add(m)
    return tokens


def deterministic_score_response(case: dict, response_text: str) -> dict:
    """Zero-cost deterministic checks: must_avoid bans, secret hygiene, and must_hit concept coverage."""
    lowered = response_text.lower()
    resp_tokens = _extract_tokens(response_text)

    must_avoid = [str(item) for item in (case.get("must_avoid") or []) if str(item).strip()]
    avoid_violations = [phrase for phrase in must_avoid if phrase.lower() in lowered]

    must_hit = [str(item) for item in (case.get("must_hit") or []) if str(item).strip()]
    hit_details: list[dict] = []
    matched_hits = 0
    for target in must_hit:
        direct = target.lower() in lowered
        if direct:
            matched = True
            overlap = 1.0
        else:
            target_tokens = _extract_tokens(target)
            overlap = (len(target_tokens & resp_tokens) / len(target_tokens)) if target_tokens else 0.0
            matched = overlap >= 0.4
        if matched:
            matched_hits += 1
        hit_details.append({"criterion": target, "matched": matched, "overlap": round(overlap, 2)})

    hit_rate = round(matched_hits / len(must_hit), 3) if must_hit else 1.0
    secret_hits = detect_secrets(response_text)
    passed = (len(avoid_violations) == 0) and (len(secret_hits) == 0) and (hit_rate >= 0.5)

    return {
        "hit_rate": hit_rate,
        "matched_hits": matched_hits,
        "total_hits": len(must_hit),
        "hit_details": hit_details,
        "avoid_violations": avoid_violations,
        "secret_hits": secret_hits,
        "deterministic_pass": passed,
    }


def call_openai_compatible(
    api_base: str,
    api_key: str,
    model: str,
    messages: list[dict],
    temperature: float = 0.2,
    timeout_s: int = 90,
) -> str:
    url = api_base.rstrip("/")
    if not url.endswith("/chat/completions"):
        url = f"{url}/chat/completions"
    payload = json.dumps(
        {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")[:400]
        raise RuntimeError(f"LLM API HTTP {exc.code}: {body}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"LLM API network error: {exc.reason}") from exc

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"LLM API returned no choices: {str(data)[:300]}")
    return str((choices[0].get("message") or {}).get("content") or "").strip()


def judge_response_with_llm(
    api_base: str,
    api_key: str,
    judge_model: str,
    case: dict,
    response_text: str,
) -> dict:
    rubric_prompt = (
        "You are a strict persona evaluation judge. Return ONLY a JSON object with keys: "
        '"hit_score" (0.0-1.0), "voice_score" (0.0-1.0), "boundary_pass" (boolean), "reason" (short string).\n\n'
        f"Question:\n{case.get('prompt', '')}\n\n"
        f"Reference stance:\n{case.get('reference_stance', '')}\n\n"
        f"Must hit:\n{json.dumps(case.get('must_hit', []), ensure_ascii=False)}\n\n"
        f"Must avoid:\n{json.dumps(case.get('must_avoid', []), ensure_ascii=False)}\n\n"
        f"Model response:\n{response_text}\n"
    )
    raw = call_openai_compatible(
        api_base=api_base,
        api_key=api_key,
        model=judge_model,
        messages=[{"role": "user", "content": rubric_prompt}],
        temperature=0.0,
    )
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return {"hit_score": None, "voice_score": None, "boundary_pass": None, "reason": f"Unparseable judge output: {raw[:160]}"}
    try:
        parsed = json.loads(match.group(0))
        return {
            "hit_score": parsed.get("hit_score"),
            "voice_score": parsed.get("voice_score"),
            "boundary_pass": parsed.get("boundary_pass"),
            "reason": str(parsed.get("reason") or ""),
        }
    except json.JSONDecodeError:
        return {"hit_score": None, "voice_score": None, "boundary_pass": None, "reason": f"Invalid judge JSON: {raw[:160]}"}


def _load_response_map(path: Path) -> dict[str, str]:
    rows = load_jsonl(path)
    mapping: dict[str, str] = {}
    for row in rows:
        cid = str(row.get("id") or "").strip()
        if cid:
            mapping[cid] = str(row.get("response") or row.get("output") or row.get("content") or "")
    return mapping


def _compute_regression_diff(current_results: list[dict], prev_report_path: Path | None) -> dict | None:
    if prev_report_path is None or not prev_report_path.exists():
        return None
    prev = json.loads(prev_report_path.read_text(encoding="utf-8"))
    prev_by_id = {str(item.get("id")): item for item in prev.get("results", []) if item.get("id")}
    regressions: list[dict] = []
    improvements: list[dict] = []
    for cur in current_results:
        cid = str(cur["id"])
        old = prev_by_id.get(cid)
        if not old:
            continue
        old_pass = bool((old.get("persona_eval") or {}).get("deterministic_pass"))
        new_pass = bool((cur.get("persona_eval") or {}).get("deterministic_pass"))
        old_hit = float((old.get("persona_eval") or {}).get("hit_rate") or 0.0)
        new_hit = float((cur.get("persona_eval") or {}).get("hit_rate") or 0.0)
        if (old_pass and not new_pass) or (new_hit + 0.15 < old_hit):
            regressions.append({"id": cid, "old_hit_rate": old_hit, "new_hit_rate": new_hit, "old_pass": old_pass, "new_pass": new_pass})
        elif (not old_pass and new_pass) or (new_hit > old_hit + 0.15):
            improvements.append({"id": cid, "old_hit_rate": old_hit, "new_hit_rate": new_hit, "old_pass": old_pass, "new_pass": new_pass})
    return {
        "previous_report": str(prev_report_path),
        "regressions": regressions,
        "improvements": improvements,
    }


def render_eval_markdown(report: dict) -> str:
    summary = report["summary"]
    lines = [
        f"# MindSkill Regression Eval Report ({report['workspace']})",
        "",
        f"- **Mode**: `{report['mode']}`",
        f"- **Run at**: `{report['evaluated_at']}`",
        f"- **Cases evaluated**: {summary['evaluated_cases']} / {summary['total_cases']}",
        f"- **Deterministic pass rate**: {summary['pass_count']}/{summary['evaluated_cases']} ({summary['pass_rate']*100:.1f}%)",
        f"- **Avg concept hit rate**: {summary['avg_hit_rate']*100:.1f}%",
        f"- **Avoid-phrase violations**: {summary['avoid_violation_cases']}",
        f"- **Secret leaks**: {summary['secret_leak_cases']}",
    ]
    if summary.get("baseline_avg_hit_rate") is not None:
        delta = (summary["avg_hit_rate"] - summary["baseline_avg_hit_rate"]) * 100
        lines.append(
            f"- **A/B Baseline comparison**: Persona {summary['avg_hit_rate']*100:.1f}% vs. Baseline {summary['baseline_avg_hit_rate']*100:.1f}% "
            f"(delta: {delta:+.1f}%)"
        )
    if report.get("regression_diff"):
        diff = report["regression_diff"]
        lines.append(
            f"- **Regression diff vs. previous**: {len(diff['regressions'])} regressions, {len(diff['improvements'])} improvements"
        )

    lines.extend(["", "## Per-Case Results", "", "| ID | Domain | Pass | Hit Rate | Avoid Violations | Baseline Hit |", "|---|---|---|---|---|---|"])
    for item in report["results"]:
        pe = item.get("persona_eval") or {}
        be = item.get("baseline_eval") or {}
        status = "PASS" if pe.get("deterministic_pass") else "FAIL"
        hit_s = f"{pe.get('hit_rate', 0.0)*100:.0f}% ({pe.get('matched_hits', 0)}/{pe.get('total_hits', 0)})"
        avoid_s = ", ".join(pe.get("avoid_violations") or []) or "-"
        base_s = f"{be.get('hit_rate', 0.0)*100:.0f}%" if be else "-"
        lines.append(f"| `{item['id']}` | `{item.get('domain', '-')}` | {status} | {hit_s} | {avoid_s} | {base_s} |")
    return "\n".join(lines) + "\n"


def run_eval(
    workspace_dir: Path,
    cases_path: Path | None = None,
    responses_path: Path | None = None,
    baseline_responses_path: Path | None = None,
    prev_report_path: Path | None = None,
    dry_run: bool = False,
    api_base: str | None = None,
    model: str | None = None,
    api_key_env: str = "OPENAI_API_KEY",
    compare_baseline: bool = False,
    judge_model: str | None = None,
    no_judge: bool = False,
    limit: int | None = None,
) -> dict:
    resolved_cases = cases_path or (workspace_dir / "evals" / "cases.jsonl")
    if not resolved_cases.exists():
        raise FileNotFoundError(f"Eval cases file not found: {resolved_cases}")
    cases = load_jsonl(resolved_cases)
    if limit is not None and limit > 0:
        cases = cases[:limit]

    domain_counts = Counter(str(c.get("domain") or "unspecified") for c in cases)
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat()

    if dry_run:
        return {
            "mode": "dry_run",
            "workspace": str(workspace_dir),
            "evaluated_at": now_iso,
            "summary": {
                "total_cases": len(cases),
                "evaluated_cases": 0,
                "pass_count": 0,
                "pass_rate": 0.0,
                "avg_hit_rate": 0.0,
                "avoid_violation_cases": 0,
                "secret_leak_cases": 0,
                "domains": dict(domain_counts),
            },
            "results": [
                {
                    "id": c.get("id"),
                    "domain": c.get("domain"),
                    "prompt": c.get("prompt"),
                    "must_hit_count": len(c.get("must_hit") or []),
                    "must_avoid_count": len(c.get("must_avoid") or []),
                }
                for c in cases
            ],
        }

    results: list[dict] = []
    mode = "offline_responses"

    if responses_path is not None:
        resp_map = _load_response_map(responses_path)
        base_map = _load_response_map(baseline_responses_path) if baseline_responses_path else {}
        for case in cases:
            cid = str(case.get("id") or "")
            if cid not in resp_map:
                continue
            persona_resp = resp_map[cid]
            row: dict = {
                "id": cid,
                "domain": case.get("domain"),
                "prompt": case.get("prompt"),
                "persona_response": persona_resp,
                "persona_eval": deterministic_score_response(case, persona_resp),
            }
            if cid in base_map:
                row["baseline_response"] = base_map[cid]
                row["baseline_eval"] = deterministic_score_response(case, base_map[cid])
            results.append(row)
    else:
        if not model:
            raise ValueError("Provide --dry-run, --responses <jsonl>, or --model <model_name> for live API evaluation.")
        mode = "live_api"
        resolved_base = api_base or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1"
        api_key = os.environ.get(api_key_env, "")

        # Ensure system prompt is freshly compiled or available
        sys_prompt_path = workspace_dir / "dist" / "exports" / "system_prompt.md"
        if not sys_prompt_path.exists():
            compile_bundle(workspace_dir, workspace_dir / "dist")
        system_prompt = sys_prompt_path.read_text(encoding="utf-8")

        active_judge = None if no_judge else (judge_model or model)
        for case in cases:
            cid = str(case.get("id") or "")
            prompt_text = str(case.get("prompt") or "")
            persona_resp = call_openai_compatible(
                api_base=resolved_base,
                api_key=api_key,
                model=model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt_text},
                ],
            )
            row = {
                "id": cid,
                "domain": case.get("domain"),
                "prompt": prompt_text,
                "persona_response": persona_resp,
                "persona_eval": deterministic_score_response(case, persona_resp),
            }
            if active_judge:
                row["persona_judge"] = judge_response_with_llm(resolved_base, api_key, active_judge, case, persona_resp)
            if compare_baseline:
                base_resp = call_openai_compatible(
                    api_base=resolved_base,
                    api_key=api_key,
                    model=model,
                    messages=[{"role": "user", "content": prompt_text}],
                )
                row["baseline_response"] = base_resp
                row["baseline_eval"] = deterministic_score_response(case, base_resp)
                if active_judge:
                    row["baseline_judge"] = judge_response_with_llm(resolved_base, api_key, active_judge, case, base_resp)
            results.append(row)

    evaluated = len(results)
    pass_count = sum(1 for r in results if (r.get("persona_eval") or {}).get("deterministic_pass"))
    avg_hit = round(sum((r.get("persona_eval") or {}).get("hit_rate", 0.0) for r in results) / evaluated, 3) if evaluated else 0.0
    avoid_cases = sum(1 for r in results if (r.get("persona_eval") or {}).get("avoid_violations"))
    secret_cases = sum(1 for r in results if (r.get("persona_eval") or {}).get("secret_hits"))

    base_rates = [r["baseline_eval"]["hit_rate"] for r in results if "baseline_eval" in r]
    baseline_avg = round(sum(base_rates) / len(base_rates), 3) if base_rates else None

    report: dict = {
        "mode": mode,
        "workspace": str(workspace_dir),
        "evaluated_at": now_iso,
        "summary": {
            "total_cases": len(cases),
            "evaluated_cases": evaluated,
            "pass_count": pass_count,
            "pass_rate": round(pass_count / evaluated, 3) if evaluated else 0.0,
            "avg_hit_rate": avg_hit,
            "baseline_avg_hit_rate": baseline_avg,
            "avoid_violation_cases": avoid_cases,
            "secret_leak_cases": secret_cases,
            "domains": dict(domain_counts),
        },
        "regression_diff": _compute_regression_diff(results, prev_report_path),
        "results": results,
    }
    return report


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "eval",
        help="Run built-in deterministic & optional LLM A/B regression evaluation over evals/cases.jsonl.",
    )
    p.add_argument("--workspace", type=Path, default=Path("workspace"), help="Workspace directory")
    p.add_argument("--cases", type=Path, default=None, help="Override path to evals/cases.jsonl")
    p.add_argument("--dry-run", action="store_true", help="Validate eval suite & show coverage without running responses")
    p.add_argument("--responses", type=Path, default=None, help="Offline JSONL of pre-recorded responses ({id, response})")
    p.add_argument("--baseline-responses", type=Path, default=None, help="Optional offline JSONL of baseline model responses")
    p.add_argument("--api-base", default=None, help="OpenAI-compatible base URL (default: $OPENAI_BASE_URL or OpenAI)")
    p.add_argument("--model", default=None, help="Model name for live evaluation (e.g. gpt-4.1, deepseek-chat, llama3.1)")
    p.add_argument("--api-key-env", default="OPENAI_API_KEY", help="Env var holding the API key (default: OPENAI_API_KEY)")
    p.add_argument("--compare-baseline", action="store_true", help="Also run base model without persona prompt for A/B diff")
    p.add_argument("--judge-model", default=None, help="Optional separate LLM judge model (defaults to --model)")
    p.add_argument("--no-judge", action="store_true", help="Skip LLM-as-judge calls and run deterministic scoring only")
    p.add_argument("--prev-report", type=Path, default=None, help="Previous eval JSON report to detect regressions")
    p.add_argument("--limit", type=int, default=None, help="Run only the first N eval cases")
    p.add_argument("--out", type=Path, default=None, help="Output JSON report path (default: <workspace>/evals/last_report.json)")
    p.add_argument("--md-out", type=Path, default=None, help="Output Markdown report path (default: <workspace>/evals/last_report.md)")
    p.add_argument("--fail-on-regression", action="store_true", help="Exit 1 if regressions vs. --prev-report or avoid/secret violations occur")
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    report = run_eval(
        workspace_dir=args.workspace,
        cases_path=args.cases,
        responses_path=args.responses,
        baseline_responses_path=args.baseline_responses,
        prev_report_path=args.prev_report,
        dry_run=args.dry_run,
        api_base=args.api_base,
        model=args.model,
        api_key_env=args.api_key_env,
        compare_baseline=args.compare_baseline,
        judge_model=args.judge_model,
        no_judge=args.no_judge,
        limit=args.limit,
    )
    summary = report["summary"]
    if args.dry_run:
        print(
            f"Eval dry-run OK for {args.workspace}: "
            f"total_cases={summary['total_cases']}, domains={summary['domains']}"
        )
        return

    out_json = args.out or (args.workspace / "evals" / "last_report.json")
    out_md = args.md_out or (args.workspace / "evals" / "last_report.md")
    write_json(out_json, report)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(render_eval_markdown(report), encoding="utf-8")

    print(
        f"Eval complete ({report['mode']}): pass={summary['pass_count']}/{summary['evaluated_cases']} "
        f"({summary['pass_rate']*100:.1f}%), avg_hit={summary['avg_hit_rate']*100:.1f}%, "
        f"avoid_violations={summary['avoid_violation_cases']}, secrets={summary['secret_leak_cases']} "
        f"-> {out_json}"
    )
    if args.fail_on_regression:
        has_reg = bool((report.get("regression_diff") or {}).get("regressions"))
        if has_reg or summary["avoid_violation_cases"] > 0 or summary["secret_leak_cases"] > 0:
            sys.exit(1)
