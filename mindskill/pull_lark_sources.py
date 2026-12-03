"""Optional read-only puller for target-authored Feishu/Lark docs and IM messages via lark-cli."""

from __future__ import annotations

import argparse
import json
import os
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
from mindskill.filter_lark_export import filter_lark_im

TAG_RE = re.compile(r"<[^>]+>")
LOW_VALUE_TITLE_TERMS = ("会议纪要", "周报", "日报", "待办", "面试", "排期表", "请假", "报销", "首页", "新人入职")


def run_lark_json(args: list[str], timeout_s: int = 30, no_proxy: bool = True) -> dict | None:
    env = os.environ.copy()
    if no_proxy:
        env["LARK_CLI_NO_PROXY"] = "1"
    else:
        env["LARK_CLI_NO_PROXY_WARN"] = "1"
    try:
        proc = subprocess.run(
            ["lark-cli", *args],
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": {"type": "timeout", "message": f"command timed out after {timeout_s}s"}}

    stdout = proc.stdout.strip()
    if not stdout:
        return {"ok": False, "error": {"type": "empty_output", "message": proc.stderr.strip()[:300]}}
    try:
        return json.loads(stdout)
    except json.JSONDecodeError:
        return {"ok": False, "error": {"type": "json_decode_error", "message": stdout[:300]}}


def search_docs_paginated(base_args: list[str], max_pages: int = 4, no_proxy: bool = True) -> tuple[list[dict], list[dict]]:
    items: list[dict] = []
    errors: list[dict] = []
    page_token: str | None = None

    for _ in range(max_pages):
        cmd = [*base_args, "--page-size", "20", "--format", "json"]
        if page_token:
            cmd.extend(["--page-token", page_token])
        res = run_lark_json(cmd, timeout_s=30, no_proxy=no_proxy)
        if not res or not res.get("ok"):
            errors.append({"cmd": " ".join(cmd[:6]), "error": (res or {}).get("error")})
            break
        data = res.get("data") or {}
        batch = data.get("results") or data.get("entities") or data.get("items") or []
        if isinstance(batch, list):
            items.extend(batch)
        has_more = bool(data.get("has_more"))
        page_token = data.get("page_token")
        if not has_more or not page_token:
            break

    return items, errors


def extract_doc_ref(item: dict) -> dict:
    meta = item.get("result_meta") or item
    title_raw = str(item.get("title_highlighted") or meta.get("title") or meta.get("name") or "")
    title = TAG_RE.sub("", title_raw).strip()
    return {
        "token": str(meta.get("token") or meta.get("obj_token") or meta.get("doc_token") or ""),
        "url": str(meta.get("url") or ""),
        "title": title,
        "doc_type": str(meta.get("doc_types") or item.get("entity_type") or ""),
        "owner_id": str(meta.get("owner_id") or ""),
        "update_time_iso": str(meta.get("update_time_iso") or ""),
    }


def title_signal_priority(title: str, keywords: tuple[str, ...]) -> int:
    t = title.lower()
    if any(k in t for k in LOW_VALUE_TITLE_TERMS):
        return -1
    return 1 if any(k.lower() in t for k in keywords) else 0


def pull_lark_docs(
    target_open_id: str,
    space_ids: list[str],
    created_by_me: bool = False,
    query: str | None = None,
    max_fetch: int = 50,
    min_chars: int = 250,
    no_proxy: bool = True,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], dict]:
    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    raw_items: list[dict] = []
    errors: list[dict] = []

    use_created_by_me = created_by_me or (not space_ids and not query)

    if space_ids:
        wiki_cmd = [
            "drive", "+search", "--as", "user",
            "--doc-types", "wiki,docx,doc",
            "--space-ids", ",".join(space_ids),
            "--sort", "edit_time",
        ]
        if use_created_by_me:
            wiki_cmd.append("--created-by-me")
        if query:
            wiki_cmd.extend(["--query", query])
        wiki_items, wiki_errs = search_docs_paginated(wiki_cmd, max_pages=5, no_proxy=no_proxy)
        raw_items.extend(wiki_items)
        errors.extend(wiki_errs)

    if use_created_by_me or query:
        drive_cmd = ["drive", "+search", "--as", "user", "--doc-types", "docx,doc", "--sort", "edit_time"]
        if use_created_by_me:
            drive_cmd.append("--created-by-me")
        if query:
            drive_cmd.extend(["--query", query])
        drive_items, drive_errs = search_docs_paginated(drive_cmd, max_pages=5, no_proxy=no_proxy)
        raw_items.extend(drive_items)
        errors.extend(drive_errs)

    deduped_refs: list[dict] = []
    seen_tokens: set[str] = set()
    skipped_not_owner = 0
    for item in raw_items:
        ref = extract_doc_ref(item)
        key = ref["token"] or ref["url"]
        if not key or key in seen_tokens:
            continue
        if ref["owner_id"] and ref["owner_id"] != target_open_id:
            skipped_not_owner += 1
            continue
        seen_tokens.add(key)
        deduped_refs.append(ref)

    prioritized = sorted(
        deduped_refs,
        key=lambda r: (title_signal_priority(r["title"], keywords), r["update_time_iso"]),
        reverse=True,
    )

    candidates: list[dict] = []
    rejected: list[dict] = []
    seen_hashes: set[str] = set()

    for ref in prioritized[:max_fetch]:
        target = ref["url"] or ref["token"]
        res = run_lark_json(
            ["docs", "+fetch", "--doc", target, "--doc-format", "markdown", "--as", "user", "--format", "json"],
            timeout_s=30,
            no_proxy=no_proxy,
        )
        if not res or not res.get("ok"):
            rejected.append({"target": target, "title": ref["title"], "reason": f"fetch_failed:{(res or {}).get('error')}"})
            continue
        doc_obj = (res.get("data") or {}).get("document") or (res.get("data") or {})
        content = str(doc_obj.get("content") or doc_obj.get("markdown") or "").strip()
        compact_len = len(re.sub(r"\s+", "", content))
        if compact_len < min_chars:
            rejected.append({"target": target, "title": ref["title"], "reason": f"too_short:{compact_len}"})
            continue
        secret_hits = detect_secrets(content)
        if secret_hits:
            rejected.append({"target": target, "title": ref["title"], "reason": f"secret_detected:{secret_hits}"})
            continue
        digest = content_hash(content)
        if digest in seen_hashes:
            rejected.append({"target": target, "title": ref["title"], "reason": "duplicate_content"})
            continue
        seen_hashes.add(digest)
        kw_hits = signal_keyword_hits(content, keywords=keywords)
        candidates.append(
            {
                "source": "lark_doc",
                "doc_token": ref["token"],
                "url": ref["url"],
                "title": ref["title"],
                "doc_type": ref["doc_type"],
                "update_time_iso": ref["update_time_iso"],
                "char_count": compact_len,
                "signal_keywords": kw_hits,
                "signal_keyword_count": len(kw_hits),
                "content_hash": digest,
                "content": content,
            }
        )

    report = {
        "source": "lark_doc",
        "discovered_unique": len(deduped_refs),
        "skipped_not_owner": skipped_not_owner,
        "attempted_fetch": min(len(prioritized), max_fetch),
        "kept": len(candidates),
        "rejected": len(rejected),
        "search_errors": errors,
        "rejected_samples": rejected[:100],
    }
    return candidates, report


