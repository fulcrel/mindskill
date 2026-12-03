"""Shared helpers for attribution verification, signal presets, frontmatter parsing, secret checks, and I/O."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("openai_or_dashscope_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b")),
    ("lark_secret_or_token", re.compile(r"\b(?:cli_[a-z0-9]{12,}|t-[a-z0-9]{20,}|u-[a-z0-9]{20,})\b")),
    (
        "generic_secret_assignment",
        re.compile(
            r"(?i)\b(?:api_key|app_secret|access_token|secret_key|password)\s*[:=]\s*['\"]?[A-Za-z0-9_\-/.+=]{12,}"
        ),
    ),
]

GENERAL_SIGNAL_KEYWORDS: tuple[str, ...] = (
    "原则",
    "底线",
    "本质",
    "核心",
    "前提",
    "假设",
    "取舍",
    "权衡",
    "代价",
    "风险",
    "边界",
    "约束",
    "为什么",
    "不建议",
    "不要",
    "反对",
    "误区",
    "反常识",
    "结论",
    "判断",
    "标准",
    "方法论",
    "复盘",
    "教训",
    "根因",
    "逻辑",
    "对比",
    "优先",
    "长期",
    "短期",
    "关键",
    "策略",
    "框架",
    "视角",
    "principle",
    "trade-off",
    "tradeoff",
    "first principle",
    "assumption",
    "constraint",
    "boundary",
    "framework",
    "mental model",
    "heuristic",
    "anti-pattern",
    "instead of",
    "disagree",
    "mistake",
    "lesson",
    "root cause",
    "why",
    "strategy",
    "priority",
)

ENGINEERING_EXTRA_KEYWORDS: tuple[str, ...] = (
    "架构",
    "方案",
    "一致性",
    "幂等",
    "超时",
    "回滚",
    "隔离",
    "吞吐",
    "延迟",
    "单点",
    "瓶颈",
    "重构",
    "迁移",
    "兼容",
    "评审",
    "反模式",
    "adr",
    "rfc",
    "idempotent",
    "timeout",
    "rollback",
    "latency",
    "throughput",
)

SIGNAL_PRESETS: dict[str, tuple[str, ...]] = {
    "general": GENERAL_SIGNAL_KEYWORDS,
    "engineering": GENERAL_SIGNAL_KEYWORDS + ENGINEERING_EXTRA_KEYWORDS,
}

NOISE_EXACT: set[str] = {
    "收到",
    "好的",
    "好",
    "ok",
    "okay",
    "roger",
    "明白",
    "了解",
    "辛苦",
    "谢谢",
    "感谢",
    "赞",
    "可以",
    "没问题",
    "行",
    "嗯",
    "嗯嗯",
    "是的",
    "对",
    "对的",
    "哈哈",
    "哈哈哈",
    "yes",
    "no",
    "sure",
    "thanks",
    "thank you",
    "got it",
    "sounds good",
    "+1",
}

URL_ONLY_RE = re.compile(r"^\s*(https?://\S+\s*)+$")
FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
URL_OR_WIKILINK_RE = re.compile(r"https?://\S+|\[\[[^\]]+\]\]|\[[^\]]+\]\([^)]+\)")


def resolve_signal_keywords(
    preset: str = "general",
    keywords_file: Path | None = None,
) -> tuple[str, ...]:
    if preset not in SIGNAL_PRESETS:
        raise ValueError(f"Unknown signal preset '{preset}'. Expected one of: {sorted(SIGNAL_PRESETS)}")
    words: list[str] = list(SIGNAL_PRESETS[preset])
    if keywords_file is not None:
        if not keywords_file.exists():
            raise FileNotFoundError(f"Keywords file not found: {keywords_file}")
        for raw_line in keywords_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            words.append(line.lower())
    seen: set[str] = set()
    deduped: list[str] = []
    for w in words:
        key = w.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(w)
    return tuple(deduped)


def content_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def detect_secrets(text: str) -> list[str]:
    hits: list[str] = []
    for name, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            hits.append(name)
    return hits


def signal_keyword_hits(text: str, keywords: Iterable[str] | None = None) -> list[str]:
    lowered = text.lower()
    active = GENERAL_SIGNAL_KEYWORDS if keywords is None else keywords
    return [kw for kw in active if kw.lower() in lowered]


def parse_frontmatter(text: str) -> tuple[dict[str, object], str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text

    raw_yaml = match.group(1)
    body = text[match.end() :]
    meta: dict[str, object] = {}
    current_list_key: str | None = None

    for line in raw_yaml.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("- ") and current_list_key:
            meta.setdefault(current_list_key, [])
            assert isinstance(meta[current_list_key], list)
            meta[current_list_key].append(stripped[2:].strip().strip("'\""))
            continue
        if ":" in stripped:
            key, val = stripped.split(":", 1)
            key = key.strip().lower()
            val = val.strip()
            current_list_key = None
            if not val:
                meta[key] = []
                current_list_key = key
            elif val.startswith("[") and val.endswith("]"):
                items = [item.strip().strip("'\"") for item in val[1:-1].split(",") if item.strip()]
                meta[key] = items
            else:
                meta[key] = val.strip("'\"")
    return meta, body


def extract_tags(meta: dict[str, object], body: str) -> set[str]:
    tags: set[str] = set()
    raw_tags = meta.get("tags") or meta.get("tag")
    if isinstance(raw_tags, list):
        tags.update(str(t).lstrip("#").lower() for t in raw_tags)
    elif isinstance(raw_tags, str):
        tags.update(t.strip().lstrip("#").lower() for t in re.split(r"[,\s]+", raw_tags) if t.strip())
    inline = re.findall(r"(?<!\w)#([A-Za-z0-9_\-/\u4e00-\u9fff]+)", body)
    tags.update(t.lower() for t in inline)
    return tags


def link_char_ratio(body: str) -> float:
    compact = re.sub(r"\s+", "", body)
    if not compact:
        return 1.0
    link_chars = sum(len(m.group(0)) for m in URL_OR_WIKILINK_RE.finditer(body))
    return min(1.0, link_chars / len(compact))


def parse_simple_yaml(path: Path) -> dict[str, str]:
    """Parse flat key: value YAML files without external dependencies."""
    if not path.exists():
        return {}
    result: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        result[key.strip()] = value.strip().strip("'\"")
    return result


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    items: list[dict] = []
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            items.append(json.loads(line))
    return items


def write_jsonl(path: Path, records: Iterable[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1
    return count


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
