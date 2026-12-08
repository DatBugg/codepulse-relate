# ADR-001: Single-File Relate Store for Portable Agent Memory

- **ID:** ADR-001
- **Status:** Accepted
- **Date:** 2026-12-08
- **Applies-To:** src/codepulse/graph_store.py, src/codepulse/indexer.py, src/codepulse/cli.py

## Context
AI coding agents lose architectural context across sessions and cannot easily trace multi-hop dependencies or why design constraints exist. Running a separate database server adds operational friction for local developer workflows and CI pipelines.

## Decision
Store the entire repository knowledge graph (files, symbols, endpoints, decisions, bugs, and agent sessions) in a single portable Relate bundle (`data/codepulse.rl`) using `relate-db` in-process.

## Consequences
- Zero external server setup: `git clone` immediately includes an inspectable, queryable `.rl` graph store.
- Transactional commits keep concurrent MCP agent writes safe and consistent.
- All graph queries execute in-process with sub-millisecond latency via Cypher 25.
