"""Unified CLI entrypoint for MindSkill."""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

from mindskill import (
    __version__,
    compile_bundle,
    filter_git,
    filter_git_docs,
    filter_lark_export,
    filter_obsidian,
    filter_texts,
    filter_transcript,
    prepare_distill,
    pull_lark_sources,
    rank_candidates,
)


def _find_templates_dir() -> Path:
    repo_root = Path(__file__).resolve().parent.parent
    candidate = repo_root / "templates"
    if candidate.exists():
        return candidate
    raise FileNotFoundError(f"Templates directory not found at {candidate}")


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "mindskill-persona"


def init_workspace(
    target: Path,
    preset: str = "general",
    name: str | None = None,
    skill_name: str | None = None,
    role_summary: str | None = None,
    force: bool = False,
) -> Path:
    templates_dir = _find_templates_dir()
    if preset not in ("general", "engineering"):
        raise ValueError(f"Unknown preset '{preset}'. Expected 'general' or 'engineering'.")
    if target.exists() and any(target.iterdir()) and not force:
        raise FileExistsError(f"Target workspace already exists and is not empty: {target} (pass --force to overwrite)")

    def _ignore_presets(_src: str, names: list[str]) -> list[str]:
        return ["presets"] if "presets" in names else []

    shutil.copytree(templates_dir, target, dirs_exist_ok=True, ignore=_ignore_presets)

    preset_dir = templates_dir / "presets" / preset
    if preset_dir.exists():
        preset_domains = preset_dir / "domains"
        if preset_domains.exists():
            shutil.rmtree(target / "domains", ignore_errors=True)
            shutil.copytree(preset_domains, target / "domains", dirs_exist_ok=True)

    persona_path = target / "persona.yaml"
    if any(v is not None for v in (name, skill_name, role_summary)):
        resolved_name = name or "Subject Name"
        resolved_skill = skill_name or _slugify(f"{resolved_name}-mindskill")
        resolved_role = role_summary or (
            "专注系统架构/技术决策评审、选型权衡与技术文档撰写与评审"
            if preset == "engineering"
            else "一句话概括这个人的核心专长、思考视角与适用场景"
        )
        persona_path.write_text(
            f'name: "{resolved_name}"\n'
            f'skill_name: "{resolved_skill}"\n'
            f'role_summary: "{resolved_role}"\n',
            encoding="utf-8",
        )
    elif preset == "engineering" and persona_path.exists():
        persona_path.write_text(
            'name: "Subject Name"\n'
            'skill_name: "tech-mindskill"\n'
            'role_summary: "专注系统架构/技术决策评审、选型权衡与技术文档撰写与评审"\n',
            encoding="utf-8",
        )

    for sub in ("raw", "staging", "dist"):
        (target / sub).mkdir(parents=True, exist_ok=True)
    return target


def _add_init_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser("init", help="Initialize a new private distillation workspace from templates.")
    p.add_argument("--workspace", type=Path, default=Path("workspace"), help="Destination workspace directory")
    p.add_argument("--preset", choices=["general", "engineering"], default="general", help="Domain template preset (default: general)")
    p.add_argument("--name", default=None, help="Name of the person being distilled")
    p.add_argument("--skill-name", default=None, help="Slug for the compiled Agent Skill package")
    p.add_argument("--role-summary", default=None, help="One-line summary of this persona's focus and perspective")
    p.add_argument("--force", action="store_true", help="Overwrite existing files in target directory")
    p.set_defaults(func=_run_init)


def _run_init(args: argparse.Namespace) -> None:
    created = init_workspace(
        args.workspace,
        preset=args.preset,
        name=args.name,
        skill_name=args.skill_name,
        role_summary=args.role_summary,
        force=args.force,
    )
    print(f"Initialized MindSkill workspace ({args.preset}) -> {created}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mindskill",
        description="MindSkill: distill a person from their verified writings, transcripts, notes, Git history, or chats into portable AI Skills.",
    )
    parser.add_argument("--version", action="version", version=f"mindskill {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    _add_init_parser(subparsers)
    filter_texts.add_parser(subparsers)
    filter_transcript.add_parser(subparsers)
    filter_obsidian.add_parser(subparsers)
    filter_git.add_parser(subparsers)
    filter_git_docs.add_parser(subparsers)
    filter_lark_export.add_parser(subparsers)
    pull_lark_sources.add_parser(subparsers)
    rank_candidates.add_parser(subparsers)
    prepare_distill.add_parser(subparsers)
    compile_bundle.add_parser(subparsers)
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
