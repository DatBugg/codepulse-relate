# ADR-002: Offline-First Deterministic Hybrid Vectors in Relate

- **ID:** ADR-002
- **Status:** Accepted
- **Date:** 2026-12-08
- **Applies-To:** src/codepulse/embeddings.py, src/codepulse/graph_store.py, src/codepulse/gemini_advisor.py

## Context
Semantic search over architectural decisions, bugs, and symbols is essential for GraphRAG, but requiring a paid API key or heavy local GPU model breaks reproducibility and offline developer usage.

## Decision
Generate deterministic 64-dimensional normalized feature vectors in pure Python (`embeddings.py`) stored directly as Relate `FLOAT32` `vector()` properties and queried via `vector.similarity.cosine()` inside Cypher 25. Use Gemini API (`google-genai`) optionally for narrative Pre-Flight Risk Reports on top of the Relate subgraph.

## Consequences
- Hybrid vector + graph retrieval works 100% offline with zero GPU and zero API keys.
- Adding `GEMINI_API_KEY` upgrades risk synthesis without changing the underlying Relate graph schema.
