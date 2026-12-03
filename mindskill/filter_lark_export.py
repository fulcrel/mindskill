"""Stage-1 attribution & quality filter for exported Feishu/Lark IM messages and docs."""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

from mindskill.common import (
    NOISE_EXACT,
    URL_ONLY_RE,
    content_hash,
    detect_secrets,
    load_jsonl,
    resolve_signal_keywords,
    signal_keyword_hits,
    write_json,
    write_jsonl,
)

MENTION_RE = re.compile(r"@_user_\d+\s*")


def _sort_key_create_time(msg: dict) -> tuple[int, str]:
    raw = str(msg.get("create_time", "")).strip()
    if raw.isdigit():
        return (0, raw.zfill(20))
    return (1, raw)


def filter_lark_im(
    messages: list[dict],
    target_open_id: str | None = None,
    my_open_id: str | None = None,
    context_window_before: int = 2,
    min_chars: int = 40,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    subject_id = target_open_id or my_open_id
    if not subject_id:
        raise ValueError("target_open_id is required")

    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    by_chat: dict[str, list[dict]] = defaultdict(list)
    for msg in messages:
        by_chat[str(msg.get("chat_id", "unknown"))].append(msg)

    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for chat_id, chat_msgs in by_chat.items():
        chat_msgs.sort(key=_sort_key_create_time)
        for idx, msg in enumerate(chat_msgs):
            sender_id = str(msg.get("sender_id", ""))
            msg_id = str(msg.get("message_id", f"{chat_id}:{idx}"))
            if sender_id != subject_id:
                continue

            raw_text = str(msg.get("content", "")).strip()
            cleaned = MENTION_RE.sub("", raw_text).strip()

            if not cleaned or cleaned.lower() in NOISE_EXACT:
                rejected.append({"message_id": msg_id, "reason": "noise_acknowledgement"})
                continue
            if URL_ONLY_RE.match(cleaned):
                rejected.append({"message_id": msg_id, "reason": "url_only"})
                continue

            compact_len = len(re.sub(r"\s+", "", cleaned))
            kw_hits = signal_keyword_hits(cleaned, keywords=keywords)
            if compact_len < min_chars and not kw_hits:
                rejected.append({"message_id": msg_id, "reason": f"too_short_low_signal:{compact_len}"})
                continue

            secret_hits = detect_secrets(cleaned)
            if secret_hits:
                rejected.append({"message_id": msg_id, "reason": f"secret_detected:{secret_hits}"})
                continue

            digest = content_hash(cleaned)
            if digest in seen_hashes:
                rejected.append({"message_id": msg_id, "reason": "duplicate_content"})
                continue
            seen_hashes.add(digest)

            context_only: list[dict] = []
            start = max(0, idx - context_window_before)
            for prev in chat_msgs[start:idx]:
                prev_text = MENTION_RE.sub("", str(prev.get("content", "")).strip()).strip()
                if not prev_text or detect_secrets(prev_text):
                    continue
                context_only.append(
                    {
                        "role": "subject" if str(prev.get("sender_id", "")) == subject_id else "other_context_only",
                        "content": prev_text[:400],
                    }
                )

            candidates.append(
                {
                    "source": "lark_im",
                    "chat_id": chat_id,
                    "message_id": msg_id,
                    "create_time": msg.get("create_time"),
                    "char_count": compact_len,
                    "signal_keywords": kw_hits,
                    "signal_keyword_count": len(kw_hits),
                    "content_hash": digest,
                    "context_only": context_only,
                    "content": cleaned,
                }
            )

    return candidates, rejected


def filter_lark_docs(
    docs: list[dict],
    target_open_id: str | None = None,
    my_open_id: str | None = None,
    min_chars: int = 250,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    subject_id = target_open_id or my_open_id
    if not subject_id:
        raise ValueError("target_open_id is required")

    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for doc in docs:
        doc_id = str(doc.get("doc_token") or doc.get("id") or "unknown")
        owner_id = str(doc.get("owner_id", ""))
        if owner_id != subject_id:
            rejected.append({"doc_id": doc_id, "reason": "not_target_owner"})
            continue

        content = str(doc.get("content", "")).strip()
        compact_len = len(re.sub(r"\s+", "", content))
        if compact_len < min_chars:
            rejected.append({"doc_id": doc_id, "reason": f"too_short:{compact_len}"})
            continue

        secret_hits = detect_secrets(content)
        if secret_hits:
            rejected.append({"doc_id": doc_id, "reason": f"secret_detected:{secret_hits}"})
            continue

        digest = content_hash(content)
        if digest in seen_hashes:
            rejected.append({"doc_id": doc_id, "reason": "duplicate_content"})
            continue
        seen_hashes.add(digest)

        kw_hits = signal_keyword_hits(content, keywords=keywords)
        candidates.append(
            {
                "source": "lark_doc",
                "doc_id": doc_id,
                "title": str(doc.get("title", "")),
                "char_count": compact_len,
                "signal_keywords": kw_hits,
                "signal_keyword_count": len(kw_hits),
                "content_hash": digest,
                "content": content,
            }
        )

    return candidates, rejected


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("filter-lark", help="Filter exported Lark/Feishu IM or Doc JSONL strictly to the target person.")
    p.add_argument("--mode", choices=["im", "doc"], required=True)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument(
        "--target-id",
        "--my-open-id",
        dest="target_id",
        required=True,
        help="Exact Feishu/Lark open_id (ou_...) of the target person",
    )
    p.add_argument("--min-chars", type=int, default=None)
    p.add_argument("--context-window", type=int, default=2)
    p.add_argument("--preset", choices=["general", "engineering"], default="general")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--report", type=Path, required=True)
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    records = load_jsonl(args.input)
    if args.mode == "im":
        kept, dropped = filter_lark_im(
            records,
            target_open_id=args.target_id,
            context_window_before=args.context_window,
            min_chars=args.min_chars if args.min_chars is not None else 40,
            signal_preset=args.preset,
            keywords_file=args.keywords_file,
        )
    else:
        kept, dropped = filter_lark_docs(
            records,
            target_open_id=args.target_id,
            min_chars=args.min_chars if args.min_chars is not None else 250,
            signal_preset=args.preset,
            keywords_file=args.keywords_file,
        )

    kept_count = write_jsonl(args.out, kept)
    write_json(
        args.report,
        {
            "source": f"lark_{args.mode}",
            "kept": kept_count,
            "rejected": len(dropped),
            "rejected_samples": dropped[:200],
        },
    )
    print(f"Lark {args.mode} filter complete: kept={kept_count}, rejected={len(dropped)} -> {args.out}")
