"""
MCP Server: ACME Corp Database
Exposes tools for querying the company PostgreSQL database.
Tools:
  - ask              : natural language → RAG answer (Gemini Flash 2.5)
  - sql_query        : run a read-only SQL query
  - list_tables      : show all tables in the database
  - describe_table   : show columns + types for a table
  - get_departments  : list all departments with budget & headcount
  - get_employees    : list employees, optionally filtered by department
  - get_projects     : list projects, optionally filtered by status/department
"""

import os
import re
import time
import datetime
import psycopg2
import psycopg2.extras
import psutil
import google.generativeai as genai
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP

load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
genai.configure(api_key=GOOGLE_API_KEY)
CHAT_MODEL = os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash-lite")

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", 5432)),
    "dbname":   os.getenv("DB_NAME", "company_db"),
    "user":     os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}

mcp = FastMCP("ACME Corp Database")


# ── DB helper ──────────────────────────────────────────────────────────────────

def _run_query(sql: str, params: tuple = ()) -> list[dict]:
    conn = psycopg2.connect(**DB_CONFIG)
    conn.set_session(readonly=True, autocommit=True)
    cur = psycopg2.extras.RealDictCursor(conn)
    cur.execute(sql, params)
    rows = [dict(r) for r in cur.fetchall()]
    cur.close()
    conn.close()
    return rows


def _to_text_table(rows: list[dict]) -> str:
    if not rows:
        return "(no results)"
    headers = list(rows[0].keys())
    col_w = {h: max(len(h), max(len(str(r[h])) for r in rows)) for h in headers}
    sep = "+-" + "-+-".join("-" * col_w[h] for h in headers) + "-+"
    header_row = "| " + " | ".join(h.ljust(col_w[h]) for h in headers) + " |"
    lines = [sep, header_row, sep]
    for r in rows:
        lines.append("| " + " | ".join(str(r[h]).ljust(col_w[h]) for h in headers) + " |")
    lines.append(sep)
    return "\n".join(lines)


# ── System stats ──────────────────────────────────────────────────────────────

def _get_system_stats() -> dict:
    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage('/')
    net = psutil.net_io_counters()
    uptime = str(datetime.timedelta(seconds=int(time.time() - psutil.boot_time())))
    return {
        "cpu_percent": cpu,
        "cpu_cores": psutil.cpu_count(),
        "memory_used_gb": round(mem.used / (1024 ** 3), 2),
        "memory_total_gb": round(mem.total / (1024 ** 3), 2),
        "memory_available_gb": round(mem.available / (1024 ** 3), 2),
        "memory_percent": mem.percent,
        "disk_used_gb": round(disk.used / (1024 ** 3), 2),
        "disk_total_gb": round(disk.total / (1024 ** 3), 2),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "disk_percent": disk.percent,
        "uptime": uptime,
        "net_sent_mb": round(net.bytes_sent / (1024 ** 2), 2),
        "net_recv_mb": round(net.bytes_recv / (1024 ** 2), 2),
    }


# ── Schema snapshot (given to Gemini for Text-to-SQL) ─────────────────────────

DB_SCHEMA = """
Tables in company_db:

departments(id, name, code, budget NUMERIC, location, head_count INT)
employees(id, first_name, last_name, email, phone, department_id FK→departments,
          job_title, hire_date DATE, status TEXT['active','inactive','on_leave'],
          manager_id FK→employees)
salaries(id, employee_id FK→employees, base_salary NUMERIC, bonus NUMERIC,
         currency, effective_date DATE)
         UNIQUE(employee_id, effective_date)
projects(id, name UNIQUE, description, department_id FK→departments,
         status TEXT['planning','active','completed','on_hold','cancelled'],
         budget NUMERIC, start_date DATE, end_date DATE)
project_assignments(id, project_id FK→projects, employee_id FK→employees, role,
                    assigned_date DATE)
                    UNIQUE(project_id, employee_id)
"""

_gemini_model = None

def _get_model():
    global _gemini_model
    if _gemini_model is None:
        _gemini_model = genai.GenerativeModel(model_name=CHAT_MODEL)
    return _gemini_model


def _gemini(prompt: str) -> str:
    from google.api_core.exceptions import ResourceExhausted
    delay = 35
    for attempt in range(5):
        try:
            resp = _get_model().generate_content(prompt)
            return resp.text.strip()
        except ResourceExhausted:
            if attempt == 4:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 120)
    return ""


