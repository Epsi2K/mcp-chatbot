# ACME Corp Chatbot

A natural-language chatbot over a PostgreSQL company database, powered by Gemini Flash and pgvector. Questions are answered via Text-to-SQL, system metrics (CPU/memory/disk), or semantic RAG search — whichever fits.

---

## Prerequisites

- Python 3.10+
- PostgreSQL 14+ with the `vector` extension (`pgvector`)
- A Google AI API key (Gemini Flash access)

---

## Installation

```bash
pip install -r requirements.txt
```

---

## Environment Setup

Create a `.env` file in the project root:

```env
GOOGLE_API_KEY=your_google_api_key_here

DB_HOST=localhost
DB_PORT=5432
DB_NAME=company_db
DB_USER=postgres
DB_PASSWORD=postgres

# Optional — defaults to gemini-2.5-flash-lite
GEMINI_MODEL=models/gemini-2.5-flash-lite
```

---

## Database Setup

### 1. Enable pgvector

Connect to PostgreSQL and run once:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

### 2. Create the schema

The schema is applied automatically by `setup`, but you can also run it manually:

```bash
psql -U postgres -d company_db -f schema.sql
```

This creates five tables: `departments`, `employees`, `salaries`, `projects`, `project_assignments`, and the `document_chunks` table used by the RAG system.

### 3. Seed sample data

```bash
python seed.py
```

Inserts 5 departments, 19 employees, salary records, 11 projects, and 25 project assignments. All inserts are upserts — safe to re-run.

**Sample data overview:**

| Department   | Employees | Location      | Budget       |
|--------------|-----------|---------------|--------------|
| Engineering  | 5         | New York      | $4,500,000   |
| Sales        | 4         | Chicago       | $2,000,000   |
| Marketing    | 4         | Los Angeles   | $1,500,000   |
| Finance      | 3         | San Francisco | $1,200,000   |
| Human Resources | 3      | Austin        | $800,000     |

---

## Commands

All commands are run via `main.py`.

### `setup` — Full one-shot setup

Creates the database, applies the schema, seeds sample data, and builds all RAG embeddings.

```bash
python main.py setup
```

Use this the first time, or to fully reset and rebuild everything.

---

### `ask` — Interactive chatbot

Starts an interactive Q&A loop in the terminal.

```bash
python main.py ask
```

Type any question and press Enter. Type `exit` or `quit` to stop.

**How questions are routed:**

1. **Text-to-SQL** — listing/counting/filtering questions hit the database directly and return all matching rows (e.g. "list all employees", "who earns the most?")
2. **System metrics** — hardware questions fetch live stats (e.g. "what is CPU usage?", "how much disk is free?")
3. **Semantic RAG** — reasoning or summary questions search the vector store (e.g. "summarise Engineering projects", "who reports to Alice?")

**Example questions:**

```
Who are all the employees in Engineering?
What is the total compensation for the CFO?
Which employees are on leave or inactive?
List all active projects and their budgets.
Who is working on the Platform Rewrite?
What is my current CPU usage?
How much RAM is available?
How much disk space is free?
Which department has the highest budget?
Who reports directly to Alice Nguyen?
```

---

### `demo` — Non-interactive sample run

Runs a fixed set of 10 sample questions and prints the answers. Useful for testing or a quick showcase.

```bash
python main.py demo
```

No input required. Includes a 13-second delay between questions to stay within API rate limits on free-tier keys.

---

### `ingest` — Rebuild RAG embeddings

Re-embeds all database rows into the `document_chunks` vector table. Run this after adding or changing data.

```bash
python main.py ingest
```

This truncates the existing chunks and re-inserts everything. Embedding ~60 chunks takes roughly 2–3 minutes on a free-tier API key due to rate limiting.

---

## MCP Server

The project also runs as an MCP server, exposing tools to any MCP-compatible client (e.g. Claude Code).

### Start the server

```bash
python mcp_server.py
```

### Claude Code integration

The `.mcp.json` file at the project root registers the server automatically when you open the folder in Claude Code. The following tools are available:

| Tool | Description |
|------|-------------|
| `ask` | Natural language — routes to SQL, system stats, or RAG automatically |
| `sql_query` | Run a raw read-only `SELECT` query |
| `get_employees` | List employees, optionally filtered by department or status |
| `get_departments` | List all departments with budget and headcount |
| `get_projects` | List projects, optionally filtered by status or department |
| `get_salaries` | Show employee compensation; supports top-N filter |
| `system_info` | Live CPU, memory, disk, uptime, and network stats |
| `list_tables` | Show all tables in the database |
| `describe_table` | Show columns and types for a given table |

---

## Project Structure

```
.
├── main.py          # CLI entrypoint (setup / ask / demo / ingest)
├── mcp_server.py    # MCP server + all tool definitions
├── rag.py           # Embedding ingestion and semantic retrieval
├── seed.py          # Sample data (departments, employees, projects)
├── schema.sql       # PostgreSQL schema
├── requirements.txt
├── .env             # API keys and DB config (not committed)
└── .mcp.json        # MCP server registration for Claude Code
```
