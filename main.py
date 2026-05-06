"""
Company RAG Demo  –  Gemini Flash 2.5 + pgvector
-------------------------------------------------
Modes
  python main.py setup   – create schema, seed data, ingest embeddings
  python main.py ask     – interactive Q&A loop
  python main.py demo    – run a set of sample questions non-interactively
  python main.py ingest  – (re)embed all DB rows into document_chunks
"""
import sys
import time
import os
import psycopg2
from dotenv import load_dotenv
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich import print as rprint
import rag
import mcp_server

load_dotenv()
console = Console(highlight=False)

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", 5432)),
    "dbname":   os.getenv("DB_NAME", "company_db"),
    "user":     os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}

SAMPLE_QUESTIONS = [
    "Which department has the highest budget?",
    "Who are all the employees in the Engineering department?",
    "What is Alice Nguyen's salary including bonus?",
    "List all active projects and their budgets.",
    "Who is working on the Platform Rewrite project?",
    "What is the total compensation for the CFO?",
    "Which employees are currently on leave or inactive?",
    "What projects does the Finance department own?",
    "Who reports directly to Alice Nguyen?",
    "Which department has the most employees?",
]


def ensure_db():
    """Create database if it doesn't exist, then apply schema."""
    # Connect to default postgres db to create company_db
    admin_cfg = {**DB_CONFIG, "dbname": "postgres"}
    conn = psycopg2.connect(**admin_cfg)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB_CONFIG["dbname"],))
    if not cur.fetchone():
        cur.execute(f"CREATE DATABASE {DB_CONFIG['dbname']}")
        console.print(f"  [green]Created database '{DB_CONFIG['dbname']}'[/green]")
    cur.close()
    conn.close()

    # Apply schema
    schema_path = os.path.join(os.path.dirname(__file__), "schema.sql")
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = True
    cur = conn.cursor()
    with open(schema_path) as f:
        cur.execute(f.read())
    cur.close()
    conn.close()
    console.print("  [green]Schema applied.[/green]")


def cmd_setup():
    console.print(Panel("[bold cyan]Setting up ACME Corp database[/bold cyan]"))

    console.print("\n[bold]Step 1/3[/bold] – Creating database & schema…")
    ensure_db()

    console.print("\n[bold]Step 2/3[/bold] – Seeding sample data…")
    import seed as seed_mod
    seed_mod.seed()

    console.print("\n[bold]Step 3/3[/bold] – Ingesting embeddings into pgvector…")
    n = rag.ingest(force=True)
    console.print(f"\n[bold green]Setup complete![/bold green] {n} chunks embedded and stored.")
    console.print("\nRun  [bold]python main.py ask[/bold]  to start the Q&A chatbot.\n")


def cmd_ingest():
    console.print(Panel("[bold cyan]Ingesting / refreshing embeddings[/bold cyan]"))
    n = rag.ingest(force=True)
    console.print(f"[green]Done.[/green] {n} chunks stored.")


def cmd_ask():
    n = rag.chunk_count()
    if n == 0:
        console.print("[red]No embeddings found. Run  python main.py setup  first.[/red]")
        sys.exit(1)

    console.print(Panel(
        f"[bold cyan]ACME Corp Assistant[/bold cyan]\n"
        f"[dim]Powered by Gemini Flash 2.5 · {n} knowledge chunks loaded[/dim]\n\n"
        f"Type your question and press Enter. Type [bold]exit[/bold] to quit.",
        expand=False,
    ))

    while True:
        try:
            question = Prompt.ask("\n[bold yellow]You[/bold yellow]")
        except (KeyboardInterrupt, EOFError):
            console.print("\nGoodbye!")
            break

        if question.strip().lower() in ("exit", "quit", "q"):
            console.print("Goodbye!")
            break

        if not question.strip():
            continue

        with console.status("[dim]Thinking…[/dim]", spinner="dots"):
            response = mcp_server.ask(question)

        console.print(Panel(response, title="[bold green]Assistant[/bold green]", expand=False))


def cmd_demo():
    n = rag.chunk_count()
    if n == 0:
        console.print("[red]No embeddings found. Run  python main.py setup  first.[/red]")
        sys.exit(1)

    console.print(Panel(
        f"[bold cyan]ACME Corp RAG Demo[/bold cyan]\n"
        f"[dim]{n} chunks · Gemini Flash 2.5[/dim]",
        expand=False,
    ))

    for i, q in enumerate(SAMPLE_QUESTIONS):
        console.print(f"\n[bold yellow]Q:[/bold yellow] {q}")
        with console.status("[dim]Thinking…[/dim]", spinner="dots"):
            resp = mcp_server.ask(q)
        console.print(Panel(resp, title="[green]A[/green]", expand=False))
        console.print("-" * 60)
        if i < len(SAMPLE_QUESTIONS) - 1:
            time.sleep(13)   # stay under 5 RPM free-tier limit


COMMANDS = {
    "setup":  cmd_setup,
    "ingest": cmd_ingest,
    "ask":    cmd_ask,
    "demo":   cmd_demo,
}

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "ask"
    if cmd not in COMMANDS:
        console.print(f"[red]Unknown command '{cmd}'. Choose: {list(COMMANDS)}[/red]")
        sys.exit(1)
    COMMANDS[cmd]()