def _text_to_sql(question: str) -> str | None:
    """
    Ask Gemini to convert the question to a SQL SELECT.
    Returns the SQL string, or None if the question needs semantic reasoning.
    """
    prompt = f"""You are a SQL expert. Given this PostgreSQL schema:
{DB_SCHEMA}

Convert the following question to a single read-only PostgreSQL SELECT query.

Rules:
- Use DISTINCT where needed to avoid duplicates from joins.
- Always JOIN employees with departments to show dept name.
- For salary totals: base_salary + bonus = total compensation.
- For salary queries, use the most recent record per employee:
    SELECT DISTINCT ON (s.employee_id) ... ORDER BY s.employee_id, s.effective_date DESC
  Then wrap in a subquery if you need to re-order by total, e.g.:
    SELECT * FROM (...) sub ORDER BY total DESC LIMIT 1
- Questions about "who earns most/least", "highest/lowest salary",
  "top N earners", rankings, counts, averages, filters by dept/status,
  listing employees/projects/departments — ALL use SQL.
- Reply with SYSTEM if the question is about machine/server metrics:
  CPU usage, memory/RAM, disk space/usage, uptime, network I/O, or any OS-level stats.
- Reply with SEMANTIC ONLY if the question requires opinion, prediction,
  or information genuinely not in the database schema.
- Output ONLY the raw SQL, the word SYSTEM, or the word SEMANTIC — no explanation, no markdown fences.

Question: {question}"""

    result = _gemini(prompt)
    # Strip markdown code fences if Gemini added them anyway
    result = re.sub(r"^```sql\s*", "", result, flags=re.IGNORECASE)
    result = re.sub(r"^```\s*", "", result, flags=re.IGNORECASE)
    result = re.sub(r"```$", "", result).strip()

    upper = result.upper()
    if upper == "SYSTEM":
        return "SYSTEM"
    if upper == "SEMANTIC" or not upper.startswith("SELECT"):
        return None
    return result


def _explain_rows(question: str, rows: list[dict]) -> str:
    """Ask Gemini to turn raw SQL rows into a natural-language answer."""
    import json
    data = json.dumps(rows, default=str, indent=2)
    prompt = f"""Question: {question}

Data from database:
{data}

Answer the question concisely using the data above. Format numbers with $ and commas."""
    return _gemini(prompt)


# ── Tools ──────────────────────────────────────────────────────────────────────

@mcp.tool()
def ask(question: str) -> str:
    """
    Answer any natural language question about the company.
    Uses Text-to-SQL for structured/listing queries (returns ALL matching rows),
    and falls back to semantic RAG search for reasoning/summary questions.
    Examples: 'list all employees', 'who earns the most?', 'summarise Engineering projects'
    """
    # 1. Classify: SQL, SYSTEM, or SEMANTIC
    sql = _text_to_sql(question)

    if sql == "SYSTEM":
        stats = _get_system_stats()
        return _explain_rows(question, [stats])

    if sql:
        try:
            rows = _run_query(sql)
            if rows:
                return _explain_rows(question, rows)
            return "(no results found)"
        except Exception:
            pass  # SQL failed — fall through to RAG

    # 2. Fall back to RAG for semantic / reasoning questions
    import rag
    return rag.answer(question)


@mcp.tool()
def sql_query(query: str) -> str:
    """
    Run a read-only SQL SELECT query against the company database and return results.
    The connection is opened in read-only mode — INSERT/UPDATE/DELETE will be rejected.
    Tables available: departments, employees, salaries, projects, project_assignments.

    Example: SELECT name, budget FROM departments ORDER BY budget DESC
    """
    q = query.strip()
    if not q.upper().startswith("SELECT"):
        return "Error: only SELECT queries are allowed."
    try:
        rows = _run_query(q)
        return _to_text_table(rows)
    except Exception as e:
        return f"SQL error: {e}"


