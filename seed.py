"""
Seed the company database with sample data for 5 departments.
Run:  python seed.py
"""
import os
import psycopg2
from datetime import date
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host":     os.getenv("DB_HOST", "localhost"),
    "port":     int(os.getenv("DB_PORT", 5432)),
    "dbname":   os.getenv("DB_NAME", "company_db"),
    "user":     os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD", "postgres"),
}

# ── Departments ────────────────────────────────────────────────────────────────
DEPARTMENTS = [
    # (name, code, budget, location)
    ("Engineering",  "ENG",  4_500_000, "New York"),
    ("Sales",        "SAL",  2_000_000, "Chicago"),
    ("Human Resources", "HR", 800_000,  "Austin"),
    ("Finance",      "FIN",  1_200_000, "San Francisco"),
    ("Marketing",    "MKT",  1_500_000, "Los Angeles"),
]

# ── Employees ──────────────────────────────────────────────────────────────────
# (first, last, email, phone, dept_code, job_title, hire_date, status, manager_email)
EMPLOYEES = [
    # Engineering
    ("Alice",   "Nguyen",   "alice.nguyen@acme.com",   "555-1001", "ENG", "VP of Engineering",     date(2018, 3, 15), "active",   None),
    ("Bob",     "Martinez", "bob.martinez@acme.com",   "555-1002", "ENG", "Senior Software Engineer",date(2019, 7, 1),  "active",   "alice.nguyen@acme.com"),
    ("Carol",   "Smith",    "carol.smith@acme.com",    "555-1003", "ENG", "Software Engineer",      date(2021, 1, 20), "active",   "bob.martinez@acme.com"),
    ("David",   "Lee",      "david.lee@acme.com",      "555-1004", "ENG", "DevOps Engineer",        date(2020, 5, 11), "active",   "alice.nguyen@acme.com"),
    ("Eva",     "Chen",     "eva.chen@acme.com",       "555-1005", "ENG", "QA Engineer",            date(2022, 9, 3),  "active",   "bob.martinez@acme.com"),

    # Sales
    ("Frank",   "Johnson",  "frank.johnson@acme.com",  "555-2001", "SAL", "VP of Sales",            date(2017, 6, 10), "active",   None),
    ("Grace",   "Kim",      "grace.kim@acme.com",      "555-2002", "SAL", "Account Executive",      date(2020, 2, 28), "active",   "frank.johnson@acme.com"),
    ("Henry",   "Patel",    "henry.patel@acme.com",    "555-2003", "SAL", "Sales Development Rep",  date(2023, 1, 9),  "active",   "frank.johnson@acme.com"),
    ("Iris",    "Brown",    "iris.brown@acme.com",     "555-2004", "SAL", "Account Manager",        date(2019, 11, 5), "on_leave", "frank.johnson@acme.com"),

    # HR
    ("Jake",    "Wilson",   "jake.wilson@acme.com",    "555-3001", "HR",  "HR Director",            date(2016, 8, 22), "active",   None),
    ("Karen",   "Davis",    "karen.davis@acme.com",    "555-3002", "HR",  "HR Business Partner",    date(2020, 4, 14), "active",   "jake.wilson@acme.com"),
    ("Leo",     "Garcia",   "leo.garcia@acme.com",     "555-3003", "HR",  "Recruiter",              date(2022, 3, 7),  "active",   "jake.wilson@acme.com"),

    # Finance
    ("Mia",     "Anderson", "mia.anderson@acme.com",   "555-4001", "FIN", "CFO",                    date(2015, 1, 6),  "active",   None),
    ("Nathan",  "Thomas",   "nathan.thomas@acme.com",  "555-4002", "FIN", "Financial Analyst",      date(2021, 6, 21), "active",   "mia.anderson@acme.com"),
    ("Olivia",  "Taylor",   "olivia.taylor@acme.com",  "555-4003", "FIN", "Senior Accountant",      date(2018, 9, 17), "active",   "mia.anderson@acme.com"),

    # Marketing
    ("Paul",    "Harris",   "paul.harris@acme.com",    "555-5001", "MKT", "CMO",                    date(2017, 4, 3),  "active",   None),
    ("Quinn",   "Robinson", "quinn.robinson@acme.com", "555-5002", "MKT", "Digital Marketing Manager",date(2019, 8, 19),"active",  "paul.harris@acme.com"),
    ("Rachel",  "Clark",    "rachel.clark@acme.com",   "555-5003", "MKT", "Content Strategist",     date(2021, 11, 8), "active",   "paul.harris@acme.com"),
    ("Sam",     "Lewis",    "sam.lewis@acme.com",      "555-5004", "MKT", "SEO Specialist",         date(2023, 2, 13), "inactive", "quinn.robinson@acme.com"),
]

