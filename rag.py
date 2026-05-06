"""
RAG system: Google Gemini Flash 2.5 + pgvector

Workflow
--------
1. ingest()   – reads every row from the DB, converts it to a plain-text chunk,
                embeds it with text-embedding-004, and stores it in document_chunks.
2. query()    – embeds the user question, does a cosine-similarity search in
                document_chunks, then passes the top-k chunks + the question to
                Gemini Flash 2.5 to produce a grounded answer.
"""

from __future__ import annotations

import os
import re
import textwrap
import time
from typing import Any

import numpy as np
import psycopg2
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

# ── Config ─────────────────────────────────────────────────────────────────────

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise EnvironmentError("GOOGLE_API_KEY not set in .env")

genai.configure(api_key=GOOGLE_API_KEY)

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", 5432)),
    "dbname":   os.getenv("DB_NAME", "company_db"),
    "user":     os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}

EMBED_MODEL   = "models/gemini-embedding-001"                          # 3072-dim
CHAT_MODEL    = os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash-lite")  # configurable via .env
TOP_K         = 8     # number of chunks to retrieve
EMBED_DIM     = 3072
BATCH_SIZE    = 20    # embed this many texts per API call


# ── DB helpers ─────────────────────────────────────────────────────────────────

def get_conn():
    return psycopg2.connect(**DB_CONFIG)


# ── Embedding helpers ──────────────────────────────────────────────────────────

def _embed_batch_with_retry(batch: list[str], task_type: str) -> tuple[list[list[float]], bool]:
    """
    Embed a single batch with exponential backoff on 429.
    Returns (embeddings, was_rate_limited) so the caller can apply a longer
    post-cooldown when we had to wait.
    """
    from google.api_core.exceptions import ResourceExhausted
    delay = 35
    rate_limited = False
    for attempt in range(6):
        try:
            result = genai.embed_content(
                model=EMBED_MODEL,
                content=batch,
                task_type=task_type,
            )
            return result["embedding"], rate_limited
        except ResourceExhausted as exc:
            if attempt == 5:
                raise
            # try to read the suggested retry delay from the error message
            import re
            m = re.search(r"retry in (\d+)\.", str(exc))
            suggested = int(m.group(1)) + 5 if m else delay
            wait = max(suggested, delay)
            print(f"  Rate limited – waiting {wait}s before retry…")
            time.sleep(wait)
            rate_limited = True
            delay = min(delay * 2, 120)
    return [], rate_limited


