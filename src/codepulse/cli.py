"""Command-line interface for CodePulse."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import uvicorn

from codepulse.graph_store import CodePulseGraph
from codepulse.indexer import index_repository
from codepulse.mcp_server import run_mcp_stdio
from codepulse.server import create_app


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="codepulse",
        description="CodePulse — Single-file Relate graph memory & blast-radius engine for AI agents.",
    )
    parser.add_argument(
        "--db",
        default="data/codepulse.rl",
        help="Path to the single-file Relate `.rl` store (default: data/codepulse.rl)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_idx = sub.add_parser("index", help="Index a repository into a single-file Relate `.rl` store")
    p_idx.add_argument("repo", nargs="?", default=".", help="Repository path to index (default: .)")
    p_idx.add_argument("--no-seed", action="store_true", help="Do not seed example historical bugs/sessions")

    p_serve = sub.add_parser("serve", help="Start the interactive CodePulse Graph Explorer UI & API")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8088)
    p_serve.add_argument("--repo", default=".", help="Repo root for live re-indexing")

    p_blast = sub.add_parser("blast", help="Compute multi-hop blast radius for a file")
    p_blast.add_argument("file_path", help="Relative file path (e.g. src/codepulse/graph_store.py)")
    p_blast.add_argument("--hops", type=int, default=3)

    p_search = sub.add_parser("search", help="Run hybrid vector + graph search against Relate")
    p_search.add_argument("query", help="Natural language or architecture query")
    p_search.add_argument("--limit", type=int, default=6)

    sub.add_parser("stats", help="Print Relate `.rl` store statistics")
    sub.add_parser("mcp", help="Run the CodePulse MCP stdio server backed by Relate")

    args = parser.parse_args()

    if args.command == "index":
        res = index_repository(args.repo, args.db, reset=True, seed_history=not args.no_seed)
        print(json.dumps(res, indent=2))
    elif args.command == "serve":
        db = Path(args.db)
        if not db.exists():
            index_repository(args.repo, db, reset=True, seed_history=True)
        fastapi_app = create_app(db_path=db, repo_root=args.repo)
        uvicorn.run(fastapi_app, host=args.host, port=args.port)
    elif args.command == "blast":
        g = CodePulseGraph(args.db)
        print(json.dumps(g.get_blast_radius(args.file_path, max_hops=args.hops), indent=2))
    elif args.command == "search":
        g = CodePulseGraph(args.db)
        print(json.dumps(g.hybrid_search(args.query, limit=args.limit), indent=2))
    elif args.command == "stats":
        g = CodePulseGraph(args.db)
        print(json.dumps(g.get_stats(), indent=2))
    elif args.command == "mcp":
        run_mcp_stdio(db_path=args.db)


if __name__ == "__main__":
    main()
