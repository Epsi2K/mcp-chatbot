-- Company Database Schema

-- ─────────────────────────────────────────
-- Core tables
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS departments (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) NOT NULL UNIQUE,
    code        VARCHAR(10)  NOT NULL UNIQUE,
    budget      NUMERIC(15, 2) NOT NULL,
    location    VARCHAR(100),
    head_count  INT DEFAULT 0,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS employees (
    id              SERIAL PRIMARY KEY,
    first_name      VARCHAR(50) NOT NULL,
    last_name       VARCHAR(50) NOT NULL,
    email           VARCHAR(150) NOT NULL UNIQUE,
    phone           VARCHAR(20),
    department_id   INT REFERENCES departments(id) ON DELETE SET NULL,
    job_title       VARCHAR(100),
    hire_date       DATE NOT NULL,
    status          VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'inactive', 'on_leave')),
    manager_id      INT REFERENCES employees(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS salaries (
    id              SERIAL PRIMARY KEY,
    employee_id     INT NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    base_salary     NUMERIC(12, 2) NOT NULL,
    bonus           NUMERIC(12, 2) DEFAULT 0,
    currency        VARCHAR(5) DEFAULT 'USD',
    effective_date  DATE NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (employee_id, effective_date)
);

CREATE TABLE IF NOT EXISTS projects (
    id              SERIAL PRIMARY KEY,
    name            VARCHAR(150) NOT NULL UNIQUE,
    description     TEXT,
    department_id   INT REFERENCES departments(id) ON DELETE SET NULL,
    status          VARCHAR(30) DEFAULT 'active' CHECK (status IN ('planning', 'active', 'completed', 'on_hold', 'cancelled')),
    budget          NUMERIC(15, 2),
    start_date      DATE,
    end_date        DATE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS project_assignments (
    id              SERIAL PRIMARY KEY,
    project_id      INT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    employee_id     INT NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    role            VARCHAR(100),
    assigned_date   DATE NOT NULL DEFAULT CURRENT_DATE,
    UNIQUE (project_id, employee_id)
);

-- ─────────────────────────────────────────
-- RAG: document chunks + embeddings
-- ─────────────────────────────────────────

CREATE TABLE IF NOT EXISTS document_chunks (
    id           SERIAL PRIMARY KEY,
    content      TEXT    NOT NULL,       -- human-readable text about a row
    source_table VARCHAR(60),            -- which table this came from
    source_id    INT,                    -- PK of the source row
    embedding    FLOAT[] NOT NULL,       -- Gemini gemini-embedding-001 (3072-dim)
    created_at   TIMESTAMPTZ DEFAULT NOW()
);
