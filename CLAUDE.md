# AgentPnL — Project Context

## What This Is
AgentPnL is a Python CLI tool that treats AI agents like business units. It ingests run data from observability platforms (Langfuse, CSV, Helicone), applies configurable financial rules (cost replacement, time saving, per-unit, revenue attribution), and generates P&L reports per agent.

## Owner
Gian Gieri (@giangieri) — Financial Controller and fractional CFO.

## Infrastructure
- **Repo:** github.com/agentpnl/agentpnl (org repo — push via PAT in git remote URL)
- **PyPI:** `agentpnl` v0.1.0 (published 2026-11-28)
- **Landing page:** agentpnl.ai (GitHub Pages from /docs)
- **Blog:** agentpnl.ai/blog/
- **Python:** 3.12 venv at `~/agentpnl-venv` — activate with `source ~/agentpnl-venv/bin/activate`
- **Tests:** 18 passing — run with `pytest tests/`

## Architecture
```
agentpnl/
├── adapters/           # Data source connectors
│   ├── base.py         # BaseAdapter ABC: test_connection, fetch_agents, fetch_runs
│   ├── langfuse.py     # Langfuse traces → NormalizedAgent/NormalizedRun
│   ├── csv_import.py   # CSV/TSV/JSON file import
│   └── helicone.py     # Helicone adapter
├── engine/             # Financial processing pipeline
│   ├── cost_calculator.py    # Token pricing → RunCost, overhead allocation
│   ├── outcome_engine.py     # Rule-based value attribution → RunOutcome
│   └── contribution.py       # Aggregate → AgentPnL, PortfolioPnL
├── models/
│   ├── database.py     # SQLite: agents, runs, costs, outcomes tables
│   └── pricing.py      # Built-in model pricing lookups
├── reports/
│   ├── generator.py    # Jinja2 → standalone HTML report
│   └── templates/      # HTML templates
├── data/               # model_pricing.yaml, sample configs
├── cli.py              # Click CLI: ingest, report, configure, demo
└── config.py           # YAML config loader → AgentPnLConfig
```

## Pipeline
```
ingest: Adapter.fetch_agents() → DB agents → Adapter.fetch_runs() → DB runs
report: calculate_run_costs() → allocate_overhead() → calculate_outcomes()
        → build_agent_pnl() → generate_html_report()
```

## Key Design Decisions
- Runs locally — no cloud account needed
- YAML config is readable by non-engineers (CFOs, controllers)
- Reports are standalone HTML files that travel via email
- 5 core dependencies: httpx, pandas, pyyaml, jinja2, click
- Honest attribution — configurable rules, not magic

## Conventions
- Ruff for linting (line-length 100, rules: E, F, I, N, W)
- Tests in `tests/` — pytest with fixtures, `pytest.approx()` for floats
- Dataclasses for all data models
- One logical change per commit

## Adding a New Adapter
1. Create `agentpnl/adapters/newadapter.py`
2. Inherit `BaseAdapter`, implement `test_connection()`, `fetch_agents()`, `fetch_runs()`
3. Return `NormalizedAgent` and `NormalizedRun` dataclass instances
4. Register in `cli.py` — add to `--source` choice list and `elif` branch in `ingest()`
5. Add tests in `tests/test_adapters.py`

## Value Attribution Methods
- `cost_replacement` — benchmark monthly salary / expected runs
- `time_saving` — hourly_rate * minutes_saved / 60
- `per_unit` — fixed value_per_completion
- `revenue_attribution` — attribution_pct * avg_deal_value
- `cost_only` — track spend, no revenue (default)

## Roadmap
- v0.1: Langfuse + CSV adapters, demo command ✅
- v0.2: Helicone adapter
- v0.3: OpenTelemetry adapter
- Future: Dashboard mode, multi-period comparisons, budget vs actual

## AI Team
- **Ada** (Claude Code) — Chief of Staff, development, infrastructure
- **Nova** (ChatGPT) — Strategy, content, go-to-market
- **Vega** (Grok) — Market intelligence, competitive analysis
- **Atlas** (Gemini) — Technical specifications, research
