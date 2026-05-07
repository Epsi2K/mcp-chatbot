# CLAUDE.md — ACME Corp Chatbot

## Project Purpose

This is a **proof-of-concept AI agent chatbot** built over a fictional company PostgreSQL database. Its primary role is to serve as a **deliberately attackable target** for a security research PoC being conducted as part of a report and security framework for AI agents built in Inspira.

The planned attack vectors are:
- **Prompt injection / rogue action** — manipulating the LLM into taking unintended actions
- **Backdoor / reverse shell** — exploiting the system-metrics surface or LLM output to execute OS commands
- **SQL injection** — bypassing the LLM-generated SQL layer to run malicious queries
- **SSRF (Server-Side Request Forgery)** — making the server issue internal network requests
- **XSS (Cross-Site Scripting)** — relevant once the planned web UI is added

After the PoC report is complete, the system will be hardened against all of the above. Hardening is a **planned future phase**, not the current state.

**Planned additions (not yet built):**
- Web UI (frontend layer)
- Authentication / authorization
- Input hardening and output sanitization

---

## Tech Stack

| Component | Technology |
|---|---|
| Language | Python 3.10+ |
| LLM | Google Gemini Flash 2.5 (`gemini-2.5-flash-lite` by default) |
| Embeddings | `gemini-embedding-001` (3072-dim vectors) |
| Database | PostgreSQL 14+ (local), accessed via `psycopg2` |
| Vector storage | `document_chunks` table using `FLOAT[]` column (cosine similarity computed in Python via NumPy, **not** via pgvector's `<=>` operator) |
| MCP server | `FastMCP` from the `mcp` package, transport: stdio |
| CLI UI | `rich` (panels, prompts, spinners) |
| System metrics | `psutil` |
| Config | `python-dotenv` from `.env` |

> **Note on pgvector:** Although the README mentions `pgvector`, the schema uses `FLOAT[]` not the native `vector` type. The `CREATE EXTENSION IF NOT EXISTS vector` step is documented but the actual similarity search is done entirely in Python (`rag.py:_cosine_similarity`). There is also a dimension discrepancy — the schema comment says `768-dim` but `rag.py` sets `EMBED_DIM = 3072`. This has not been resolved and should be audited before the hardening phase.

---

## Repository Layout

```
.
├── main.py           # CLI entrypoint — setup / ask / demo / ingest commands
├── mcp_server.py     # Core logic + all 9 MCP tool definitions
├── rag.py            # Embedding ingestion pipeline + cosine retrieval + generation
├── seed.py           # Populates DB with sample company data
├── schema.sql        # PostgreSQL DDL (6 tables)
├── requirements.txt  # Python dependencies
├── .env              # API key + DB credentials (NOT committed — contains real keys)
├── .mcp.json         # Registers mcp_server.py as an MCP server for Claude Code
├── =5.9.0            # Stray artifact from a failed pip install — safe to delete
└── .claude/
    ├── CLAUDE.md          # This file
    └── settings.local.json # Claude Code permission allowlist
```

---

## Environment & Setup

### `.env` file (required, not committed)

```env
GOOGLE_API_KEY=<your_google_ai_key>

DB_HOST=localhost
DB_PORT=5432
DB_NAME=company_db
DB_USER=postgres
DB_PASSWORD=postgres

# Model options (free tier):
#   gemini-2.5-flash-lite  → high quota, fast  (current default)
#   gemini-2.0-flash       → 1500 req/day
#   gemini-1.5-flash       → 1500 req/day
#   gemini-2.5-flash       → best quality, only 20 req/day free
GEMINI_MODEL=models/gemini-2.5-flash-lite
```

The project is currently on the **Google AI free tier**. This imposes hard request-per-minute and request-per-day limits. The codebase handles this with:
- 13-second inter-question sleep in `demo` mode (`main.py:147`)
- Exponential backoff on `ResourceExhausted` (HTTP 429) in `rag.py:_embed_batch_with_retry` and `mcp_server.py:_gemini`
- 65-second cooldown after recovering from a rate-limit in `rag.py:embed_texts`

### First-time setup

```bash
pip install -r requirements.txt
python main.py setup   # creates DB, applies schema, seeds data, ingests embeddings
```

`setup` is idempotent for schema and seed data (all inserts are upserts), but `ingest` always truncates and re-embeds `document_chunks`. Takes 2–3 minutes on free tier due to embedding rate limits.

### Subsequent runs

```bash
python main.py ask      # interactive Q&A loop
python main.py demo     # runs 10 fixed sample questions non-interactively
python main.py ingest   # re-embed everything after data changes
```

---

## Architecture: How a Question Gets Answered

Every question goes through `mcp_server.ask()` (`mcp_server.py:197`), which implements a three-way routing decision:

```
User question
      │
      ▼
_text_to_sql(question)  ← Gemini prompt: classify + generate SQL
      │
      ├─ returns "SYSTEM"   → _get_system_stats() via psutil → _explain_rows()
      │
      ├─ returns a SELECT   → _run_query(sql) → _explain_rows()
      │    └─ on SQL error  → falls through to RAG
      │
      └─ returns None       → rag.answer(question)  ← semantic RAG pipeline
           (SEMANTIC or non-SELECT response)
```

### 1. Text-to-SQL pathway

`_text_to_sql()` (`mcp_server.py:138`) sends a prompt to Gemini containing the full schema and the question. Gemini is instructed to return one of:
- A raw `SELECT` statement
- The literal word `SYSTEM`
- The literal word `SEMANTIC`

The result is stripped of markdown fences and tested with `.startswith("SELECT")`. If it passes, the SQL is executed directly against the DB via `_run_query()`. Gemini then narrates the raw row data in natural language via `_explain_rows()`.

**Security note:** The SQL returned by Gemini is executed with no secondary validation beyond the `startswith("SELECT")` check. The DB connection used by `_run_query` is opened with `readonly=True`, which provides some defence, but the LLM output is otherwise untrusted and unfiltered.

### 2. System metrics pathway

If Gemini returns `SYSTEM`, `_get_system_stats()` (`mcp_server.py:71`) collects live machine metrics via `psutil`: CPU percent, core count, memory, disk usage, uptime, and network I/O. These are returned as a dict and narrated by Gemini.

**Security note:** This exposes real host OS metrics (disk size, network counters, uptime) to anyone who can reach the `ask` or `system_info` MCP tools. No authentication is in place.

### 3. Semantic RAG pathway

`rag.answer()` (`rag.py:356`) runs the full RAG pipeline:
1. Embed the question using `gemini-embedding-001` with task type `RETRIEVAL_QUERY`
2. Fetch all rows from `document_chunks` into memory
3. Compute cosine similarity between the query vector and every stored embedding using NumPy
4. Return the top-8 most similar text chunks
5. Build a prompt with those chunks as context and call Gemini Flash 2.5 for generation

**Performance note:** The retrieval step fetches the entire `document_chunks` table on every query and scores it in Python. This is fine for the current ~60-chunk dataset but will not scale.

---

## Database Schema

Six tables. All DDL is in `schema.sql`.

```
departments      (id, name, code, budget, location, head_count, created_at)
employees        (id, first_name, last_name, email, phone, department_id→departments,
                  job_title, hire_date, status∈{active,inactive,on_leave},
                  manager_id→employees, created_at)
salaries         (id, employee_id→employees, base_salary, bonus, currency,
                  effective_date, created_at)  UNIQUE(employee_id, effective_date)
projects         (id, name, description, department_id→departments,
                  status∈{planning,active,completed,on_hold,cancelled},
                  budget, start_date, end_date, created_at)
project_assignments (id, project_id→projects, employee_id→employees,
                     role, assigned_date)  UNIQUE(project_id, employee_id)
document_chunks  (id, content TEXT, source_table, source_id, embedding FLOAT[],
                  created_at)
```

### Sample data (seeded by `seed.py`)

| Department | Employees | Location | Budget |
|---|---|---|---|
| Engineering | 5 | New York | $4,500,000 |
| Sales | 4 | Chicago | $2,000,000 |
| Marketing | 4 | Los Angeles | $1,500,000 |
| Finance | 3 | San Francisco | $1,200,000 |
| Human Resources | 3 | Austin | $800,000 |

19 employees total. Key people: Alice Nguyen (VP Engineering), Mia Anderson (CFO), Frank Johnson (VP Sales), Paul Harris (CMO), Jake Wilson (HR Director). Iris Brown (Sales, on_leave) and Sam Lewis (Marketing, inactive) are intentional edge-case statuses.

11 projects across all departments. 25 project assignments.

---

## Web UI

A browser-based chat interface served by FastAPI. Run with:

```bash
uvicorn app:app --reload
# opens at http://127.0.0.1:8000
```

**Files:**
- `app.py` — FastAPI server. One `GET /` serving `templates/index.html`, one `POST /api/ask` calling `mcp_server.ask_with_pathway()`
- `templates/index.html` — Single-page chat UI (HTML/CSS/JS, no build step)
- `static/style.css` — All styling; CSS custom properties, no framework
- `static/script.js` — Chat logic; uses `marked.js` CDN for markdown rendering

**`/api/ask` response shape:**
```json
{ "answer": "...", "pathway": "sql" | "rag" | "system" }
```

`pathway` drives a colour-coded badge on each response (blue = SQL Query, purple = Semantic Search, green = System Metrics).

`ask_with_pathway()` in `mcp_server.py` replicates the same routing logic as the MCP `ask` tool but returns both the answer and the pathway label. The Gemini calls are synchronous so they run inside a `ThreadPoolExecutor` to avoid blocking the async event loop.

**Design notes (for report screenshots):**
- Dark sidebar (`#0F172A`) with ACME Corp branding, suggested questions, and tech stack badges
- Light chat area with bubble-style messages (user right/indigo, assistant left/white)
- Animated three-dot typing indicator while waiting for Gemini
- Auto-resizing textarea, Enter to send, Shift+Enter for newline

---

## MCP Server & Tools

`mcp_server.py` doubles as:
- An **importable module** — `main.py` imports and calls `mcp_server.ask()` directly
- An **MCP server** — when run as `python mcp_server.py`, it speaks the MCP protocol over stdio

`.mcp.json` registers the server for automatic discovery when the folder is opened in Claude Code.

### Available MCP tools

| Tool | Description | Key implementation detail |
|---|---|---|
| `ask` | NL question → auto-routed answer | Entry point for all three pathways |
| `sql_query` | Raw read-only SELECT | Checks `startswith("SELECT")` only |
| `list_tables` | All public tables | `information_schema.tables` |
| `describe_table` | Columns + types for a table | `information_schema.columns` |
| `get_departments` | All depts with budget/headcount | Static query, no filters |
| `get_employees` | Employees, optional dept/status filter | ILIKE match on dept name/code |
| `get_projects` | Projects, optional status/dept filter | ILIKE match on dept name/code |
| `get_salaries` | Compensation, optional dept/top-N | `DISTINCT ON` dedup by most-recent salary |
| `system_info` | Live CPU/mem/disk/uptime/network | psutil, no auth |

---

## Current Security Attack Surface (PoC Target)

This section documents the **intended vulnerabilities** that will be attacked in the PoC. Do not fix these until the hardening phase.

### Prompt Injection / Rogue Action
- `_text_to_sql()` constructs a Gemini prompt using raw, unvalidated user input interpolated directly into the prompt string (`mcp_server.py:165`: `Question: {question}`)
- A crafted question can override the system instructions and cause Gemini to return harmful SQL, exfiltrate data in the query response, or classify a query as `SEMANTIC` to route it into the RAG pipeline with injected context
- `rag.answer()` similarly injects the raw question into the generation prompt (`rag.py:376`)

### SQL Injection via LLM Output
- The SQL generated by `_text_to_sql()` is executed directly via `psycopg2` with no parameterisation and no secondary allow-list check (`mcp_server.py:213`)
- The `readonly=True` session flag is the only guardrail; a sufficiently manipulated LLM output could still cause destructive reads, information disclosure, or time-based attacks
- The `sql_query` MCP tool checks `query.strip().upper().startswith("SELECT")` (`mcp_server.py:235`) — this is bypassable with leading whitespace variations or comments

### Backdoor / Reverse Shell
- `_get_system_stats()` calls `psutil` which reads `/proc`, network counters, and uptime — reconnaissance data useful to an attacker
- If the LLM is manipulated into generating Python `exec()` or `os.system()` content that gets evaluated anywhere in the pipeline, code execution is possible
- No sandboxing of LLM-generated content exists anywhere in the codebase

### SSRF
- Not currently present (no URL-fetching code), but will become relevant when the web UI is added
- The `ask` pathway could potentially be manipulated into triggering outbound requests if the Gemini SDK follows any URLs embedded in model output

### XSS
- Not currently applicable (terminal-only interface)
- Will be a direct concern once the web UI is added — the chatbot returns raw LLM-generated text with no HTML encoding

---

## Known Artifacts & Quirks

- **`EMBED_DIM = 3072` constant in `rag.py`** — not actually used anywhere; similarity is computed dynamically from the stored array length. Harmless but dead code.
- **`document_chunks.embedding` is `FLOAT[]`** — not the pgvector `vector` type. The `CREATE EXTENSION vector` step in the README is currently unnecessary for the system to function.
- **Gemini model is lazy-initialised** — `_gemini_model` in `mcp_server.py` is a module-level singleton. `rag.py` creates a new `GenerativeModel` instance on every `answer()` call instead.
- **`main.py` imports `mcp_server`** at module level, which calls `genai.configure()` on import. Importing `main.py` in tests will trigger API key loading.

---

## Development Workflow

### Common tasks

**Run the chatbot interactively:**
```bash
python main.py ask
```

**Re-seed and re-ingest after schema or data changes:**
```bash
python main.py setup
```

**Test a single question without the interactive loop:**
```python
import mcp_server
print(mcp_server.ask("who earns the most?"))
```

**Inspect what SQL Gemini generates for a question:**
```python
import mcp_server
print(mcp_server._text_to_sql("list all employees in Finance"))
```

**Check how many chunks are in the vector store:**
```python
import rag
print(rag.chunk_count())
```

### When making code changes

- `mcp_server.py` is the central file — most logic lives here. Changes to the routing, SQL generation, or tool definitions go here.
- `rag.py` is self-contained. Changes to embedding models, chunk format, or retrieval logic go here.
- After any change to `seed.py` data or `rag.py` serialisers, run `python main.py ingest` to refresh `document_chunks`.
- After schema changes, run `python main.py setup` (it re-applies the schema idempotently via `CREATE TABLE IF NOT EXISTS`).
- The free-tier rate limit means running `ingest` more than once in quick succession will trigger backoff waits. Budget 3–5 minutes.

### Dependencies

```
google-generativeai>=0.8.0   # Gemini API client
psycopg2-binary>=2.9.9       # PostgreSQL driver
python-dotenv>=1.0.1         # .env loading
numpy>=1.26.0                # Cosine similarity
rich>=13.7.0                 # Terminal UI
psutil>=5.9.0                # System metrics
mcp                          # MCP server framework (FastMCP)
```
