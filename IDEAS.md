# Proposals — Relate by Neo4j Hackathon ("Context, connected")

**Deadline:** 11 dic 2026 @ 23:00 AR (~3 días)
**Objetivo de diseño:** Maximizar los 100 puntos de la rúbrica — especialmente **Relate & connected context (30%)**, **Functionality (25%)** y **Reproducibility (15%)** — con cero GPU local, API cloud (Gemini API) y demo visual de 1–2 min impecable.

---

## Propuesta 1: **CodePulse** — Memoria de Arquitectura y *Blast-Radius* en Grafo para Coding Agents *(Recomendada)*
- **Concepto:** Una herramienta + **MCP Server** + **UI web interactiva** respaldada por un único archivo Relate (`codepulse.relate`) que indexa un codebase (módulos, funciones, endpoints, tablas, decisiones arquitectónicas/ADRs y bugs pasados) en un grafo vivo. Permite tanto a humanos como a agentes (Antigravity / Claude / Cursor vía MCP) consultar en milisegundos el **radio de impacto (blast radius)** antes de tocar un archivo y registrar nuevas decisiones con **transacciones multi-agente**.
- **Qué modela el grafo (`single file`):**
  - Nodos: `File`, `Symbol`, `Endpoint`, `Decision (ADR)`, `Bug`, `AgentSession`
  - Relaciones: `IMPORTS`, `CALLS`, `EXPOSES`, `GOVERNED_BY`, `BROKE_IN`, `MODIFIED_BY`
  - Búsqueda híbrida: vector search (semántica de decisiones/bugs) + traversal Cypher de 2–3 saltos para descubrir dependencias ocultas.
- **Cómo entra Gemini API:** Analiza un cambio/PR o pregunta en lenguaje natural, ejecuta queries en Relate y genera un *Pre-Flight Risk Report* (qué se puede romper, qué ADR histórica contradice y qué tests correr).
- **Por qué puede ganar:**
  - Encaja 10/10 con el propósito literal de Relate (*"built for AI agents and the engineers who build them"*).
  - Usa **4 capacidades fuertes de Relate** en simultáneo: single-file store, Cypher traversal, hybrid vector search y MCP + transacciones.
  - Ultra fácil de reproducir para los jueces: el repo ya trae su propio `codepulse.relate` pre-indexado (se analiza a sí mismo!) + 1 comando para levantar la UI visual y probar el MCP.
- **Alcance MVP (3 días):** Indexador Python (AST) → archivo `.relate` + MCP server (4 tools: `blast_radius`, `why_exists`, `record_decision`, `similar_bugs`) + UI web limpia con visualización interactiva del grafo y panel de Gemini Risk Report.

---

## Propuesta 2: **LoreGraph** — Motor de Mundo Vivo y Memoria de NPCs en Grafo (Web App + Gemini)
- **Concepto:** Un RPG narrativo corto / experiencia interactiva donde **todo el estado del mundo vive en un grafo Relate** (personajes, facciones, secretos, ítems, lugares y eventos). Cada NPC solo "ve" el subgrafo de lo que presenció o le contaron: si traicionás a una facción o robás un objeto y alguien te vio, la información se propaga por el grafo y cambia cómo te hablan los demás NPCs (Gemini API). A la derecha de la pantalla, un **Live Graph Inspector** muestra en tiempo real cómo nacen y mutan las relaciones tras cada turno.
- **Qué modela el grafo (`single file` o `WASM`):**
  - Nodos: `Character`, `Faction`, `Location`, `Item`, `Secret`, `Event`
  - Relaciones: `TRUSTS`, `BETRAYED`, `WITNESSED`, `KNOWS_SECRET`, `OWNS`, `ALLIED_WITH`, `LOCATED_AT`
- **Cómo entra Gemini API:** Genera diálogos coherentes estrictamente condicionados al subgrafo local del NPC + extrae acciones estructuradas (JSON) para mutar el grafo en cada turno.
- **Por qué puede ganar:**
  - **Creatividad (10%) y Factor Wow en video de 1–2 min** brutales: ver el grafo mutar en vivo mientras un NPC descubre una mentira tuya por cadena de testigos es visualmente inolvidable.
  - Resuelve un problema real y clásico de juegos con AI (amnesia e inconsistencia narrativa).
- **Alcance MVP (3 días):** Mundo semilla curado (6 NPCs, 3 facciones, 1 misterio jugable en 2 min) guardado en `world.relate` + backend Python/FastAPI (o WASM) con Relate + frontend dark/arcade con chat de NPC + grafo interactivo en vivo + modo "Replay / Inspect Graph" sin API key para jueces.

---

## Propuesta 3: **TraceGraph** — Detective de Incidentes y Causa Raíz en Grafo (Infra / DevOps + Gemini)
- **Concepto:** Un asistente de triaje de incidentes que unifica topología de microservicios, deploys, alertas y post-mortems históricos en un único archivo `incidents.relate`. Cuando salta una alerta, en vez de buscar en logs planos, recorre las relaciones aguas arriba (`DEPENDS_ON` + deploys recientes en los últimos 30 min) y cruza por búsqueda vectorial con incidentes pasados similares para señalar la causa raíz más probable y el runbook exacto.
- **Qué modela el grafo (`single file`):**
  - Nodos: `Service`, `Deploy`, `Alert`, `Incident`, `Runbook`, `Owner`
  - Relaciones: `DEPENDS_ON`, `DEPLOYED_TO`, `TRIGGERED_ON`, `CAUSED_BY`, `RESOLVED_BY`, `OWNED_BY`
- **Cómo entra Gemini API:** Sintetiza la cadena causal devuelta por Relate en un briefing ejecutivo de incidente con pasos de rollback recomendados.
- **Por qué puede ganar:**
  - **Utilidad (20%)** indiscutible y demostración clarísima de por qué un grafo supera a RAG tradicional (la causa raíz está a 3 saltos de distancia en un deploy de un servicio upstream).
  - Dataset realista pre-cargado en `incidents.relate` + CLI + dashboard web interactivo.
- **Alcance MVP (3 días):** Dataset simulado realista de 12 servicios + 3 escenarios de incidente en `incidents.relate` + motor de consulta Cypher/vector + UI web de triaje interactivo con grafo causal.

---

## Decisión (Checkpoint 2)
- **Estado:** `APPROVED` (2026-12-08)
- **Propuesta elegida:** **Propuesta 1 — CodePulse** (Memoria de Arquitectura y *Blast-Radius* en Grafo para Coding Agents vía MCP + UI interactiva + Gemini Risk Report)
