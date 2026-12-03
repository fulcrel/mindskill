"""Stage-1 deterministic filter for generic Markdown/TXT articles, essays, books, and notes."""

from __future__ import annotations

import argparse
import re
from pathlib import Path

from mindskill.common import (
    content_hash,
    detect_secrets,
    extract_tags,
    link_char_ratio,
    parse_frontmatter,
    resolve_signal_keywords,
    signal_keyword_hits,
    write_json,
    write_jsonl,
)

DEFAULT_EXTENSIONS = (".md", ".markdown", ".txt")


def _collect_text_files(inputs: list[Path], extensions: tuple[str, ...]) -> list[tuple[Path, Path]]:
    """Return list of (base_root, file_path) tuples for files/directories."""
    ext_set = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in extensions}
    collected: list[tuple[Path, Path]] = []
    for entry in inputs:
        if entry.is_file():
            if entry.suffix.lower() in ext_set:
                collected.append((entry.parent, entry))
        elif entry.is_dir():
            for path in sorted(entry.rglob("*")):
                if path.is_file() and path.suffix.lower() in ext_set:
                    collected.append((entry, path))
    return collected


def filter_text_corpus(
    inputs: list[Path],
    target_authors: set[str] | None = None,
    require_author: bool = False,
    exclude_dirs: list[str] | None = None,
    exclude_tags: set[str] | None = None,
    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS,
    min_chars: int = 200,
    max_link_ratio: float = 0.45,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    exclude_dir_set = {d.strip("/").lower() for d in (exclude_dirs or [".git", ".obsidian", "clippings", "templates"])}
    exclude_tag_set = {t.lower() for t in (exclude_tags or {"clipping", "readwise", "excerpt", "ai-raw"})}
    author_set = {a.strip().lower() for a in (target_authors or set()) if a.strip()}
    keywords = resolve_signal_keywords(signal_preset, keywords_file)

    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for base_root, file_path in _collect_text_files(inputs, extensions):
        rel_path = file_path.relative_to(base_root)
        parts_lower = {p.lower() for p in rel_path.parts[:-1]}
        if parts_lower & exclude_dir_set:
            rejected.append({"path": str(rel_path), "reason": "excluded_dir"})
            continue

        try:
            raw_text = file_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError) as exc:
            rejected.append({"path": str(rel_path), "reason": f"read_error:{type(exc).__name__}"})
            continue

        meta, body = parse_frontmatter(raw_text)
        body_clean = body.strip()

        author = str(meta.get("author", "")).strip()
        if meta.get("clipped_from"):
            rejected.append({"path": str(rel_path), "reason": "external_source_frontmatter"})
            continue
        if meta.get("source"):
            if not (author and author_set and author.lower() in author_set):
                rejected.append({"path": str(rel_path), "reason": "external_source_frontmatter"})
                continue

        if require_author:
            if not author or (author_set and author.lower() not in author_set):
                rejected.append({"path": str(rel_path), "reason": f"missing_or_mismatched_author:{author or 'none'}"})
                continue
        elif author and author_set and author.lower() not in author_set:
            rejected.append({"path": str(rel_path), "reason": f"external_author:{author}"})
            continue

        tags = extract_tags(meta, body_clean)
        if tags & exclude_tag_set:
            rejected.append({"path": str(rel_path), "reason": f"excluded_tag:{sorted(tags & exclude_tag_set)}"})
            continue

        compact_len = len(re.sub(r"\s+", "", body_clean))
        if compact_len < min_chars:
            rejected.append({"path": str(rel_path), "reason": f"too_short:{compact_len}"})
            continue

        ratio = link_char_ratio(body_clean)
        if ratio > max_link_ratio:
            rejected.append({"path": str(rel_path), "reason": f"link_dump:{ratio:.2f}"})
            continue

        secret_hits = detect_secrets(body_clean)
        if secret_hits:
            rejected.append({"path": str(rel_path), "reason": f"secret_detected:{secret_hits}"})
            continue

        digest = content_hash(body_clean)
        if digest in seen_hashes:
            rejected.append({"path": str(rel_path), "reason": "duplicate_content"})
            continue
        seen_hashes.add(digest)

        kw_hits = signal_keyword_hits(body_clean, keywords=keywords)
        candidates.append(
            {
                "source": "text_doc",
                "path": str(rel_path),
                "title": str(meta.get("title") or file_path.stem),
                "author": author or None,
                "char_count": compact_len,
                "tags": sorted(tags),
                "signal_keywords": kw_hits,
                "signal_keyword_count": len(kw_hits),
                "content_hash": digest,
                "content": body_clean,
            }
        )

    return candidates, rejected


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "filter-texts",
        help="Filter Markdown/TXT articles, essays, books, or notes attributed to the target person.",
    )
    p.add_argument("--input", action="append", required=True, type=Path, help="File or directory to scan (repeatable)")
    p.add_argument("--author", action="append", default=None, help="Target author name allowed in frontmatter (repeatable)")
    p.add_argument(
        "--require-author",
        action="store_true",
        help="Require explicit frontmatter author matching --author (use when scanning mixed-author folders)",
    )
    p.add_argument("--exclude-dir", action="append", default=None, help="Directory name to exclude (repeatable)")
    p.add_argument("--exclude-tag", action="append", default=None, help="Tag to exclude (repeatable)")
    p.add_argument("--min-chars", type=int, default=200)
    p.add_argument("--max-link-ratio", type=float, default=0.45)
    p.add_argument("--preset", choices=["general", "engineering"], default="general")
    p.add_argument("--keywords-file", type=Path, default=None, help="Optional newline-delimited custom signal keywords")
    p.add_argument("--out", type=Path, default=Path("workspace/staging/text_docs_candidates.jsonl"))
    p.add_argument("--report", type=Path, default=Path("workspace/staging/text_docs_report.json"))
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    candidates, rejected = filter_text_corpus(
        inputs=args.input,
        target_authors=set(args.author) if args.author else None,
        require_author=args.require_author,
        exclude_dirs=args.exclude_dir,
        exclude_tags=set(args.exclude_tag) if args.exclude_tag else None,
        min_chars=args.min_chars,
        max_link_ratio=args.max_link_ratio,
        signal_preset=args.preset,
        keywords_file=args.keywords_file,
    )
    kept_count = write_jsonl(args.out, candidates)
    write_json(
        args.report,
        {
            "source": "text_doc",
            "inputs": [str(p) for p in args.input],
            "kept": kept_count,
            "rejected": len(rejected),
            "rejected_samples": rejected[:200],
        },
    )
    print(f"Text corpus filter complete: kept={kept_count}, rejected={len(rejected)} -> {args.out}")
