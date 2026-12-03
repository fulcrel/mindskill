"""Validate a MindSkill workspace for completeness, placeholders, secrets, eval format, and size budgets."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from mindskill.common import detect_secrets, parse_simple_yaml
from mindskill.compile_bundle import PROFILE_ORDER, strip_template_comments

PLACEHOLDER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("zh_placeholder", re.compile(r"待填写|待补充|一句话概括这个人")),
    ("en_placeholder", re.compile(r"\b(?:TODO|TBD|PLACEHOLDER)\b")),
    ("default_name", re.compile(r"\b(?:Your Name|Subject Name)\b")),
]


def validate_workspace(workspace_dir: Path) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, int] = {
        "profile_files": 0,
        "domain_files": 0,
        "case_files": 0,
        "eval_cases": 0,
        "core_chars": 0,
    }

    if not workspace_dir.exists():
        return {"ok": False, "errors": [f"Workspace directory not found: {workspace_dir}"], "warnings": [], "stats": stats}

    persona_path = workspace_dir / "persona.yaml"
    if not persona_path.exists():
        warnings.append("Missing persona.yaml (compiler will fall back to default metadata)")
        meta: dict[str, str] = {}
    else:
        meta = parse_simple_yaml(persona_path)
        name = meta.get("name") or meta.get("owner_name") or ""
        if not name:
            errors.append("persona.yaml: missing required 'name' field")
        elif any(pat.search(name) for _, pat in PLACEHOLDER_PATTERNS):
            warnings.append(f"persona.yaml: 'name' still looks like a template placeholder ({name!r})")
        role = meta.get("role_summary") or ""
        if not role:
            warnings.append("persona.yaml: missing 'role_summary'")
        elif any(pat.search(role) for _, pat in PLACEHOLDER_PATTERNS):
            warnings.append("persona.yaml: 'role_summary' still contains template placeholder text")

    profile_dir = workspace_dir / "profile"
    for filename in PROFILE_ORDER:
        path = profile_dir / filename
        if not path.exists():
            errors.append(f"Missing required profile file: profile/{filename}")
            continue
        raw = path.read_text(encoding="utf-8")
        cleaned = strip_template_comments(raw)
        secret_hits = detect_secrets(cleaned)
        if secret_hits:
            errors.append(f"Secret detected in profile/{filename}: {secret_hits}")
        non_heading_lines = [
            line.strip()
            for line in cleaned.splitlines()
            if line.strip() and not line.strip().startswith(("#", ">", "|"))
        ]
        substantive = [line for line in non_heading_lines if line not in ("-", "*", "1.", "2.", "3.")]
        if not substantive:
            warnings.append(f"profile/{filename} appears empty (only headings or template comments)")
        for label, pat in PLACEHOLDER_PATTERNS:
            if pat.search(cleaned):
                warnings.append(f"profile/{filename} still contains placeholder text ({label})")
                break
        stats["profile_files"] += 1
        stats["core_chars"] += len(cleaned)

    compact_path = profile_dir / "compact.md"
    if compact_path.exists():
        compact_text = strip_template_comments(compact_path.read_text(encoding="utf-8"))
        secret_hits = detect_secrets(compact_text)
        if secret_hits:
            errors.append(f"Secret detected in profile/compact.md: {secret_hits}")
        if len(compact_text) > 1500:
            warnings.append(f"profile/compact.md is {len(compact_text)} chars (consider keeping <= 1200 chars for short prompt boxes)")

    domains_dir = workspace_dir / "domains"
    if domains_dir.exists():
        for path in sorted(domains_dir.glob("*.md")):
            if path.name.lower() == "readme.md":
                continue
            cleaned = strip_template_comments(path.read_text(encoding="utf-8"))
            secret_hits = detect_secrets(cleaned)
            if secret_hits:
                errors.append(f"Secret detected in domains/{path.name}: {secret_hits}")
            for label, pat in PLACEHOLDER_PATTERNS:
                if pat.search(cleaned):
                    warnings.append(f"domains/{path.name} still contains placeholder text ({label})")
                    break
            stats["domain_files"] += 1
    if stats["domain_files"] == 0:
        warnings.append("No domain guides found under domains/*.md")

    cases_dir = workspace_dir / "cases"
    if cases_dir.exists():
        for path in sorted(cases_dir.glob("*.md")):
            if path.name.lower() == "readme.md":
                continue
            cleaned = strip_template_comments(path.read_text(encoding="utf-8"))
            secret_hits = detect_secrets(cleaned)
            if secret_hits:
                errors.append(f"Secret detected in cases/{path.name}: {secret_hits}")
            stats["case_files"] += 1

    evals_file = workspace_dir / "evals" / "cases.jsonl"
    if evals_file.exists():
        for line_no, raw_line in enumerate(evals_file.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"evals/cases.jsonl:{line_no}: invalid JSON ({exc.msg})")
                continue
            if not isinstance(row, dict):
                errors.append(f"evals/cases.jsonl:{line_no}: expected JSON object")
                continue
            missing_keys = [k for k in ("id", "prompt", "must_hit") if not row.get(k)]
            if missing_keys:
                errors.append(f"evals/cases.jsonl:{line_no}: missing required fields {missing_keys}")
            if detect_secrets(line):
                errors.append(f"evals/cases.jsonl:{line_no}: secret detected")
            stats["eval_cases"] += 1
    else:
        warnings.append("No regression eval set found at evals/cases.jsonl")

    return {
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
    }


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("validate", help="Check workspace completeness, placeholders, secrets, and eval JSONL format.")
    p.add_argument("--workspace", type=Path, default=Path("workspace"), help="Workspace directory to validate")
    p.add_argument("--strict", action="store_true", help="Treat warnings (e.g. template placeholders or missing evals) as failures")
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    report = validate_workspace(args.workspace)
    stats = report["stats"]
    print(
        f"Validation summary for {args.workspace}: "
        f"profiles={stats['profile_files']}/4, domains={stats['domain_files']}, "
        f"cases={stats['case_files']}, evals={stats['eval_cases']}, core_chars={stats['core_chars']}"
    )
    for err in report["errors"]:
        print(f"  [ERROR] {err}")
    for warn in report["warnings"]:
        print(f"  [WARN]  {warn}")

    failed = (not report["ok"]) or (args.strict and len(report["warnings"]) > 0)
    if failed:
        print("Result: FAILED")
        sys.exit(1)
    print("Result: PASSED")