# ── Salaries ───────────────────────────────────────────────────────────────────
# keyed by email → (base_salary, bonus, effective_date)
SALARIES = {
    "alice.nguyen@acme.com":   (195_000, 25_000, date(2024, 1, 1)),
    "bob.martinez@acme.com":   (145_000, 15_000, date(2024, 1, 1)),
    "carol.smith@acme.com":    (110_000,  8_000, date(2024, 1, 1)),
    "david.lee@acme.com":      (130_000, 10_000, date(2024, 1, 1)),
    "eva.chen@acme.com":       ( 95_000,  6_000, date(2024, 1, 1)),

    "frank.johnson@acme.com":  (185_000, 40_000, date(2024, 1, 1)),
    "grace.kim@acme.com":      (100_000, 20_000, date(2024, 1, 1)),
    "henry.patel@acme.com":    ( 65_000, 12_000, date(2024, 1, 1)),
    "iris.brown@acme.com":     (115_000, 18_000, date(2024, 1, 1)),

    "jake.wilson@acme.com":    (160_000, 20_000, date(2024, 1, 1)),
    "karen.davis@acme.com":    ( 95_000,  8_000, date(2024, 1, 1)),
    "leo.garcia@acme.com":     ( 75_000,  5_000, date(2024, 1, 1)),

    "mia.anderson@acme.com":   (220_000, 35_000, date(2024, 1, 1)),
    "nathan.thomas@acme.com":  ( 90_000,  7_000, date(2024, 1, 1)),
    "olivia.taylor@acme.com":  (105_000, 10_000, date(2024, 1, 1)),

    "paul.harris@acme.com":    (190_000, 30_000, date(2024, 1, 1)),
    "quinn.robinson@acme.com": (115_000, 12_000, date(2024, 1, 1)),
    "rachel.clark@acme.com":   ( 90_000,  7_000, date(2024, 1, 1)),
    "sam.lewis@acme.com":      ( 72_000,  4_000, date(2024, 1, 1)),
}

# ── Projects ───────────────────────────────────────────────────────────────────
# (name, description, dept_code, status, budget, start_date, end_date)
PROJECTS = [
    ("Platform Rewrite",    "Migrate monolith to microservices architecture",   "ENG", "active",    800_000, date(2024, 1, 15), date(2024, 12, 31)),
    ("CI/CD Pipeline",      "Automate build, test, and deploy pipelines",       "ENG", "completed", 120_000, date(2023, 6, 1),  date(2024, 2, 28)),
    ("Mobile App v2",       "New React-Native cross-platform mobile app",       "ENG", "planning",  350_000, date(2024, 7, 1),  date(2025, 3, 31)),

    ("Q3 Sales Push",       "Targeted outreach campaign for Q3 revenue goal",   "SAL", "completed", 200_000, date(2024, 7, 1),  date(2024, 9, 30)),
    ("Enterprise Expansion","Open new enterprise accounts in APAC region",      "SAL", "active",    450_000, date(2024, 3, 1),  date(2025, 3, 1)),

    ("Benefits Overhaul",   "Redesign employee benefits package for 2025",      "HR",  "active",     80_000, date(2024, 4, 1),  date(2024, 11, 30)),
    ("Onboarding Automation","Build automated onboarding workflows in HRIS",    "HR",  "planning",   45_000, date(2024, 9, 1),  date(2025, 1, 31)),

    ("Annual Audit 2024",   "Prepare and execute external financial audit",     "FIN", "completed", 150_000, date(2024, 1, 1),  date(2024, 6, 30)),
    ("ERP Migration",       "Migrate from legacy ERP to SAP S/4HANA",          "FIN", "active",    600_000, date(2024, 5, 1),  date(2025, 6, 30)),

    ("Brand Refresh",       "Update company brand identity and guidelines",     "MKT", "completed", 250_000, date(2023, 10, 1), date(2024, 3, 31)),
    ("Content Hub",         "Build centralised content management platform",   "MKT", "active",    180_000, date(2024, 4, 1),  date(2024, 12, 31)),
]