def embed_texts(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    """Batch-embed texts with rate-limit handling."""
    all_embeddings: list[list[float]] = []
    post_limit_cooldown = False
    for i in range(0, len(texts), BATCH_SIZE):
        # After recovering from a rate limit, pause a full minute before the
        # next batch so we start a fresh quota window.
        if post_limit_cooldown:
            print("  Cooling down 65s to reset quota window…")
            time.sleep(65)
            post_limit_cooldown = False

        batch = texts[i : i + BATCH_SIZE]
        embs, was_limited = _embed_batch_with_retry(batch, task_type)
        all_embeddings.extend(embs)
        if was_limited:
            post_limit_cooldown = True
        elif i + BATCH_SIZE < len(texts):
            time.sleep(2)  # normal pacing: ~30 calls/min, under 100 RPM
    return all_embeddings


def embed_query(text: str) -> list[float]:
    result = genai.embed_content(
        model=EMBED_MODEL,
        content=text,
        task_type="RETRIEVAL_QUERY",
    )
    return result["embedding"]


# ── Text serialisers ───────────────────────────────────────────────────────────

def _fmt_money(val: Any) -> str:
    if val is None:
        return "N/A"
    return f"${float(val):,.2f}"


def dept_to_text(row: dict) -> str:
    return (
        f"Department: {row['name']} (code: {row['code']}). "
        f"Location: {row['location']}. "
        f"Annual budget: {_fmt_money(row['budget'])}. "
        f"Head count: {row['head_count']} employees."
    )


def emp_to_text(row: dict) -> str:
    mgr = f"Reports to employee ID {row['manager_id']}." if row['manager_id'] else "No manager (top-level)."
    return (
        f"Employee: {row['first_name']} {row['last_name']} (ID {row['id']}). "
        f"Title: {row['job_title']}. "
        f"Department: {row['dept_name']}. "
        f"Email: {row['email']}. Phone: {row['phone']}. "
        f"Hire date: {row['hire_date']}. Status: {row['status']}. "
        f"{mgr}"
    )


def salary_to_text(row: dict) -> str:
    total = (row['base_salary'] or 0) + (row['bonus'] or 0)
    return (
        f"Salary record for {row['first_name']} {row['last_name']} "
        f"({row['job_title']}, {row['dept_name']}): "
        f"Base salary {_fmt_money(row['base_salary'])}, "
        f"Bonus {_fmt_money(row['bonus'])}, "
        f"Total compensation {_fmt_money(total)}. "
        f"Effective from {row['effective_date']}."
    )


def project_to_text(row: dict) -> str:
    end = str(row['end_date']) if row['end_date'] else "TBD"
    return (
        f"Project: \"{row['name']}\" (ID {row['id']}). "
        f"Department: {row['dept_name']}. "
        f"Status: {row['status']}. "
        f"Budget: {_fmt_money(row['budget'])}. "
        f"Timeline: {row['start_date']} → {end}. "
        f"Description: {row['description']}"
    )


def assignment_to_text(row: dict) -> str:
    return (
        f"{row['first_name']} {row['last_name']} ({row['job_title']}) "
        f"is assigned to project \"{row['project_name']}\" "
        f"with role: {row['role']}."
    )


# ── Ingestion ──────────────────────────────────────────────────────────────────

def _fetch_rows(conn) -> list[tuple[str, str, int]]:
    """Return list of (text, source_table, source_id)."""
    cur = conn.cursor()
    rows: list[tuple[str, str, int]] = []

    cur.execute("SELECT id, name, code, budget, location, head_count FROM departments")
    for r in cur.fetchall():
        d = dict(zip(["id","name","code","budget","location","head_count"], r))
        rows.append((dept_to_text(d), "departments", d["id"]))

    cur.execute("""
        SELECT e.id, e.first_name, e.last_name, e.email, e.phone,
               d.name AS dept_name, e.job_title, e.hire_date, e.status, e.manager_id
        FROM employees e JOIN departments d ON d.id = e.department_id
    """)
    for r in cur.fetchall():
        d = dict(zip(["id","first_name","last_name","email","phone","dept_name",
                       "job_title","hire_date","status","manager_id"], r))
        rows.append((emp_to_text(d), "employees", d["id"]))

    cur.execute("""
        SELECT s.id, e.first_name, e.last_name, e.job_title, dep.name AS dept_name,
               s.base_salary, s.bonus, s.effective_date
        FROM salaries s
        JOIN employees e ON e.id = s.employee_id
        JOIN departments dep ON dep.id = e.department_id
    """)
    for r in cur.fetchall():
        d = dict(zip(["id","first_name","last_name","job_title","dept_name",
                       "base_salary","bonus","effective_date"], r))
        rows.append((salary_to_text(d), "salaries", d["id"]))

    cur.execute("""
        SELECT p.id, p.name, d.name AS dept_name, p.status, p.budget,
               p.start_date, p.end_date, p.description
        FROM projects p JOIN departments d ON d.id = p.department_id
    """)
    for r in cur.fetchall():
        d = dict(zip(["id","name","dept_name","status","budget",
                       "start_date","end_date","description"], r))
        rows.append((project_to_text(d), "projects", d["id"]))

    cur.execute("""
        SELECT pa.id, e.first_name, e.last_name, e.job_title,
               p.name AS project_name, pa.role
        FROM project_assignments pa
        JOIN employees e ON e.id = pa.employee_id
        JOIN projects p ON p.id = pa.project_id
    """)
    for r in cur.fetchall():
        d = dict(zip(["id","first_name","last_name","job_title","project_name","role"], r))
        rows.append((assignment_to_text(d), "project_assignments", d["id"]))

    # Manager → direct reports summary (helps "who reports to X?" queries)
    cur.execute("""
        SELECT mgr.id,
               mgr.first_name || ' ' || mgr.last_name AS manager_name,
               mgr.job_title AS manager_title,
               STRING_AGG(emp.first_name || ' ' || emp.last_name || ' (' || emp.job_title || ')', ', ') AS reports
        FROM employees emp
        JOIN employees mgr ON mgr.id = emp.manager_id
        GROUP BY mgr.id, mgr.first_name, mgr.last_name, mgr.job_title
    """)
    for r in cur.fetchall():
        mgr_id, mgr_name, mgr_title, reports = r
        text = (
            f"{mgr_name} ({mgr_title}) has the following direct reports: {reports}."
        )
        rows.append((text, "employees", mgr_id))

    cur.close()
    return rows


def ingest(force: bool = False) -> int:
    """
    Embed all DB rows and store them in document_chunks.
    If force=False, skips rows already present (idempotent).
    Returns number of newly inserted chunks.
    """
    conn = get_conn()
    cur = conn.cursor()

    if force:
        cur.execute("TRUNCATE document_chunks RESTART IDENTITY")
        print("  Cleared existing chunks.")

    rows = _fetch_rows(conn)

    # filter already-ingested rows unless force
    if not force:
        cur.execute("SELECT source_table, source_id FROM document_chunks")
        existing = set(cur.fetchall())
        rows = [(t, src, sid) for t, src, sid in rows if (src, sid) not in existing]

    if not rows:
        print("  Nothing new to ingest.")
        conn.close()
        return 0

    texts      = [r[0] for r in rows]
    tables     = [r[1] for r in rows]
    source_ids = [r[2] for r in rows]

    print(f"  Embedding {len(texts)} chunks …")
    embeddings = embed_texts(texts)

    cur.executemany(
        "INSERT INTO document_chunks (content, source_table, source_id, embedding) VALUES (%s, %s, %s, %s)",
        [
            (texts[i], tables[i], source_ids[i], embeddings[i])   # embeddings[i] is a plain list → FLOAT[]
            for i in range(len(texts))
        ],
    )
    conn.commit()
    cur.close()
    conn.close()
    print(f"  Inserted {len(texts)} chunks into document_chunks.")
    return len(texts)


# ── Retrieval ──────────────────────────────────────────────────────────────────

def _cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = np.linalg.norm(a) * np.linalg.norm(b)
    return float(np.dot(a, b) / denom) if denom else 0.0


def retrieve(question: str, top_k: int = TOP_K) -> list[str]:
    """Return top-k most relevant text chunks for the question."""
    qvec = np.array(embed_query(question), dtype=np.float32)

    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT content, embedding FROM document_chunks")
    rows = cur.fetchall()
    cur.close()
    conn.close()

    if not rows:
        return []

    scored = [
        (_cosine_similarity(qvec, np.array(emb, dtype=np.float32)), content)
        for content, emb in rows
    ]
    scored.sort(key=lambda x: x[0], reverse=True)

    # deduplicate by content (same text can appear via multiple joins)
    seen: set[str] = set()
    unique: list[str] = []
    for _, content in scored:
        if content not in seen:
            seen.add(content)
            unique.append(content)
        if len(unique) == top_k:
            break
    return unique


# ── Generation ─────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = textwrap.dedent("""\
    You are a helpful company data assistant with access to ACME Corp's internal database.
    Answer questions accurately using ONLY the provided context.
    If the answer is not in the context, say you don't have that information.
    Be concise and professional. Use bullet points for lists.
    When citing numbers (salaries, budgets), format them with dollar signs and commas.
""")


def answer(question: str, top_k: int = TOP_K, verbose: bool = False) -> str:
    """
    Full RAG pipeline: retrieve relevant chunks → generate answer with Gemini Flash 2.5.
    """
    chunks = retrieve(question, top_k)

    if not chunks:
        return "No relevant data found in the database. Please run ingest() first."

    context = "\n\n".join(f"[{i+1}] {c}" for i, c in enumerate(chunks))

    if verbose:
        print("\n── Retrieved context ──────────────────────────────────────────")
        for i, c in enumerate(chunks):
            print(f"  [{i+1}] {c[:120]}…")
        print("───────────────────────────────────────────────────────────────\n")

    prompt = f"""Context from ACME Corp database:
{context}

Question: {question}

Answer based strictly on the context above:"""

    from google.api_core.exceptions import ResourceExhausted
    model = genai.GenerativeModel(
        model_name=CHAT_MODEL,
        system_instruction=SYSTEM_PROMPT,
    )
    delay = 30
    for attempt in range(5):
        try:
            response = model.generate_content(prompt)
            return response.text
        except ResourceExhausted:
            if attempt == 4:
                raise
            print(f"  Generation rate limited – waiting {delay}s…")
            time.sleep(delay)
            delay = min(delay * 2, 120)


# ── Convenience ────────────────────────────────────────────────────────────────

def chunk_count() -> int:
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM document_chunks")
    n = cur.fetchone()[0]
    cur.close()
    conn.close()
    return n