def pull_lark_im_from_chats(
    target_open_id: str,
    max_chats: int = 20,
    msgs_per_chat: int = 50,
    min_chars: int = 35,
    no_proxy: bool = True,
    signal_preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[list[dict], dict]:
    keywords = resolve_signal_keywords(signal_preset, keywords_file)
    chat_res = run_lark_json(
        ["im", "+chat-list", "--as", "user", "--exclude-muted", "--page-size", "50", "--format", "json"],
        timeout_s=30,
        no_proxy=no_proxy,
    )
    if not chat_res or not chat_res.get("ok"):
        return [], {"source": "lark_im", "kept": 0, "rejected": 0, "errors": [(chat_res or {}).get("error")]}

    data = chat_res.get("data") or {}
    chats = data.get("chats") or data.get("items") or []

    def chat_priority(c: dict) -> int:
        name = str(c.get("name") or "").lower()
        return 1 if any(w.lower() in name for w in keywords) else 0

    chats_sorted = sorted(chats, key=chat_priority, reverse=True)[:max_chats]
    normalized_msgs: list[dict] = []
    chat_names: dict[str, str] = {}
    errors: list[dict] = []

    for chat in chats_sorted:
        cid = str(chat.get("chat_id") or "")
        cname = str(chat.get("name") or "")
        if not cid:
            continue
        chat_names[cid] = cname
        mres = run_lark_json(
            ["im", "+chat-messages-list", "--as", "user", "--chat-id", cid, "--no-reactions", "--page-size", str(msgs_per_chat), "--format", "json"],
            timeout_s=25,
            no_proxy=no_proxy,
        )
        if not mres or not mres.get("ok"):
            errors.append({"chat_id": cid, "chat_name": cname, "error": (mres or {}).get("error")})
            continue
        mdata = mres.get("data") or {}
        raw_msgs = mdata.get("messages") or mdata.get("items") or []
        for msg in raw_msgs:
            sender = msg.get("sender") or {}
            sender_id = str(sender.get("id") or msg.get("sender_id") or "")
            content = msg.get("content") or msg.get("text") or ""
            if isinstance(content, dict):
                content = str(content.get("text") or json.dumps(content, ensure_ascii=False))
            normalized_msgs.append(
                {
                    "chat_id": cid,
                    "message_id": str(msg.get("message_id") or ""),
                    "sender_id": sender_id,
                    "create_time": str(msg.get("create_time") or "0"),
                    "content": str(content),
                }
            )

    kept, rejected = filter_lark_im(
        normalized_msgs,
        target_open_id=target_open_id,
        context_window_before=2,
        min_chars=min_chars,
        signal_preset=signal_preset,
        keywords_file=keywords_file,
    )
    for item in kept:
        item["chat_name"] = chat_names.get(item["chat_id"], "")

    report = {
        "source": "lark_im",
        "chats_discovered": len(chats),
        "chats_scanned": len(chats_sorted),
        "raw_messages_scanned": len(normalized_msgs),
        "kept": len(kept),
        "rejected": len(rejected),
        "errors": errors[:50],
        "rejected_samples": rejected[:100],
    }
    return kept, report


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("pull-lark", help="Pull target-authored Feishu/Lark docs and IM signals via lark-cli.")
    p.add_argument("--target-id", "--my-open-id", dest="target_id", required=True, help="Target person's Feishu/Lark open_id (ou_...)")
    p.add_argument("--space-id", action="append", default=[])
    p.add_argument("--query", default=None, help="Optional search keyword when pulling docs in shared spaces")
    p.add_argument("--created-by-me", action="store_true", help="Restrict doc search to items created by the logged-in user")
    p.add_argument("--max-docs", type=int, default=45)
    p.add_argument("--max-chats", type=int, default=20)
    p.add_argument("--im-only", action="store_true")
    p.add_argument("--use-proxy", action="store_true")
    p.add_argument("--preset", choices=["general", "engineering"], default="general")
    p.add_argument("--keywords-file", type=Path, default=None)
    p.add_argument("--staging-dir", type=Path, default=Path("workspace/staging"))
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    no_proxy = not args.use_proxy
    if not args.im_only:
        doc_candidates, doc_report = pull_lark_docs(
            target_open_id=args.target_id,
            space_ids=args.space_id,
            created_by_me=args.created_by_me,
            query=args.query,
            max_fetch=args.max_docs,
            no_proxy=no_proxy,
            signal_preset=args.preset,
            keywords_file=args.keywords_file,
        )
        write_jsonl(args.staging_dir / "lark_docs_candidates.jsonl", doc_candidates)
        write_json(args.staging_dir / "lark_docs_report.json", doc_report)
        print(
            f"Lark docs: discovered={doc_report['discovered_unique']}, "
            f"kept={doc_report['kept']}, rejected={doc_report['rejected']}"
        )

    im_candidates, im_report = pull_lark_im_from_chats(
        target_open_id=args.target_id,
        max_chats=args.max_chats,
        no_proxy=no_proxy,
        signal_preset=args.preset,
        keywords_file=args.keywords_file,
    )
    write_jsonl(args.staging_dir / "lark_im_candidates.jsonl", im_candidates)
    write_json(args.staging_dir / "lark_im_report.json", im_report)
    print(
        f"Lark IM: chats_scanned={im_report.get('chats_scanned', 0)}, "
        f"kept={im_report['kept']}, rejected={im_report['rejected']}, errors={len(im_report.get('errors', []))}"
    )
