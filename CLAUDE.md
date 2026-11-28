# AgentPnL

Management accounting for autonomous AI agents. A local Python CLI that ingests agent run data (Langfuse, CSV/JSON), applies user-defined financial rules from YAML, and produces a per-agent P&L as a single HTML report a CFO can read.

## Commands

```bash
pip install -e ".[dev]"        # install with pytest + ruff
python -m pytest -q            # run tests (CI runs 3.11, 3.12, 3.13)
ruff check .                   # lint (line length 100; has pre-existing errors, non-blocking in CI)

agentpnl configure                          # writes agentpnl.yaml from data/sample_config.yaml
agentpnl ingest --source csv --file runs.csv
agentpnl ingest --source langfuse           # needs LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY
agentpnl report -o report.html
```

## Architecture

Pipeline: **adapter → SQLite → cost calc → outcome attribution → P&L assembly → HTML report**.

- `agentpnl/cli.py` — click entry point (`ingest`, `report`, `configure`). Imports are lazy inside commands.
- `agentpnl/config.py` — dataclasses + `load_config()` for `agentpnl.yaml` (company, model_pricing overrides, outcome_rules, overhead, error_costs).
- `agentpnl/adapters/` — `base.py` defines `BaseAdapter`, `NormalizedAgent`, `NormalizedRun`. `langfuse.py` (httpx), `csv_import.py`. New sources subclass `BaseAdapter`.
- `agentpnl/models/database.py` — SQLite schema (`agents`, `runs`, `costs`, `outcomes`) and `Database` context manager. `pricing.py` loads `data/model_pricing.yaml`.
- `agentpnl/engine/`
  - `cost_calculator.py` — inference cost per run (config pricing first, then built-in), then `allocate_overhead()` (`per_run`, `proportional_cost`; `per_agent` is a stub that falls back to `per_run`).
  - `outcome_engine.py` — value per run by method: `cost_replacement`, `time_saving`, `per_unit`, `revenue_attribution`, `cost_only`. Rule lookup: exact `agent_type`, then `default`.
  - `contribution.py` — `AgentPnL` / `PortfolioPnL` dataclasses and `build_agent_pnl()`.
- `agentpnl/reports/` — `generator.py` renders `templates/report.html` with Jinja (autoescape on; `currency`, `pct`, `number` filters).
- `docs/index.html` + `docs/CNAME` — the agentpnl.ai landing page, not generated docs.

## Conventions and constraints

- Runtime deps are capped at 5 (httpx, pandas, pyyaml, jinja2, click). Don't add more without discussion; optional extras (e.g. `pdf`) are fine.
- Runs fully local. No telemetry, no cloud services beyond the configured data source.
- Attribution is explicit and auditable: every outcome stores the method and a human-readable note. Don't add "magic" value inference.
- Cost and outcome steps only process runs that lack a `costs`/`outcomes` row, so `report` is safe to re-run. Preserve that.
- Money identities: `total_cost = direct + allocated_overhead + error_cost`; `net_contribution = gross_value - total_cost`. Guard ROI/margin math against zero denominators.
- Tests use temp SQLite files and build `AgentPnLConfig` directly; no network calls in tests.
- `.gitignore` ignores `*.html` except report templates; `docs/index.html` is already tracked.

## Subagents

`.claude/agents/`: `code-reviewer` (PR review), `test-runner` (run/write tests), `docs-writer` (README, docs/, this file).
