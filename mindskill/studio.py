"""Zero-dependency local Web Studio for inspecting MindSkill personas, purity funnels, exports, and evals."""

from __future__ import annotations

import argparse
import html
import http.server
import json
import socketserver
import webbrowser
from collections import Counter
from pathlib import Path

from mindskill.common import load_jsonl, parse_simple_yaml
from mindskill.compile_bundle import PROFILE_ORDER, compile_bundle, resolve_language, strip_template_comments
from mindskill.validate_workspace import validate_workspace


def _collect_staging_funnel(staging_dir: Path) -> dict:
    sources: list[dict] = []
    reason_counts: Counter[str] = Counter()
    total_kept = 0
    total_rejected = 0

    if staging_dir.exists():
        for report_path in sorted(staging_dir.glob("*_report.json")):
            try:
                data = json.loads(report_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            kept = int(data.get("kept") or 0)
            rejected = int(data.get("rejected") or 0)
            total_kept += kept
            total_rejected += rejected
            sources.append(
                {
                    "source": str(data.get("source") or report_path.stem.replace("_report", "")),
                    "kept": kept,
                    "rejected": rejected,
                }
            )
            for sample in data.get("rejected_samples") or []:
                reason = str(sample.get("reason") or "other").split(":", 1)[0]
                reason_counts[reason] += 1

    return {
        "has_staging_reports": len(sources) > 0,
        "total_kept": total_kept,
        "total_rejected": total_rejected,
        "sources": sources,
        "top_rejection_reasons": [{"reason": k, "count": v} for k, v in reason_counts.most_common(8)],
    }


def collect_studio_payload(workspace_dir: Path, auto_compile: bool = True) -> dict:
    meta = parse_simple_yaml(workspace_dir / "persona.yaml")
    validation = validate_workspace(workspace_dir)

    profile_files: dict[str, str] = {}
    for fname in PROFILE_ORDER:
        p = workspace_dir / "profile" / fname
        if p.exists():
            profile_files[fname] = strip_template_comments(p.read_text(encoding="utf-8"))

    domains: dict[str, str] = {}
    domains_dir = workspace_dir / "domains"
    if domains_dir.exists():
        for p in sorted(domains_dir.glob("*.md")):
            if p.name.lower() != "readme.md":
                domains[p.name] = strip_template_comments(p.read_text(encoding="utf-8"))

    cases: dict[str, str] = {}
    cases_dir = workspace_dir / "cases"
    if cases_dir.exists():
        for p in sorted(cases_dir.glob("*.md")):
            if p.name.lower() != "readme.md":
                cases[p.name] = strip_template_comments(p.read_text(encoding="utf-8"))

    name = meta.get("name") or meta.get("owner_name") or workspace_dir.name
    skill_name = meta.get("skill_name") or "mindskill-persona"
    role_summary = meta.get("role_summary") or ""
    lang = resolve_language(None, meta, role_summary + "\n" + profile_files.get("worldview.md", ""))

    exports_dir = workspace_dir / "dist" / "exports"
    if auto_compile and validation["ok"] and not (exports_dir / "system_prompt.md").exists():
        try:
            compile_bundle(workspace_dir, workspace_dir / "dist")
        except Exception:
            pass

    exports: dict[str, str] = {}
    for ename in ("persona_compact.md", "system_prompt.md", "SKILL.md", "full_knowledge.md"):
        ep = exports_dir / ename
        if ep.exists():
            exports[ename] = ep.read_text(encoding="utf-8")

    zip_path = exports_dir / f"{skill_name}.zip"
    zip_info = {
        "exists": zip_path.exists(),
        "filename": zip_path.name,
        "size_bytes": zip_path.stat().st_size if zip_path.exists() else 0,
    }

    eval_cases = load_jsonl(workspace_dir / "evals" / "cases.jsonl")
    eval_report = None
    last_report_path = workspace_dir / "evals" / "last_report.json"
    if last_report_path.exists():
        try:
            eval_report = json.loads(last_report_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            eval_report = None

    corrections = load_jsonl(workspace_dir / "corrections" / "log.jsonl")
    funnel = _collect_staging_funnel(workspace_dir / "staging")

    return {
        "workspace": str(workspace_dir),
        "meta": {
            "name": name,
            "skill_name": skill_name,
            "role_summary": role_summary,
            "language": lang,
        },
        "validation": validation,
        "funnel": funnel,
        "profile": profile_files,
        "domains": domains,
        "cases": cases,
        "exports": exports,
        "zip": zip_info,
        "eval_cases": eval_cases,
        "eval_report": eval_report,
        "corrections": corrections,
    }


def render_studio_html(payload: dict, live_server: bool = False) -> str:
    safe_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    title = html.escape(f"MindSkill Studio — {payload['meta']['name']}")
    live_flag = "true" if live_server else "false"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title}</title>
<style>
  :root {{
    --bg: #0b0f17;
    --panel: #111827;
    --panel-2: #161f30;
    --border: #243045;
    --text: #e5edf8;
    --muted: #8fa1bc;
    --accent: #38bdf8;
    --accent-2: #818cf8;
    --ok: #34d399;
    --warn: #fbbf24;
    --err: #fb7185;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, "PingFang SC", "Hiragino Sans GB", sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: radial-gradient(circle at top right, rgba(56,189,248,0.08), transparent 40%),
                radial-gradient(circle at top left, rgba(129,140,248,0.08), transparent 35%),
                var(--bg);
    color: var(--text);
    font-family: var(--sans);
    line-height: 1.55;
  }}
  .wrap {{ max-width: 1220px; margin: 0 auto; padding: 24px 24px 48px; }}
  .topbar {{
    display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 16px;
    padding: 20px 24px; background: var(--panel); border: 1px solid var(--border); border-radius: 16px;
    box-shadow: 0 10px 30px rgba(0,0,0,0.28);
  }}
  .brand-row {{ display: flex; align-items: center; gap: 12px; }}
  .logo {{
    width: 40px; height: 40px; border-radius: 11px;
    background: linear-gradient(135deg, var(--accent), var(--accent-2));
    display: flex; align-items: center; justify-content: center; font-weight: 800; color: #06101f; font-size: 18px;
  }}
  .title {{ font-size: 20px; font-weight: 700; margin: 0; letter-spacing: -0.01em; }}
  .subtitle {{ font-size: 13px; color: var(--muted); margin: 3px 0 0; }}
  .badges {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-top: 6px; }}
  .badge {{
    font-size: 11px; font-family: var(--mono); padding: 3px 9px; border-radius: 999px;
    background: var(--panel-2); border: 1px solid var(--border); color: var(--muted);
  }}
  .badge.ok {{ color: var(--ok); border-color: rgba(52,211,153,0.35); background: rgba(52,211,153,0.08); }}
  .badge.warn {{ color: var(--warn); border-color: rgba(251,191,36,0.35); background: rgba(251,191,36,0.08); }}
  .badge.err {{ color: var(--err); border-color: rgba(251,113,133,0.35); background: rgba(251,113,133,0.08); }}
  .actions {{ display: flex; flex-wrap: wrap; gap: 10px; }}
  .btn {{
    cursor: pointer; border: 1px solid var(--border); background: var(--panel-2); color: var(--text);
    padding: 9px 14px; border-radius: 10px; font-size: 13px; font-weight: 600; text-decoration: none;
    transition: all 0.15s ease;
  }}
  .btn:hover {{ border-color: var(--accent); color: #fff; transform: translateY(-1px); }}
  .btn.primary {{
    background: linear-gradient(135deg, #0284c7, #4f46e5); border-color: transparent; color: #fff;
  }}
  .tabs {{
    display: flex; gap: 8px; margin: 20px 0 18px; border-bottom: 1px solid var(--border); padding-bottom: 10px;
    overflow-x: auto;
  }}
  .tab {{
    cursor: pointer; border: 1px solid transparent; background: transparent; color: var(--muted);
    padding: 8px 15px; border-radius: 9px; font-size: 13.5px; font-weight: 600;
  }}
  .tab.active {{
    color: var(--text); background: var(--panel); border-color: var(--border);
    box-shadow: inset 0 -2px 0 var(--accent);
  }}
  .grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px; }}
  @media (max-width: 900px) {{ .grid {{ grid-template-columns: repeat(2, minmax(0, 1fr)); }} }}
  .card {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 14px; padding: 18px;
  }}
  .kpi-label {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; }}
  .kpi-val {{ font-size: 26px; font-weight: 700; margin: 6px 0 2px; font-family: var(--mono); }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); }}
  .two-col {{ display: grid; grid-template-columns: 1.15fr 1fr; gap: 16px; margin-top: 16px; }}
  @media (max-width: 900px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
  .section-title {{ font-size: 14px; font-weight: 700; margin: 0 0 12px; display: flex; justify-content: space-between; align-items: center; }}
  .bar-row {{ margin-bottom: 11px; }}
  .bar-meta {{ display: flex; justify-content: space-between; font-size: 12.5px; margin-bottom: 5px; }}
  .bar-track {{ height: 9px; background: var(--panel-2); border-radius: 999px; overflow: hidden; border: 1px solid var(--border); }}
  .bar-fill {{ height: 100%; border-radius: 999px; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }}
  .bar-fill.ok {{ background: linear-gradient(90deg, #10b981, #34d399); }}
  .bar-fill.err {{ background: linear-gradient(90deg, #f43f5e, #fb7185); }}
  .split {{ display: grid; grid-template-columns: 260px 1fr; gap: 16px; }}
  @media (max-width: 820px) {{ .split {{ grid-template-columns: 1fr; }} }}
  .nav-list {{ display: flex; flex-direction: column; gap: 6px; }}
  .nav-group {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.06em; margin: 10px 0 4px 6px; }}
  .nav-item {{
    cursor: pointer; text-align: left; width: 100%; background: transparent; color: var(--muted);
    border: 1px solid transparent; padding: 8px 11px; border-radius: 9px; font-family: var(--mono); font-size: 12.5px;
  }}
  .nav-item:hover {{ background: var(--panel-2); color: var(--text); }}
  .nav-item.active {{ background: var(--panel-2); border-color: var(--accent); color: #fff; }}
  pre.doc {{
    margin: 0; white-space: pre-wrap; word-break: break-word; font-family: var(--mono); font-size: 12.8px;
    line-height: 1.65; color: #dbe7f7; background: #0a0f18; border: 1px solid var(--border);
    border-radius: 12px; padding: 18px; max-height: 620px; overflow: auto;
  }}
  .eval-card {{
    background: var(--panel-2); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; margin-bottom: 12px;
  }}
  .pill-row {{ display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }}
  .pill {{ font-size: 11.5px; padding: 2px 9px; border-radius: 999px; }}
  .pill.hit {{ background: rgba(52,211,153,0.12); color: var(--ok); border: 1px solid rgba(52,211,153,0.3); }}
  .pill.avoid {{ background: rgba(251,113,133,0.12); color: var(--err); border: 1px solid rgba(251,113,133,0.3); }}
  .hidden {{ display: none !important; }}
  .toast {{
    position: fixed; right: 20px; bottom: 20px; background: #0f172a; color: #fff; border: 1px solid var(--accent);
    padding: 10px 16px; border-radius: 10px; font-size: 13px; box-shadow: 0 8px 24px rgba(0,0,0,0.4);
    opacity: 0; pointer-events: none; transition: opacity 0.2s ease;
  }}
  .toast.show {{ opacity: 1; }}
</style>
</head>
<body>
<div class="wrap">
  <header class="topbar">
    <div>
      <div class="brand-row">
        <div class="logo">M</div>
        <div>
          <h1 class="title" id="persona-name">MindSkill Studio</h1>
          <p class="subtitle" id="persona-role"></p>
        </div>
      </div>
      <div class="badges" id="meta-badges"></div>
    </div>
    <div class="actions">
      <button class="btn" id="btn-copy-compact">Copy Compact Prompt</button>
      <button class="btn" id="btn-copy-system">Copy System Prompt</button>
      <a class="btn primary hidden" id="btn-download-zip" href="/download/skill.zip">Download Skill .zip</a>
      <button class="btn hidden" id="btn-recompile">Recompile</button>
    </div>
  </header>

  <nav class="tabs">
    <button class="tab active" data-tab="overview">Overview &amp; Purity Funnel</button>
    <button class="tab" data-tab="source">Persona Source (Markdown)</button>
    <button class="tab" data-tab="exports">Compiled Exports</button>
    <button class="tab" data-tab="evals">Regression Evals &amp; Corrections</button>
  </nav>

  <section id="tab-overview">
    <div class="grid" id="kpi-grid"></div>
    <div class="two-col">
      <div class="card" id="funnel-card"></div>
      <div class="card" id="validation-card"></div>
    </div>
  </section>

  <section id="tab-source" class="hidden">
    <div class="split">
      <div class="card"><div class="nav-list" id="source-nav"></div></div>
      <div class="card">
        <div class="section-title"><span id="source-title"></span><span class="badge" id="source-chars"></span></div>
        <pre class="doc" id="source-body"></pre>
      </div>
    </div>
  </section>

  <section id="tab-exports" class="hidden">
    <div class="split">
      <div class="card"><div class="nav-list" id="exports-nav"></div></div>
      <div class="card">
        <div class="section-title">
          <span id="export-title"></span>
          <div style="display:flex;gap:8px;align-items:center;">
            <span class="badge" id="export-chars"></span>
            <button class="btn" id="btn-copy-active-export" style="padding:5px 10px;font-size:12px;">Copy</button>
          </div>
        </div>
        <pre class="doc" id="export-body"></pre>
      </div>
    </div>
  </section>

  <section id="tab-evals" class="hidden">
    <div class="card" id="eval-report-banner" style="margin-bottom:16px;"></div>
    <div class="two-col" style="grid-template-columns: 1.4fr 1fr;">
      <div class="card" id="eval-cases-card"></div>
      <div class="card" id="corrections-card"></div>
    </div>
  </section>
</div>
<div class="toast" id="toast"></div>

<script id="studio-data" type="application/json">{safe_json}</script>
<script>
const LIVE_SERVER = {live_flag};
const DATA = JSON.parse(document.getElementById("studio-data").textContent);

function esc(s) {{
  return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}}
function toast(msg) {{
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2200);
}}
async function copyText(text, label) {{
  try {{
    await navigator.clipboard.writeText(text || "");
    toast("Copied " + label);
  }} catch {{
    toast("Copy failed — select text manually");
  }}
}}

// Header
document.getElementById("persona-name").textContent = DATA.meta.name;
document.getElementById("persona-role").textContent = DATA.meta.role_summary || "Auditable, testable distilled persona";
const val = DATA.validation;
const statusClass = !val.ok ? "err" : (val.warnings.length ? "warn" : "ok");
const statusText = !val.ok ? "VALIDATION FAILED" : (val.warnings.length ? "PASSED WITH WARNINGS" : "VALIDATED STRICT");
document.getElementById("meta-badges").innerHTML = [
  `<span class="badge ${{statusClass}}">${{statusText}}</span>`,
  `<span class="badge">skill: ${{esc(DATA.meta.skill_name)}}</span>`,
  `<span class="badge">lang: ${{esc(DATA.meta.language)}}</span>`,
  DATA.zip.exists ? `<span class="badge ok">${{esc(DATA.zip.filename)}} (${{(DATA.zip.size_bytes/1024).toFixed(1)}} KB)</span>` : ""
].join("");

if (LIVE_SERVER) {{
  if (DATA.zip.exists) document.getElementById("btn-download-zip").classList.remove("hidden");
  document.getElementById("btn-recompile").classList.remove("hidden");
}}
document.getElementById("btn-copy-compact").onclick = () => copyText(DATA.exports["persona_compact.md"], "persona_compact.md");
document.getElementById("btn-copy-system").onclick = () => copyText(DATA.exports["system_prompt.md"], "system_prompt.md");
document.getElementById("btn-recompile").onclick = async () => {{
  const res = await fetch("/api/recompile", {{ method: "POST" }});
  if (res.ok) {{ toast("Recompiled — reloading..."); setTimeout(() => location.reload(), 500); }}
  else toast("Recompile failed");
}};

// Tabs (supports URL hash #overview, #source, #exports, #evals)
function activateTab(tabId) {{
  const valid = ["overview", "source", "exports", "evals"];
  const target = valid.includes(tabId) ? tabId : "overview";
  document.querySelectorAll(".tab").forEach(b => b.classList.toggle("active", b.dataset.tab === target));
  valid.forEach(id => {{
    document.getElementById("tab-" + id).classList.toggle("hidden", target !== id);
  }});
}}
document.querySelectorAll(".tab").forEach(btn => {{
  btn.onclick = () => {{
    activateTab(btn.dataset.tab);
    if (history.replaceState) history.replaceState(null, "", "#" + btn.dataset.tab);
  }};
}});
if (location.hash) activateTab(location.hash.slice(1));

// KPI Grid
const stats = val.stats;
const compactChars = (DATA.exports["persona_compact.md"] || "").length;
const kpis = [
  {{ label: "4-Layer Core Profile", val: stats.core_chars.toLocaleString() + " ch", sub: `${{stats.profile_files}}/4 required profile files` }},
  {{ label: "Compact Prompt", val: compactChars.toLocaleString() + " ch", sub: "Dynamically distilled, zero hardcode" }},
  {{ label: "Domains & Cases", val: `${{stats.domain_files}} / ${{stats.case_files}}`, sub: "Task guides / desensitized cases" }},
  {{ label: "Regression Evals", val: `${{stats.eval_cases}}`, sub: `${{DATA.corrections.length}} logged corrections` }},
];
document.getElementById("kpi-grid").innerHTML = kpis.map(k => `
  <div class="card">
    <div class="kpi-label">${{esc(k.label)}}</div>
    <div class="kpi-val">${{esc(k.val)}}</div>
    <div class="kpi-sub">${{esc(k.sub)}}</div>
  </div>`).join("");

// Funnel / Asset Breakdown
const funnel = DATA.funnel;
if (funnel.has_staging_reports) {{
  const total = Math.max(1, funnel.total_kept + funnel.total_rejected);
  const keptPct = ((funnel.total_kept / total) * 100).toFixed(1);
  const rejPct = ((funnel.total_rejected / total) * 100).toFixed(1);
  const reasonBars = funnel.top_rejection_reasons.map(r => {{
    const pct = Math.min(100, Math.round((r.count / Math.max(1, funnel.total_rejected)) * 100));
    return `<div class="bar-row"><div class="bar-meta"><span>${{esc(r.reason)}}</span><span>${{r.count}}</span></div>
            <div class="bar-track"><div class="bar-fill err" style="width:${{pct}}%"></div></div></div>`;
  }}).join("");
  document.getElementById("funnel-card").innerHTML = `
    <div class="section-title"><span>Stage-1 Attribution &amp; Purity Funnel</span><span class="badge">${{total}} scanned</span></div>
    <div class="bar-row">
      <div class="bar-meta"><span>Verified Subject Signal Kept</span><span>${{funnel.total_kept}} (${{keptPct}}%)</span></div>
      <div class="bar-track"><div class="bar-fill ok" style="width:${{keptPct}}%"></div></div>
    </div>
    <div class="bar-row">
      <div class="bar-meta"><span>Noise / Clippings / Other Authors / Secrets Dropped</span><span>${{funnel.total_rejected}} (${{rejPct}}%)</span></div>
      <div class="bar-track"><div class="bar-fill err" style="width:${{rejPct}}%"></div></div>
    </div>
    <div style="margin-top:16px;font-size:12px;color:var(--muted);margin-bottom:8px;">TOP REJECTION REASONS (SAMPLE)</div>
    ${{reasonBars || '<p class="subtitle">No rejections recorded.</p>'}}
  `;
}} else {{
  const sections = Object.entries(DATA.profile).map(([k, v]) => [k, v.length]);
  const maxLen = Math.max(1, ...sections.map(s => s[1]));
  const bars = sections.map(([k, len]) => {{
    const pct = Math.round((len / maxLen) * 100);
    return `<div class="bar-row"><div class="bar-meta"><span>profile/${{esc(k)}}</span><span>${{len}} chars</span></div>
            <div class="bar-track"><div class="bar-fill" style="width:${{pct}}%"></div></div></div>`;
  }}).join("");
  document.getElementById("funnel-card").innerHTML = `
    <div class="section-title"><span>Curated 4-Layer Persona Architecture</span><span class="badge ok">100% Markdown</span></div>
    ${{bars}}
    <p class="subtitle" style="margin-top:12px;">Run <code>mindskill filter-*</code> to populate live Stage-1 attribution &amp; noise-filtering funnel reports here.</p>
  `;
}}

// Validation & Exports Card
const issuesHtml = [
  ...val.errors.map(e => `<div class="badge err" style="display:block;border-radius:8px;padding:7px 10px;margin-bottom:6px;">[ERROR] ${{esc(e)}}</div>`),
  ...val.warnings.map(w => `<div class="badge warn" style="display:block;border-radius:8px;padding:7px 10px;margin-bottom:6px;">[WARN] ${{esc(w)}}</div>`),
].join("") || `<div class="badge ok" style="display:block;border-radius:8px;padding:10px 12px;">All 4 profile layers, domains, cases, secret checks, and eval JSONL passed strict validation.</div>`;
const exportRows = Object.entries(DATA.exports).map(([k, v]) =>
  `<div class="bar-meta" style="padding:6px 0;border-bottom:1px solid var(--border);"><span>exports/${{esc(k)}}</span><span class="badge">${{v.length.toLocaleString()}} ch</span></div>`
).join("");
document.getElementById("validation-card").innerHTML = `
  <div class="section-title"><span>Trust Guard &amp; Compiled Artifacts</span><span class="badge">Zero Secrets</span></div>
  ${{issuesHtml}}
  <div style="margin-top:16px;">${{exportRows}}</div>
`;

// Source Explorer
const sourceItems = [];
Object.entries(DATA.profile).forEach(([k, v]) => sourceItems.push({{ group: "Profile (4 Layers)", label: k, body: v }}));
Object.entries(DATA.domains).forEach(([k, v]) => sourceItems.push({{ group: "Domains", label: k, body: v }}));
Object.entries(DATA.cases).forEach(([k, v]) => sourceItems.push({{ group: "Desensitized Cases", label: k, body: v }}));

function renderExplorer(items, navId, titleId, charsId, bodyId, onSelect) {{
  const nav = document.getElementById(navId);
  let lastGroup = "";
  nav.innerHTML = "";
  items.forEach((item, idx) => {{
    if (item.group && item.group !== lastGroup) {{
      const g = document.createElement("div");
      g.className = "nav-group";
      g.textContent = item.group;
      nav.appendChild(g);
      lastGroup = item.group;
    }}
    const btn = document.createElement("button");
    btn.className = "nav-item" + (idx === 0 ? " active" : "");
    btn.textContent = item.label;
    btn.onclick = () => {{
      nav.querySelectorAll(".nav-item").forEach(b => b.classList.remove("active"));
      btn.classList.add("active");
      document.getElementById(titleId).textContent = item.label;
      document.getElementById(charsId).textContent = item.body.length.toLocaleString() + " chars";
      document.getElementById(bodyId).textContent = item.body;
      if (onSelect) onSelect(item);
    }};
    nav.appendChild(btn);
  }});
  if (items.length) nav.querySelector(".nav-item").click();
}}
renderExplorer(sourceItems, "source-nav", "source-title", "source-chars", "source-body");

let activeExport = null;
const exportItems = Object.entries(DATA.exports).map(([k, v]) => ({{ group: "dist/exports", label: k, body: v }}));
renderExplorer(exportItems, "exports-nav", "export-title", "export-chars", "export-body", item => {{ activeExport = item; }});
document.getElementById("btn-copy-active-export").onclick = () => activeExport && copyText(activeExport.body, activeExport.label);

// Evals & Corrections
const rep = DATA.eval_report;
if (rep && rep.summary) {{
  const s = rep.summary;
  const baseBadge = s.baseline_avg_hit_rate != null
    ? `<span class="badge ok">A/B Delta: ${{((s.avg_hit_rate - s.baseline_avg_hit_rate)*100).toFixed(1)}}% vs Baseline</span>`
    : "";
  document.getElementById("eval-report-banner").innerHTML = `
    <div class="section-title" style="margin:0;">
      <span>Latest Regression Eval Report (${{esc(rep.mode)}})</span>
      <div class="badges" style="margin:0;">
        <span class="badge ok">Pass: ${{s.pass_count}}/${{s.evaluated_cases}} (${{(s.pass_rate*100).toFixed(0)}}%)</span>
        <span class="badge">Avg Hit: ${{(s.avg_hit_rate*100).toFixed(0)}}%</span>
        <span class="badge ${{s.avoid_violation_cases ? 'err' : 'ok'}}">Avoid Violations: ${{s.avoid_violation_cases}}</span>
        ${{baseBadge}}
      </div>
    </div>`;
}} else {{
  document.getElementById("eval-report-banner").innerHTML = `
    <div class="section-title" style="margin:0;">
      <span>Regression Eval Suite (${{DATA.eval_cases.length}} cases ready)</span>
      <span class="badge">Run: mindskill eval --workspace ${{esc(DATA.workspace)}} --model &lt;model&gt; --compare-baseline</span>
    </div>`;
}}

document.getElementById("eval-cases-card").innerHTML = `
  <div class="section-title"><span>Regression Cases (evals/cases.jsonl)</span><span class="badge">${{DATA.eval_cases.length}} cases</span></div>
  ${{DATA.eval_cases.map(c => `
    <div class="eval-card">
      <div class="bar-meta"><strong>${{esc(c.id)}}</strong><span class="badge">${{esc(c.domain || 'general')}}</span></div>
      <div style="font-size:13.5px;margin-top:6px;">${{esc(c.prompt)}}</div>
      <div class="pill-row">
        ${{(c.must_hit || []).map(h => `<span class="pill hit">✓ ${{esc(h)}}</span>`).join("")}}
        ${{(c.must_avoid || []).map(a => `<span class="pill avoid">✕ ${{esc(a)}}</span>`).join("")}}
      </div>
      ${{c.reference_stance ? `<div class="subtitle" style="margin-top:8px;">Stance: ${{esc(c.reference_stance)}}</div>` : ""}}
    </div>`).join("") || '<p class="subtitle">No eval cases yet.</p>'}}
`;

document.getElementById("corrections-card").innerHTML = `
  <div class="section-title"><span>Drift Corrections (corrections/log.jsonl)</span><span class="badge">${{DATA.corrections.length}}</span></div>
  ${{DATA.corrections.map(c => `
    <div class="eval-card">
      <div class="bar-meta"><strong>${{esc(c.id)}}</strong><span class="badge ${{c.status === 'promoted' ? 'ok' : 'warn'}}">${{esc(c.status || 'pending')}}</span></div>
      <div style="font-size:13px;margin-top:6px;">${{esc(c.root_principle || c.expected_response)}}</div>
      <div class="subtitle" style="margin-top:6px;">Trigger: ${{esc(c.trigger_prompt)}}</div>
    </div>`).join("") || '<p class="subtitle">No drift corrections logged yet. Run <code>mindskill correct add ... --promote</code> whenever the persona drifts.</p>'}}
`;
</script>
</body>
</html>
"""


def serve_studio(workspace_dir: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    ws = workspace_dir.resolve()

    class StudioHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: object) -> None:
            return

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                payload = collect_studio_payload(ws, auto_compile=True)
                body = render_studio_html(payload, live_server=True).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/api/data":
                payload = collect_studio_payload(ws, auto_compile=True)
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if self.path == "/download/skill.zip":
                payload = collect_studio_payload(ws, auto_compile=True)
                zip_path = ws / "dist" / "exports" / payload["zip"]["filename"]
                if not zip_path.exists():
                    self.send_error(404, "Compiled skill zip not found")
                    return
                data = zip_path.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{zip_path.name}"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self.send_error(404, "Not found")

        def do_POST(self) -> None:
            if self.path == "/api/recompile":
                try:
                    bundle = compile_bundle(ws, ws / "dist")
                    body = json.dumps({"ok": True, "name": bundle["name"], "skill_name": bundle["skill_name"]}).encode("utf-8")
                    self.send_response(200)
                except Exception as exc:
                    body = json.dumps({"ok": False, "error": str(exc)}).encode("utf-8")
                    self.send_response(400)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self.send_error(404, "Not found")

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    with ReusableTCPServer((host, port), StudioHandler) as httpd:
        url = f"http://{host}:{port}"
        print(f"MindSkill Studio running for {ws} -> {url} (Ctrl+C to stop)")
        if open_browser:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped MindSkill Studio.")


def add_parser(subparsers: argparse._SubParsersAction) -> None:
    p = subparsers.add_parser(
        "studio",
        help="Launch the zero-dependency local Web Studio (or export a static HTML dashboard snapshot).",
    )
    p.add_argument("--workspace", type=Path, default=Path("workspace"), help="Workspace directory")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-open", action="store_true", help="Do not auto-open the system browser")
    p.add_argument("--export-html", type=Path, default=None, help="Write a standalone HTML snapshot instead of starting a server")
    p.set_defaults(func=_run_cli)


def _run_cli(args: argparse.Namespace) -> None:
    if args.export_html is not None:
        payload = collect_studio_payload(args.workspace, auto_compile=True)
        html_doc = render_studio_html(payload, live_server=False)
        args.export_html.parent.mkdir(parents=True, exist_ok=True)
        args.export_html.write_text(html_doc, encoding="utf-8")
        print(f"Exported MindSkill Studio snapshot -> {args.export_html} ({len(html_doc)} chars)")
        return
    serve_studio(args.workspace, host=args.host, port=args.port, open_browser=not args.no_open)
