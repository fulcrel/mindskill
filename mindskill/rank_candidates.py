"""Rank Stage-1 candidates across all sources by judgment, reasoning, and expression signal density."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from mindskill.common import load_jsonl, resolve_signal_keywords, signal_keyword_hits

DECISION_MARKERS: tuple[str, ...] = (
    "结论",
    "原则",
    "底线",
    "本质",
    "取舍",
    "权衡",
    "不建议",
    "不选",
    "否决",
    "反对",
    "误区",
    "反常识",
    "根因",
    "边界",
    "约束",
    "代价",
    "风险",
    "为什么",
    "对比",
    "方法论",
    "教训",
    "复盘",
    "principle",
    "trade-off",
    "tradeoff",
    "instead of",
    "disagree",
    "mistake",
    "lesson",
    "root cause",
    "boundary",
    "constraint",
    "why",
)

KNOWN_SOURCES: list[tuple[str, str]] = [
    ("TEXT_DOCS", "text_docs_candidates.jsonl"),
    ("TRANSCRIPTS", "transcript_candidates.jsonl"),
    ("OBSIDIAN", "obsidian_candidates.jsonl"),
    ("GIT_DOCS", "git_docs_candidates.jsonl"),
    ("GIT_COMMITS", "git_candidates.jsonl"),
    ("LARK_DOCS", "lark_docs_candidates.jsonl"),
    ("LARK_IM", "lark_im_candidates.jsonl"),
]


def decision_score(
    record: dict,
    signal_preset: str | None = None,
    keywords_file: Path | None = None,
) -> float:
    text = str(record.get("content") or record.get("my_content") or "")
    lowered = text.lower()
    chars = int(record.get("char_count") or len(text))

    if signal_preset is not None or keywords_file is not None:
        keywords = resolve_signal_keywords(signal_preset or "general", keywords_file)
        kw_count = len(signal_keyword_hits(text, keywords=keywords))
    else:
        kw_count = int(record.get("signal_keyword_count") or 0)

    marker_hits = sum(1 for m in DECISION_MARKERS if m in lowered)
    has_table = 1.5 if ("\n|---" in text or "\n| ---" in text) else 0.0
    has_headings = min(2.0, len(re.findall(r"(?m)^#{1,3}\s+", text)) * 0.25)

    if chars < 120:
        len_bonus = 0.0
    elif chars <= 8000:
        len_bonus = min(3.0, chars / 1500.0)
    else:
        len_bonus = 2.0

    return round(kw_count * 1.2 + marker_hits * 1.5 + has_table + has_headings + len_bonus, 2)


def discover_candidate_files(staging_dir: Path) -> list[tuple[str, Path]]:
    result: list[tuple[str, Path]] = []
    seen_names: set[str] = set()
    for label, filename in KNOWN_SOURCES:
        path = staging_dir / filename
        if path.exists():
            result.append((label, path))
            seen_names.add(filename)
    if staging_dir.exists():
        for path in sorted(staging_dir.glob("*_candidates.jsonl")):
            if path.name not in seen_names:
                label = path.stem.replace("_candidates", "").upper()
                result.append((label, path))
    return result


def summarize_source(
    path: Path,
    label: str,
    top_n: int = 12,
    signal_preset: str | None = None,
    keywords_file: Path | None = None,
) -> list[dict]:
    rows = load_jsonl(path)
    print(f"\n=== {label}: {len(rows)} candidates ({path.name}) ===")
    if not rows:
        return []

    if label in ("OBSIDIAN", "TEXT_DOCS"):
        buckets = Counter(r.get("path", "").split("/")[0] for r in rows)
        print("  folders:", dict(buckets.most_common(10)))
    elif label in ("GIT_DOCS", "GIT_COMMITS"):
        buckets = Counter(r.get("repo", "") for r in rows)
        print("  top repos:", dict(buckets.most_common(12)))
    elif label == "LARK_IM":
        buckets = Counter(r.get("chat_name", "") or r.get("chat_id", "") for r in rows)
        print("  top chats:", dict(buckets.most_common(10)))
    elif label == "TRANSCRIPTS":
        buckets = Counter(r.get("source_file", "") or r.get("conversation_id", "") for r in rows)
        print("  top transcripts:", dict(buckets.most_common(10)))

    scored = []
    for r in rows:
        item = dict(r)
        item["rank_score"] = decision_score(r, signal_preset=signal_preset, keywords_file=keywords_file)
        scored.append(item)

    scored.sort(key=lambda x: x["rank_score"], reverse=True)
    for item in scored[:top_n]:
        score = item["rank_score"]
        chars = item.get("char_count", 0)
        kw_n = item.get("signal_keyword_count", 0)
        title = (
            item.get("title")
            or item.get("path")
            or (str(item.get("content") or item.get("my_content") or "").splitlines()[0][:70])
        )
        prefix = item.get("repo") or item.get("chat_name") or item.get("source_file") or item.get("source")
        print(f"  score={score:5.1f} kw={kw_n:2d} chars={chars:5d} | [{prefix}] {title}")
    return scored[:top_n]


def rank_staging_dir(
    staging_dir: Path,
    top_n: int = 15,
    signal_preset: str | None = None,
    keywords_file: Path | None = None,
) -> dict[str, list[dict]]:
    shortlist: dict[str, list[dict]] = {}
    for label, path in discover_candidate_files(staging_dir):
        shortlist[label] = summarize_source(
            path,
            label,
            top_n=top_n,
            signal_preset=signal_preset,
            keywords_file=keywords_file,
        )
    return shortlist


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("rank", help="Rank Stage-1 candidates by judgment, reasoning, and expression signal density.")
    p.add_argument("--staging-dir", type=Path, default=Path("workspace/staging"))
    p.add_argument("--top", type=int, default=15)
    p.add_argument("--preset", choices=["general", "engineering"], default=None, help="Optionally re-score with a keyword preset")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--out", type=Path, default=None, help="Output shortlist JSON (default: <staging-dir>/shortlist_top.json)")
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    shortlist = rank_staging_dir(
        args.staging_dir,
        top_n=args.top,
        signal_preset=args.preset,
        keywords_file=args.keywords_file,
    )
    out_path = args.out or (args.staging_dir / "shortlist_top.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(shortlist, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved top shortlist -> {out_path}")
