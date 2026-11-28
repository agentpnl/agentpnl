# AgentPnL Financial Reporting Standard v0.1

**Version:** 0.1.0
**Date:** November 2026
**Status:** Draft — Community Review
**License:** CC BY 4.0 (methodology) / MIT (software)

---

## Purpose

This document defines how AgentPnL measures the financial performance of autonomous AI agents. It specifies cost allocation methods, value attribution frameworks, margin calculations, and reporting conventions.

The standard exists so that:

1. **Financial teams** can audit every number in an AgentPnL report and trace it to its methodology
2. **Engineering teams** know exactly what data to instrument for financial reporting
3. **The community** can propose improvements, challenge assumptions, and contribute better frameworks

Every assumption is stated. Every calculation is reproducible. No black boxes.

---

## 1. Scope

This standard covers agents that perform discrete units of work via LLM inference — customer support resolution, code review, document processing, research synthesis, data entry, and similar tasks. It does not cover:

- Continuous background processes without discrete runs (e.g., always-on monitoring)
- Human-in-the-loop workflows where the agent is an assistant rather than a worker (covered in a future revision)
- Training and fine-tuning costs (capex, not opex — addressed separately)

---

## 2. Definitions

| Term | Definition |
|------|-----------|
| **Agent** | A distinct AI system identity that performs a defined type of work. One agent may use multiple LLM models across runs. |
| **Run** | A single execution of an agent from invocation to completion or failure. A run may include multiple LLM calls, tool calls, and reasoning steps. |
| **Successful Run** | A run that completes without error and produces an accepted outcome. |
| **Failed Run** | A run that terminates with an error, timeout, or produces a rejected outcome. |
| **Cost Center** | An organizational grouping for cost allocation (e.g., "support," "engineering," "finance"). |
| **Reporting Period** | The time interval for financial reporting. Default: calendar month. |
| **Contribution Margin** | Net value minus fully-loaded cost, expressed as a percentage of gross value. |
| **Fully-Loaded Cost** | The sum of all direct costs, allocated overhead, and error costs for an agent. |

---

## 3. Cost Framework

### 3.1 Direct Costs

Direct costs are attributable to a specific run.

#### 3.1.1 Inference Cost

The cost of LLM API calls within a run, calculated as:

```
inference_cost = (input_tokens / 1,000,000 × input_price_per_1M)
              + (output_tokens / 1,000,000 × output_price_per_1M)
```

**Price source priority:**
1. User-defined override in `agentpnl.yaml` (highest priority)
2. AgentPnL built-in model pricing registry (updated with each release)
3. Actual cost reported by the observability platform (e.g., Helicone `costUSD`)

When multiple price sources disagree, AgentPnL uses the highest-priority source and flags the discrepancy in report methodology notes.

**Token types recognized:** input, output, cached (priced at reduced rate when known), reasoning (priced at output rate unless overridden).

#### 3.1.2 External API Cost

Cost of third-party API calls made by the agent during a run (search APIs, database queries, SaaS integrations). Currently requires manual configuration per agent type or ingestion from tool-call metadata when available.

**Default:** $0.00 per run (user must configure if applicable).

#### 3.1.3 Tool Cost

Cost of MCP server calls, function executions, or compute resources consumed by tool use within a run.

**Default:** $0.00 per run (user must configure if applicable).

#### 3.1.4 Compute Cost

Infrastructure cost attributable to the run (cloud function execution time, container runtime, GPU time). Applicable primarily to self-hosted model deployments.

**Default:** $0.00 per run (user must configure if applicable).

#### 3.1.5 Total Direct Cost

```
total_direct = inference_cost + api_cost + tool_cost + compute_cost
```

### 3.2 Allocated Overhead

Fixed costs shared across all agents, distributed according to a configured allocation method.

**Configurable fixed costs:**
- Monthly platform fees (observability tools, hosting, monitoring)
- Infrastructure costs not attributable to specific runs

**Allocation methods:**

| Method | Formula | Best For |
|--------|---------|----------|
| `per_run` | `overhead / total_runs_in_period` | Equal weighting across all activity |
| `proportional_cost` | `overhead × (agent_direct_cost / total_direct_cost)` | Cost-weighted — expensive agents absorb more |
| `per_agent` | `overhead / number_of_active_agents` | Equal per-agent share regardless of volume |

**Default:** `per_run`

### 3.3 Error Costs

Costs incurred when a run fails:

