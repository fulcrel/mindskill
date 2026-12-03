"""Stage-1 speaker-verified filter for interviews, podcasts, lectures, and generic chat transcripts."""

from __future__ import annotations

import argparse
import json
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

# Matches common transcript lines:
#   [00:12:34] Speaker Name: utterance
#   **Speaker Name**: utterance
#   Speaker Name：utterance
SPEAKER_LINE_RE = re.compile(
    r"^\s*(?:\[\d{1,2}:\d{2}(?::\d{2})?\]\s*)?"
    r"(?:\*\*)?([^\n:：\*]{1,40})(?:\*\*)?\s*[:：]\s*(.*)$"
)


def parse_text_transcript(text: str, source_name: str = "transcript") -> list[dict]:
    """Parse plain-text or Markdown speaker-attributed transcript into ordered turns."""
    turns: list[dict] = []
    current_speaker: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        nonlocal current_speaker, current_lines
        if current_speaker is not None:
            content = "\n".join(current_lines).strip()
            if content:
                turns.append(
                    {
                        "conversation_id": source_name,
                        "turn_index": len(turns),
                        "speaker": current_speaker,
                        "content": content,
                    }
                )
        current_speaker = None
        current_lines = []

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            if current_speaker is not None and current_lines:
                current_lines.append("")
            continue
        # Avoid mistaking URLs or markdown headings for speaker labels
        if line.lstrip().startswith(("#", "http://", "https://", "-", "* ", ">")):
            if current_speaker is not None:
                current_lines.append(line.strip())
            continue
        match = SPEAKER_LINE_RE.match(line)
        if match:
            candidate_speaker = match.group(1).strip()
            rest = match.group(2).strip()
            # Reject likely URLs or key-value metadata inside body text
            if "http" in candidate_speaker.lower() or len(candidate_speaker.split()) > 5:
                if current_speaker is not None:
                    current_lines.append(line.strip())
                continue
            flush()
            current_speaker = candidate_speaker
            if rest:
                current_lines.append(rest)
        elif current_speaker is not None:
            current_lines.append(line.strip())

    flush()
    return turns


def load_transcript_turns(inputs: list[Path], fmt: str = "auto") -> list[dict]:
    files: list[Path] = []
    for entry in inputs:
        if entry.is_file():
            files.append(entry)
        elif entry.is_dir():
            for path in sorted(entry.rglob("*")):
                if path.is_file() and path.suffix.lower() in {".txt", ".md", ".markdown", ".jsonl"}:
                    files.append(path)

    turns: list[dict] = []
    for path in files:
        mode = fmt
        if mode == "auto":
            mode = "jsonl" if path.suffix.lower() == ".jsonl" else "text"
        if mode == "jsonl":
            rows = load_jsonl(path)
            for idx, row in enumerate(rows):
                speaker = str(
                    row.get("speaker")
                    or row.get("author")
                    or row.get("sender")
                    or row.get("name")
                    or ""
                ).strip()
                content = str(row.get("content") or row.get("text") or "").strip()
                conv_id = str(row.get("conversation_id") or row.get("session_id") or row.get("chat_id") or path.stem)
                if speaker and content:
                    turns.append(
                        {
                            "conversation_id": conv_id,
                            "turn_index": row.get("turn_index", idx),
                            "timestamp": row.get("timestamp") or row.get("create_time"),
                            "speaker": speaker,
                            "content": content,
                            "source_file": path.name,
                        }
                    )
        else:
            raw = path.read_text(encoding="utf-8")
            parsed = parse_text_transcript(raw, source_name=path.stem)
            for turn in parsed:
                turn["source_file"] = path.name
            turns.extend(parsed)
    return turns


def _speaker_matches(speaker: str, target_speakers: list[str]) -> bool:
    s_lower = speaker.strip().lower()
    return any(t.strip().lower() == s_lower or t.strip().lower() in s_lower for t in target_speakers if t.strip())


