"""Stage-1 deterministic filter for Git commits strictly authored by a target person."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

from mindskill.common import (
    content_hash,
    detect_secrets,
    resolve_signal_keywords,
    signal_keyword_hits,
    write_json,
    write_jsonl,
)

RECORD_SEP = "\x1e"
FIELD_SEP = "\x1f"


def extract_git_commits(
    repo_path: Path,
    author_patterns: list[str],
    since: str | None = None,
    min_msg_chars: int = 40,
    exclude_prefixes: tuple[str, ...] = ("Merge ", "chore(deps)", "style:", "format:", "Revert "),
    signal_preset: str = "engineering",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    if not (repo_path / ".git").exists():
        return [], [{"repo": str(repo_path), "reason": "not_a_git_repo"}]

    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    cmd = [
        "git",
        "-C",
        str(repo_path),
        "log",
        "--no-merges",
        f"--pretty=format:%H{FIELD_SEP}%aI{FIELD_SEP}%an{FIELD_SEP}%ae{FIELD_SEP}%B{RECORD_SEP}",
    ]
    for pattern in author_patterns:
        cmd.append(f"--author={pattern}")
    if since:
        cmd.append(f"--since={since}")

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return [], [{"repo": str(repo_path), "reason": f"git_error:{proc.stderr.strip()}"}]

    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for raw_record in proc.stdout.split(RECORD_SEP):
        raw_record = raw_record.strip()
        if not raw_record:
            continue
        parts = raw_record.split(FIELD_SEP, 4)
        if len(parts) != 5:
            continue
        sha, committed_at, author_name, author_email, message = parts
        message = message.strip()
        first_line = message.splitlines()[0] if message else ""

        if any(first_line.startswith(prefix) for prefix in exclude_prefixes):
            rejected.append({"repo": repo_path.name, "sha": sha[:10], "reason": "excluded_prefix"})
            continue

        if len(message) < min_msg_chars:
            rejected.append({"repo": repo_path.name, "sha": sha[:10], "reason": f"too_short:{len(message)}"})
            continue

        secret_hits = detect_secrets(message)
        if secret_hits:
            rejected.append({"repo": repo_path.name, "sha": sha[:10], "reason": f"secret_detected:{secret_hits}"})
            continue

        digest = content_hash(message)
        if digest in seen_hashes:
            rejected.append({"repo": repo_path.name, "sha": sha[:10], "reason": "duplicate_content"})
            continue
        seen_hashes.add(digest)

        kw_hits = signal_keyword_hits(message, keywords=keywords)
        candidates.append(
            {
                "source": "git_commit",
                "repo": repo_path.name,
                "sha": sha,
                "date": committed_at,
                "author_name": author_name,
                "author_email": author_email,
                "char_count": len(message),
                "signal_keywords": kw_hits,
                "signal_keyword_count": len(kw_hits),
                "content_hash": digest,
                "content": message,
            }
        )

    return candidates, rejected


def resolve_repos(paths: list[Path]) -> list[Path]:
    repos: list[Path] = []
    for root in paths:
        if (root / ".git").exists():
            repos.append(root)
        elif root.exists():
            for child in sorted(root.iterdir()):
                if (child / ".git").exists():
                    repos.append(child)
    return repos


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("filter-git", help="Filter Git commits strictly authored by the target person.")
    p.add_argument("--repo", action="append", required=True, type=Path, help="Git repo or parent folder (repeatable)")
    p.add_argument("--author", action="append", required=True, help="Target Git author email/name regex (repeatable)")
    p.add_argument("--since", default=None, help="Git --since date, e.g. 2024-01-01")
    p.add_argument("--min-msg-chars", type=int, default=40)
    p.add_argument("--preset", choices=["general", "engineering"], default="engineering")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("workspace/staging/git_candidates.jsonl"))
    p.add_argument("--report", type=Path, default=Path("workspace/staging/git_report.json"))
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    repos = resolve_repos(args.repo)
    all_candidates: list[dict] = []
    all_rejected: list[dict] = []
    for repo in repos:
        kept, dropped = extract_git_commits(
            repo_path=repo,
            author_patterns=args.author,
            since=args.since,
            min_msg_chars=args.min_msg_chars,
            signal_preset=args.preset,
            keywords_file=args.keywords_file,
        )
        all_candidates.extend(kept)
        all_rejected.extend(dropped)

    kept_count = write_jsonl(args.out, all_candidates)
    write_json(
        args.report,
        {
            "source": "git_commit",
            "repos_scanned": len(repos),
            "kept": kept_count,
            "rejected": len(all_rejected),
            "rejected_samples": all_rejected[:200],
        },
    )
    print(f"Git filter complete: repos={len(repos)}, kept={kept_count}, rejected={len(all_rejected)} -> {args.out}")