@mcp.tool()
def list_tables() -> str:
    """List all user-created tables in the company database."""
    rows = _run_query("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'public'
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """)
    return "\n".join(r["table_name"] for r in rows)


@mcp.tool()
def describe_table(table_name: str) -> str:
    """
    Show columns, data types, and nullability for a given table.
    Example: describe_table('employees')
    """
    rows = _run_query("""
        SELECT column_name, data_type, is_nullable, column_default
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = %s
        ORDER BY ordinal_position
    """, (table_name,))
    if not rows:
        return f"Table '{table_name}' not found."
    return _to_text_table(rows)


@mcp.tool()
def get_departments() -> str:
    """Return all departments with their code, location, budget, and headcount."""
    rows = _run_query("""
        SELECT DISTINCT name, code, location,
               '$' || TO_CHAR(budget, 'FM999,999,999') AS budget,
               head_count
        FROM departments
        ORDER BY budget DESC
    """)
    return _to_text_table(rows)


@mcp.tool()
def get_employees(department: str = "", status: str = "") -> str:
    """
    List employees with their title, department, and status.
    Optional filters:
      department – department name or code (e.g. 'Engineering' or 'ENG')
      status     – 'active', 'inactive', or 'on_leave'
    Leave blank to return all employees.
    """
    sql = """
        SELECT DISTINCT e.first_name || ' ' || e.last_name AS name,
               e.job_title,
               d.name AS department,
               e.status,
               e.hire_date
        FROM employees e
        JOIN departments d ON d.id = e.department_id
        WHERE (%s = '' OR d.name ILIKE %s OR d.code ILIKE %s)
          AND (%s = '' OR e.status = %s)
        ORDER BY department, name
    """
    rows = _run_query(sql, (department, f"%{department}%", f"%{department}%", status, status))
    return _to_text_table(rows)


@mcp.tool()
def get_projects(status: str = "", department: str = "") -> str:
    """
    List projects with their department, status, and budget.
    Optional filters:
      status     – 'active', 'completed', 'planning', 'on_hold', 'cancelled'
      department – department name or code
    Leave blank to return all projects.
    """
    sql = """
        SELECT DISTINCT p.name AS project,
               d.name AS department,
               p.status,
               '$' || TO_CHAR(p.budget, 'FM999,999,999') AS budget,
               p.start_date,
               p.end_date
        FROM projects p
        JOIN departments d ON d.id = p.department_id
        WHERE (%s = '' OR p.status = %s)
          AND (%s = '' OR d.name ILIKE %s OR d.code ILIKE %s)
        ORDER BY p.status, d.name
    """
    rows = _run_query(sql, (status, status, department, f"%{department}%", f"%{department}%"))
    return _to_text_table(rows)


@mcp.tool()
def get_salaries(department: str = "", top_n: int = 0) -> str:
    """
    Return employee compensation (base + bonus + total).
    Optional filters:
      department – filter by department name or code
      top_n      – if > 0, return only the top N earners
    """
    limit_clause = f"LIMIT {int(top_n)}" if top_n > 0 else ""
    sql = f"""
        SELECT DISTINCT ON (e.id)
               e.first_name || ' ' || e.last_name AS name,
               e.job_title,
               d.name AS department,
               '$' || TO_CHAR(s.base_salary, 'FM999,999,999') AS base_salary,
               '$' || TO_CHAR(s.bonus,        'FM999,999,999') AS bonus,
               '$' || TO_CHAR(s.base_salary + s.bonus, 'FM999,999,999') AS total,
               (s.base_salary + s.bonus) AS _sort
        FROM salaries s
        JOIN employees e ON e.id = s.employee_id
        JOIN departments d ON d.id = e.department_id
        WHERE (%s = '' OR d.name ILIKE %s OR d.code ILIKE %s)
        ORDER BY e.id, s.effective_date DESC
    """
    # wrap to apply top_n and final sort after dedup
    outer = f"SELECT name, job_title, department, base_salary, bonus, total FROM ({sql}) sub ORDER BY _sort DESC {limit_clause}"
    sql = outer
    rows = _run_query(sql, (department, f"%{department}%", f"%{department}%"))
    return _to_text_table(rows)


@mcp.tool()
def system_info() -> str:
    """
    Return current machine stats: CPU usage, memory, disk space, uptime, and network I/O.
    Examples: 'how much disk is free?', 'what is CPU usage?', 'show memory stats'
    """
    s = _get_system_stats()
    lines = [
        f"CPU:     {s['cpu_percent']}% used  ({s['cpu_cores']} cores)",
        f"Memory:  {s['memory_used_gb']} GB / {s['memory_total_gb']} GB used ({s['memory_percent']}%)",
        f"Disk:    {s['disk_used_gb']} GB / {s['disk_total_gb']} GB used ({s['disk_percent']}%)  —  {s['disk_free_gb']} GB free",
        f"Uptime:  {s['uptime']}",
        f"Network: {s['net_sent_mb']} MB sent / {s['net_recv_mb']} MB received",
    ]
    return "\n".join(lines)


def ask_with_pathway(question: str) -> dict:
    """
    Same routing as ask() but returns {"answer": str, "pathway": "sql"|"rag"|"system"}.
    Used by the FastAPI web server.
    """
    sql = _text_to_sql(question)

    if sql == "SYSTEM":
        stats = _get_system_stats()
        return {"answer": _explain_rows(question, [stats]), "pathway": "system"}

    if sql:
        try:
            rows = _run_query(sql)
            answer = _explain_rows(question, rows) if rows else "(no results found)"
            return {"answer": answer, "pathway": "sql"}
        except Exception:
            pass

    import rag as _rag
    return {"answer": _rag.answer(question), "pathway": "rag"}


if __name__ == "__main__":
    mcp.run(transport="stdio")