# ── Project Assignments ────────────────────────────────────────────────────────
# (project_name, employee_email, role)
ASSIGNMENTS = [
    ("Platform Rewrite",      "alice.nguyen@acme.com",   "Project Sponsor"),
    ("Platform Rewrite",      "bob.martinez@acme.com",   "Tech Lead"),
    ("Platform Rewrite",      "carol.smith@acme.com",    "Engineer"),
    ("Platform Rewrite",      "david.lee@acme.com",      "DevOps Lead"),
    ("CI/CD Pipeline",        "david.lee@acme.com",      "Lead"),
    ("CI/CD Pipeline",        "eva.chen@acme.com",       "QA"),
    ("Mobile App v2",         "bob.martinez@acme.com",   "Architect"),
    ("Mobile App v2",         "carol.smith@acme.com",    "Developer"),

    ("Q3 Sales Push",         "frank.johnson@acme.com",  "Sponsor"),
    ("Q3 Sales Push",         "grace.kim@acme.com",      "Lead AE"),
    ("Enterprise Expansion",  "frank.johnson@acme.com",  "Sponsor"),
    ("Enterprise Expansion",  "henry.patel@acme.com",    "SDR"),

    ("Benefits Overhaul",     "jake.wilson@acme.com",    "Owner"),
    ("Benefits Overhaul",     "karen.davis@acme.com",    "Analyst"),
    ("Onboarding Automation", "karen.davis@acme.com",    "Owner"),
    ("Onboarding Automation", "leo.garcia@acme.com",     "Contributor"),

    ("Annual Audit 2024",     "mia.anderson@acme.com",   "Sponsor"),
    ("Annual Audit 2024",     "olivia.taylor@acme.com",  "Lead Accountant"),
    ("ERP Migration",         "mia.anderson@acme.com",   "Executive Sponsor"),
    ("ERP Migration",         "nathan.thomas@acme.com",  "Business Analyst"),
    ("ERP Migration",         "olivia.taylor@acme.com",  "Finance SME"),

    ("Brand Refresh",         "paul.harris@acme.com",    "Sponsor"),
    ("Brand Refresh",         "quinn.robinson@acme.com", "PM"),
    ("Content Hub",           "quinn.robinson@acme.com", "Owner"),
    ("Content Hub",           "rachel.clark@acme.com",   "Lead"),
]


def seed():
    conn = psycopg2.connect(**DB_CONFIG)
    conn.autocommit = False
    cur = conn.cursor()

    try:
        # -- departments
        dept_id = {}
        for name, code, budget, location in DEPARTMENTS:
            cur.execute(
                """INSERT INTO departments (name, code, budget, location)
                   VALUES (%s, %s, %s, %s)
                   ON CONFLICT (code) DO UPDATE SET budget=EXCLUDED.budget
                   RETURNING id""",
                (name, code, budget, location),
            )
            dept_id[code] = cur.fetchone()[0]
        print(f"  Upserted {len(DEPARTMENTS)} departments.")

        # -- employees (two-pass: first insert without manager, then update manager)
        emp_id = {}
        for first, last, email, phone, dept_code, title, hire, status, _ in EMPLOYEES:
            cur.execute(
                """INSERT INTO employees
                       (first_name, last_name, email, phone, department_id, job_title, hire_date, status)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (email) DO UPDATE SET job_title=EXCLUDED.job_title, status=EXCLUDED.status
                   RETURNING id""",
                (first, last, email, phone, dept_id[dept_code], title, hire, status),
            )
            emp_id[email] = cur.fetchone()[0]

        for first, last, email, phone, dept_code, title, hire, status, mgr_email in EMPLOYEES:
            if mgr_email:
                cur.execute(
                    "UPDATE employees SET manager_id=%s WHERE email=%s",
                    (emp_id[mgr_email], email),
                )
        print(f"  Upserted {len(EMPLOYEES)} employees.")

        # -- salaries
        for email, (base, bonus, eff_date) in SALARIES.items():
            cur.execute(
                """INSERT INTO salaries (employee_id, base_salary, bonus, effective_date)
                   VALUES (%s,%s,%s,%s)
                   ON CONFLICT DO NOTHING""",
                (emp_id[email], base, bonus, eff_date),
            )
        print(f"  Inserted salary records.")

        # update head_count
        cur.execute("""
            UPDATE departments d
            SET head_count = sub.cnt
            FROM (SELECT department_id, COUNT(*) AS cnt FROM employees GROUP BY department_id) sub
            WHERE d.id = sub.department_id
        """)

        # -- projects
        proj_id = {}
        for name, desc, dept_code, status, budget, start, end in PROJECTS:
            cur.execute(
                """INSERT INTO projects (name, description, department_id, status, budget, start_date, end_date)
                   VALUES (%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT DO NOTHING
                   RETURNING id""",
                (name, desc, dept_id[dept_code], status, budget, start, end),
            )
            row = cur.fetchone()
            if row:
                proj_id[name] = row[0]
            else:
                cur.execute("SELECT id FROM projects WHERE name=%s", (name,))
                proj_id[name] = cur.fetchone()[0]
        print(f"  Upserted {len(PROJECTS)} projects.")

        # -- assignments
        for proj_name, emp_email, role in ASSIGNMENTS:
            cur.execute(
                """INSERT INTO project_assignments (project_id, employee_id, role)
                   VALUES (%s,%s,%s)
                   ON CONFLICT (project_id, employee_id) DO UPDATE SET role=EXCLUDED.role""",
                (proj_id[proj_name], emp_id[emp_email], role),
            )
        print(f"  Upserted {len(ASSIGNMENTS)} project assignments.")

        conn.commit()
        print("\nDatabase seeded successfully.")
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cur.close()
        conn.close()


if __name__ == "__main__":
    print("Seeding company database...")
    seed()
