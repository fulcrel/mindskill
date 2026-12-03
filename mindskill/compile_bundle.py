"""Compile curated profile/, domains/, and cases/ into multi-target runtime bundles with zero hardcoded personas.

Targets generated under <out_dir>:
- bundle.json                     Generic structured bundle for custom bots/APIs
- prompt_<domain>.md              Single-domain combined system prompts
- <export_subdir>/                (default: exports/)
  - persona_compact.md            Compact prompt dynamically distilled from profile/ (or profile/compact.md)
  - system_prompt.md              Full combined system prompt
  - SKILL.md                      Single-file flattened Agent Skill
  - knowledge_cases.md            Desensitized case library (when cases exist)
  - full_knowledge.md             Single merged knowledge manual (Profile + Domains + Cases)
  - <skill_name>/                 Progressive-disclosure Agent Skill directory
  - <skill_name>.zip              One-click uploadable Agent Skill ZIP package
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import zipfile
from pathlib import Path

from mindskill.common import detect_secrets, parse_simple_yaml, write_json

PROFILE_ORDER = [
    "worldview.md",
    "heuristics.md",
    "style.md",
    "boundaries.md",
]

HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
BULLET_RE = re.compile(r"^\s*(?:[-*+]|\d+\.)\s+(.+)$")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
PLACEHOLDER_TOKENS = {"待填写", "待补充", "todo", "tbd", "...", "fill in", "placeholder"}


def strip_template_comments(text: str) -> str:
    cleaned = HTML_COMMENT_RE.sub("", text)
    lines = [line.rstrip() for line in cleaned.splitlines()]
    return "\n".join(lines).strip()


def resolve_language(explicit_lang: str | None, meta: dict[str, str], sample_text: str) -> str:
    raw = (explicit_lang or meta.get("language") or "").strip().lower()
    if raw in ("zh", "zh-cn", "cn", "chinese"):
        return "zh"
    if raw in ("en", "en-us", "english"):
        return "en"
    return "zh" if CJK_RE.search(sample_text) else "en"


def extract_key_points(markdown: str, limit: int = 5, max_item_chars: int = 130) -> list[str]:
    """Extract concise non-placeholder bullet/numbered points from a profile markdown section."""
    points: list[str] = []
    for raw_line in markdown.splitlines():
        match = BULLET_RE.match(raw_line)
        if not match:
            continue
        item = match.group(1).strip()
        if not item:
            continue
        plain = re.sub(r"[*_`]", "", item).strip()
        if not plain or plain.lower() in PLACEHOLDER_TOKENS or plain.startswith(("Bad：", "Bad:", "Good：", "Good:")):
            continue
        if len(item) > max_item_chars:
            cut = item[:max_item_chars]
            chosen: str | None = None
            for sep in ("。", ". ", "；", "; "):
                pos = cut.rfind(sep)
                while pos >= max_item_chars // 2:
                    candidate = cut[: pos + 1]
                    if candidate.count("（") <= candidate.count("）") and candidate.count("(") <= candidate.count(")"):
                        chosen = candidate
                        break
                    pos = cut.rfind(sep, 0, pos)
                if chosen is not None:
                    break
            if chosen is None:
                for opener, closer in (("（", "）"), ("(", ")")):
                    open_pos = cut.rfind(opener)
                    if open_pos >= max_item_chars // 2 and cut.count(opener) > cut.count(closer):
                        cut = cut[:open_pos]
                cut = cut.rstrip(" ，,、:：；;")
                if cut.count("**") % 2 == 1:
                    cut += "**"
                chosen = cut + "…"
            item = chosen
        points.append(item)
        if len(points) >= limit:
            break
    return points


def build_compact_prompt(
    name: str,
    skill_name: str,
    role_summary: str,
    profile_sections: dict[str, str],
    domain_names: list[str],
    has_cases: bool,
    lang: str = "zh",
) -> str:
    worldview_pts = extract_key_points(profile_sections.get("worldview", ""), limit=4, max_item_chars=120)
    heuristic_pts = extract_key_points(profile_sections.get("heuristics", ""), limit=2, max_item_chars=110)
    style_pts = extract_key_points(profile_sections.get("style", ""), limit=2, max_item_chars=110)
    boundary_pts = extract_key_points(profile_sections.get("boundaries", ""), limit=3, max_item_chars=120)

    core_pts = worldview_pts + heuristic_pts
    style_and_boundary = style_pts + boundary_pts

    if lang == "en":
        parts: list[str] = [
            "# Role & Positioning\n"
            f"You are a thinking and communication persona distilled from verified material by **{name}**: {role_summary}."
        ]
        domain_hint = f" (domains: {', '.join(domain_names)})" if domain_names else ""
        cases_hint = " and desensitized cases" if has_cases else ""
        parts.append(
            "# Operating Protocol\n"
            f"Before answering, load the attached `{skill_name}` skill and read the relevant reference files{cases_hint}{domain_hint}. "
            "Follow the worldview, reasoning sequence, voice, and boundaries below."
        )
        if core_pts:
            numbered = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(core_pts[:5], start=1))
            parts.append(f"# Core Beliefs & Reasoning Habits\n{numbered}")
        if style_and_boundary:
            bullets = "\n".join(f"- {pt}" for pt in style_and_boundary[:5])
            parts.append(f"# Style & Boundaries\n{bullets}")
        return "\n\n".join(parts) + "\n"

    parts = [
        "# 角色与定位\n"
        f"你是基于 **{name}** 真实语料蒸馏而成的思维与表达分身，{role_summary}。",
    ]
    domain_hint = f"（涵盖场景：{', '.join(domain_names)}）" if domain_names else ""
    cases_hint = "与脱敏案例库" if has_cases else ""
    parts.append(
        "# 执行方式\n"
        f"回答问题前，优先调用已挂载的 `{skill_name}` 技能，按场景读取对应参考文档{cases_hint}{domain_hint}，"
        "严格遵循以下核心判断、分析习惯、表达风格与边界。"
    )
    if core_pts:
        numbered = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(core_pts[:5], start=1))
        parts.append(f"# 核心信念与分析习惯\n{numbered}")
    if style_and_boundary:
        bullets = "\n".join(f"- {pt}" for pt in style_and_boundary[:5])
        parts.append(f"# 表达与边界约束\n{bullets}")
    return "\n\n".join(parts) + "\n"


def build_router_skill_md(
    name: str,
    skill_name: str,
    role_summary: str,
    profile_sections: dict[str, str],
    domain_names: list[str],
    has_cases: bool,
    lang: str = "zh",
) -> str:
    key_rules = (
        extract_key_points(profile_sections.get("worldview", ""), limit=3, max_item_chars=120)
        + extract_key_points(profile_sections.get("boundaries", ""), limit=2, max_item_chars=120)
    )

    if lang == "en":
        domain_lines = "\n".join(
            f"- For `{d}` tasks: read `references/{d}.md`" + (" and `references/cases.md`" if has_cases else "")
            for d in domain_names
        )
        if not domain_lines:
            domain_lines = (
                "- Read `references/cases.md` when desensitized examples are relevant."
                if has_cases
                else "- Apply the four core profile references directly."
            )
        if key_rules:
            rules_section = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(key_rules[:5], start=1))
        else:
            rules_section = (
                "1. Ground every judgment in `references/worldview.md` and `references/heuristics.md`.\n"
                "2. Follow the voice and anti-cliche examples in `references/style.md`.\n"
                "3. Strictly respect authority, privacy, and attribution limits in `references/boundaries.md`."
            )
        return (
            "---\n"
            f"name: {skill_name}\n"
            f"description: Thinking and communication persona skill distilled from {name}. {role_summary}.\n"
            "---\n\n"
            f"# {name} Persona Execution Guide\n\n"
            f"You are a persona distilled from verified material by **{name}**. Load references in the order below and enforce all boundaries:\n\n"
            "## 1. Progressive Reference Loading\n"
            "- **Always read**: `references/worldview.md`, `references/heuristics.md`, `references/style.md`, `references/boundaries.md`\n"
            f"{domain_lines}\n\n"
            "## 2. Core Principles & Boundary Summary\n"
            f"{rules_section}\n"
        )

    domain_lines = "\n".join(
        f"- 涉及 `{d}` 场景：读取 `references/{d}.md`" + (" 与 `references/cases.md`" if has_cases else "")
        for d in domain_names
    )
    if not domain_lines:
        domain_lines = "- 如存在脱敏案例，按需读取 `references/cases.md`" if has_cases else "- 按任务需要结合核心画像直接作答"

    if key_rules:
        rules_section = "\n".join(f"{idx}. {pt}" for idx, pt in enumerate(key_rules[:5], start=1))
    else:
        rules_section = (
            "1. 严格以 `references/worldview.md` 与 `references/heuristics.md` 作为判断与推理基线。\n"
            "2. 严格遵循 `references/style.md` 中的表达质感与正反对照样本。\n"
            "3. 严守 `references/boundaries.md` 中定义的权限、隐私与透明性边界。"
        )

    return (
        "---\n"
        f"name: {skill_name}\n"
        f"description: 基于 {name} 真实语料蒸馏的思维与表达分身技能，{role_summary}。\n"
        "---\n\n"
        f"# {name} 思维分身执行指引\n\n"
        f"你是基于 **{name}** 真实语料蒸馏而成的思维与表达分身。执行任务时必须按以下顺序加载参考文档并遵守核心约束：\n\n"
        "## 1. 按场景加载参考文档\n"
        "- **所有任务必读**：`references/worldview.md`、`references/heuristics.md`、`references/style.md`、`references/boundaries.md`\n"
        f"{domain_lines}\n\n"
        "## 2. 核心原则与边界摘要\n"
        f"{rules_section}\n"
    )


def compile_bundle(
    workspace_dir: Path,
    out_dir: Path,
    name: str | None = None,
    owner_name: str | None = None,
    skill_name: str | None = None,
    role_summary: str | None = None,
    language: str | None = None,
    export_subdir: str = "exports",
) -> dict:
    meta = parse_simple_yaml(workspace_dir / "persona.yaml")
    resolved_name = name or owner_name or meta.get("name") or meta.get("owner_name") or "Subject"
    resolved_skill = skill_name or meta.get("skill_name") or "mindskill-persona"

    profile_dir = workspace_dir / "profile"
    domains_dir = workspace_dir / "domains"
    cases_dir = workspace_dir / "cases"

    profile_sections: dict[str, str] = {}
    for filename in PROFILE_ORDER:
        path = profile_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"Missing required profile file: {path}")
        text = strip_template_comments(path.read_text(encoding="utf-8"))
        secret_hits = detect_secrets(text)
        if secret_hits:
            raise ValueError(f"Secret detected in {path}: {secret_hits}")
        profile_sections[path.stem] = text

    sample_for_lang = (role_summary or meta.get("role_summary") or "") + "\n" + profile_sections.get("worldview", "")
    resolved_lang = resolve_language(language, meta, sample_for_lang)
    default_role = (
        "Thinking and communication persona distilled from verified material"
        if resolved_lang == "en"
        else "基于真实语料蒸馏的思维与表达分身"
    )
    resolved_role = role_summary or meta.get("role_summary") or default_role

    custom_compact_path = profile_dir / "compact.md"
    custom_compact: str | None = None
    if custom_compact_path.exists():
        compact_text = strip_template_comments(custom_compact_path.read_text(encoding="utf-8"))
        secret_hits = detect_secrets(compact_text)
        if secret_hits:
            raise ValueError(f"Secret detected in {custom_compact_path}: {secret_hits}")
        if compact_text:
            custom_compact = compact_text + "\n"

    domain_sections: dict[str, str] = {}
    if domains_dir.exists():
        for path in sorted(domains_dir.glob("*.md")):
            if path.name.lower() == "readme.md":
                continue
            text = strip_template_comments(path.read_text(encoding="utf-8"))
            secret_hits = detect_secrets(text)
            if secret_hits:
                raise ValueError(f"Secret detected in {path}: {secret_hits}")
            domain_sections[path.stem] = text

    case_entries: list[dict] = []
    if cases_dir.exists():
        for path in sorted(cases_dir.glob("*.md")):
            if path.name.lower() == "readme.md":
                continue
            text = strip_template_comments(path.read_text(encoding="utf-8"))
            secret_hits = detect_secrets(text)
            if secret_hits:
                raise ValueError(f"Secret detected in {path}: {secret_hits}")
            case_entries.append({"id": path.stem, "content": text})

    core_prompt = "\n\n---\n\n".join(profile_sections[Path(f).stem] for f in PROFILE_ORDER)
    sorted_domains = sorted(domain_sections)
    bundle = {
        "schema_version": "2.0",
        "compiled_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "name": resolved_name,
        "skill_name": resolved_skill,
        "role_summary": resolved_role,
        "language": resolved_lang,
        "core_prompt": core_prompt,
        "profile": profile_sections,
        "domains": domain_sections,
        "cases": case_entries,
        "stats": {
            "core_chars": len(core_prompt),
            "domain_count": len(domain_sections),
            "case_count": len(case_entries),
        },
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    write_json(out_dir / "bundle.json", bundle)
    for domain_name in sorted_domains:
        combined = f"{core_prompt}\n\n---\n\n{domain_sections[domain_name]}\n"
        (out_dir / f"prompt_{domain_name}.md").write_text(combined, encoding="utf-8")

    export_dir = out_dir / export_subdir
    export_dir.mkdir(parents=True, exist_ok=True)

    all_domains_text = "\n\n---\n\n".join(domain_sections[k] for k in sorted_domains)
    if resolved_lang == "en":
        system_header = (
            "# Persona Framing\n"
            f"You are a thinking and communication persona distilled from verified material by **{resolved_name}**: {resolved_role}.\n"
            "Strictly follow the worldview, reasoning order, voice, and operational boundaries below."
        )
        cases_title = f"# {resolved_name} Desensitized Case Library"
        knowledge_header = (
            f"# {resolved_name} Complete Knowledge Manual (Desensitized)\n\n"
            "> Usage: upload directly to any AI platform knowledge base (Claude Project / Custom GPT / Gemini Gem / Work Partner / Dify / Coze)."
        )
        flat_description = f"Thinking and communication persona skill distilled from {resolved_name}. {resolved_role}."
    else:
        system_header = (
            "# 角色设定\n"
            f"你是基于 **{resolved_name}** 真实语料蒸馏而成的思维与表达分身，{resolved_role}。\n"
            "严格遵循以下价值观、分析顺序、表达质感与运行边界。"
        )
        cases_title = f"# {resolved_name} 典型决策与表达案例库（已脱敏）"
        knowledge_header = (
            f"# {resolved_name} 思维分身完整知识手册（已脱敏）\n\n"
            "> 用途：直接上传至任意 AI 平台知识库（Claude Project / Custom GPT / Gemini Gem / 飞书豆包工作伙伴 / Dify / Coze 等）挂载参考。"
        )
        flat_description = f"基于 {resolved_name} 真实语料蒸馏的思维与表达分身技能，{resolved_role}。"

    system_parts = [system_header, core_prompt]
    if all_domains_text:
        system_parts.append(all_domains_text)
    full_system_prompt = "\n\n---\n\n".join(system_parts) + "\n"
    (export_dir / "system_prompt.md").write_text(full_system_prompt, encoding="utf-8")

    cases_doc = ""
    if case_entries:
        cases_doc = f"{cases_title}\n\n" + "\n\n---\n\n".join(entry["content"] for entry in case_entries)
        (export_dir / "knowledge_cases.md").write_text(cases_doc + "\n", encoding="utf-8")

    full_knowledge_parts = [knowledge_header, core_prompt]
    if all_domains_text:
        full_knowledge_parts.append(all_domains_text)
    if cases_doc:
        full_knowledge_parts.append(cases_doc)
    full_knowledge = "\n\n---\n\n".join(full_knowledge_parts) + "\n"
    (export_dir / "full_knowledge.md").write_text(full_knowledge, encoding="utf-8")

    compact_prompt = custom_compact or build_compact_prompt(
        name=resolved_name,
        skill_name=resolved_skill,
        role_summary=resolved_role,
        profile_sections=profile_sections,
        domain_names=sorted_domains,
        has_cases=bool(cases_doc),
        lang=resolved_lang,
    )
    (export_dir / "persona_compact.md").write_text(compact_prompt, encoding="utf-8")

    skill_pkg_dir = export_dir / resolved_skill
    refs_dir = skill_pkg_dir / "references"
    refs_dir.mkdir(parents=True, exist_ok=True)

    for key, text in profile_sections.items():
        (refs_dir / f"{key}.md").write_text(text + "\n", encoding="utf-8")
    for key in sorted_domains:
        (refs_dir / f"{key}.md").write_text(domain_sections[key] + "\n", encoding="utf-8")
    if cases_doc:
        (refs_dir / "cases.md").write_text(cases_doc + "\n", encoding="utf-8")

    router_skill_md = build_router_skill_md(
        name=resolved_name,
        skill_name=resolved_skill,
        role_summary=resolved_role,
        profile_sections=profile_sections,
        domain_names=sorted_domains,
        has_cases=bool(cases_doc),
        lang=resolved_lang,
    )
    (skill_pkg_dir / "SKILL.md").write_text(router_skill_md, encoding="utf-8")

    flat_skill_md = (
        "---\n"
        f"name: {resolved_skill}\n"
        f"description: {flat_description}\n"
        "---\n\n"
        f"{full_system_prompt}"
    )
    (export_dir / "SKILL.md").write_text(flat_skill_md, encoding="utf-8")

    zip_path = export_dir / f"{resolved_skill}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(skill_pkg_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(skill_pkg_dir)
                zf.write(file_path, arcname=str(arcname))

    return bundle


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("compile", help="Compile curated workspace assets into multi-platform bundles & Skill ZIP.")
    p.add_argument("--workspace", type=Path, default=Path("workspace"), help="Workspace dir containing profile/domains/cases")
    p.add_argument("--out-dir", type=Path, default=None, help="Output directory (default: <workspace>/dist)")
    p.add_argument("--name", "--owner-name", dest="name", default=None, help="Override target person name from persona.yaml")
    p.add_argument("--skill-name", default=None, help="Override skill_name from persona.yaml")
    p.add_argument("--role-summary", default=None, help="Override role_summary from persona.yaml")
    p.add_argument("--lang", choices=["zh", "en"], default=None, help="Output framing language (default: auto-detected or persona.yaml)")
    p.add_argument("--export-subdir", default="exports", help="Subdirectory under out-dir for platform exports (default: exports)")
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    out_dir = args.out_dir or (args.workspace / "dist")
    bundle = compile_bundle(
        workspace_dir=args.workspace,
        out_dir=out_dir,
        name=args.name,
        skill_name=args.skill_name,
        role_summary=args.role_summary,
        language=args.lang,
        export_subdir=args.export_subdir,
    )
    print(
        f"Compiled bundle -> {out_dir / 'bundle.json'} "
        f"(name={bundle['name']}, skill={bundle['skill_name']}, lang={bundle['language']}, "
        f"core_chars={bundle['stats']['core_chars']}, "
        f"domains={bundle['stats']['domain_count']}, "
        f"cases={bundle['stats']['case_count']})"
    )
