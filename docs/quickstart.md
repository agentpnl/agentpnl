# Quick Start Guide

Get your first AgentPnL report in under 5 minutes.

## Prerequisites

- Python 3.10 or later
- An agent observability platform (Langfuse) or agent run data in CSV/JSON format

## Install

```bash
pip install agentpnl
```

Or from source:

```bash
git clone https://github.com/agentpnl/agentpnl.git
cd agentpnl
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e .
```

## 1. Generate a config file

```bash
agentpnl configure
```

This creates `agentpnl.yaml` with sensible defaults. Edit it to match your setup:

- Set your `company` name
- Define `outcome_rules` for each agent type (how to measure the value each agent creates)
- Set `overhead` to your monthly platform/infra costs
- Optionally override `model_pricing` if you have negotiated rates

## 2. Ingest your data

**From Langfuse:**

```bash
export LANGFUSE_PUBLIC_KEY=pk-lf-...
export LANGFUSE_SECRET_KEY=sk-lf-...
agentpnl ingest --source langfuse
```

Works with Langfuse Cloud and self-hosted v4 or later (pass `--langfuse-host` for your own server).

**From a CSV file:**

```bash
agentpnl ingest --source csv --file your_runs.csv
```

Your CSV needs at minimum these columns:
- `run_id` — unique identifier for each run
- `agent_name` — which agent ran
- `started_at` — ISO timestamp
- `model` — which LLM model was used (e.g., `gpt-4o`, `claude-sonnet-4`)
- `prompt_tokens` — input tokens
- `completion_tokens` — output tokens
- `status` — `success` or `error`

Optional columns: `agent_type`, `ended_at`, `latency_ms`, `error_type`, `total_tokens`

## 3. Generate a report

```bash
agentpnl report
```

This calculates costs, attributes value, assembles a P&L per agent, and writes `agentpnl_report.html`. Open it in any browser.

If a model has no known price, the report says so and lists it. Add the model's exact id under `model_pricing` in `agentpnl.yaml` and run the report again.

## Try the demo

Run the included demo to see a sample report with 5 agents and 50 runs:

```bash
agentpnl ingest --source csv --file examples/demo_data.csv --config examples/demo_config.yaml
agentpnl report --config examples/demo_config.yaml --output examples/sample_report.html
open examples/sample_report.html
```

## What the report shows

1. **Executive Summary** — total agent workforce cost, value generated, net contribution, ROI
2. **Agent P&L Table** — every agent ranked by profitability
3. **Cost Breakdown** — where the money goes (inference, API, overhead, errors)
4. **Underperformers** — agents losing money, with recommendations
5. **Methodology** — exactly how each number was calculated

## Next steps

- Read the [Financial Framework docs](financial-framework.md) to understand the value attribution methods
- Add more agent types to your `agentpnl.yaml`
- Set up a cron job to run `agentpnl ingest && agentpnl report` daily or weekly
- Star the repo if it's useful: [github.com/agentpnl/agentpnl](https://github.com/agentpnl/agentpnl)
