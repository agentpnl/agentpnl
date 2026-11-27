"""SQLite database schema and connection management."""

from __future__ import annotations

import sqlite3
from pathlib import Path

DEFAULT_DB_PATH = "agentpnl.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    agent_id        TEXT PRIMARY KEY,
    agent_name      TEXT NOT NULL,
    agent_type      TEXT DEFAULT 'default',
    cost_center     TEXT DEFAULT 'general',
    source_platform TEXT NOT NULL,
    first_seen      TIMESTAMP NOT NULL,
    last_seen       TIMESTAMP NOT NULL,
    metadata        TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS runs (
    run_id              TEXT PRIMARY KEY,
    agent_id            TEXT NOT NULL REFERENCES agents(agent_id),
    started_at          TIMESTAMP NOT NULL,
    ended_at            TIMESTAMP,
    status              TEXT NOT NULL DEFAULT 'success',
    prompt_tokens       INTEGER DEFAULT 0,
    completion_tokens   INTEGER DEFAULT 0,
    total_tokens        INTEGER DEFAULT 0,
    model               TEXT,
    latency_ms          INTEGER,
    error_type          TEXT,
    source_trace_id     TEXT,
    metadata            TEXT DEFAULT '{}',
    FOREIGN KEY (agent_id) REFERENCES agents(agent_id)
);

CREATE TABLE IF NOT EXISTS costs (
    run_id              TEXT PRIMARY KEY REFERENCES runs(run_id),
    inference_cost      REAL DEFAULT 0,
    api_cost            REAL DEFAULT 0,
    tool_cost           REAL DEFAULT 0,
    compute_cost        REAL DEFAULT 0,
    total_direct        REAL DEFAULT 0,
    allocated_overhead  REAL DEFAULT 0,
    total_fully_loaded  REAL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

CREATE TABLE IF NOT EXISTS outcomes (
    run_id          TEXT PRIMARY KEY REFERENCES runs(run_id),
    outcome_type    TEXT DEFAULT 'none',
    outcome_value   REAL DEFAULT 0,
    outcome_method  TEXT DEFAULT 'rule_based',
    confidence      TEXT DEFAULT 'low',
    notes           TEXT,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

CREATE TABLE IF NOT EXISTS rules (
    rule_id     TEXT PRIMARY KEY,
    rule_type   TEXT NOT NULL,
    applies_to  TEXT DEFAULT '*',
    config      TEXT DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_runs_agent ON runs(agent_id);
CREATE INDEX IF NOT EXISTS idx_runs_started ON runs(started_at);
CREATE INDEX IF NOT EXISTS idx_costs_run ON costs(run_id);
CREATE INDEX IF NOT EXISTS idx_outcomes_run ON outcomes(run_id);
"""


class Database:
    """Manages SQLite connection and schema for AgentPnL."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.conn: sqlite3.Connection | None = None

    def connect(self) -> sqlite3.Connection:
        """Open (or return existing) database connection."""
        if self.conn is None:
            self.conn = sqlite3.connect(str(self.db_path))
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
        return self.conn

    def initialize(self) -> None:
        """Create tables and indexes if they don't exist."""
        conn = self.connect()
        conn.executescript(SCHEMA)
        conn.commit()

    def close(self) -> None:
        if self.conn:
            self.conn.close()
            self.conn = None

    def __enter__(self):
        self.connect()
        self.initialize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def insert_agent(
        self,
        agent_id: str,
        agent_name: str,
        source_platform: str,
        agent_type: str = "default",
        cost_center: str = "general",
        first_seen: str = "",
        last_seen: str = "",
        metadata: str = "{}",
    ) -> None:
        conn = self.connect()
        conn.execute(
            """INSERT OR REPLACE INTO agents
               (agent_id, agent_name, agent_type, cost_center, source_platform,
                first_seen, last_seen, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (agent_id, agent_name, agent_type, cost_center, source_platform,
             first_seen, last_seen, metadata),
        )
        conn.commit()

    def insert_run(self, **kwargs) -> None:
        conn = self.connect()
        columns = ", ".join(kwargs.keys())
        placeholders = ", ".join("?" for _ in kwargs)
        conn.execute(
            f"INSERT OR REPLACE INTO runs ({columns}) VALUES ({placeholders})",
            tuple(kwargs.values()),
        )
        conn.commit()

    def insert_cost(self, **kwargs) -> None:
        conn = self.connect()
        columns = ", ".join(kwargs.keys())
        placeholders = ", ".join("?" for _ in kwargs)
        conn.execute(
            f"INSERT OR REPLACE INTO costs ({columns}) VALUES ({placeholders})",
            tuple(kwargs.values()),
        )
        conn.commit()

    def insert_outcome(self, **kwargs) -> None:
        conn = self.connect()
        columns = ", ".join(kwargs.keys())
        placeholders = ", ".join("?" for _ in kwargs)
        conn.execute(
            f"INSERT OR REPLACE INTO outcomes ({columns}) VALUES ({placeholders})",
            tuple(kwargs.values()),
        )
        conn.commit()

    def query(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        conn = self.connect()
        return conn.execute(sql, params).fetchall()
