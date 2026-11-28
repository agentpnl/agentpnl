"""MCP server for AgentPnL — exposes P&L data as tools for AI assistants."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from agentpnl import __version__

DEFAULT_DB = "agentpnl.db"

mcp = MCPServer(
    name="agentpnl",
    title="AgentPnL",
    description="Management accounting for autonomous AI agents. Query P&L data, costs, and trends.",
    version=__version__,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _connect(db_path: str | None = None) -> sqlite3.Connection:
    """Open a read-only SQLite connection."""
    path = Path(db_path or DEFAULT_DB)
    if not path.exists():
        raise FileNotFoundError(
            f"Database not found: {path}. Run 'agentpnl ingest' and 'agentpnl report' first."
        )
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict]:
    return [dict(r) for r in rows]


def _date_filter(col: str, since: str | None, until: str | None) -> tuple[str, list]:
    """Build a WHERE clause fragment for date filtering."""
    clauses = []
    params: list = []
    if since:
        clauses.append(f"{col} >= ?")
        params.append(since)
    if until:
        clauses.append(f"{col} <= ?")
        params.append(until)
    return (" AND ".join(clauses), params) if clauses else ("", [])


# ---------------------------------------------------------------------------
# Tool 1: Portfolio summary
# ---------------------------------------------------------------------------

@mcp.tool(
    description=(
        "Consolidated P&L summary across all agents. "
        "Returns total runs, value, cost, net contribution, ROI, and per-agent breakdown. "
        "Optionally filter by date range (ISO format, e.g. '2026-11-01')."
    ),
)
def agentpnl_summary(
    db_path: str = DEFAULT_DB,
    since: str | None = None,
    until: str | None = None,
) -> dict:
    """Consolidated P&L across all agents for a date range."""
    conn = _connect(db_path)
    try:
        date_clause, date_params = _date_filter("r.started_at", since, until)
        where = f"WHERE {date_clause}" if date_clause else ""

        rows = conn.execute(
            f"""
            SELECT
                a.agent_id,
                a.agent_name,
                a.agent_type,
                COUNT(r.run_id) AS total_runs,
                SUM(CASE WHEN r.status = 'success' THEN 1 ELSE 0 END) AS successful_runs,
                SUM(CASE WHEN r.status = 'error' THEN 1 ELSE 0 END) AS failed_runs,
                COALESCE(SUM(c.total_direct), 0) AS direct_cost,
                COALESCE(SUM(c.allocated_overhead), 0) AS overhead,
                COALESCE(SUM(c.total_fully_loaded), 0) AS total_cost,
                COALESCE(SUM(o.outcome_value), 0) AS gross_value
            FROM agents a
            LEFT JOIN runs r ON a.agent_id = r.agent_id
            LEFT JOIN costs c ON r.run_id = c.run_id
            LEFT JOIN outcomes o ON r.run_id = o.run_id
            {where}
            GROUP BY a.agent_id
            ORDER BY COALESCE(SUM(o.outcome_value), 0) - COALESCE(SUM(c.total_fully_loaded), 0) DESC
            """,
            date_params,
        ).fetchall()

        agents = []
        totals = dict(runs=0, value=0.0, cost=0.0, profitable=0, unprofitable=0)

        for r in rows:
            value = r["gross_value"] or 0
            cost = r["total_cost"] or 0
            net = round(value - cost, 2)
            agent = {
                "agent_id": r["agent_id"],
                "agent_name": r["agent_name"],
                "agent_type": r["agent_type"],
                "total_runs": r["total_runs"] or 0,
                "successful_runs": r["successful_runs"] or 0,
                "failed_runs": r["failed_runs"] or 0,
                "gross_value": round(value, 2),
                "total_cost": round(cost, 2),
                "net_contribution": net,
                "roi_pct": round(net / cost * 100, 1) if cost else 0,
            }
            agents.append(agent)
            totals["runs"] += agent["total_runs"]
            totals["value"] += value
            totals["cost"] += cost
            if net > 0:
                totals["profitable"] += 1
            else:
                totals["unprofitable"] += 1

        net_total = round(totals["value"] - totals["cost"], 2)
        return {
            "total_runs": totals["runs"],
            "total_value": round(totals["value"], 2),
            "total_cost": round(totals["cost"], 2),
            "net_contribution": net_total,
            "portfolio_roi_pct": round(net_total / totals["cost"] * 100, 1) if totals["cost"] else 0,
            "profitable_agents": totals["profitable"],
            "unprofitable_agents": totals["unprofitable"],
            "agents": agents,
            "filters": {"since": since, "until": until},
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tool 2: Single-agent P&L
# ---------------------------------------------------------------------------

@mcp.tool(
    description=(
        "Detailed P&L for a specific agent. "
        "Provide agent_id or agent_name. Returns runs, costs by category, value, margins, and ROI."
    ),
)
def agentpnl_agent_pnl(
    agent: str,
    db_path: str = DEFAULT_DB,
    since: str | None = None,
    until: str | None = None,
) -> dict:
    """Detailed P&L for a specific agent."""
    conn = _connect(db_path)
    try:
        date_clause, date_params = _date_filter("r.started_at", since, until)
        date_where = f"AND {date_clause}" if date_clause else ""

        row = conn.execute(
            f"""
            SELECT
                a.agent_id,
                a.agent_name,
                a.agent_type,
                a.cost_center,
                a.source_platform,
                a.first_seen,
                a.last_seen,
                COUNT(r.run_id) AS total_runs,
                SUM(CASE WHEN r.status = 'success' THEN 1 ELSE 0 END) AS successful_runs,
                SUM(CASE WHEN r.status = 'error' THEN 1 ELSE 0 END) AS failed_runs,
                COALESCE(SUM(c.inference_cost), 0) AS inference_cost,
                COALESCE(SUM(c.api_cost), 0) AS api_cost,
                COALESCE(SUM(c.tool_cost), 0) AS tool_cost,
                COALESCE(SUM(c.compute_cost), 0) AS compute_cost,
                COALESCE(SUM(c.total_direct), 0) AS direct_cost,
                COALESCE(SUM(c.allocated_overhead), 0) AS overhead,
                COALESCE(SUM(c.total_fully_loaded), 0) AS total_cost,
                COALESCE(SUM(o.outcome_value), 0) AS gross_value,
                COALESCE(SUM(r.prompt_tokens), 0) AS total_prompt_tokens,
                COALESCE(SUM(r.completion_tokens), 0) AS total_completion_tokens,
                COALESCE(AVG(r.latency_ms), 0) AS avg_latency_ms
            FROM agents a
            LEFT JOIN runs r ON a.agent_id = r.agent_id
            LEFT JOIN costs c ON r.run_id = c.run_id
            LEFT JOIN outcomes o ON r.run_id = o.run_id
            WHERE (a.agent_id = ? OR a.agent_name = ?)
            {date_where}
            GROUP BY a.agent_id
            """,
            [agent, agent] + date_params,
        ).fetchone()

        if not row or not row["agent_id"]:
            return {"error": f"Agent not found: {agent}"}

        total_runs = row["total_runs"] or 0
        successful = row["successful_runs"] or 0
        value = row["gross_value"] or 0
        cost = row["total_cost"] or 0
        direct = row["direct_cost"] or 0
        net = round(value - cost, 2)

        return {
            "agent_id": row["agent_id"],
            "agent_name": row["agent_name"],
            "agent_type": row["agent_type"],
            "cost_center": row["cost_center"],
            "source_platform": row["source_platform"],
            "first_seen": row["first_seen"],
            "last_seen": row["last_seen"],
            "runs": {
                "total": total_runs,
                "successful": successful,
                "failed": row["failed_runs"] or 0,
                "error_rate_pct": round((row["failed_runs"] or 0) / total_runs * 100, 1) if total_runs else 0,
            },
            "tokens": {
                "prompt": row["total_prompt_tokens"],
                "completion": row["total_completion_tokens"],
                "total": row["total_prompt_tokens"] + row["total_completion_tokens"],
            },
            "avg_latency_ms": round(row["avg_latency_ms"]),
            "costs": {
                "inference": round(row["inference_cost"], 4),
                "api": round(row["api_cost"], 4),
                "tool": round(row["tool_cost"], 4),
                "compute": round(row["compute_cost"], 4),
                "direct_total": round(direct, 2),
                "overhead": round(row["overhead"], 2),
                "fully_loaded": round(cost, 2),
            },
            "value": {
                "gross_value": round(value, 2),
                "net_contribution": net,
                "gross_margin": round(value - direct, 2),
                "margin_pct": round(net / value * 100, 1) if value else 0,
                "roi_pct": round(net / cost * 100, 1) if cost else 0,
            },
            "unit_economics": {
                "cost_per_run": round(cost / total_runs, 4) if total_runs else 0,
                "cost_per_success": round(cost / successful, 4) if successful else 0,
                "value_per_run": round(value / total_runs, 4) if total_runs else 0,
            },
            "filters": {"since": since, "until": until},
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tool 3: Rank agents
# ---------------------------------------------------------------------------

@mcp.tool(
    description=(
        "Rank agents by a financial metric. "
        "metric: 'contribution' (default), 'roi', 'cost', 'value', 'runs', 'error_rate'. "
        "order: 'desc' (default) or 'asc'. limit: number of agents to return."
    ),
)
def agentpnl_top_agents(
    metric: str = "contribution",
    order: str = "desc",
    limit: int = 10,
    db_path: str = DEFAULT_DB,
    since: str | None = None,
    until: str | None = None,
) -> dict:
    """Rank agents by contribution margin, ROI, cost, or other metrics."""
    conn = _connect(db_path)
    try:
        date_clause, date_params = _date_filter("r.started_at", since, until)
        where = f"WHERE {date_clause}" if date_clause else ""

        sort_map = {
            "contribution": "net_contribution",
            "roi": "roi_pct",
            "cost": "total_cost",
            "value": "gross_value",
            "runs": "total_runs",
            "error_rate": "error_rate_pct",
        }
        sort_col = sort_map.get(metric, "net_contribution")
        direction = "ASC" if order.lower() == "asc" else "DESC"

        rows = conn.execute(
            f"""
            SELECT
                a.agent_id,
                a.agent_name,
                a.agent_type,
                COUNT(r.run_id) AS total_runs,
                SUM(CASE WHEN r.status = 'error' THEN 1 ELSE 0 END) AS failed_runs,
                ROUND(CAST(SUM(CASE WHEN r.status = 'error' THEN 1 ELSE 0 END) AS REAL)
                      / NULLIF(COUNT(r.run_id), 0) * 100, 1) AS error_rate_pct,
                COALESCE(SUM(c.total_fully_loaded), 0) AS total_cost,
                COALESCE(SUM(o.outcome_value), 0) AS gross_value,
                ROUND(COALESCE(SUM(o.outcome_value), 0) - COALESCE(SUM(c.total_fully_loaded), 0), 2)
                    AS net_contribution,
                CASE WHEN COALESCE(SUM(c.total_fully_loaded), 0) > 0
                    THEN ROUND((COALESCE(SUM(o.outcome_value), 0) - COALESCE(SUM(c.total_fully_loaded), 0))
                         / COALESCE(SUM(c.total_fully_loaded), 0) * 100, 1)
                    ELSE 0 END AS roi_pct
            FROM agents a
            LEFT JOIN runs r ON a.agent_id = r.agent_id
            LEFT JOIN costs c ON r.run_id = c.run_id
            LEFT JOIN outcomes o ON r.run_id = o.run_id
            {where}
            GROUP BY a.agent_id
            HAVING COUNT(r.run_id) > 0
            ORDER BY {sort_col} {direction}
            LIMIT ?
            """,
            date_params + [limit],
        ).fetchall()

        return {
            "metric": metric,
            "order": order,
            "agents": [
                {
                    "rank": i + 1,
                    "agent_id": r["agent_id"],
                    "agent_name": r["agent_name"],
                    "agent_type": r["agent_type"],
                    "total_runs": r["total_runs"],
                    "gross_value": round(r["gross_value"], 2),
                    "total_cost": round(r["total_cost"], 2),
                    "net_contribution": round(r["net_contribution"], 2),
                    "roi_pct": r["roi_pct"] or 0,
                    "error_rate_pct": r["error_rate_pct"] or 0,
                }
                for i, r in enumerate(rows)
            ],
            "filters": {"since": since, "until": until, "limit": limit},
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tool 4: Cost breakdown
# ---------------------------------------------------------------------------

@mcp.tool(
    description=(
        "Break down costs by a dimension. "
        "group_by: 'category' (inference/api/tool/compute/overhead), 'model', or 'agent'. "
        "Optionally filter by date range."
    ),
)
def agentpnl_cost_breakdown(
    group_by: str = "category",
    db_path: str = DEFAULT_DB,
    since: str | None = None,
    until: str | None = None,
) -> dict:
    """Break down costs by category, model, or agent."""
    conn = _connect(db_path)
    try:
        date_clause, date_params = _date_filter("r.started_at", since, until)
        date_where = f"AND {date_clause}" if date_clause else ""

        if group_by == "category":
            row = conn.execute(
                f"""
                SELECT
                    COALESCE(SUM(c.inference_cost), 0) AS inference,
                    COALESCE(SUM(c.api_cost), 0) AS api,
                    COALESCE(SUM(c.tool_cost), 0) AS tool,
                    COALESCE(SUM(c.compute_cost), 0) AS compute,
                    COALESCE(SUM(c.allocated_overhead), 0) AS overhead,
                    COALESCE(SUM(c.total_fully_loaded), 0) AS total
                FROM costs c
                JOIN runs r ON c.run_id = r.run_id
                WHERE 1=1 {date_where}
                """,
                date_params,
            ).fetchone()

            total = row["total"] or 1
            categories = []
            for cat in ["inference", "api", "tool", "compute", "overhead"]:
                val = round(row[cat] or 0, 2)
                categories.append({
                    "category": cat,
                    "amount": val,
                    "pct_of_total": round(val / total * 100, 1) if total else 0,
                })
            return {
                "group_by": "category",
                "total_cost": round(row["total"] or 0, 2),
                "breakdown": categories,
                "filters": {"since": since, "until": until},
            }

        elif group_by == "model":
            rows = conn.execute(
                f"""
                SELECT
                    r.model,
                    COUNT(r.run_id) AS runs,
                    COALESCE(SUM(r.prompt_tokens), 0) AS prompt_tokens,
                    COALESCE(SUM(r.completion_tokens), 0) AS completion_tokens,
                    COALESCE(SUM(c.inference_cost), 0) AS inference_cost,
                    COALESCE(SUM(c.total_fully_loaded), 0) AS total_cost
                FROM runs r
                LEFT JOIN costs c ON r.run_id = c.run_id
                WHERE r.model IS NOT NULL {date_where}
                GROUP BY r.model
                ORDER BY COALESCE(SUM(c.total_fully_loaded), 0) DESC
                """,
                date_params,
            ).fetchall()

            return {
                "group_by": "model",
                "total_cost": round(sum(r["total_cost"] or 0 for r in rows), 2),
                "breakdown": [
                    {
                        "model": r["model"],
                        "runs": r["runs"],
                        "prompt_tokens": r["prompt_tokens"],
                        "completion_tokens": r["completion_tokens"],
                        "inference_cost": round(r["inference_cost"] or 0, 4),
                        "total_cost": round(r["total_cost"] or 0, 2),
                    }
                    for r in rows
                ],
                "filters": {"since": since, "until": until},
            }

        elif group_by == "agent":
            rows = conn.execute(
                f"""
                SELECT
                    a.agent_id,
                    a.agent_name,
                    a.agent_type,
                    COUNT(r.run_id) AS runs,
                    COALESCE(SUM(c.inference_cost), 0) AS inference_cost,
                    COALESCE(SUM(c.api_cost), 0) AS api_cost,
                    COALESCE(SUM(c.tool_cost), 0) AS tool_cost,
                    COALESCE(SUM(c.compute_cost), 0) AS compute_cost,
                    COALESCE(SUM(c.allocated_overhead), 0) AS overhead,
                    COALESCE(SUM(c.total_fully_loaded), 0) AS total_cost
                FROM agents a
                JOIN runs r ON a.agent_id = r.agent_id
                LEFT JOIN costs c ON r.run_id = c.run_id
                WHERE 1=1 {date_where}
                GROUP BY a.agent_id
                ORDER BY COALESCE(SUM(c.total_fully_loaded), 0) DESC
                """,
                date_params,
            ).fetchall()

            return {
                "group_by": "agent",
                "total_cost": round(sum(r["total_cost"] or 0 for r in rows), 2),
                "breakdown": [
                    {
                        "agent_id": r["agent_id"],
                        "agent_name": r["agent_name"],
                        "agent_type": r["agent_type"],
                        "runs": r["runs"],
                        "inference_cost": round(r["inference_cost"] or 0, 4),
                        "api_cost": round(r["api_cost"] or 0, 4),
                        "tool_cost": round(r["tool_cost"] or 0, 4),
                        "compute_cost": round(r["compute_cost"] or 0, 4),
                        "overhead": round(r["overhead"] or 0, 2),
                        "total_cost": round(r["total_cost"] or 0, 2),
                    }
                    for r in rows
                ],
                "filters": {"since": since, "until": until},
            }
        else:
            return {"error": f"Invalid group_by: {group_by}. Use 'category', 'model', or 'agent'."}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Tool 5: Time-series trends
# ---------------------------------------------------------------------------

@mcp.tool(
    description=(
        "Time-series of costs, value, and margin over time. "
        "interval: 'day' (default), 'week', or 'month'. "
        "metric: 'all' (default), 'cost', 'value', or 'margin'. "
        "Optionally filter by agent_id and date range."
    ),
)
def agentpnl_trend(
    interval: str = "day",
    metric: str = "all",
    agent_id: str | None = None,
    db_path: str = DEFAULT_DB,
    since: str | None = None,
    until: str | None = None,
) -> dict:
    """Time-series of costs, value, and margin by day, week, or month."""
    conn = _connect(db_path)
    try:
        date_clause, date_params = _date_filter("r.started_at", since, until)

        # Build WHERE conditions
        conditions = []
        params: list = []
        if agent_id:
            conditions.append("r.agent_id = ?")
            params.append(agent_id)
        if date_clause:
            conditions.append(date_clause)
            params.extend(date_params)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        # Date truncation per interval
        trunc_map = {
            "day": "DATE(r.started_at)",
            "week": "DATE(r.started_at, 'weekday 0', '-6 days')",
            "month": "STRFTIME('%Y-%m', r.started_at)",
        }
        trunc_expr = trunc_map.get(interval, trunc_map["day"])

        rows = conn.execute(
            f"""
            SELECT
                {trunc_expr} AS period,
                COUNT(r.run_id) AS runs,
                SUM(CASE WHEN r.status = 'success' THEN 1 ELSE 0 END) AS successful_runs,
                SUM(CASE WHEN r.status = 'error' THEN 1 ELSE 0 END) AS failed_runs,
                COALESCE(SUM(c.total_fully_loaded), 0) AS total_cost,
                COALESCE(SUM(c.total_direct), 0) AS direct_cost,
                COALESCE(SUM(o.outcome_value), 0) AS gross_value
            FROM runs r
            LEFT JOIN costs c ON r.run_id = c.run_id
            LEFT JOIN outcomes o ON r.run_id = o.run_id
            {where}
            GROUP BY period
            ORDER BY period ASC
            """,
            params,
        ).fetchall()

        series = []
        for r in rows:
            cost = r["total_cost"] or 0
            value = r["gross_value"] or 0
            point = {"period": r["period"], "runs": r["runs"]}

            if metric in ("all", "cost"):
                point["total_cost"] = round(cost, 2)
                point["direct_cost"] = round(r["direct_cost"] or 0, 2)
            if metric in ("all", "value"):
                point["gross_value"] = round(value, 2)
            if metric in ("all", "margin"):
                point["net_contribution"] = round(value - cost, 2)
                point["margin_pct"] = round((value - cost) / value * 100, 1) if value else 0

            if metric == "all":
                point["successful_runs"] = r["successful_runs"] or 0
                point["failed_runs"] = r["failed_runs"] or 0

            series.append(point)

        return {
            "interval": interval,
            "metric": metric,
            "data_points": len(series),
            "series": series,
            "filters": {"agent_id": agent_id, "since": since, "until": until},
        }
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def run_server(db_path: str | None = None) -> None:
    """Start the MCP server on stdio."""
    global DEFAULT_DB
    if db_path:
        DEFAULT_DB = db_path
    mcp.run(transport="stdio")
