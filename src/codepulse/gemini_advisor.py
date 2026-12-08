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


def _structural_only_notice(blast: dict[str, Any]) -> dict[str, Any]:
    target = blast["target"]
    impacted = blast["impacted_files"]
    endpoints = blast["impacted_endpoints"]
    decisions = blast["governing_decisions"]
    bugs = blast["related_bugs"]

    hop1 = [f["path"] for f in impacted if f["hops"] == 1]
    hop2 = [f["path"] for f in impacted if f["hops"] >= 2]

    structural_facts: list[str] = []
    if hop1:
        structural_facts.append(
            f"Hop 1 direct importers ({len(hop1)}): {', '.join(f'`{p}`' for p in hop1[:4])}."
        )
    if hop2:
        structural_facts.append(
            f"Hop 2+ transitive dependents ({len(hop2)}): {', '.join(f'`{p}`' for p in hop2[:4])}."
        )
    if endpoints:
        ep_list = ", ".join(f"`{e['method']} {e['route']}`" for e in endpoints[:4])
        structural_facts.append(f"Exposed API endpoints ({len(endpoints)}): {ep_list}.")
    for d in decisions:
        structural_facts.append(f"Governing ADR `{d['id']}` ({d['title']}): {d['summary']}")
    for b in bugs:
        structural_facts.append(f"Past regression `{b['id']}` [{b['severity']}]: {b['title']}")

    if not structural_facts:
        structural_facts.append("Leaf module: no upstream importers, ADRs, or bugs linked in Relate.")

    checklist = [
        "Supply a Gemini 4 Hydrogen API key (`GEMINI_API_KEY`) to semantically evaluate your proposed edit against these ADRs & callers.",
        f"Verify direct callers of `{target['path']}` before merging.",
        *[f"Review ADR `{d['id']}` constraints manually." for d in decisions[:2]],
    ]

    summary = (
        f"**Gemini 4 Hydrogen API key required** to semantically analyze your proposed edit. "
        f"Without an API key, Relate still mapped the exact structural blast radius offline: "
        f"**{len(impacted)} dependent file(s)**, **{len(endpoints)} endpoint(s)**, "
        f"**{len(decisions)} ADR(s)**, and **{len(bugs)} bug(s)**."
    )

    return {
        "mode": "api-key-required",
        "requires_api_key": True,
        "model": None,
        "risk_level": blast["risk_level"],
        "risk_score": blast["risk_score"],
        "executive_summary": summary,
        "key_warnings": structural_facts,
        "recommended_checklist": checklist,
        "note": "No LLM was called. Showing pure structural facts from Relate (.rl); add a Gemini 4 Hydrogen API key for AI semantic change review.",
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
        return _structural_only_notice(blast)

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
            "requires_api_key": False,
            "model": model,
            "risk_level": blast["risk_level"],
            "risk_score": blast["risk_score"],
            "executive_summary": parsed.get("executive_summary", ""),
            "key_warnings": parsed.get("key_warnings", []),
            "recommended_checklist": parsed.get("recommended_checklist", []),
            "note": f"Synthesized by {model} grounded strictly in Relate graph context.",
        }
    except Exception as exc:
        fallback = _structural_only_notice(blast)
        fallback["note"] = f"Gemini call failed ({type(exc).__name__}); showing pure Relate structural facts."
        return fallback
