# AgentPnL

**Every AI agent deserves a P&L.**

Management accounting for autonomous AI agents. Know which agents make money and which ones burn it.

<!-- TODO: Replace with actual screenshot -->
<!-- ![AgentPnL Demo Report](docs/images/demo-report.png) -->

## See it in 10 seconds

```bash
pip install agentpnl
agentpnl demo
```

Opens a full P&L report with sample data — 7 agents, 1,500+ runs, contribution margins, cost breakdowns, and ROI per agent. No API keys needed.

![AgentPnL Demo Report](docs/images/demo-report.png)

## The Problem

77% of CFOs report unexpected AI agent costs. Only 6% measure unit economics consistently. ([Bain & Company, Nov 2026](https://www.bain.com/insights/ai-agents-are-spending-are-cfos-in-control/))

Your observability tools track tokens and latency. Your CFO asks: *"What's the ROI on our AI spend?"*

You don't have an answer. AgentPnL gives you one.

## What It Does

AgentPnL connects to your existing agent telemetry, applies a configurable financial framework, and generates a P&L report per agent:

| Agent | Value | Cost | Contribution | Margin |
|---|---|---|---|---|
| CS-Agent-04 (Support) | $18,400 | $2,180 | +$16,220 | 88.2% |
| Invoice-Bot-02 (AP) | $6,200 | $890 | +$5,310 | 85.6% |
| Code-Review-07 | $4,800 | $1,650 | +$3,150 | 65.6% |
| Research-Agent-11 | $1,100 | $3,420 | -$2,320 | -210.9% |

The output is a single HTML report you can email to your CFO, print, or open in a browser. Columns are sortable. No dashboard login required.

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

  - agent_type: "invoice-processing"
    method: "per_unit"
    value_per_completion: 3.50
```

### 3. Ingest Data

From Langfuse:
```bash
export LANGFUSE_PUBLIC_KEY=pk-...
export LANGFUSE_SECRET_KEY=sk-...
agentpnl ingest --source langfuse
```
Works with Langfuse Cloud and self-hosted v4 or later (pass `--langfuse-host` for your own server).

From Helicone:
```bash
export HELICONE_API_KEY=sk-...
agentpnl ingest --source helicone
```

From CSV:
```bash
agentpnl ingest --source csv --file runs.csv
```

### 4. Generate Report

```bash
agentpnl report -o report.html
```

## Data Sources

| Source | Status |
|---|---|
| **Langfuse** | ✅ Supported |
| **Helicone** | ✅ Supported |
| **CSV / JSON** | ✅ Supported |
| OpenTelemetry | 🔜 Coming |

## Value Attribution Methods

AgentPnL doesn't pretend to magically know what an agent is worth. You define the rules — transparent, configurable, audit-friendly:

- **Cost Replacement** — "This agent replaces a $4,200/mo employee"
- **Time Saving** — "Each run saves a developer 30 minutes at $150/hr"
- **Per Unit** — "Each processed invoice is worth $3.50"
- **Revenue Attribution** — "5% of downstream deal value"
- **Cost Only** — Track spend without revenue attribution (the honest default)

Every attributed value includes the method used, parameters configured, and a confidence level (high/medium/low). No black boxes.

See the full methodology: **[AgentPnL Financial Reporting Standard v0.1](docs/financial-reporting-standard.md)**

## Design Principles

1. **Runs locally.** `pip install`, point at your API key, get a report. No cloud account needed.
2. **YAML config speaks accounting.** Non-engineers can read and validate the financial rules.
3. **Reports travel.** A CFO reads an HTML file in email. Dashboards require logins.
4. **Honest attribution.** Configurable, not magic. Methodology notes in every report.
5. **Minimal dependencies.** httpx, pandas, pyyaml, jinja2, click.

## What This Is Not

- **Not an observability tool.** We read from Langfuse/Helicone — we don't replace them.
- **Not a dashboard.** It's a report generator. The cloud dashboard comes later, if demand warrants.
- **Not magic.** The value side requires you to define the rules. We make that easy, not invisible.

## Project Status

- ✅ Core financial engine (cost calculation, outcome attribution, contribution margin)
- ✅ Langfuse adapter
- ✅ Helicone adapter
- ✅ CSV/JSON import
- ✅ Interactive HTML report (sortable columns)
- ✅ Demo command with sample data
- ✅ Financial Reporting Standard v0.1
- 🔜 OpenTelemetry adapter
- 🔜 MCP server (let agents query their own P&L)
- 🔜 PDF export
- 🔜 Cloud tier with dashboards and scheduled reports

## Contributing

We welcome contributions. See the [Financial Reporting Standard](docs/financial-reporting-standard.md) for the methodology that governs all calculations.

## License

MIT — use it however you want.

## Links

- **Website:** [agentpnl.ai](https://agentpnl.ai)
- **Blog:** [The CFO's Guide to Agent Unit Economics](https://agentpnl.ai/blog/cfo-guide-agent-unit-economics.html)
- **Financial Standard:** [docs/financial-reporting-standard.md](docs/financial-reporting-standard.md)
