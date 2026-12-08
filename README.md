# CodePulse — Single-File Relate Graph Memory & Blast-Radius Engine for AI Agents

**CodePulse** gives AI coding agents (and the engineers who review their PRs) persistent architectural memory inside a single portable **Relate** (`.rl`) graph file. Instead of blindly editing files and breaking downstream APIs or violating past Architectural Decision Records (ADRs), agents query **CodePulse** via **MCP**, **CLI**, or the **Interactive Graph Explorer** to trace 1–3 hop blast radius, surface governing ADRs and historical bugs via **hybrid vector + Cypher search**, and commit new decisions transactionally.

> Built for the **Relate by Neo4j Hackathon ("Context, connected")**. CodePulse **self-indexes its own repository** into `data/codepulse.rl` (and can switch in 1 click to the bundled **Fintech Payments** sample or clone & index **any public GitHub repository**) so judges can run one command and immediately explore real connected code context — **100% offline with zero external servers or API keys required**.
>
> **🎬 Watch the 1:43 Demo Video (YouTube):** https://www.youtube.com/watch?v=WzA73kJS384

![CodePulse Studio UI — Relate Single-File Blast-Radius Explorer](docs/assets/codepulse-studio-ui.png)

### Visual Comparison: Blind Grep Agent vs. CodePulse (Relate `.rl`)
Click **`⚡ Parallel Race`** or **`▶ Guided Demo`** in the header to watch both agents tackle the exact same refactor live, top vs. bottom — comparing token cost, latency (`ms` vs `s`), and reasoning depth (ADRs, past bugs, and Hop 2+ callers):

![CodePulse Parallel Race — Blind Agent vs Relate Graph Traversal](docs/assets/codepulse-parallel-race.png)

---

## Mode
**`single file`** (`data/codepulse.rl`)

## Why this mode
CodePulse is designed as **portable, repo-local memory** for coding agents. A single `.rl` bundle travels cleanly alongside the repository (just like SQLite for graphs), requires **zero database server setup**, supports **ACID transactional writes** for concurrent agent memory updates, and lets any judge or teammate inspect the exact pre-indexed graph immediately after `git clone`.

## What the graph models

```text
(:Decision) ──[:GOVERNS]──▶ (:File) ◀──[:AFFECTS]── (:Bug)
                              │  ▲
               [:IMPORTS] ────┘  └──── [:TOUCHED] ── (:AgentSession)
               │
               ├──[:DEFINES]──▶ (:Symbol) ──[:CALLS]──▶ (:Symbol)
               └──[:EXPOSES]──▶ (:Endpoint)
```

- **Nodes (all carrying 64-dim `FLOAT32` `vector()` embeddings for `vector.similarity.cosine`):**
  - `File`: Source files (`path`, `name`, `language`, `lines`, `summary`)
  - `Symbol`: Functions & classes extracted via Python AST (`name`, `kind`, `line`, `summary`)
  - `Endpoint`: FastAPI HTTP routes (`method`, `route`, `handler`)
  - `Decision`: Architectural Decision Records parsed from `docs/decisions/*.md` or committed live (`id`, `title`, `status`, `summary`)
  - `Bug`: Historical regressions linked to affected modules (`id`, `severity`, `root_cause`, `fix_notes`)
  - `AgentSession`: Coding agent sessions recording what changed and why (`id`, `agent_name`, `task`, `outcome`)
- **Relationships:**
  - `(:File)-[:IMPORTS]->(:File)` (including frontend `fetch('/api/...')` links to backend route files!)
  - `(:File)-[:DEFINES]->(:Symbol)` and `(:Symbol)-[:CALLS]->(:Symbol)`
  - `(:File)-[:EXPOSES]->(:Endpoint)`
  - `(:Decision)-[:GOVERNS]->(:File)`
  - `(:Bug)-[:AFFECTS]->(:File)`
  - `(:AgentSession)-[:TOUCHED]->(:File)`

## Where the data lives
- **Committed persistent Relate store:** [`data/codepulse.rl`](data/codepulse.rl)
- You can inspect it directly with the Relate CLI at any time:
  ```bash
  relate --database data/codepulse.rl --read-only -c "MATCH (n) RETURN labels(n)[0] AS label, count(n) AS count ORDER BY count DESC"
  ```

---

## Setup and run

