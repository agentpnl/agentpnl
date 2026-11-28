# Contributing to AgentPnL

AgentPnL treats AI agents like business units. This guide covers how to contribute — adding adapters, extending the financial engine, and writing tests.

## Setup

```bash
git clone https://github.com/agentpnl/agentpnl.git
cd agentpnl
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest tests/
```

## Project Structure

```
agentpnl/
├── adapters/       # Data source connectors (Langfuse, CSV, Helicone)
├── engine/         # Cost calculation, outcome attribution, P&L assembly
├── models/         # Database schema, pricing lookups
├── reports/        # HTML report generation (Jinja2)
├── data/           # Model pricing YAML, sample configs
├── cli.py          # Click CLI entry point
└── config.py       # YAML config loader
```

## How the Pipeline Works

AgentPnL runs in two phases:

**Ingest** pulls data from an observability platform into a local SQLite database:
```
Adapter.fetch_agents() → agents table
Adapter.fetch_runs()   → runs table
```

**Report** runs the financial engine and generates output:
```
calculate_run_costs()   → costs table (token pricing per run)
allocate_overhead()     → distribute platform fees across runs
calculate_outcomes()    → outcomes table (value attribution per run)
build_agent_pnl()       → aggregate into per-agent P&L
generate_html_report()  → standalone HTML file
```

## Adding a New Adapter

This is the most common contribution. An adapter connects AgentPnL to an observability platform.

### 1. Create the adapter file

Create `agentpnl/adapters/myplatform.py`:

```python
from __future__ import annotations
from datetime import datetime
from .base import BaseAdapter, NormalizedAgent, NormalizedRun


class MyPlatformAdapter(BaseAdapter):
    source_platform = "myplatform"

    def __init__(self, api_key: str, **kwargs):
        self.api_key = api_key

    def test_connection(self) -> bool:
        """Verify API credentials work. Return True/False."""
        # Hit a health endpoint
        return True

    def fetch_agents(self) -> list[NormalizedAgent]:
        """Return all unique agents from the platform."""
        return [
            NormalizedAgent(
                agent_id="myplatform:agent-name",
                agent_name="agent-name",
                agent_type="customer-support",
                cost_center="",
                source_platform=self.source_platform,
                first_seen="2024-01-01T00:00:00Z",
                last_seen="2024-01-31T00:00:00Z",
                metadata={},
            )
        ]

    def fetch_runs(
        self, since: datetime | None = None, until: datetime | None = None
    ) -> list[NormalizedRun]:
        """Return runs within the time range."""
        return [
            NormalizedRun(
                run_id="run-001",
                agent_id="myplatform:agent-name",
                started_at="2024-01-15T10:00:00Z",
                ended_at="2024-01-15T10:00:05Z",
                status="success",
                prompt_tokens=500,
                completion_tokens=200,
                total_tokens=700,
                model="gpt-4o",
                latency_ms=5000,
                error_type=None,
                source_trace_id="trace-001",
                metadata={},
            )
        ]
```

Key rules:
- Prefix `agent_id` with your platform name: `f"myplatform:{name}"`
- Handle pagination internally — callers expect a complete list
- Use `httpx` for HTTP requests (already a dependency)

### 2. Register in the CLI

In `agentpnl/cli.py`, add your adapter to the `ingest` command:

1. Add to the `--source` choice: `type=click.Choice(["langfuse", "csv", "helicone", "myplatform"])`
2. Add an `elif` branch to instantiate your adapter

### 3. Write tests

Add tests in `tests/test_adapters.py`:

```python
class TestMyPlatformAdapter:
    def test_connection(self):
        adapter = MyPlatformAdapter(api_key="test")
        assert adapter.test_connection() is True

    def test_fetch_agents(self):
        adapter = MyPlatformAdapter(api_key="test")
        agents = adapter.fetch_agents()
        assert len(agents) > 0
        assert agents[0].source_platform == "myplatform"

    def test_fetch_runs(self):
        adapter = MyPlatformAdapter(api_key="test")
        runs = adapter.fetch_runs()
        assert all(r.agent_id.startswith("myplatform:") for r in runs)
```

## Adding a Value Attribution Method

Value attribution methods live in `agentpnl/engine/outcome_engine.py`. Each method calculates how much dollar value a single agent run produces.

Current methods: `cost_replacement`, `time_saving`, `per_unit`, `revenue_attribution`, `cost_only`.

To add a new method:

1. Add a new case in `calculate_outcomes()` that returns a `RunOutcome`
2. Document the required YAML config parameters
3. Add test cases in `tests/test_engine.py`

## Code Style

- **Linter:** Ruff (line-length 100)
- **Rules:** E (errors), F (pyflakes), I (imports), N (naming), W (warnings)
- **Types:** Use `from __future__ import annotations` in all files
- **Models:** Prefer `@dataclass` for data structures
- **Dependencies:** Don't add new ones without discussion — we maintain a 5-dependency core

Run the linter:
```bash
ruff check agentpnl/ tests/
```

## Running Tests

```bash
pytest tests/           # all tests
pytest tests/ -q        # quiet output
pytest tests/ -k "cost" # filter by name
```

Tests use:
- `tmp_path` / `tempfile` for file-based adapter tests
- pytest fixtures for config and database setup
- `pytest.approx()` for float comparisons

## Commits

- One logical change per commit
- Descriptive messages: "Add Datadog adapter with pagination support", not "update code"
- Run tests before pushing

## Questions?

Open an issue at [github.com/agentpnl/agentpnl/issues](https://github.com/agentpnl/agentpnl/issues).
