"""Gemini-powered Pre-Flight Risk Report synthesizer with offline graph fallback.

Uses the current `google-genai` SDK (`from google import genai`) when a Gemini API key
is supplied via `GEMINI_API_KEY` or request header/body. When no key is present, returns
a structured deterministic Pre-Flight Risk Report computed directly from the Relate graph.
"""

from __future__ import annotations

import json
import os
from typing import Any

from google import genai
from google.genai import types


def _deterministic_report(blast: dict[str, Any], change_description: str) -> dict[str, Any]:
    target = blast["target"]
    impacted = blast["impacted_files"]
    endpoints = blast["impacted_endpoints"]
    decisions = blast["governing_decisions"]
    bugs = blast["related_bugs"]

    hop1 = [f["path"] for f in impacted if f["hops"] == 1]
    hop2 = [f["path"] for f in impacted if f["hops"] >= 2]

    warnings: list[str] = []
    if hop1:
        warnings.append(
            f"Direct breaking surface: {len(hop1)} module(s) import `{target['path']}` directly ({', '.join(hop1[:4])})."
        )
    if hop2:
        warnings.append(
            f"Transitive ripple: {len(hop2)} downstream file(s) are 2–3 hops away ({', '.join(hop2[:4])})."
        )
    if endpoints:
        ep_list = ", ".join(f"{e['method']} {e['route']}" for e in endpoints[:4])
        warnings.append(f"Exposed API impact: {len(endpoints)} endpoint(s) sit in the blast zone ({ep_list}).")
    for d in decisions:
        warnings.append(f"Governing constraint {d['id']} ({d['title']}): {d['summary']}")
    for b in bugs:
        warnings.append(f"Past regression {b['id']} [{b['severity']}]: {b['title']} — {b['root_cause']}")

    if not warnings:
        warnings.append("Low-coupling leaf module: no upstream dependents or active ADRs in the Relate graph.")

    checklist = [
        f"Verify direct callers of `{target['path']}` before merging.",
        *[f"Re-check ADR `{d['id']}` constraints remain intact." for d in decisions[:3]],
        *[f"Add regression test covering `{b['id']}` ({b['title']})." for b in bugs[:2]],
        "Run `pytest` and re-index `data/codepulse.rl` after structural changes.",
    ]

    summary = (
        f"Modifying `{target['path']}` carries a **{blast['risk_level']} ({blast['risk_score']}/100)** "
        f"blast radius across {len(impacted)} dependent file(s), {len(endpoints)} API endpoint(s), "
        f"{len(decisions)} governing ADR(s), and {len(bugs)} historical bug(s)."
    )
    if change_description.strip():
        summary += f" Proposed change: \"{change_description.strip()}\"."

    return {
        "mode": "relate-graph-offline",
        "model": None,
        "risk_level": blast["risk_level"],
        "risk_score": blast["risk_score"],
        "executive_summary": summary,
        "key_warnings": warnings,
        "recommended_checklist": checklist,
        "note": "Computed 100% offline from Relate graph topology. Supply a Gemini API key to enable AI-synthesized diff & ADR conflict analysis.",
    }


ALLOWED_GEMINI_MODELS = ("gemini-4-hydrogen", "gemini-4-neon", "gemini-4-carbon")
DEFAULT_GEMINI_MODEL = "gemini-4-hydrogen"


def generate_risk_report(
    blast: dict[str, Any],
    change_description: str = "",
    api_key: str | None = None,
    model_name: str | None = None,
) -> dict[str, Any]:
    """Generate a Pre-Flight Risk Report from Relate blast-radius context."""
    resolved_key = (api_key or os.environ.get("GEMINI_API_KEY", "")).strip()
    if not resolved_key:
        return _deterministic_report(blast, change_description)

    requested = (model_name or os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip()
    model = requested if requested in ALLOWED_GEMINI_MODELS else DEFAULT_GEMINI_MODEL

    compact_context = {
        "target_file": blast["target"],
        "proposed_change": change_description or "General refactor / modification",
        "graph_risk_score": blast["risk_score"],
        "graph_risk_level": blast["risk_level"],
        "impacted_files": [
            {"path": f["path"], "hops": f["hops"], "summary": f["summary"]}
            for f in blast["impacted_files"]
        ],
        "impacted_endpoints": [
            f"{e['method']} {e['route']} ({e['handler']})" for e in blast["impacted_endpoints"]
        ],
        "governing_decisions": [
            {"id": d["id"], "title": d["title"], "summary": d["summary"]}
            for d in blast["governing_decisions"]
        ],
        "historical_bugs": [
            {"id": b["id"], "severity": b["severity"], "title": b["title"], "root_cause": b["root_cause"]}
            for b in blast["related_bugs"]
        ],
        "semantic_matches": blast["semantic_matches"],
    }

    prompt = (
        "You are a principal software architect reviewing a proposed code change using connected "
        "graph context extracted from a Relate (Neo4j) embedded graph database.\n"
        "Return ONLY valid JSON with keys:\n"
        '  "executive_summary": string (2-3 crisp sentences),\n'
        '  "key_warnings": array of 3-5 concrete, file-specific risk strings referencing exact file paths, ADRs, or bugs,\n'
        '  "recommended_checklist": array of 3-5 actionable pre-merge verification steps.\n\n'
        f"RELATE GRAPH CONTEXT:\n{json.dumps(compact_context, indent=2)}"
    )

    try:
        client = genai.Client(api_key=resolved_key)
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2,
            ),
        )
        parsed = json.loads(response.text or "{}")
        return {
            "mode": "gemini-api",
            "model": model,
            "risk_level": blast["risk_level"],
            "risk_score": blast["risk_score"],
            "executive_summary": parsed.get("executive_summary", ""),
            "key_warnings": parsed.get("key_warnings", []),
            "recommended_checklist": parsed.get("recommended_checklist", []),
            "note": f"Synthesized by {model} grounded strictly in Relate graph context.",
        }
    except Exception as exc:
        fallback = _deterministic_report(blast, change_description)
        fallback["note"] = f"Gemini call failed ({type(exc).__name__}); returned offline Relate graph report."
        return fallback