### Prerequisites
- Python **3.11+** (tested on Python 3.13)
- *(Optional)* `relate` CLI (`curl -sSfL https://relatedb.ai/install.sh | bash`) if you want to inspect `data/codepulse.rl` from the terminal
- *(Optional)* A **Google Gemini API key** (`GEMINI_API_KEY`) for AI-synthesized Pre-Flight Risk Reports

### 1. Install
```bash
git clone https://github.com/DatBugg/codepulse-relate.git
cd codepulse-relate
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 2. Launch the Interactive Graph Explorer UI (first result in <5 seconds)
```bash
codepulse serve
```
Open **http://127.0.0.1:8088** in your browser.
- Click **`▶ Guided Demo`** or **`⚡ Parallel Race`** in the top bar for a live Top/Bottom visual comparison of a **Blind Grep Agent** vs. **CodePulse + Relate (`.rl`)**.
- Switch codebases anytime from the left **Active Codebase** dropdown: **`CodePulse (Self-Indexed)`**, **`Fintech Payments Demo`**, or **`+ Index GitHub URL / Path...`** (e.g. `https://github.com/psf/requests`).
- Try **Hybrid Vector + Graph Search (`⌘K`)** (e.g. `"lock conflict"`, `"vector"`, `"MCP"`) powered by Relate's native `vector.similarity.cosine()`.
- Use **`2. Check Change`** to generate a Pre-Flight Risk Report (with **Gemini 4 Hydrogen** when `GEMINI_API_KEY` is provided, or pure Relate structural facts offline) and click **`Copy GitHub PR Risk Comment (Markdown)`**.
- Use **`3. Rules & Cypher`** to commit new ADRs/Bugs into `data/codepulse.rl` in an ACID transaction or run read-only Cypher 25 queries live.

### CI / Pull Request Integration
A ready-to-use GitHub Actions workflow is included at [`.github/workflows/codepulse-pr.yml`](.github/workflows/codepulse-pr.yml) to run Relate blast-radius checks automatically on every PR.

### 3. CLI Commands (no browser required)
```bash
# Re-index this repository (or any other repo path) into data/codepulse.rl
codepulse index .

# Compute 3-hop blast radius from the terminal
codepulse blast src/codepulse/graph_store.py --hops 3

# Run hybrid vector + graph search
codepulse search "vector dimension mismatch"

# Inspect store stats
codepulse stats
```

### 4. Connect to AI Coding Agents via MCP (stdio)
Add CodePulse to your MCP client (Antigravity, Claude Code, Cursor):
```json
{
  "mcpServers": {
    "codepulse": {
      "command": "/path/to/.venv/bin/codepulse",
      "args": ["--db", "/path/to/data/codepulse.rl", "mcp"]
    }
  }
}
```
Exposed MCP tools: `get_blast_radius`, `hybrid_search`, `record_decision`, `record_bug`, `record_agent_session`, `graph_stats`.

### 5. Run the test suite
```bash
pytest -v
```

---

## Optional LLM / API Key Configuration (Gemini API)
- **No API key is committed or required.** All graph traversals, hybrid vector similarity queries, MCP tools, and offline Pre-Flight Risk Reports run 100% locally on Relate.
- To enable AI-synthesized Pre-Flight Risk Reports:
  - **Provider:** Google Gemini API (`google-genai` SDK)
  - **Default model:** `gemini-4-hydrogen` (Gemini 4 Hydrogen; also supports `gemini-4-neon` / `gemini-4-carbon`)
  - **Where to enter your key:** Either paste it into the **Pre-Flight AI** tab in the UI (never saved to disk) or set `GEMINI_API_KEY=...` in your environment (see `.env.example`).

---

## Disclosure Statement
- **Relate capabilities used:** `relate-db` v1.6.0 embedded Python library, single-file `.rl` bundle persistence, Cypher 25 variable-length multi-hop traversals (`[:IMPORTS*1..3]`), native `FLOAT32` `vector()` properties with `vector.similarity.cosine()` hybrid retrieval, ACID transactional commits (`commit`/`flush`/`rollback`), and read-only Cypher inspection.
- **Third-party libraries:** `fastapi`, `uvicorn`, `pydantic`, `mcp` (Model Context Protocol SDK), `google-genai`, `pytest`.
- **AI coding tools used:** Built with Google Antigravity and Gemini during the Relate by Neo4j Hackathon (started December 8, 2026; 100% new code).
