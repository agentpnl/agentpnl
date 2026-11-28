# AgentPnL — Project Context

## What This Is
AgentPnL is a Python CLI tool that treats AI agents like business units. It ingests run data from observability platforms (Langfuse, CSV), applies configurable financial rules (cost replacement, time saving, per-unit, revenue attribution), and generates P&L reports per agent.

## Owner
Gian Gieri (@giangieri) — Financial Controller and fractional CFO. This project lives in the Business Idea Simulator project on Claude.ai.

## Architecture
- `agentpnl/` — Core package
  - `adapters/` — Data source connectors (Langfuse, CSV; Helicone and OTel planned)
  - `engine/` — Cost calculator, outcome engine, contribution analysis
  - `models/` — Data models, pricing lookups, SQLite database
  - `reports/` — HTML report generator (Jinja2 templates)
  - `data/` — Model pricing YAML, sample configs
  - `cli.py` — Click-based CLI entry point
  - `config.py` — YAML config loader
- `docs/` — Financial framework docs, quickstart guide
- `examples/` — Demo configs and sample data
- `tests/` — Pytest suite

## Tech Stack
- Python 3.10+, hatchling build
- Dependencies: httpx, pandas, pyyaml, jinja2, click
- Optional: weasyprint (PDF export)
- Dev: pytest, ruff

## Key Design Decisions
- Runs locally — no cloud account needed
- YAML config is readable by non-engineers (CFOs, controllers)
- Reports are standalone HTML files that travel via email
- 5 core dependencies, minimal footprint
- Honest attribution — configurable rules, not magic

## Conventions
- Ruff for linting (line-length 100)
- Tests in `tests/` — run with `pytest`
- Commits should be descriptive, one logical change per commit

## Roadmap (from README)
- v0.1: Langfuse + CSV adapters ✅
- v0.2: Helicone adapter
- v0.3: OpenTelemetry adapter
- Future: Dashboard mode, multi-period comparisons, budget vs actual
