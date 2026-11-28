# AgentPnL

**Management accounting for autonomous AI agents.**

Know which agents make money and which ones burn it. AgentPnL connects to your agent observability platform, applies a financial framework, and generates P&L reports per agent that a CFO can read.

```
pip install agentpnl
agentpnl configure
agentpnl ingest --source langfuse
agentpnl report
```

![AgentPnL Demo Report](docs/images/demo-report.png)

## The Problem

You're running 15 AI agents. Your monthly inference bill is $4,200. Some agents save your team 40 hours a week. Others run 500 times and produce nothing measurable.

Your observability tool shows tokens and latency. Your CFO asks: *"What's the ROI on our AI spend?"*

You don't have an answer.

## What AgentPnL Does

AgentPnL treats every AI agent like a business unit:

| Metric | What It Tells You |
|---|---|
| **Gross Value** | Dollar value each agent produces (configurable per agent type) |
| **Direct Costs** | Inference + API + tool costs per agent |
| **Allocated Overhead** | Share of platform/infra costs |
| **Error Costs** | Cost of failed runs and human escalations |
| **Net Contribution** | Value minus all costs — the bottom line per agent |
| **ROI** | Return on investment per agent |

The output is a single HTML report you can email to your CFO, print, or open in a browser.

## Try It Now

See a full report in 10 seconds with sample data:

```bash
pip install agentpnl
agentpnl demo
```

## Quick Start

### 1. Install

```bash
pip install agentpnl
```

### 2. Configure

```bash
agentpnl configure  # generates agentpnl.yaml
```

Edit `agentpnl.yaml` to define how each agent type creates value:

```yaml
company: "Acme Corp"
currency: "USD"

outcome_rules:
  - agent_type: "customer-support"
    method: "cost_replacement"
    benchmark: 4200  # monthly cost of human doing same job

  - agent_type: "code-review"
    method: "time_saving"
    hourly_rate: 150
    avg_time_saved_minutes: 30
```

### 3. Ingest Data

From Langfuse:
```bash
export LANGFUSE_PUBLIC_KEY=pk-...
export LANGFUSE_SECRET_KEY=sk-...
agentpnl ingest --source langfuse
```

From CSV:
```bash
agentpnl ingest --source csv --file runs.csv
```

### 4. Generate Report

```bash
agentpnl report -o report.html
```

## Supported Data Sources

| Source | Status |
|---|---|
| **Langfuse** | ✅ v0.1 |
| **CSV / JSON** | ✅ v0.1 |
| Helicone | 🔜 v0.2 |
| OpenTelemetry | 🔜 v0.3 |

## Value Attribution Methods

AgentPnL doesn't pretend to magically know what an agent is worth. You define the rules:

- **Cost Replacement** — "This agent replaces a $4,200/mo employee"
- **Time Saving** — "Each run saves a developer 30 minutes at $150/hr"
- **Per Unit** — "Each processed invoice is worth $3.50"
- **Revenue Attribution** — "5% of downstream deal value"
- **Cost Only** — Track spend without revenue attribution

## Design Principles

1. **Runs locally.** `pip install`, point at your API key, get a report. No cloud account needed.
2. **YAML config speaks accounting.** Non-engineers can read and validate the financial rules.
3. **Reports travel.** A CFO reads an HTML file in email. Dashboards require logins.
4. **Honest attribution.** Configurable, not magic. Audit-friendly methodology notes in every report.
5. **5 dependencies.** httpx, pandas, pyyaml, jinja2, click.

## License

MIT — use it however you want.

## Links

- **Website:** [agentpnl.ai](https://agentpnl.ai)
- **Docs:** [docs/](docs/)
