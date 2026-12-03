"""Extract primary-authored Markdown docs from Git repos for a target person."""

from __future__ import annotations

import argparse
import re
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
from mindskill.filter_git import resolve_repos

EXCLUDE_PATH_PARTS = {
    ".git",
    "node_modules",
    "vendor",
    "target",
    "dist",
    "build",
    ".venv",
    "__pycache__",
}
EXCLUDE_FILENAMES = {
    "changelog.md",
    "license.md",
    "code_of_conduct.md",
    "contributing.md",
}


def file_author_stats(repo: Path, rel_file: str, author_patterns: list[str]) -> tuple[int, int, bool]:
    proc = subprocess.run(
        ["git", "-C", str(repo), "log", "--no-renames", "--format=%an|%ae", "--", rel_file],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return 0, 0, False
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if not lines:
        return 0, 0, False
    patterns = [p.lower() for p in author_patterns]
    matched = sum(1 for line in lines if any(p in line.lower() for p in patterns))
    creator_matched = any(p in lines[-1].lower() for p in patterns)
    return matched, len(lines), creator_matched


def extract_git_docs(
    repos: list[Path],
    author_patterns: list[str],
    min_chars: int = 300,
    min_author_ratio: float = 0.6,
    signal_preset: str = "engineering",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for repo in repos:
        if not (repo / ".git").exists():
            continue
        for md_path in sorted(repo.rglob("*.md")):
            rel = md_path.relative_to(repo)
            if any(part.lower() in EXCLUDE_PATH_PARTS for part in rel.parts[:-1]):
                continue
            if md_path.name.lower() in EXCLUDE_FILENAMES:
                continue

            matched, total, creator_matched = file_author_stats(repo, str(rel), author_patterns)
            if total == 0:
                continue
            ratio = matched / total
            if ratio < min_author_ratio and not (creator_matched and ratio >= 0.5):
                rejected.append(
                    {
                        "repo": repo.name,
                        "path": str(rel),
                        "reason": f"not_primary_author:{matched}/{total}",
                    }
                )
                continue

            try:
                text = md_path.read_text(encoding="utf-8").strip()
            except (UnicodeDecodeError, OSError) as exc:
                rejected.append({"repo": repo.name, "path": str(rel), "reason": f"read_error:{type(exc).__name__}"})
                continue

            compact_len = len(re.sub(r"\s+", "", text))
            if compact_len < min_chars:
                rejected.append({"repo": repo.name, "path": str(rel), "reason": f"too_short:{compact_len}"})
                continue

            secret_hits = detect_secrets(text)
            if secret_hits:
                rejected.append({"repo": repo.name, "path": str(rel), "reason": f"secret_detected:{secret_hits}"})
                continue

            digest = content_hash(text)
            if digest in seen_hashes:
                rejected.append({"repo": repo.name, "path": str(rel), "reason": "duplicate_content"})
                continue
            seen_hashes.add(digest)

            kw_hits = signal_keyword_hits(text, keywords=keywords)
            candidates.append(
                {
                    "source": "git_doc",
                    "repo": repo.name,
                    "path": str(rel),
                    "author_commits": f"{matched}/{total}",
                    "creator_matched": creator_matched,
                    "char_count": compact_len,
                    "signal_keywords": kw_hits,
                    "signal_keyword_count": len(kw_hits),
                    "content_hash": digest,
                    "content": text,
                }
            )

    return candidates, rejected


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("filter-git-docs", help="Extract primary-authored Markdown docs from Git repos.")
    p.add_argument("--repo", action="append", required=True, type=Path, help="Git repo or parent folder (repeatable)")
    p.add_argument("--author", action="append", required=True, help="Target author name/email substring (repeatable)")
    p.add_argument("--min-chars", type=int, default=300)
    p.add_argument("--min-author-ratio", type=float, default=0.6)
    p.add_argument("--preset", choices=["general", "engineering"], default="engineering")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("workspace/staging/git_docs_candidates.jsonl"))
    p.add_argument("--report", type=Path, default=Path("workspace/staging/git_docs_report.json"))
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    repos = resolve_repos(args.repo)
    kept, dropped = extract_git_docs(
        repos,
        author_patterns=args.author,
        min_chars=args.min_chars,
        min_author_ratio=args.min_author_ratio,
        signal_preset=args.preset,
        keywords_file=args.keywords_file,
    )
    kept_count = write_jsonl(args.out, kept)
    write_json(
        args.report,
        {
            "source": "git_doc",
            "repos_scanned": len(repos),
            "kept": kept_count,
            "rejected": len(dropped),
            "rejected_samples": dropped[:200],
        },
    )
    print(f"Git docs filter complete: repos={len(repos)}, kept={kept_count}, rejected={len(dropped)} -> {args.out}")
