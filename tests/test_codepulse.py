"""End-to-end test suite for CodePulse backed by Relate single-file `.rl` stores."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from codepulse.graph_store import CodePulseGraph
from codepulse.indexer import index_repository
from codepulse.server import create_app

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def indexed_db(tmp_path: Path) -> Path:
    db_file = tmp_path / "test_codepulse.rl"
    res = index_repository(REPO_ROOT, db_file, reset=True, seed_history=True)
    assert res["files_indexed"] >= 7
    assert res["adrs_indexed"] >= 3
    assert db_file.exists()
    return db_file


def test_blast_radius_multi_hop(indexed_db: Path) -> None:
    graph = CodePulseGraph(indexed_db)
    blast = graph.get_blast_radius("src/codepulse/graph_store.py", max_hops=3)

    assert blast["target"]["path"] == "src/codepulse/graph_store.py"
    impacted_paths = {f["path"] for f in blast["impacted_files"]}
    # Direct callers (Hop 1) and frontend (Hop 2 via server.py -> /api/...)
    assert "src/codepulse/server.py" in impacted_paths
    assert "src/codepulse/mcp_server.py" in impacted_paths
    assert "src/codepulse/static/index.html" in impacted_paths

    assert len(blast["impacted_endpoints"]) >= 5
    assert any(d["id"] == "ADR-001" for d in blast["governing_decisions"])
    assert any(b["id"] == "BUG-001" for b in blast["related_bugs"])
    assert blast["risk_score"] >= 50


def test_hybrid_vector_search(indexed_db: Path) -> None:
    graph = CodePulseGraph(indexed_db)
    res = graph.hybrid_search("lock contention single file relate transaction", limit=6)
    assert len(res["results"]) >= 3
    top_ids = [r["id"] for r in res["results"]]
    assert any(i in top_ids for i in ("BUG-001", "ADR-001", "FILE:src/codepulse/graph_store.py"))


def test_transactional_memory_writes(indexed_db: Path) -> None:
    graph = CodePulseGraph(indexed_db)
    dec = graph.record_decision(
        title="Keep Cypher playground strictly read-only",
        summary="Prevent accidental graph mutation from arbitrary UI queries.",
        target_files=["src/codepulse/graph_store.py"],
    )
    assert dec["id"].startswith("ADR-")

    blast = graph.get_blast_radius("src/codepulse/graph_store.py", max_hops=2)
    assert any(d["id"] == dec["id"] for d in blast["governing_decisions"])


def test_readonly_cypher_guardrail(indexed_db: Path) -> None:
    graph = CodePulseGraph(indexed_db)
    ok = graph.run_readonly_cypher("MATCH (f:File) RETURN count(f) AS total")
    assert ok["rows"][0]["total"] >= 7

    with pytest.raises(ValueError, match="read-only"):
        graph.run_readonly_cypher("CREATE (x:Test {name: 'blocked'})")


def test_fastapi_endpoints_and_offline_risk_report(indexed_db: Path) -> None:
    app = create_app(db_path=indexed_db, repo_root=REPO_ROOT)
    client = TestClient(app)

    assert client.get("/").status_code == 200
    stats = client.get("/api/stats").json()
    assert stats["total_nodes"] > 15
    assert stats["total_relationships"] > 20

    report_res = client.post(
        "/api/risk-report",
        json={
            "file_path": "src/codepulse/embeddings.py",
            "max_hops": 3,
            "change_description": "Change VECTOR_DIM from 64 to 128",
        },
    )
    assert report_res.status_code == 200
    payload = report_res.json()
    assert payload["report"]["mode"] == "api-key-required"
    assert payload["report"]["requires_api_key"] is True
    assert len(payload["report"]["key_warnings"]) >= 1
    assert payload["blast_radius"]["roi_comparison"]["with_codepulse"]["token_savings_pct"] > 50


def test_fintech_sample_indexing_and_api_switch(tmp_path: Path) -> None:
    db_file = tmp_path / "fintech.rl"
    app = create_app(db_path=db_file, repo_root=REPO_ROOT)
    client = TestClient(app)

    res = client.post("/api/index-target", json={"source": "fintech"})
    assert res.status_code == 200
    assert res.json()["files_indexed"] == 5
    assert res.json()["adrs_indexed"] == 2

    blast = client.get("/api/blast-radius", params={"file_path": "ledger.py", "max_hops": 3}).json()
    impacted = {f["path"] for f in blast["impacted_files"]}
    assert "checkout_service.py" in impacted
    assert "api.py" in impacted
    assert any(d["id"] == "ADR-101" for d in blast["governing_decisions"])
    assert any(b["id"] == "BUG-101" for b in blast["related_bugs"])


def test_mcp_server_registers_all_tools(indexed_db: Path) -> None:
    from codepulse.mcp_server import create_mcp_server

    server = create_mcp_server(db_path=indexed_db)
    assert server is not None
    # Verify graph_store methods backing MCP tools work end-to-end
    graph = CodePulseGraph(indexed_db)
    ses = graph.record_agent_session(
        agent_name="Pytest MCP Agent",
        task="Verify transactional session recording",
        outcome="Committed cleanly to Relate .rl",
        target_files=["src/codepulse/mcp_server.py"],
    )
    assert ses["id"].startswith("SES-")