def filter_transcript_turns(
    turns: list[dict],
    target_speakers: list[str],
    context_window_before: int = 2,
    min_chars: int = 40,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], list[dict]]:
    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    by_conv: dict[str, list[dict]] = defaultdict(list)
    for turn in turns:
        by_conv[str(turn.get("conversation_id", "default"))].append(turn)

    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for conv_id, conv_turns in by_conv.items():
        for idx, turn in enumerate(conv_turns):
            speaker = str(turn.get("speaker", "")).strip()
            turn_id = f"{conv_id}:{turn.get('turn_index', idx)}"
            if not _speaker_matches(speaker, target_speakers):
                continue

            cleaned = str(turn.get("content", "")).strip()
            if not cleaned or cleaned.lower() in NOISE_EXACT:
                rejected.append({"turn_id": turn_id, "reason": "noise_acknowledgement"})
                continue
            if URL_ONLY_RE.match(cleaned):
                rejected.append({"turn_id": turn_id, "reason": "url_only"})
                continue

            compact_len = len(re.sub(r"\s+", "", cleaned))
            kw_hits = signal_keyword_hits(cleaned, keywords=keywords)
            if compact_len < min_chars and not kw_hits:
                rejected.append({"turn_id": turn_id, "reason": f"too_short_low_signal:{compact_len}"})
                continue

            secret_hits = detect_secrets(cleaned)
            if secret_hits:
                rejected.append({"turn_id": turn_id, "reason": f"secret_detected:{secret_hits}"})
                continue

            digest = content_hash(cleaned)
            if digest in seen_hashes:
                rejected.append({"turn_id": turn_id, "reason": "duplicate_content"})
                continue
            seen_hashes.add(digest)

            context_only: list[dict] = []
            start = max(0, idx - context_window_before)
            for prev in conv_turns[start:idx]:
                prev_text = str(prev.get("content", "")).strip()
                if not prev_text or detect_secrets(prev_text):
                    continue
                prev_speaker = str(prev.get("speaker", "")).strip()
                context_only.append(
                    {
                        "role": "subject" if _speaker_matches(prev_speaker, target_speakers) else "other_context_only",
                        "speaker": prev_speaker,
                        "content": prev_text[:400],
                    }
                )

            candidates.append(
                {
                    "source": "transcript",
                    "conversation_id": conv_id,
                    "source_file": turn.get("source_file", conv_id),
                    "turn_id": turn_id,
                    "speaker": speaker,
                    "timestamp": turn.get("timestamp"),
                    "char_count": compact_len,
                    "signal_keywords": kw_hits,
                    "signal_keyword_count": len(kw_hits),
                    "content_hash": digest,
                    "context_only": context_only,
                    "content": cleaned,
                }
            )

    return candidates, rejected


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "filter-transcript",
        help="Extract a target speaker's utterances from interviews, podcasts, or chat logs (isolating others as context_only).",
    )
    p.add_argument("--input", action="append", required=True, type=Path, help="Transcript file or directory (repeatable)")
    p.add_argument("--speaker", action="append", required=True, help="Target speaker name/label to extract (repeatable)")
    p.add_argument("--format", choices=["auto", "text", "jsonl"], default="auto")
    p.add_argument("--context-window", type=int, default=2)
    p.add_argument("--min-chars", type=int, default=40)
    p.add_argument("--preset", choices=["general", "engineering"], default="general")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("workspace/staging/transcript_candidates.jsonl"))
    p.add_argument("--report", type=Path, default=Path("workspace/staging/transcript_report.json"))
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    turns = load_transcript_turns(args.input, fmt=args.format)
    kept, dropped = filter_transcript_turns(
        turns,
        target_speakers=args.speaker,
        context_window_before=args.context_window,
        min_chars=args.min_chars,
        signal_preset=args.preset,
        keywords_file=args.keywords_file,
    )
    kept_count = write_jsonl(args.out, kept)
    write_json(
        args.report,
        {
            "source": "transcript",
            "inputs": [str(p) for p in args.input],
            "target_speakers": args.speaker,
            "total_turns_parsed": len(turns),
            "kept": kept_count,
            "rejected": len(dropped),
            "rejected_samples": dropped[:200],
        },
    )
    print(f"Transcript filter complete: turns={len(turns)}, kept={kept_count}, rejected={len(dropped)} -> {args.out}")
