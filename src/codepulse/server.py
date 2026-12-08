"""FastAPI web server for CodePulse interactive Graph Explorer & REST API."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from codepulse.gemini_advisor import generate_risk_report
from codepulse.graph_store import CodePulseGraph
from codepulse.indexer import index_repository

_STATIC_DIR = Path(__file__).parent / "static"


class RiskReportRequest(BaseModel):
    file_path: str
    max_hops: int = Field(default=3, ge=1, le=5)
    change_description: str = ""
    gemini_api_key: str | None = None


class DecisionRequest(BaseModel):
    title: str = Field(min_length=3)
    summary: str = Field(min_length=5)
    target_files: list[str] = Field(min_length=1)
    status: str = "Accepted"


class BugRequest(BaseModel):
    title: str = Field(min_length=3)
    root_cause: str = Field(min_length=5)
    target_files: list[str] = Field(min_length=1)
    severity: str = "HIGH"
    fix_notes: str = ""


class CypherRequest(BaseModel):
    query: str = Field(min_length=3)


class IndexTargetRequest(BaseModel):
    source: str = Field(min_length=1, description="'self', 'fintech', local folder path, or https://github.com/owner/repo")


def create_app(
    db_path: str | Path | None = None,
    repo_root: str | Path | None = None,
) -> FastAPI:
    resolved_db = Path(db_path or os.environ.get("CODEPULSE_DB", "data/codepulse.rl"))
    resolved_repo = Path(repo_root or Path.cwd())
    graph = CodePulseGraph(resolved_db)

    app = FastAPI(
        title="CodePulse — Relate Graph Memory",
        description="Single-file Relate graph explorer, blast-radius analyzer, and agent memory.",
        version="0.1.0",
    )

    @app.get("/", response_class=HTMLResponse)
    def serve_ui() -> HTMLResponse:
        index_html = _STATIC_DIR / "index.html"
        if not index_html.exists():
            return HTMLResponse("<h1>CodePulse UI not found</h1>", status_code=404)
        return HTMLResponse(
            index_html.read_text(encoding="utf-8"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    @app.get("/api/stats")
    def api_stats() -> dict[str, Any]:
        return graph.get_stats()

    @app.get("/api/files")
    def api_files() -> list[dict[str, Any]]:
        return graph.list_files()

    @app.get("/api/graph")
    def api_graph(include_symbols: bool = False) -> dict[str, Any]:
        return graph.get_full_graph(include_symbols=include_symbols)

    @app.get("/api/blast-radius")
    def api_blast_radius(
        file_path: str = Query(..., description="Relative path of the target file"),
        max_hops: int = Query(3, ge=1, le=5),
    ) -> dict[str, Any]:
        try:
            return graph.get_blast_radius(file_path, max_hops=max_hops)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/search")
    def api_search(
        q: str = Query(..., min_length=1, description="Natural language or symbol query"),
        limit: int = Query(8, ge=1, le=20),
    ) -> dict[str, Any]:
        return graph.hybrid_search(q, limit=limit)

    @app.post("/api/risk-report")
    def api_risk_report(req: RiskReportRequest) -> dict[str, Any]:
        try:
            blast = graph.get_blast_radius(req.file_path, max_hops=req.max_hops)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        report = generate_risk_report(
            blast,
            change_description=req.change_description,
            api_key=req.gemini_api_key,
        )
        return {"blast_radius": blast, "report": report}

    @app.post("/api/decisions")
    def api_record_decision(req: DecisionRequest) -> dict[str, Any]:
        return graph.record_decision(
            title=req.title,
            summary=req.summary,
            target_files=req.target_files,
            status=req.status,
        )

    @app.post("/api/bugs")
    def api_record_bug(req: BugRequest) -> dict[str, Any]:
        return graph.record_bug(
            title=req.title,
            root_cause=req.root_cause,
            target_files=req.target_files,
            severity=req.severity,
            fix_notes=req.fix_notes,
        )

    @app.post("/api/cypher")
    def api_cypher(req: CypherRequest) -> dict[str, Any]:
        try:
            return graph.run_readonly_cypher(req.query)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/reindex")
    def api_reindex() -> dict[str, Any]:
        return index_repository(resolved_repo, resolved_db, reset=True, seed_history=True)

    @app.post("/api/index-target")
    def api_index_target(req: IndexTargetRequest) -> dict[str, Any]:
        src = req.source.strip()
        if src == "self":
            return index_repository(resolved_repo, resolved_db, reset=True, seed_history=True)
        if src == "fintech":
            fintech_dir = resolved_repo / "examples" / "fintech-payments"
            if not fintech_dir.exists():
                raise HTTPException(status_code=404, detail="Fintech example directory not found")
            return index_repository(fintech_dir, resolved_db, reset=True, seed_history=True)
        if src.startswith("https://github.com/"):
            with tempfile.TemporaryDirectory(prefix="codepulse_clone_") as tmp_dir:
                proc = subprocess.run(
                    ["git", "clone", "--depth", "1", src, tmp_dir],
                    capture_output=True,
                    text=True,
                    timeout=45,
                )
                if proc.returncode != 0:
                    raise HTTPException(status_code=400, detail=f"git clone failed: {proc.stderr.strip()[:200]}")
                return index_repository(tmp_dir, resolved_db, reset=True, seed_history=False)
        target_path = Path(src).expanduser().resolve()
        if not target_path.exists() or not target_path.is_dir():
            raise HTTPException(status_code=404, detail=f"Directory not found: {src}")
        return index_repository(target_path, resolved_db, reset=True, seed_history=False)

    return app


app = create_app()
