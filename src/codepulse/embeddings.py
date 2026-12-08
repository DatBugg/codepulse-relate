"""Deterministic offline 64-dim embeddings for Relate hybrid vector + graph search.

No local GPU or external API key is required: token + character trigram feature hashing
produces L2-normalized FLOAT32 vectors compatible with Relate's `vector(..., 64, FLOAT32)`
and `vector.similarity.cosine()`.
"""

from __future__ import annotations

import hashlib
import math
import re

VECTOR_DIM = 64

# Lightweight domain concept expansion so semantic queries (e.g. "database", "crash",
# "agent", "api") align closely with code symbols, ADRs, and bug reports.
_CONCEPT_EXPANSIONS: dict[str, tuple[str, ...]] = {
    "database": ("relate", "graph", "store", "cypher", "wal", "transaction", "bundle"),
    "relate": ("graph", "database", "cypher", "store", "vector", "node", "edge"),
    "graph": ("relate", "node", "edge", "traversal", "hop", "blast", "dependency"),
    "blast": ("impact", "radius", "dependency", "downstream", "upstream", "risk", "breaking"),
    "risk": ("blast", "bug", "failure", "regression", "security", "breaking", "impact"),
    "bug": ("error", "crash", "fix", "regression", "failure", "exception", "issue"),
    "agent": ("mcp", "llm", "gemini", "memory", "session", "tool", "autonomous"),
    "mcp": ("agent", "protocol", "tool", "stdio", "memory", "server"),
    "api": ("endpoint", "route", "http", "fastapi", "rest", "server", "request"),
    "endpoint": ("api", "route", "fastapi", "http", "handler", "server"),
    "vector": ("embedding", "cosine", "similarity", "semantic", "hybrid", "search"),
    "decision": ("adr", "architecture", "constraint", "rule", "rationale", "design"),
    "adr": ("decision", "architecture", "constraint", "design", "policy"),
    "security": ("auth", "key", "secret", "injection", "readonly", "validation"),
    "ui": ("frontend", "html", "canvas", "graph", "interactive", "browser", "visualizer"),
}

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def _hash_bucket(feature: str) -> tuple[int, float]:
    digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
    bucket = int.from_bytes(digest[:4], "little") % VECTOR_DIM
    sign = 1.0 if (digest[4] & 1) == 0 else -1.0
    return bucket, sign


def embed_text(text: str) -> list[float]:
    """Return an L2-normalized 64-dim float vector for Relate `vector($v, 64, FLOAT32)`."""
    vec = [0.0] * VECTOR_DIM
    normalized = text.lower().strip()
    if not normalized:
        vec[0] = 1.0
        return vec

    raw_tokens = _TOKEN_RE.findall(normalized)
    tokens: list[str] = []
    for tok in raw_tokens:
        # Split snake_case / camel-like fragments
        parts = [p for p in tok.split("_") if len(p) >= 2]
        tokens.extend(parts or [tok])

    for tok in tokens:
        idx, sign = _hash_bucket(f"w:{tok}")
        vec[idx] += 2.0 * sign

        # Character trigrams capture morphological similarity (index/indexer/indexing)
        if len(tok) >= 3:
            for i in range(len(tok) - 2):
                tri = tok[i : i + 3]
                t_idx, t_sign = _hash_bucket(f"g:{tri}")
                vec[t_idx] += 0.45 * t_sign

        # Concept expansion for semantic recall across code + ADRs + bugs
        for syn in _CONCEPT_EXPANSIONS.get(tok, ()):
            s_idx, s_sign = _hash_bucket(f"w:{syn}")
            vec[s_idx] += 0.85 * s_sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0.0:
        vec[0] = 1.0
        return vec
    return [round(v / norm, 6) for v in vec]
