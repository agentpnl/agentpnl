# Financial Framework

AgentPnL treats every AI agent like a business unit. This document explains how costs are calculated, how value is attributed, and how the P&L is assembled.

## Cost Calculation

Every agent run incurs costs in up to four categories:

### Inference Cost
Token usage × model pricing. AgentPnL ships with pricing for 20+ models (OpenAI, Anthropic, Google, Meta, Mistral). Override with your negotiated rates in `agentpnl.yaml`.

```yaml
model_pricing:
  gpt-4o:
    input_per_1m: 2.50   # your rate per 1M input tokens
    output_per_1m: 10.00  # your rate per 1M output tokens
```

### API Cost
External API calls the agent makes (Stripe, Salesforce, etc.). Currently tracked via metadata in the run data. Future versions will auto-detect from traces.

### Tool Cost
MCP tool usage, function calls, database queries. Tracked via metadata.

### Compute Cost
Cloud function execution time, container costs. Tracked via metadata when available.

**Total Direct Cost** = Inference + API + Tool + Compute

## Overhead Allocation

Fixed monthly costs (Langfuse hosting, infrastructure, platform fees) are spread across runs. Three methods:

| Method | How It Works |
|---|---|
| `per_run` | Total overhead ÷ number of runs. Simple, equal split. |
| `per_agent` | Total overhead ÷ number of agents, then ÷ runs per agent. |
| `proportional_cost` | Allocated in proportion to each run's direct cost. High-cost runs bear more overhead. |

```yaml
overhead:
  monthly_platform_fees: 500
  allocation_method: per_run
```

**Total Fully Loaded Cost** = Total Direct + Allocated Overhead

## Value Attribution

This is what separates AgentPnL from observability tools. You define how each agent type creates value:

### Cost Replacement
*"This agent does the job of a human who costs $X/month."*

The value per run = monthly benchmark ÷ expected monthly runs. A customer support agent replacing a $4,200/month employee running 200 times per month creates $21 of value per successful run.

```yaml
- agent_type: "customer-support"
  method: "cost_replacement"
  benchmark: 4200
  expected_monthly_runs: 200
```

### Time Saving
*"Each run saves a human N minutes at $Y/hour."*

Value per run = hourly rate × (minutes saved ÷ 60). A code review agent saving developers 30 minutes at $150/hour creates $75 of value per review.

```yaml
- agent_type: "code-review"
  method: "time_saving"
  hourly_rate: 150
  avg_time_saved_minutes: 30
```

### Per Unit
*"Each successful completion is worth $X."*

Fixed dollar value per completion. An invoice processor that replaces $3.50 of manual processing per invoice.

```yaml
- agent_type: "invoice-processing"
  method: "per_unit"
  value_per_completion: 3.50
```

### Revenue Attribution
*"This agent contributes X% of downstream revenue."*

Value per run = attribution percentage × average deal value. A sales research agent contributing 5% to $10,000 average deals creates $500 of attributed value per run.

```yaml
- agent_type: "sales-research"
  method: "revenue_attribution"
  attribution_pct: 0.05
  avg_deal_value: 10000
```

### Cost Only
*"Just track how much this agent costs."*

No value attribution. Use this for agents whose value is hard to measure or for initial tracking before defining a method.

```yaml
- agent_type: "default"
  method: "cost_only"
```

## Error Costing

Failed runs have costs too:

- **Error cost**: wasted tokens plus the delay/disruption of a failure (default: $5)
- **Escalation cost**: when a failure triggers human intervention (default: $25)

```yaml
error_costs:
  default_error_cost: 5.00
  escalation_cost: 25.00
```

Failed runs receive zero value attribution — they produced nothing — but their costs still count against the agent's P&L.

## P&L Assembly

For each agent, per reporting period:

| Line Item | Calculation |
|---|---|
| **Gross Value** | Sum of attributed value across all successful runs |
| **Direct Costs** | Sum of inference + API + tool + compute |
| **Gross Margin** | Gross Value − Direct Costs |
| **Allocated Overhead** | Agent's share of fixed costs |
| **Error Costs** | (Failed runs × error cost) + (Escalations × escalation cost) |
| **Total Cost** | Direct + Overhead + Error |
| **Net Contribution** | Gross Value − Total Cost |
| **Contribution Margin %** | Net Contribution ÷ Gross Value × 100 |
| **ROI** | Net Contribution ÷ Total Cost × 100 |

An agent with positive net contribution is profitable. An agent with negative net contribution is burning money.

## Confidence Levels

Every attributed value carries a confidence level:

- **High**: Direct measurement (e.g., per-unit with verified completions)
- **Medium**: Rule-based estimate (e.g., cost replacement with reasonable benchmark)
- **Low**: Rough proxy (e.g., revenue attribution with estimated deal values)

The report flags confidence levels so readers know which numbers to trust and which are estimates.

## Audit Trail

Every calculation is traceable:
- Each run's cost breakdown is stored in the database
- Each outcome attribution records the method used and a note explaining the calculation
- The report includes a Methodology section documenting all assumptions
- The YAML config is the single source of truth for all financial rules
