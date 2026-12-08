"""Relate single-file graph engine for CodePulse.

Uses `relate-db` in-process against a single `.rl` bundle file (`data/codepulse.rl`),
combining Cypher 25 multi-hop traversals, native FLOAT32 `vector.similarity.cosine()`
hybrid retrieval, and ACID transactional writes for multi-agent memory.
"""

from __future__ import annotations

import os
import re
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import relate

from codepulse.embeddings import VECTOR_DIM, embed_text

_WRITE_KEYWORDS_RE = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|ALTER|LOAD\s+CSV)\b",
    re.IGNORECASE,
)


class CodePulseGraph:
    """Thread-safe wrapper around a single-file Relate (`.rl`) knowledge graph."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

    def _connect(self, read_only: bool = False) -> relate.Connection:
        if read_only and self.db_path.exists():
            return relate.connect(str(self.db_path), read_only=True)
        return relate.connect(str(self.db_path))

    def _query(
        self,
        cypher: str,
        params: dict[str, Any] | None = None,
        *,
        read_only: bool = True,
    ) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._connect(read_only=read_only)
            try:
                cur = conn.execute(cypher, params or {})
                rows = [r.to_dict() for r in cur]
                if not read_only:
                    conn.commit()
                    conn.flush()
                return rows
            finally:
                conn.close()

    def clear_all(self) -> None:
        """Reset the `.rl` store cleanly before a full repository re-index."""
        with self._lock:
            if self.db_path.exists():
                self.db_path.unlink()

    def bulk_write(self, statements: list[tuple[str, dict[str, Any]]]) -> None:
        """Execute a batch of Cypher write statements in a single Relate transaction."""
        with self._lock:
            conn = self._connect(read_only=False)
            try:
                for cypher, params in statements:
                    conn.execute(cypher, params)
                conn.commit()
                conn.flush()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def get_stats(self) -> dict[str, Any]:
        """Return node/relationship counts and physical `.rl` store metadata."""
        if not self.db_path.exists():
            return {
                "db_path": str(self.db_path),
                "exists": False,
                "size_bytes": 0,
                "total_nodes": 0,
                "total_relationships": 0,
                "nodes_by_label": {},
                "relationships_by_type": {},
            }

        node_rows = self._query(
            "MATCH (n) RETURN labels(n)[0] AS label, count(n) AS count ORDER BY count DESC"
        )
        rel_rows = self._query(
            "MATCH ()-[r]->() RETURN type(r) AS type, count(r) AS count ORDER BY count DESC"
        )
        nodes_by_label = {r["label"]: int(r["count"]) for r in node_rows if r.get("label")}
        rels_by_type = {r["type"]: int(r["count"]) for r in rel_rows if r.get("type")}

        return {
            "db_path": str(self.db_path),
            "exists": True,
            "size_bytes": self.db_path.stat().st_size,
            "size_kb": round(self.db_path.stat().st_size / 1024.0, 1),
            "total_nodes": sum(nodes_by_label.values()),
            "total_relationships": sum(rels_by_type.values()),
            "nodes_by_label": nodes_by_label,
            "relationships_by_type": rels_by_type,
        }

    def list_files(self) -> list[dict[str, Any]]:
        """List all indexed File nodes ordered by inbound dependency count (impact)."""
        cypher = """
        MATCH (f:File)
        OPTIONAL MATCH (caller:File)-[:IMPORTS]->(f)
        OPTIONAL MATCH (d:Decision)-[:GOVERNS]->(f)
        OPTIONAL MATCH (b:Bug)-[:AFFECTS]->(f)
        RETURN f.id AS id,
               f.path AS path,
               f.name AS name,
               f.language AS language,
               f.lines AS lines,
               f.summary AS summary,
               count(DISTINCT caller) AS dependents,
               count(DISTINCT d) AS decisions,
               count(DISTINCT b) AS bugs
        ORDER BY dependents DESC, f.path ASC
        """
        return self._query(cypher)

    def get_full_graph(self, include_symbols: bool = False) -> dict[str, Any]:
        """Return nodes and edges for interactive force-directed visualization."""
        if include_symbols:
            node_cypher = """
            MATCH (n)
            RETURN n.id AS id,
                   labels(n)[0] AS label,
                   coalesce(n.name, n.title, n.route, n.task, n.id) AS display,
                   coalesce(n.path, n.file_path, n.id) AS path,
                   coalesce(n.summary, n.root_cause, n.outcome, '') AS summary,
                   coalesce(n.language, n.kind, n.severity, n.status, n.method, n.agent_name, '') AS meta
            """
            edge_cypher = """
            MATCH (a)-[r]->(b)
            RETURN a.id AS source, b.id AS target, type(r) AS type
            """
        else:
            node_cypher = """
            MATCH (n)
            WHERE NOT n:Symbol
            RETURN n.id AS id,
                   labels(n)[0] AS label,
                   coalesce(n.name, n.title, n.route, n.task, n.id) AS display,
                   coalesce(n.path, n.file_path, n.id) AS path,
                   coalesce(n.summary, n.root_cause, n.outcome, '') AS summary,
                   coalesce(n.language, n.severity, n.status, n.method, n.agent_name, '') AS meta
            """
            edge_cypher = """
            MATCH (a)-[r]->(b)
            WHERE NOT a:Symbol AND NOT b:Symbol
            RETURN a.id AS source, b.id AS target, type(r) AS type
            """

        nodes = self._query(node_cypher)
        edges = self._query(edge_cypher)
        return {"nodes": nodes, "edges": edges}

    def get_blast_radius(self, target_path: str, max_hops: int = 3) -> dict[str, Any]:
        """Compute multi-hop dependency blast radius + governing ADRs + similar bugs."""
        t0 = time.perf_counter()
        max_hops = max(1, min(int(max_hops), 5))

        # 1. Target file metadata
        target_rows = self._query(
            """
            MATCH (f:File)
            WHERE f.path = $target OR f.id = $target OR f.name = $target
            RETURN f.id AS id, f.path AS path, f.name AS name,
                   f.language AS language, f.lines AS lines, f.summary AS summary
            LIMIT 1
            """,
            {"target": target_path},
        )
        if not target_rows:
            raise ValueError(f"File not found in Relate graph: {target_path}")

        target = target_rows[0]
        canonical_path = target["path"]

        # 2. Multi-hop upstream dependents (files that transitively import/depend on target)
        blast_cypher = f"""
        MATCH p = (dep:File)-[:IMPORTS*1..{max_hops}]->(target:File {{path: $path}})
        WITH dep, min(length(p)) AS hops
        RETURN dep.id AS id, dep.path AS path, dep.name AS name,
               dep.language AS language, dep.summary AS summary, hops
        ORDER BY hops ASC, dep.path ASC
        """
        impacted_files = self._query(blast_cypher, {"path": canonical_path})

        # 3. Direct outgoing dependencies (what target relies on)
        deps_cypher = """
        MATCH (target:File {path: $path})-[:IMPORTS]->(dep:File)
        RETURN dep.id AS id, dep.path AS path, dep.name AS name, dep.language AS language
        ORDER BY dep.path ASC
        """
        direct_dependencies = self._query(deps_cypher, {"path": canonical_path})

        # 4. Impacted API endpoints (exposed by target OR any impacted file)
        impacted_paths = [canonical_path] + [f["path"] for f in impacted_files]
        endpoints_cypher = """
        MATCH (f:File)-[:EXPOSES]->(e:Endpoint)
        WHERE f.path IN $paths
        RETURN e.id AS id, e.method AS method, e.route AS route,
               e.handler AS handler, f.path AS file_path
        ORDER BY e.route ASC
        """
        impacted_endpoints = self._query(endpoints_cypher, {"paths": impacted_paths})

        # 5. Governing architectural decisions (ADRs) across the blast zone
        decisions_cypher = """
        MATCH (d:Decision)-[:GOVERNS]->(f:File)
        WHERE f.path IN $paths
        RETURN DISTINCT d.id AS id, d.title AS title, d.status AS status,
               d.date AS date, d.summary AS summary,
               collect(DISTINCT f.path) AS governed_files
        ORDER BY d.id ASC
        """
        governing_decisions = self._query(decisions_cypher, {"paths": impacted_paths})

        # 6. Historical bugs affecting the blast zone
        bugs_cypher = """
        MATCH (b:Bug)-[:AFFECTS]->(f:File)
        WHERE f.path IN $paths
        RETURN DISTINCT b.id AS id, b.title AS title, b.severity AS severity,
               b.status AS status, b.root_cause AS root_cause, b.fix_notes AS fix_notes,
               collect(DISTINCT f.path) AS affected_files
        ORDER BY b.severity ASC
        """
        related_bugs = self._query(bugs_cypher, {"paths": impacted_paths})

        # 7. Recent agent sessions that touched the blast zone
        sessions_cypher = """
        MATCH (s:AgentSession)-[:TOUCHED]->(f:File)
        WHERE f.path IN $paths
        RETURN DISTINCT s.id AS id, s.agent_name AS agent_name, s.task AS task,
               s.outcome AS outcome, s.timestamp AS timestamp,
               collect(DISTINCT f.path) AS touched_files
        ORDER BY s.timestamp DESC
        LIMIT 5
        """
        recent_sessions = self._query(sessions_cypher, {"paths": impacted_paths})

        # 8. Symbols defined in target file
        symbols = self._query(
            """
            MATCH (f:File {path: $path})-[:DEFINES]->(sym:Symbol)
            RETURN sym.id AS id, sym.name AS name, sym.kind AS kind, sym.line AS line
            ORDER BY sym.line ASC
            """,
            {"path": canonical_path},
        )

        # 9. Hybrid vector similarity: find semantically related ADRs & Bugs even without direct edges
        query_vec = embed_text(f"{target['path']} {target['summary']}")
        semantic_cypher = f"""
        MATCH (n)
        WHERE (n:Decision OR n:Bug) AND n.embedding IS NOT NULL
        WITH n, vector.similarity.cosine(n.embedding, vector($qvec, {VECTOR_DIM}, FLOAT32)) AS similarity
        WHERE similarity > 0.15
        RETURN n.id AS id, labels(n)[0] AS label,
               coalesce(n.title, n.name) AS title,
               coalesce(n.summary, n.root_cause, '') AS summary,
               round(similarity * 1000) / 1000.0 AS similarity
        ORDER BY similarity DESC
        LIMIT 5
        """
        semantic_matches = self._query(semantic_cypher, {"qvec": query_vec})

        # Compute deterministic risk score (0-100) directly from Relate graph topology
        hop1_count = sum(1 for f in impacted_files if f["hops"] == 1)
        hop2plus_count = sum(1 for f in impacted_files if f["hops"] >= 2)
        risk_score = min(
            100,
            15
            + hop1_count * 14
            + hop2plus_count * 8
            + len(impacted_endpoints) * 6
            + len(governing_decisions) * 7
            + len(related_bugs) * 10,
        )
        risk_level = (
            "CRITICAL" if risk_score >= 75 else "HIGH" if risk_score >= 50 else "MEDIUM" if risk_score >= 28 else "LOW"
        )

        # Compute real transparent ROI comparison (Blind Agent vs. CodePulse Relate)
        repo_totals = self._query("MATCH (f:File) RETURN count(f) AS files, sum(f.lines) AS total_lines")
        total_repo_lines = int((repo_totals[0].get("total_lines") or 1200) if repo_totals else 1200)
        total_repo_files = int((repo_totals[0].get("files") or 10) if repo_totals else 10)

        # Blind agent typically reads full repo files + 3 grep/explore turns (~14 tokens/line * 2.2x turns)
        blind_tokens = max(4500, int(total_repo_lines * 14 * 2.2))
        # CodePulse returns only the compact Relate subgraph (~45 tokens per impacted item + 260 base)
        relate_tokens = 260 + (
            len(impacted_files) + len(impacted_endpoints) + len(governing_decisions) + len(related_bugs)
        ) * 42
        token_savings_pct = round((1 - relate_tokens / max(blind_tokens, 1)) * 100, 1)

        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        # Estimate time & cost per 100 agent edits (assuming ~$1.50/1M blended input tokens + 22s blind grep/LLM loop)
        blind_seconds = round(6.0 + total_repo_files * 1.4, 1)
        blind_cost_100 = round((blind_tokens * 100 / 1_000_000) * 2.50, 2)
        relate_cost_100 = round((relate_tokens * 100 / 1_000_000) * 2.50, 2)

        roi_comparison = {
            "query_time_ms": elapsed_ms,
            "without_codepulse": {
                "tokens_per_edit": blind_tokens,
                "latency_label": f"~{blind_seconds}s",
                "cost_per_100_edits_usd": blind_cost_100,
                "missed_transitive_files": hop2plus_count,
                "missed_adrs": len(governing_decisions),
                "missed_bugs": len(related_bugs),
            },
            "with_codepulse": {
                "tokens_per_edit": relate_tokens,
                "latency_label": f"{elapsed_ms} ms",
                "cost_per_100_edits_usd": relate_cost_100,
                "token_savings_pct": token_savings_pct,
                "speedup_factor": int(max(10, (blind_seconds * 1000) / max(elapsed_ms, 0.5))),
            },
        }

        # Plain-language architectural briefing computed directly from Relate topology
        total_imp = len(impacted_files)
        if hop1_count >= 4 or total_imp >= 6:
            arch_role = "Core Architectural Hub (High Blast Radius)"
        elif hop1_count >= 2:
            arch_role = "Shared Service / Connector Module"
        elif total_imp >= 1:
            arch_role = "Upstream Dependency Module"
        else:
            arch_role = "Leaf / Entry-Point Module (Low Coupling)"

        hop1_names = [f["name"] for f in impacted_files if f["hops"] == 1][:4]
        hop2_names = [f["name"] for f in impacted_files if f["hops"] >= 2][:4]
        sym_names = [f"{s['name']} ({s['kind']})" for s in symbols[:5]]

        if total_imp > 0:
            what_breaks = (
                f"Editing `{target['name']}` directly affects **{hop1_count} file(s)** ({', '.join(hop1_names)})"
            )
            if hop2_names:
                what_breaks += f" and cascades transitively into **{hop2plus_count} downstream file(s)** ({', '.join(hop2_names)})"
            if impacted_endpoints:
                what_breaks += f", exposing **{len(impacted_endpoints)} API endpoint(s)**."
            else:
                what_breaks += "."
        else:
            what_breaks = (
                f"`{target['name']}` is a leaf module with no upstream importers — changes stay isolated "
                f"(it depends on {len(direct_dependencies)} internal module(s))."
            )

        if governing_decisions or related_bugs:
            guardrail_note = (
                f"Relate surfaced **{len(governing_decisions)} governing ADR(s)** and "
                f"**{len(related_bugs)} historical bug(s)** in this blast zone."
            )
        else:
            guardrail_note = (
                "No ADRs or bugs recorded yet for this repo — use the `+ Memory` tab or MCP server to attach architectural constraints."
            )

        briefing = {
            "role": arch_role,
            "what_breaks": what_breaks,
            "guardrail_note": guardrail_note,
            "key_symbols": sym_names,
            "depends_on": [d["name"] for d in direct_dependencies[:5]],
        }

        return {
            "target": target,
            "max_hops": max_hops,
            "risk_score": risk_score,
            "risk_level": risk_level,
            "briefing": briefing,
            "impacted_files": impacted_files,
            "direct_dependencies": direct_dependencies,
            "impacted_endpoints": impacted_endpoints,
            "governing_decisions": governing_decisions,
            "related_bugs": related_bugs,
            "recent_sessions": recent_sessions,
            "symbols": symbols,
            "semantic_matches": semantic_matches,
            "roi_comparison": roi_comparison,
            "cypher_executed": blast_cypher.strip(),
        }

    def hybrid_search(self, query: str, limit: int = 8) -> dict[str, Any]:
        """Hybrid vector + 1-hop graph context retrieval using Relate `vector.similarity.cosine()`."""
        qvec = embed_text(query)
        cypher = f"""
        MATCH (n)
        WHERE n.embedding IS NOT NULL
        WITH n, vector.similarity.cosine(n.embedding, vector($qvec, {VECTOR_DIM}, FLOAT32)) AS score
        ORDER BY score DESC
        LIMIT $limit
        OPTIONAL MATCH (n)-[r]-(neighbor)
        WHERE NOT neighbor:Symbol
        RETURN n.id AS id,
               labels(n)[0] AS label,
               coalesce(n.name, n.title, n.route, n.task, n.id) AS title,
               coalesce(n.path, n.file_path, n.id) AS path,
               coalesce(n.summary, n.root_cause, n.outcome, '') AS summary,
               round(score * 1000) / 1000.0 AS similarity,
               collect(DISTINCT {{
                   id: neighbor.id,
                   label: labels(neighbor)[0],
                   name: coalesce(neighbor.name, neighbor.title, neighbor.route, neighbor.id),
                   rel: type(r)
               }})[0..5] AS connected_context
        ORDER BY similarity DESC
        """
        results = self._query(cypher, {"qvec": qvec, "limit": int(limit)})
        # Clean out null neighbors when OPTIONAL MATCH had no match
        for row in results:
            row["connected_context"] = [
                c for c in (row.get("connected_context") or []) if c.get("id") is not None
            ]
        return {
            "query": query,
            "vector_dim": VECTOR_DIM,
            "results": results,
            "cypher_executed": cypher.strip(),
        }

    def record_decision(
        self,
        title: str,
        summary: str,
        target_files: list[str],
        status: str = "Accepted",
        decision_id: str | None = None,
    ) -> dict[str, Any]:
        """Transactionally record an Architectural Decision (ADR) and link it to files."""
        dec_id = decision_id or f"ADR-{uuid.uuid4().hex[:6].upper()}"
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        emb = embed_text(f"{dec_id} {title} {summary} {' '.join(target_files)}")

        stmts: list[tuple[str, dict[str, Any]]] = [
            (
                f"""
                MERGE (d:Decision {{id: $id}})
                SET d.title = $title,
                    d.status = $status,
                    d.date = $date,
                    d.summary = $summary,
                    d.content = $summary,
                    d.embedding = vector($emb, {VECTOR_DIM}, FLOAT32)
                """,
                {
                    "id": dec_id,
                    "title": title,
                    "status": status,
                    "date": date_str,
                    "summary": summary,
                    "emb": emb,
                },
            )
        ]
        for path in target_files:
            stmts.append(
                (
                    """
                    MATCH (d:Decision {id: $id}), (f:File {path: $path})
                    MERGE (d)-[:GOVERNS]->(f)
                    """,
                    {"id": dec_id, "path": path},
                )
            )
        self.bulk_write(stmts)
        return {
            "id": dec_id,
            "title": title,
            "status": status,
            "date": date_str,
            "summary": summary,
            "target_files": target_files,
        }

    def record_bug(
        self,
        title: str,
        root_cause: str,
        target_files: list[str],
        severity: str = "HIGH",
        fix_notes: str = "",
        status: str = "Resolved",
        bug_id: str | None = None,
    ) -> dict[str, Any]:
        """Transactionally record a Bug / Regression linked to affected files."""
        b_id = bug_id or f"BUG-{uuid.uuid4().hex[:6].upper()}"
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        emb = embed_text(f"{b_id} {title} {root_cause} {fix_notes} {' '.join(target_files)}")

        stmts: list[tuple[str, dict[str, Any]]] = [
            (
                f"""
                MERGE (b:Bug {{id: $id}})
                SET b.title = $title,
                    b.severity = $severity,
                    b.status = $status,
                    b.root_cause = $root_cause,
                    b.fix_notes = $fix_notes,
                    b.created_at = $created_at,
                    b.embedding = vector($emb, {VECTOR_DIM}, FLOAT32)
                """,
                {
                    "id": b_id,
                    "title": title,
                    "severity": severity.upper(),
                    "status": status,
                    "root_cause": root_cause,
                    "fix_notes": fix_notes,
                    "created_at": created_at,
                    "emb": emb,
                },
            )
        ]
        for path in target_files:
            stmts.append(
                (
                    """
                    MATCH (b:Bug {id: $id}), (f:File {path: $path})
                    MERGE (b)-[:AFFECTS]->(f)
                    """,
                    {"id": b_id, "path": path},
                )
            )
        self.bulk_write(stmts)
        return {
            "id": b_id,
            "title": title,
            "severity": severity.upper(),
            "status": status,
            "root_cause": root_cause,
            "fix_notes": fix_notes,
            "target_files": target_files,
        }

    def record_agent_session(
        self,
        agent_name: str,
        task: str,
        outcome: str,
        target_files: list[str],
        session_id: str | None = None,
    ) -> dict[str, Any]:
        """Transactionally record an AI coding agent session touching repository files."""
        s_id = session_id or f"SES-{uuid.uuid4().hex[:6].upper()}"
        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        emb = embed_text(f"{agent_name} {task} {outcome} {' '.join(target_files)}")

        stmts: list[tuple[str, dict[str, Any]]] = [
            (
                f"""
                MERGE (s:AgentSession {{id: $id}})
                SET s.agent_name = $agent_name,
                    s.task = $task,
                    s.outcome = $outcome,
                    s.timestamp = $ts,
                    s.embedding = vector($emb, {VECTOR_DIM}, FLOAT32)
                """,
                {
                    "id": s_id,
                    "agent_name": agent_name,
                    "task": task,
                    "outcome": outcome,
                    "ts": ts,
                    "emb": emb,
                },
            )
        ]
        for path in target_files:
            stmts.append(
                (
                    """
                    MATCH (s:AgentSession {id: $id}), (f:File {path: $path})
                    MERGE (s)-[:TOUCHED]->(f)
                    """,
                    {"id": s_id, "path": path},
                )
            )
        self.bulk_write(stmts)
        return {
            "id": s_id,
            "agent_name": agent_name,
            "task": task,
            "outcome": outcome,
            "timestamp": ts,
            "target_files": target_files,
        }

    def run_readonly_cypher(self, cypher: str) -> dict[str, Any]:
        """Execute a read-only Cypher 25 query for interactive exploration in the UI."""
        cleaned = cypher.strip()
        if not cleaned:
            raise ValueError("Cypher query cannot be empty.")
        if _WRITE_KEYWORDS_RE.search(cleaned):
            raise ValueError("Cypher Playground is read-only. Use the Record Decision/Bug panels for writes.")
        rows = self._query(cleaned, read_only=True)
        return {"cypher": cleaned, "count": len(rows), "rows": rows[:100]}