```
error_cost = failed_runs × default_error_cost
           + escalations × escalation_cost
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `default_error_cost` | $5.00 | Estimated waste per failed run (tokens consumed + delay) |
| `escalation_cost` | $25.00 | Cost when failure triggers human intervention |

Users should calibrate these defaults to their actual costs. The defaults are intentionally conservative.

### 3.4 Fully-Loaded Cost

```
fully_loaded_cost = total_direct + allocated_overhead + error_cost
```

This is the number that appears as "Total Cost" in the agent P&L.

---

## 4. Value Attribution Framework

Value attribution measures what an agent produces, not what it consumes. This is the most challenging and most important part of agent financial reporting.

### 4.1 Principles

1. **Configurable, not automatic.** Users define attribution rules. AgentPnL does not infer value from telemetry alone.
2. **Transparent assumptions.** Every attributed value includes the method used, the parameters configured, and a confidence level.
3. **Conservative by default.** When in doubt, attribute less value, not more. Understating agent value is safer than overstating it.
4. **Audit-friendly.** A CFO should be able to trace any value figure back to its rule, its parameters, and the data that produced it.

### 4.2 Attribution Methods

#### 4.2.1 Cost Replacement

**Use when:** The agent performs work previously done by humans.

**Calculation:**
```
value_per_run = monthly_human_cost / expected_monthly_runs
```

**Parameters:**
- `benchmark`: Monthly fully-loaded cost of the human labor displaced (salary + benefits + overhead)
- `expected_monthly_runs`: Expected number of agent runs per month performing this work

**Confidence level:** Medium. Assumes the agent produces equivalent quality to human work. Users should discount the benchmark if agent quality is lower (e.g., use 80% of the human cost if the agent handles only routine cases while humans handle complex ones).

**Example:** A customer support agent replaces a $4,200/month team member. Expected volume: 500 runs/month. Value per successful run: $8.40.

#### 4.2.2 Time Saving

**Use when:** The agent accelerates human work rather than replacing it.

**Calculation:**
```
value_per_run = hourly_rate × (minutes_saved / 60)
```

**Parameters:**
- `hourly_rate`: Fully-loaded hourly cost of the human whose time is saved
- `avg_time_saved_minutes`: Average time saved per agent run

**Confidence level:** Medium. Time-saved estimates should come from measurement (before/after studies), not assumptions. If estimated rather than measured, use confidence level "low."

**Example:** A code review agent saves developers 30 minutes per review. Developer hourly rate: $150. Value per run: $75.00.

#### 4.2.3 Per-Unit Value

**Use when:** Each successful completion has a known, fixed economic value.

**Calculation:**
```
value_per_run = value_per_completion
```

**Parameters:**
- `value_per_completion`: Dollar value of each successful agent completion

**Confidence level:** High (when the per-unit value is established by existing business metrics) or Medium (when estimated).

**Example:** An invoice processing agent saves $3.50 per invoice vs. manual processing. Value per successful run: $3.50.

#### 4.2.4 Revenue Attribution

**Use when:** The agent contributes to revenue-generating activities.

**Calculation:**
```
value_per_run = attribution_pct × avg_deal_value
```

**Parameters:**
- `attribution_pct`: Percentage of downstream value attributed to the agent (0.0 to 1.0)
- `avg_deal_value`: Average value of the business outcome the agent contributes to

**Confidence level:** Low. Revenue attribution is inherently uncertain. This method should be used with explicit acknowledgment that the attribution percentage is a judgment call, not a measurement.

**Example:** A sales research agent contributes to deals averaging $50,000. Attribution: 5%. Value per run: $2,500. Confidence: low.

#### 4.2.5 Cost Only (No Value Attribution)

**Use when:** No defensible value measurement exists for this agent type, or the agent is too new to measure.

**Calculation:** Value = $0.00. Only costs are tracked.

**Confidence level:** N/A — this method explicitly declines to attribute value. The agent will appear as a pure cost on the P&L, which is honest when value is unknown.

This is the **default method** for any agent type not explicitly configured.

### 4.3 Confidence Levels

Every attributed value carries a confidence level:

| Level | Meaning | When to Use |
|-------|---------|-------------|
| **High** | Value is based on measured business outcomes or established unit economics | Per-unit with known historical cost savings |
| **Medium** | Value is based on reasonable estimates with stated assumptions | Cost replacement with quality-adjusted benchmarks, time saving with measured time data |
| **Low** | Value is based on judgment, proxies, or attributed percentages | Revenue attribution, time saving with estimated (not measured) time data |

Reports should clearly flag the confidence distribution. A portfolio where 80% of attributed value is "low confidence" needs methodological improvement before it's presented to a board.

---

## 5. P&L Construction

### 5.1 Agent-Level P&L

For each agent, per reporting period:

| Line Item | Calculation |
|-----------|-------------|
| **Gross Value** | Sum of `outcome_value` for all successful runs |
| **Less: Direct Costs** | Sum of inference + API + tool + compute costs |
| **= Gross Margin** | Gross Value − Direct Costs |
| **Less: Allocated Overhead** | Agent's share of fixed costs per allocation method |
| **Less: Error Costs** | (Failed runs × error cost) + (Escalations × escalation cost) |
| **= Net Contribution** | Gross Margin − Overhead − Error Costs |
| **Contribution Margin %** | Net Contribution / Gross Value × 100 |
| **Cost per Run** | Fully-Loaded Cost / Total Runs |
| **Cost per Successful Run** | Fully-Loaded Cost / Successful Runs |
| **ROI** | Net Contribution / Fully-Loaded Cost × 100 |

### 5.2 Portfolio-Level P&L

Aggregated across all agents:

| Line Item | Calculation |
|-----------|-------------|
| **Total Agents** | Count of active agents in period |
| **Total Runs** | Sum of all runs across all agents |
| **Total Value** | Sum of all agents' gross value |
| **Total Cost** | Sum of all agents' fully-loaded cost |
| **Net Contribution** | Total Value − Total Cost |
| **Portfolio ROI** | Net Contribution / Total Cost × 100 |
| **Profitable Agents** | Count where Net Contribution > 0 |
| **Unprofitable Agents** | Count where Net Contribution ≤ 0 |

### 5.3 Reporting Conventions

1. **Currency:** All amounts in the configured currency (default: USD). No multi-currency support in v0.1.
2. **Precision:** Costs calculated to 6 decimal places internally, displayed to 2 decimal places in reports.
3. **Rounding:** Standard half-up rounding at display time.
4. **Period boundaries:** Runs are attributed to the period containing their `started_at` timestamp.
5. **Partial periods:** The first and last periods in a report may be partial. This is noted in the report header.

---

## 6. Report Sections

A complete AgentPnL report contains:

### 6.1 Executive Summary
Total agent workforce cost, total value generated, net contribution, and blended ROI. One paragraph a CFO reads in 30 seconds.

### 6.2 Agent P&L Table
Every agent ranked by net contribution. Columns: Agent Name, Type, Runs, Value, Cost, Contribution, Margin %. Profitable agents in positive formatting, unprofitable in negative.

### 6.3 Cost Breakdown
Where the money goes — by model, by agent type, by cost category (inference, API, tool, compute, overhead).

### 6.4 Value Attribution Summary
How value was calculated for each agent type. Method used, parameters configured, confidence level. This section makes the report auditable.

### 6.5 Underperformers
Agents with negative contribution margin or high error rates, with specific observations. No automated recommendations in v0.1 — the data speaks for itself.

### 6.6 Trend (when historical data exists)
Period-over-period comparison of costs, values, and margins per agent.

### 6.7 Methodology Notes
Complete documentation of:
- Configuration parameters used
- Model pricing sources and versions
- Overhead allocation method
- Value attribution rules per agent type
- Any data quality issues or gaps
- Report generation timestamp

---

## 7. Data Quality and Limitations

### 7.1 Known Limitations

1. **Token counting accuracy** depends on the upstream observability platform. AgentPnL does not independently verify token counts.
2. **Model pricing** may lag provider price changes. Users should verify pricing for high-spend models.
3. **Value attribution** is only as good as the rules configured. AgentPnL does not validate that attribution parameters reflect reality.
4. **Multi-step agent architectures** (agent calling sub-agents) may result in double-counting if each sub-agent is tracked independently. Users should configure either the orchestrator or the sub-agents, not both, for value attribution.
5. **Shared infrastructure costs** (e.g., a Kubernetes cluster running multiple agents) require external allocation before being input to AgentPnL.

### 7.2 Data Quality Flags

Reports should flag:
- Agents with no value attribution configured (cost-only method)
- Agents with zero runs in the reporting period
- Runs with missing token counts or model information
- Periods with no overhead configured (direct costs only)

---

## 8. Versioning and Changes

This standard follows semantic versioning:
- **Patch** (0.1.x): Clarifications, typo fixes, examples added
- **Minor** (0.x.0): New attribution methods, new cost categories, new report sections
- **Major** (x.0.0): Breaking changes to calculation methods or report structure

Changes are proposed via GitHub Issues and discussed publicly before adoption.

---

## 9. Relationship to Other Standards

| Standard | Relationship |
|----------|-------------|
| **FinOps Foundation Tokenomics** | AgentPnL adopts compatible cost tracking terminology. This standard extends Tokenomics into value attribution and contribution analysis. |
| **OpenTelemetry GenAI Conventions** | AgentPnL ingests OTLP data using GenAI semantic attributes as the mapping layer. |
| **GAAP / IFRS** | AgentPnL reports are management accounting (internal), not financial accounting (external). They complement but do not replace statutory financial statements. |

---

## Contributing

This standard is maintained at [github.com/agentpnl/agentpnl](https://github.com/agentpnl/agentpnl).

To propose changes:
1. Open a GitHub Issue describing the proposed change and its rationale
2. Reference the specific section(s) affected
3. Include examples where applicable

The standard is licensed under CC BY 4.0 to encourage adoption and adaptation.

---

*AgentPnL — Management accounting for the autonomous workforce.*
*Every AI agent deserves a P&L.*
