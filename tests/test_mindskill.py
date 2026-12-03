import json
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from mindskill.cli import build_parser, init_workspace
from mindskill.compile_bundle import compile_bundle
from mindskill.correct_log import add_correction, promote_corrections
from mindskill.eval_runner import deterministic_score_response, render_eval_markdown, run_eval
from mindskill.filter_git import extract_git_commits
from mindskill.filter_git_docs import extract_git_docs
from mindskill.filter_lark_export import filter_lark_docs, filter_lark_im
from mindskill.filter_obsidian import filter_obsidian_vault
from mindskill.filter_texts import filter_text_corpus
from mindskill.filter_transcript import (
    filter_transcript_turns,
    load_transcript_turns,
    parse_subtitle_transcript,
    parse_text_transcript,
)
from mindskill.prepare_distill import build_distill_prompt
from mindskill.rank_candidates import decision_score, rank_staging_dir
from mindskill.studio import collect_studio_payload, render_studio_html
from mindskill.validate_workspace import validate_workspace


class MindSkillPipelineTests(unittest.TestCase):
    def test_init_workspace_general_and_engineering_presets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws_gen = Path(tmp) / "general-person"
            init_workspace(ws_gen, preset="general", name="Jane Doe", role_summary="独立作家与书评人")
            self.assertTrue((ws_gen / "persona.yaml").exists())
            self.assertTrue((ws_gen / "domains" / "decision-making.md").exists())
            self.assertTrue((ws_gen / "domains" / "writing-and-expression.md").exists())
            self.assertFalse((ws_gen / "domains" / "architecture-decision.md").exists())
            self.assertFalse((ws_gen / "presets").exists())

            out_dir = ws_gen / "dist"
            bundle = compile_bundle(ws_gen, out_dir)
            self.assertEqual(bundle["name"], "Jane Doe")
            self.assertEqual(bundle["skill_name"], "jane-doe-mindskill")
            self.assertTrue((out_dir / "bundle.json").exists())
            self.assertTrue((out_dir / "exports" / "jane-doe-mindskill.zip").exists())

            # Ensure zero hardcoded architect/engineering leakage in general persona exports
            compact = (out_dir / "exports" / "persona_compact.md").read_text(encoding="utf-8")
            skill_md = (out_dir / "exports" / "jane-doe-mindskill" / "SKILL.md").read_text(encoding="utf-8")
            for forbidden in ("个人技术分身", "规则层", "DDL", "威胁模型", "架构评审"):
                self.assertNotIn(forbidden, compact)
                self.assertNotIn(forbidden, skill_md)

            ws_eng = Path(tmp) / "eng-person"
            init_workspace(ws_eng, preset="engineering")
            self.assertTrue((ws_eng / "domains" / "architecture-decision.md").exists())
            self.assertTrue((ws_eng / "domains" / "tech-writing.md").exists())
            self.assertFalse((ws_eng / "domains" / "decision-making.md").exists())

    def test_filter_texts_attribution_clippings_and_general_signals(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "essays").mkdir()
            (root / "Clippings").mkdir()

            essay = (
                "做长期投资决策时，我坚持一条核心原则：先看下行风险与边界，再谈潜在收益。"
                "很多人把短期热闹当成壁垒，这是最常见的误区。为什么不建议追逐热点？"
                "因为没有护城河的增长，最终都会付出远超预期的代价。"
            )
            (root / "essays" / "01-principle.md").write_text(
                "---\nauthor: Mentor Lin\nsource: https://mentorlin.example/01\n---\n" + essay,
                encoding="utf-8",
            )
            (root / "essays" / "02-unattributed.txt").write_text(essay + "\n补充观察段落。", encoding="utf-8")
            (root / "essays" / "03-other.md").write_text("---\nauthor: Someone Else\n---\n" + essay, encoding="utf-8")
            (root / "essays" / "04-clipped.md").write_text(
                "---\nsource: https://random-blog.example/post\n---\n" + essay,
                encoding="utf-8",
            )
            (root / "Clippings" / "web.md").write_text(essay, encoding="utf-8")

            # Default mode: allows unattributed files in curated folder, allows matching author+source, rejects others & untrusted source
            kept, rejected = filter_text_corpus([root], target_authors={"Mentor Lin"}, min_chars=80)
            self.assertEqual(sorted(item["path"] for item in kept), ["essays/01-principle.md", "essays/02-unattributed.txt"])
            self.assertGreater(kept[0]["signal_keyword_count"], 0)
            reasons = {item["path"]: item["reason"] for item in rejected}
            self.assertEqual(reasons["essays/03-other.md"], "external_author:Someone Else")
            self.assertEqual(reasons["essays/04-clipped.md"], "external_source_frontmatter")
            self.assertEqual(reasons["Clippings/web.md"], "excluded_dir")

            # Strict mode (--require-author): drops unattributed files in mixed-author folders
            kept_strict, _ = filter_text_corpus([root], target_authors={"Mentor Lin"}, require_author=True, min_chars=80)
            self.assertEqual([item["path"] for item in kept_strict], ["essays/01-principle.md"])

    def test_filter_transcript_text_and_jsonl_isolates_other_speakers(self) -> None:
        raw_transcript = """
[00:01:10] Host: 你平时做关键决策时，最看重哪一点？
[00:01:25] **Mentor Lin**: 收到
[00:01:30] Host: 能不能结合实际案例聊聊你的判断标准？
[00:01:45] Mentor Lin: 我的核心原则非常简单：先区分哪些决定是不可逆的，哪些决定可以低成本试错。
对于不可逆的决定，宁可慢三周把关键假设验证清楚，也不要为了赶进度拍脑袋。
[00:02:15] Host: 那如果团队催着要结果怎么办？
[00:02:30] Mentor Lin: https://example.com/only-a-link
"""
        turns = parse_text_transcript(raw_transcript, source_name="podcast_ep1")
        self.assertEqual(len(turns), 6)

        kept, rejected = filter_transcript_turns(turns, target_speakers=["Mentor Lin"], min_chars=30)
        self.assertEqual(len(kept), 1)
        self.assertIn("核心原则", kept[0]["content"])
        self.assertEqual(len(kept[0]["context_only"]), 2)
        self.assertEqual(kept[0]["context_only"][-1]["role"], "other_context_only")
        self.assertEqual(kept[0]["context_only"][-1]["speaker"], "Host")
        rej_reasons = {r["reason"] for r in rejected}
        self.assertIn("noise_acknowledgement", rej_reasons)
        self.assertIn("url_only", rej_reasons)

        with tempfile.TemporaryDirectory() as tmp:
            jsonl_path = Path(tmp) / "qa.jsonl"
            rows = [
                {"conversation_id": "c1", "speaker": "Interviewer", "content": "你如何看待盲目扩张？"},
                {
                    "conversation_id": "c1",
                    "speaker": "Mentor Lin",
                    "content": "我反对为了规模而规模，核心边界是先确认单一场景能稳定赚钱，再谈复制，否则只会把错误放大。",
                },
            ]
            jsonl_path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
            loaded = load_transcript_turns([jsonl_path])
            kept_j, _ = filter_transcript_turns(loaded, target_speakers=["Mentor Lin"], min_chars=25)
            self.assertEqual(len(kept_j), 1)
            self.assertEqual(kept_j[0]["context_only"][0]["role"], "other_context_only")

    def test_obsidian_filter_respects_target_author_and_drops_noise(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp)
            (vault / "work").mkdir()
            (vault / "Clippings").mkdir()

            good_note = (
                "在做异步任务队列选型时，必须先核实峰值吞吐、幂等边界和失败重放策略。"
                "这里不建议直接引入重型编排平台，因为核心诉求只是保证单租户有界并发与可观测回滚。"
                "我们先对比了数据库轮询与消息队列的运维代价，最终以最小依赖原则先落本地表状态机。"
            )
            (vault / "work" / "adr-queue.md").write_text("---\nauthor: Alice\n---\n" + good_note, encoding="utf-8")
            (vault / "work" / "other-author.md").write_text("---\nauthor: Bob\n---\n" + good_note, encoding="utf-8")
            (vault / "work" / "clipped.md").write_text("---\nsource: https://example.com/post\n---\n" + good_note, encoding="utf-8")
            (vault / "Clippings" / "web.md").write_text(good_note, encoding="utf-8")
            (vault / "work" / "links.md").write_text(
                "\n".join(f"- [item{i}](https://example.com/very/long/url/{i})" for i in range(10)),
                encoding="utf-8",
            )
            (vault / "work" / "secret.md").write_text(
                good_note + "\napi_key=sk-1234567890abcdefghijklmno",
                encoding="utf-8",
            )

            kept, rejected = filter_obsidian_vault(vault, target_authors={"Alice"}, min_chars=80, signal_preset="engineering")
            self.assertEqual([item["path"] for item in kept], ["work/adr-queue.md"])
            reasons = {item["path"]: item["reason"] for item in rejected}
            self.assertEqual(reasons["work/other-author.md"], "external_author:Bob")
            self.assertEqual(reasons["work/clipped.md"], "external_source_frontmatter")
            self.assertEqual(reasons["Clippings/web.md"], "excluded_dir")
            self.assertTrue(reasons["work/links.md"].startswith("link_dump:"))
            self.assertTrue(reasons["work/secret.md"].startswith("secret_detected:"))

    def test_git_commits_and_docs_filter_strictly_by_author(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "sample-repo"
            repo.mkdir()
            subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Alice"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "alice@example.com"], check=True)

            doc_body = "# 架构取舍\n\n" + ("先核实约束与回滚边界，再比较复用与新建代价，不盲目引入新平台。" * 10)
            (repo / "design.md").write_text(doc_body, encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "design.md"], check=True)
            subprocess.run(
                [
                    "git", "-C", str(repo), "commit", "-m",
                    "feat(queue): enforce idempotency key before enqueue\n\nAvoid duplicate retries causing double billing on upstream timeout.",
                ],
                check=True,
                capture_output=True,
            )

            (repo / "other.md").write_text(doc_body + "\n补充内容", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "other.md"], check=True)
            subprocess.run(
                [
                    "git", "-C", str(repo),
                    "-c", "user.name=Bob", "-c", "user.email=bob@example.com",
                    "commit", "-m",
                    "feat(arch): colleague commit with long detailed explanation that must never be included",
                ],
                check=True,
                capture_output=True,
            )

            kept_commits, _ = extract_git_commits(repo, author_patterns=["alice@example.com"], min_msg_chars=30)
            self.assertEqual(len(kept_commits), 1)
            self.assertEqual(kept_commits[0]["author_email"], "alice@example.com")

            kept_docs, rejected_docs = extract_git_docs([repo], author_patterns=["alice@example.com"], min_chars=100)
            self.assertEqual([d["path"] for d in kept_docs], ["design.md"])
            self.assertEqual(rejected_docs[0]["path"], "other.md")

    def test_lark_im_and_docs_enforce_target_attribution(self) -> None:
        target_id = "ou_target_sample"
        messages = [
            {
                "chat_id": "oc_1",
                "message_id": "m1",
                "sender_id": "ou_other",
                "create_time": "2026-10-12 10:28",
                "content": "这个接口要不要加一层 Redis 缓存？",
            },
            {
                "chat_id": "oc_1",
                "message_id": "m2",
                "sender_id": target_id,
                "create_time": "2026-10-12 10:29",
                "content": "收到",
            },
            {
                "chat_id": "oc_1",
                "message_id": "m3",
                "sender_id": target_id,
                "create_time": "2026-10-12 10:30",
                "content": "先别急着加缓存，先核实核心瓶颈和一致性边界，否则缓存失效的代价远高于直接优化查询。",
            },
        ]
        kept_im, rejected_im = filter_lark_im(messages, target_open_id=target_id, context_window_before=2, min_chars=25)
        self.assertEqual(len(kept_im), 1)
        self.assertEqual(kept_im[0]["message_id"], "m3")
        self.assertEqual(kept_im[0]["context_only"][0]["role"], "other_context_only")
        self.assertEqual(rejected_im[0]["reason"], "noise_acknowledgement")
        self.assertGreater(decision_score(kept_im[0]), 0.0)

        docs = [
            {"doc_token": "d1", "owner_id": "ou_other", "title": "Other", "content": "x" * 300},
            {"doc_token": "d2", "owner_id": target_id, "title": "Target", "content": "核心原则与取舍边界：" + "内容" * 150},
        ]
        kept_docs, rejected_docs = filter_lark_docs(docs, target_open_id=target_id, min_chars=100)
        self.assertEqual([d["doc_id"] for d in kept_docs], ["d2"])
        self.assertEqual(rejected_docs[0]["reason"], "not_target_owner")

    def test_rank_and_prepare_distill_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "ws"
            init_workspace(ws, name="Mentor Lin", role_summary="产品与商业战略顾问")
            staging = ws / "staging"
            (staging / "text_docs_candidates.jsonl").write_text(
                json.dumps(
                    {
                        "source": "text_doc",
                        "path": "essay1.md",
                        "title": "为什么先砍需求",
                        "char_count": 300,
                        "signal_keyword_count": 4,
                        "content": "核心原则是先验证付费痛点，反对盲目补齐功能矩阵，宁可做窄但做深。",
                    },
                    ensure_ascii=False,
                )
                + "\n"
                + json.dumps(
                    {
                        "source": "text_doc",
                        "path": "leaked.md",
                        "title": "包含密钥应被跳过",
                        "char_count": 300,
                        "signal_keyword_count": 5,
                        "content": "api_key=sk-1234567890abcdefghijklmnop 原则与取舍",
                    },
                    ensure_ascii=False,
                )
                + "\n",
                encoding="utf-8",
            )

            shortlist = rank_staging_dir(staging, top_n=5)
            self.assertIn("TEXT_DOCS", shortlist)
            shortlist_path = staging / "shortlist_top.json"
            shortlist_path.write_text(json.dumps(shortlist, ensure_ascii=False), encoding="utf-8")

            prompt_text, stats = build_distill_prompt(ws, shortlist_path=shortlist_path)
            self.assertEqual(stats["mode"], "corpus")
            self.assertEqual(stats["included_items"], 1)
            self.assertEqual(stats["skipped_secrets"], 1)
            self.assertIn("Mentor Lin", prompt_text)
            self.assertIn("为什么先砍需求", prompt_text)
            self.assertNotIn("sk-1234567890", prompt_text)

            interview_text, istats = build_distill_prompt(ws, interview_only=True)
            self.assertEqual(istats["mode"], "interview")
            self.assertIn("深度访谈提纲", interview_text)

    def test_both_examples_compile_cleanly_and_blocks_secrets_and_legacy_owner_name(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent

        # 1. Non-engineering example: Product Strategist
        ps_ws = repo_root / "examples" / "product-strategist"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "dist"
            bundle = compile_bundle(ps_ws, out_dir)
            self.assertEqual(bundle["name"], "Product Strategist")
            self.assertEqual(bundle["skill_name"], "product-strategist-advisor")
            compact = (out_dir / "exports" / "persona_compact.md").read_text(encoding="utf-8")
            self.assertIn("不买单有多痛", compact)
            self.assertNotIn("DDL", compact)
            self.assertNotIn("个人技术分身", compact)
            self.assertTrue((out_dir / "exports" / "product-strategist-advisor.zip").exists())

        # 2. Engineering example: Senior Architect
        sa_ws = repo_root / "examples" / "senior-architect"
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "dist"
            bundle = compile_bundle(sa_ws, out_dir)
            self.assertEqual(bundle["name"], "Senior Architect")
            self.assertEqual(bundle["skill_name"], "senior-architect-twin")
            self.assertGreaterEqual(bundle["stats"]["case_count"], 6)
            zip_path = out_dir / "exports" / "senior-architect-twin.zip"
            with zipfile.ZipFile(zip_path) as zf:
                names = set(zf.namelist())
                self.assertIn("SKILL.md", names)
                self.assertIn("references/worldview.md", names)
                self.assertIn("references/cases.md", names)

        # 3. Custom profile/compact.md override + legacy owner_name compatibility + secret guard
        with tempfile.TemporaryDirectory() as tmp:
            legacy_ws = Path(tmp)
            (legacy_ws / "persona.yaml").write_text('owner_name: "Legacy User"\nskill_name: "legacy-twin"\n', encoding="utf-8")
            (legacy_ws / "profile").mkdir()
            for fname in ("worldview.md", "heuristics.md", "style.md", "boundaries.md"):
                (legacy_ws / "profile" / fname).write_text(f"# {fname}\n- 有效规则", encoding="utf-8")
            (legacy_ws / "profile" / "compact.md").write_text("# Custom Compact\n手工定制版本", encoding="utf-8")

            bundle = compile_bundle(legacy_ws, legacy_ws / "dist")
            self.assertEqual(bundle["name"], "Legacy User")
            compact = (legacy_ws / "dist" / "exports" / "persona_compact.md").read_text(encoding="utf-8")
            self.assertIn("手工定制版本", compact)

            # Secret blocking
            (legacy_ws / "profile" / "style.md").write_text("token: sk-abcdefghijklmnopqrstuvwx", encoding="utf-8")
            with self.assertRaises(ValueError):
                compile_bundle(legacy_ws, legacy_ws / "dist")

    def test_subtitle_vtt_and_srt_parsing(self) -> None:
        vtt_sample = """WEBVTT

00:00:01.000 --> 00:00:04.000
<v Host>What is your first principle when choosing a strategy?</v>

00:00:04.500 --> 00:00:09.000
<v Elena>My core principle is simple: always verify the downside boundary before chasing upside.</v>

00:00:09.200 --> 00:00:13.000
<v Elena>Instead of copying competitors, focus on one irreversible constraint that matters.</v>
"""
        vtt_turns = parse_subtitle_transcript(vtt_sample, source_name="ep1")
        self.assertEqual(len(vtt_turns), 2)
        self.assertEqual(vtt_turns[0]["speaker"], "Host")
        self.assertEqual(vtt_turns[1]["speaker"], "Elena")
        kept_vtt, _ = filter_transcript_turns(vtt_turns, target_speakers=["Elena"], min_chars=30)
        self.assertEqual(len(kept_vtt), 1)
        self.assertEqual(kept_vtt[0]["context_only"][0]["role"], "other_context_only")

        srt_solo = """1
00:00:01,000 --> 00:00:04,000
First principle thinking starts with testing your hidden assumptions.

2
00:00:04,500 --> 00:00:08,500
Most mistakes come from skipping the trade-off analysis under real constraints.
"""
        with tempfile.TemporaryDirectory() as tmp:
            srt_path = Path(tmp) / "keynote.srt"
            srt_path.write_text(srt_solo, encoding="utf-8")
            turns = load_transcript_turns([srt_path], default_speaker="Elena")
            self.assertEqual(len(turns), 1)
            self.assertEqual(turns[0]["speaker"], "Elena")
            kept_srt, _ = filter_transcript_turns(turns, target_speakers=["Elena"], min_chars=30)
            self.assertEqual(len(kept_srt), 1)
            self.assertGreater(kept_srt[0]["signal_keyword_count"], 0)

    def test_english_compile_and_prepare_distill_have_zero_chinese_framing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "en-persona"
            init_workspace(
                ws,
                name="Ada Mentor",
                skill_name="ada-mentor-skill",
                role_summary="Essayist and strategy advisor focused on clear writing and trade-offs",
                language="en",
            )
            (ws / "profile" / "worldview.md").write_text(
                "# Worldview\n- **Test assumptions early**: prefer small irreversible-risk checks over grand plans.\n",
                encoding="utf-8",
            )
            (ws / "profile" / "heuristics.md").write_text(
                "# Heuristics\n1. Isolate the single decisive constraint before comparing options.\n",
                encoding="utf-8",
            )
            (ws / "profile" / "style.md").write_text(
                "# Style\n- Lead with the conclusion in plain, concrete English.\n",
                encoding="utf-8",
            )
            (ws / "profile" / "boundaries.md").write_text(
                "# Boundaries\n- Simulated perspective based on public essays; does not represent Ada's official stance.\n",
                encoding="utf-8",
            )
            (ws / "domains" / "decision-making.md").write_text(
                "# Strategy Review\n- Check hidden assumptions and downside boundaries.\n",
                encoding="utf-8",
            )
            (ws / "domains" / "writing-and-expression.md").unlink()

            bundle = compile_bundle(ws, ws / "dist")
            self.assertEqual(bundle["language"], "en")
            for rel in (
                "exports/persona_compact.md",
                "exports/system_prompt.md",
                "exports/ada-mentor-skill/SKILL.md",
            ):
                content = (ws / "dist" / rel).read_text(encoding="utf-8")
                self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in content), f"Unexpected CJK in {rel}")
                self.assertIn("Ada Mentor", content)

            interview_en, istats = build_distill_prompt(ws, interview_only=True, language="en")
            self.assertEqual(istats["language"], "en")
            self.assertIn("Structured Deep Interview Guide", interview_en)
            self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in interview_en))

    def test_validate_workspace_detects_clean_placeholders_and_errors(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        for example_name in ("product-strategist-en", "product-strategist", "senior-architect"):
            report = validate_workspace(repo_root / "examples" / example_name)
            self.assertTrue(report["ok"], f"{example_name} failed: {report['errors']}")
            self.assertEqual(report["warnings"], [], f"{example_name} warnings: {report['warnings']}")

        # Verify init --lang en produces 100% English templates (general & engineering)
        with tempfile.TemporaryDirectory() as tmp:
            en_ws = Path(tmp) / "en-init"
            init_workspace(en_ws, name="Ada", language="en")
            self.assertFalse((en_ws / "en").exists())
            for rel in ("profile/worldview.md", "profile/heuristics.md", "domains/decision-making.md"):
                txt = (en_ws / rel).read_text(encoding="utf-8")
                self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in txt), f"Unexpected CJK in {rel}")

            en_eng = Path(tmp) / "en-eng"
            init_workspace(en_eng, preset="engineering", name="Ada", language="en")
            eng_doc = (en_eng / "domains" / "architecture-decision.md").read_text(encoding="utf-8")
            self.assertIn("Architecture & Technical Decisions", eng_doc)
            self.assertFalse(any("\u4e00" <= ch <= "\u9fff" for ch in eng_doc))

        # Verify English showcase sample_corpus reproduces real Stage-1 filtering cleanly
        sample_root = repo_root / "examples" / "product-strategist-en" / "sample_corpus"
        kept_docs, dropped_docs = filter_text_corpus([sample_root / "essays"], target_authors={"Elena Vance"})
        self.assertEqual(len(kept_docs), 3)
        self.assertEqual(len(dropped_docs), 3)
        vtt_turns = load_transcript_turns([sample_root / "interviews" / "podcast_ep1.vtt"])
        kept_turns, dropped_turns = filter_transcript_turns(vtt_turns, target_speakers=["Elena Vance"])
        self.assertEqual(len(kept_turns), 2)
        self.assertGreaterEqual(len(dropped_turns), 1)

        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "fresh"
            init_workspace(ws)
            fresh_report = validate_workspace(ws)
            self.assertTrue(fresh_report["ok"])
            self.assertGreater(len(fresh_report["warnings"]), 0)

            (ws / "evals" / "cases.jsonl").write_text("{bad json\n", encoding="utf-8")
            bad_report = validate_workspace(ws)
            self.assertFalse(bad_report["ok"])
            self.assertTrue(any("invalid JSON" in e for e in bad_report["errors"]))

    def test_eval_engine_deterministic_ab_and_regression_diff(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent
        ps_ws = repo_root / "examples" / "product-strategist"

        dry = run_eval(ps_ws, dry_run=True)
        self.assertEqual(dry["mode"], "dry_run")
        self.assertEqual(dry["summary"]["total_cases"], 3)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            persona_resp = tmp_dir / "persona_resp.jsonl"
            baseline_resp = tmp_dir / "baseline_resp.jsonl"
            persona_rows = [
                {
                    "id": "ps-001",
                    "response": "质疑功能矩阵追平策略：先追问当前替代品与单一高频痛点，避免低价拉偏路线图，先用单点验证付费意愿。",
                },
                {
                    "id": "ps-002",
                    "response": "访谈里的礼貌赞美不等于付费或迁移证据，需要补充真实行为、替代成本或预付费验证。",
                },
            ]
            baseline_rows = [
                {
                    "id": "ps-001",
                    "response": "可以打造全链路生态，方案各有优劣建议灵活选择。",
                },
                {
                    "id": "ps-002",
                    "response": "市场反馈非常积极，可以放心开发。",
                },
            ]
            persona_resp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in persona_rows), encoding="utf-8")
            baseline_resp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in baseline_rows), encoding="utf-8")

            report = run_eval(ps_ws, responses_path=persona_resp, baseline_responses_path=baseline_resp)
            self.assertEqual(report["summary"]["evaluated_cases"], 2)
            self.assertEqual(report["summary"]["pass_count"], 2)
            self.assertEqual(report["summary"]["avoid_violation_cases"], 0)
            self.assertGreater(report["summary"]["avg_hit_rate"], report["summary"]["baseline_avg_hit_rate"])

            md = render_eval_markdown(report)
            self.assertIn("A/B Baseline comparison", md)

            # Verify regression detection when a previously passing case violates must_avoid
            prev_path = tmp_dir / "prev.json"
            prev_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
            regressed_resp = tmp_dir / "regressed.jsonl"
            regressed_resp.write_text(
                json.dumps({"id": "ps-001", "response": "建议打造全链路生态，直接批准立项。"}, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            reg_report = run_eval(ps_ws, responses_path=regressed_resp, prev_report_path=prev_path)
            self.assertEqual(len(reg_report["regression_diff"]["regressions"]), 1)
            self.assertEqual(reg_report["summary"]["avoid_violation_cases"], 1)

            # Direct helper check on secret leak
            leak_check = deterministic_score_response(
                {"must_hit": ["原则"], "must_avoid": []},
                "原则是这样：sk-1234567890abcdefghijklmnop",
            )
            self.assertFalse(leak_check["deterministic_pass"])
            self.assertTrue(len(leak_check["secret_hits"]) > 0)

    def test_correction_loop_and_studio_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp) / "loop-ws"
            init_workspace(ws, name="Mentor Chen", role_summary="Strategy advisor", language="en")
            entry = add_correction(
                ws,
                domain="decision-making",
                trigger_prompt="Should we add a new microservice?",
                got_excerpt="Microservices are great for scalability.",
                expected_response="Start with a modular monolith unless independent scaling is proven.",
                root_principle="Verify bottleneck before splitting services",
                must_avoid=["great for scalability"],
                promote=False,
            )
            self.assertEqual(entry["id"], "corr-001")
            self.assertEqual(entry["status"], "pending")

            promoted = promote_corrections(ws)
            self.assertEqual(len(promoted), 1)
            self.assertEqual(promoted[0]["source_correction_id"], "corr-001")
            # Re-promoting is idempotent
            self.assertEqual(promote_corrections(ws), [])

            # Secret in correction must be blocked
            with self.assertRaises(ValueError):
                add_correction(
                    ws,
                    domain="decision-making",
                    trigger_prompt="test",
                    got_excerpt="bad",
                    expected_response="api_key=sk-1234567890abcdefghijklmno",
                    root_principle="none",
                )

            # Studio payload & HTML export with synthetic staging report
            (ws / "staging" / "obsidian_report.json").write_text(
                json.dumps(
                    {
                        "source": "obsidian",
                        "kept": 12,
                        "rejected": 28,
                        "rejected_samples": [
                            {"path": "a.md", "reason": "external_source_frontmatter"},
                            {"path": "b.md", "reason": "too_short:30"},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            payload = collect_studio_payload(ws, auto_compile=True)
            self.assertTrue(payload["funnel"]["has_staging_reports"])
            self.assertEqual(payload["funnel"]["total_kept"], 12)
            self.assertEqual(len(payload["eval_cases"]), 1)
            html_out = render_studio_html(payload, live_server=False)
            self.assertIn("Mentor Chen", html_out)
            self.assertIn("Stage-1 Attribution", html_out)

    def test_cli_parser_registers_all_commands(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["filter-transcript", "--input", "demo.txt", "--speaker", "Alice"])
        self.assertEqual(args.command, "filter-transcript")
        self.assertEqual(args.speaker, ["Alice"])
        vargs = parser.parse_args(["validate", "--workspace", "examples/product-strategist", "--strict"])
        self.assertEqual(vargs.command, "validate")
        self.assertTrue(vargs.strict)
        eargs = parser.parse_args(["eval", "--workspace", "examples/senior-architect", "--dry-run"])
        self.assertEqual(eargs.command, "eval")
        self.assertTrue(eargs.dry_run)
        sargs = parser.parse_args(["studio", "--workspace", "examples/senior-architect", "--no-open"])
        self.assertEqual(sargs.command, "studio")
        self.assertTrue(sargs.no_open)


if __name__ == "__main__":
    unittest.main()
