# ADR-003: Transactional MCP Memory Surface for Multi-Agent Workflows

- **ID:** ADR-003
- **Status:** Accepted
- **Date:** 2026-12-08
- **Applies-To:** src/codepulse/mcp_server.py, src/codepulse/server.py, src/codepulse/graph_store.py

## Context
When multiple coding agents work on the same repository, they can silently violate architectural decisions or overwrite each other's findings unless shared memory is exposed through a standard protocol with transactional writes.

## Decision
Expose CodePulse's Relate graph via a Model Context Protocol (MCP) stdio server with dedicated tools (`get_blast_radius`, `explain_architecture`, `search_decisions_and_bugs`, `record_decision`, `record_agent_session`) backed by explicit Relate transactions.

## Consequences
- Any MCP-compatible coding agent (Antigravity, Claude Code, Cursor) can inspect blast radius before editing files.
- Agents persist decisions and session outcomes directly into `codepulse.rl` with ACID semantics.
