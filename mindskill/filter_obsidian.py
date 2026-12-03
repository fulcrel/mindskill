"""Stage-1 deterministic filter for Obsidian Markdown notes attributed to a target person."""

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


def filter_obsidian_vault(
    vault_root: Path,
    include_dirs: list[str] | None = None,
    exclude_dirs: list[str] | None = None,
    exclude_tags: set[str] | None = None,
    target_authors: set[str] | None = None,
    self_authors: set[str] | None = None,
    min_chars: int = 200,
    max_link_ratio: float = 0.45,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    exclude_dir_set = {d.strip("/").lower() for d in (exclude_dirs or [".obsidian", "clippings", "templates"])}
    exclude_tag_set = {t.lower() for t in (exclude_tags or {"clipping", "readwise", "excerpt", "ai-raw"})}
    merged_authors = set(target_authors or set()) | set(self_authors or set())
    author_set = {a.strip().lower() for a in merged_authors if a.strip()}
    keywords = resolve_signal_keywords(signal_preset, keywords_file)

    roots = [vault_root / rel for rel in include_dirs] if include_dirs else [vault_root]
    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for scan_root in roots:
        if not scan_root.exists():
            rejected.append({"path": str(scan_root), "reason": "include_dir_not_found"})
            continue

        for md_path in sorted(scan_root.rglob("*.md")):
            rel_path = md_path.relative_to(vault_root)
            parts_lower = {p.lower() for p in rel_path.parts[:-1]}
            if parts_lower & exclude_dir_set:
                rejected.append({"path": str(rel_path), "reason": "excluded_dir"})
                continue

            try:
                raw_text = md_path.read_text(encoding="utf-8")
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
            if author and author.lower() not in author_set:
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
                    "source": "obsidian",
                    "path": str(rel_path),
                    "title": str(meta.get("title") or md_path.stem),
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
    p = subparsers.add_parser("filter-obsidian", help="Filter high-signal Obsidian notes attributed to the target person.")
    p.add_argument("--vault", required=True, type=Path, help="Path to Obsidian vault root")
    p.add_argument("--include-dir", action="append", default=None, help="Relative subdirectory to scan (repeatable)")
    p.add_argument("--exclude-dir", action="append", default=None, help="Directory name to exclude (repeatable)")
    p.add_argument("--exclude-tag", action="append", default=None, help="Tag to exclude (repeatable)")
    p.add_argument(
        "--author",
        "--self-author",
        dest="author",
        action="append",
        default=None,
        help="Target author name allowed in frontmatter (repeatable)",
    )
    p.add_argument("--min-chars", type=int, default=200)
    p.add_argument("--max-link-ratio", type=float, default=0.45)
    p.add_argument("--preset", choices=["general", "engineering"], default="general")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("workspace/staging/obsidian_candidates.jsonl"))
    p.add_argument("--report", type=Path, default=Path("workspace/staging/obsidian_report.json"))
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    candidates, rejected = filter_obsidian_vault(
        vault_root=args.vault,
        include_dirs=args.include_dir,
        exclude_dirs=args.exclude_dir,
        exclude_tags=set(args.exclude_tag) if args.exclude_tag else None,
        target_authors=set(args.author) if args.author else None,
        min_chars=args.min_chars,
        max_link_ratio=args.max_link_ratio,
        signal_preset=args.preset,
        keywords_file=args.keywords_file,
    )
    kept_count = write_jsonl(args.out, candidates)
    write_json(
        args.report,
        {
            "source": "obsidian",
            "vault": str(args.vault),
            "kept": kept_count,
            "rejected": len(rejected),
            "rejected_samples": rejected[:200],
        },
    )
    print(f"Obsidian filter complete: kept={kept_count}, rejected={len(rejected)} -> {args.out}")
