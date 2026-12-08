"""Model Context Protocol (MCP) server for CodePulse backed by Relate single-file `.rl`.

Allows AI coding agents (Antigravity, Claude Code, Cursor, etc.) to query multi-hop
blast radius, run hybrid vector+graph search, and transactionally record ADRs, bugs,
and agent sessions into `data/codepulse.rl`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

try:
    from mcp.server.mcpserver import MCPServer as _MCPServer
except ImportError:  # pragma: no cover - mcp v1 fallback
    from mcp.server.fastmcp import FastMCP as _MCPServer

from codepulse.graph_store import CodePulseGraph


def create_mcp_server(db_path: str | Path | None = None) -> _MCPServer:
    resolved_db = Path(db_path or os.environ.get("CODEPULSE_DB", "data/codepulse.rl"))
    graph = CodePulseGraph(resolved_db)

    mcp = _MCPServer("CodePulse (Relate Graph Memory)")

    @mcp.tool()
    def get_blast_radius(file_path: str, max_hops: int = 3) -> str:
        """Compute 1..3-hop dependency blast radius, impacted API endpoints, governing ADRs, and past bugs for a file."""
        result = graph.get_blast_radius(file_path, max_hops=max_hops)
        return json.dumps(result, indent=2)

    @mcp.tool()
    def hybrid_search(query: str, limit: int = 6) -> str:
        """Run hybrid vector similarity + 1-hop graph context search across files, symbols, ADRs, and bugs in Relate."""
        result = graph.hybrid_search(query, limit=limit)
        return json.dumps(result, indent=2)

    @mcp.tool()
    def record_decision(
        title: str,
        summary: str,
        target_files: list[str],
        status: str = "Accepted",
    ) -> str:
        """Transactionally persist a new Architectural Decision (ADR) into Relate and link it to governed files."""
        result = graph.record_decision(
            title=title, summary=summary, target_files=target_files, status=status
        )
        return json.dumps(result, indent=2)

    @mcp.tool()
    def record_bug(
        title: str,
        root_cause: str,
        target_files: list[str],
        severity: str = "HIGH",
        fix_notes: str = "",
    ) -> str:
        """Transactionally record a bug/regression in Relate linked to affected files so future agents avoid repeating it."""
        result = graph.record_bug(
            title=title,
            root_cause=root_cause,
            target_files=target_files,
            severity=severity,
            fix_notes=fix_notes,
        )
        return json.dumps(result, indent=2)

    @mcp.tool()
    def record_agent_session(
        agent_name: str,
        task: str,
        outcome: str,
        target_files: list[str],
    ) -> str:
        """Record a coding agent session and the files it touched into shared Relate transactional memory."""
        result = graph.record_agent_session(
            agent_name=agent_name,
            task=task,
            outcome=outcome,
            target_files=target_files,
        )
        return json.dumps(result, indent=2)

    @mcp.tool()
    def graph_stats() -> str:
        """Return Relate `.rl` store size, node counts by label, and relationship counts."""
        return json.dumps(graph.get_stats(), indent=2)

    return mcp


def run_mcp_stdio(db_path: str | Path | None = None) -> None:
    server = create_mcp_server(db_path=db_path)
    server.run(transport="stdio")


if __name__ == "__main__":
    run_mcp_stdio()
