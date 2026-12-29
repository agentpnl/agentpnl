"""Command-line interface for AgentPnL."""

from __future__ import annotations

from pathlib import Path

import click

from agentpnl import __version__


@click.group()
@click.version_option(version=__version__, prog_name="agentpnl")
def cli():
    """AgentPnL — Management accounting for autonomous AI agents.

    Generate P&L reports per agent. Know which agents make money and which burn it.
    """
    pass


@cli.command()
@click.option("--config", "-c", default="agentpnl.yaml", help="Path to config file")
@click.option("--db", default="agentpnl.db", help="Path to SQLite database")
@click.option("--source", "-s", required=True, type=click.Choice(["langfuse", "helicone", "csv"]),
              help="Data source to ingest from")
@click.option("--file", "-f", "file_path", help="Path to CSV/JSON file (for csv source)")
@click.option("--langfuse-public-key", envvar="LANGFUSE_PUBLIC_KEY", help="Langfuse public key")
@click.option("--langfuse-secret-key", envvar="LANGFUSE_SECRET_KEY", help="Langfuse secret key")
@click.option("--langfuse-host", default="https://cloud.langfuse.com", help="Langfuse host URL")
@click.option("--helicone-api-key", envvar="HELICONE_API_KEY", help="Helicone API key")
def ingest(config, db, source, file_path, langfuse_public_key, langfuse_secret_key,
           langfuse_host, helicone_api_key):
    """Ingest agent run data from a source into the local database."""
    import httpx

    from agentpnl.adapters.base import AdapterError
    from agentpnl.config import load_config
    from agentpnl.models.database import Database

    load_config(config)

    with Database(db) as database:
        if source == "langfuse":
            if not langfuse_public_key or not langfuse_secret_key:
                raise click.ClickException(
                    "Langfuse requires --langfuse-public-key and --langfuse-secret-key "
                    "(or set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY env vars)"
                )
            from agentpnl.adapters.langfuse import LangfuseAdapter
            adapter = LangfuseAdapter(langfuse_public_key, langfuse_secret_key, langfuse_host)

        elif source == "helicone":
            if not helicone_api_key:
                raise click.ClickException(
                    "Helicone requires --helicone-api-key (or set HELICONE_API_KEY env var)"
                )
            from agentpnl.adapters.helicone import HeliconeAdapter
            adapter = HeliconeAdapter(helicone_api_key)

        elif source == "csv":
            if not file_path:
                raise click.ClickException("CSV source requires --file path")
            from agentpnl.adapters.csv_import import CSVAdapter
            adapter = CSVAdapter(file_path)

        else:
            raise click.ClickException(f"Unknown source: {source}")

        try:
            _ingest_from(adapter, source, database)
        except AdapterError as e:
            raise click.ClickException(str(e))
        except httpx.HTTPError as e:
            raise click.ClickException(f"Request to {source} failed: {e}")
        finally:
            if hasattr(adapter, "close"):
                adapter.close()


def _ingest_from(adapter, source, database):
    """Copy every agent and run from an adapter into the database."""
    click.echo(f"Testing connection to {source}...")
    if not adapter.test_connection():
        raise click.ClickException(f"Could not connect to {source}. Check credentials.")
    click.echo("✓ Connected")

    click.echo("Fetching agents...")
    agents = adapter.fetch_agents()
    for agent in agents:
        database.insert_agent(
            agent_id=agent.agent_id,
            agent_name=agent.agent_name,
            agent_type=agent.agent_type,
            cost_center=agent.cost_center,
            source_platform=agent.source_platform,
            first_seen=agent.first_seen,
            last_seen=agent.last_seen,
        )
    click.echo(f"✓ {len(agents)} agents")

    click.echo("Fetching runs...")
    runs = adapter.fetch_runs()
    for run in runs:
        database.insert_run(
            run_id=run.run_id,
            agent_id=run.agent_id,
            started_at=run.started_at,
            ended_at=run.ended_at,
            status=run.status,
            prompt_tokens=run.prompt_tokens,
            completion_tokens=run.completion_tokens,
            total_tokens=run.total_tokens,
            model=run.model,
            latency_ms=run.latency_ms,
            error_type=run.error_type,
            source_trace_id=run.source_trace_id,
        )
    click.echo(f"✓ {len(runs)} runs ingested")


@cli.command()
@click.option("--config", "-c", default="agentpnl.yaml", help="Path to config file")
@click.option("--db", default="agentpnl.db", help="Path to SQLite database")
@click.option("--output", "-o", default="agentpnl_report.html", help="Output report path")
def report(config, db, output):
    """Generate a P&L report from ingested data."""
    from agentpnl.config import load_config
    from agentpnl.engine.contribution import build_agent_pnl
    from agentpnl.engine.cost_calculator import (
        allocate_overhead,
        calculate_run_costs,
        persist_costs,
        reprice_zero_cost_runs,
    )
    from agentpnl.engine.outcome_engine import calculate_outcomes, persist_outcomes
    from agentpnl.models.database import Database
    from agentpnl.reports.generator import generate_html_report

    cfg = load_config(config)

    with Database(db) as database:
        # Step 1: Calculate costs
        click.echo("Calculating costs...")
        repriced = reprice_zero_cost_runs(database, cfg)
        costs = calculate_run_costs(database, cfg)
        costs = allocate_overhead(costs, cfg)
        written = persist_costs(database, costs)
        click.echo(f"✓ {written} run costs calculated")
        if repriced:
            click.echo(f"✓ {repriced} earlier runs priced that were saved at $0")

        # Step 2: Attribute outcomes
        click.echo("Attributing outcomes...")
        outcomes = calculate_outcomes(database, cfg)
        written = persist_outcomes(database, outcomes)
        click.echo(f"✓ {written} outcomes attributed")

        # Step 3: Build P&L
        click.echo("Building P&L...")
        portfolio = build_agent_pnl(database, cfg)

        # Step 4: Generate report
        click.echo(f"Generating report → {output}")
        path = generate_html_report(portfolio, output)

        click.echo(f"\n{'='*50}")
        click.echo(f"  Report: {path}")
        click.echo(f"  Agents: {len(portfolio.agents)}")
        click.echo(f"  Total Value: ${portfolio.total_value:,.2f}")
        click.echo(f"  Total Cost:  ${portfolio.total_cost:,.2f}")
        click.echo(f"  Net:         ${portfolio.net_contribution:,.2f}")
        click.echo(f"  ROI:         {portfolio.portfolio_roi:.1f}%")
        click.echo(f"{'='*50}")

        if portfolio.unpriced_models:
            click.echo("\n⚠ No price for these models, so total cost is understated:")
            for model, runs in portfolio.unpriced_models.items():
                click.echo(f"    {model} ({runs:,} runs counted at $0 inference cost)")
            click.echo(f"  Add them under model_pricing in {config} and run the report again.")


@cli.command()
@click.option("--output", "-o", default="agentpnl.yaml", help="Output config path")
def configure(output):
    """Generate a sample agentpnl.yaml configuration file."""
    sample = Path(__file__).parent / "data" / "sample_config.yaml"
    if sample.exists():
        import shutil
        shutil.copy(sample, output)
        click.echo(f"✓ Sample config written to {output}")
        click.echo("  Edit this file to set your company name, model pricing overrides,")
        click.echo("  and outcome rules for each agent type.")
    else:
        click.echo("Sample config not found. Creating minimal config...")
        Path(output).write_text(
            "company: My Company\n"
            "currency: USD\n"
            "reporting_period: monthly\n\n"
            "model_pricing: {}\n\n"
            "outcome_rules:\n"
            "  - agent_type: default\n"
            "    method: cost_only\n\n"
            "overhead:\n"
            "  monthly_platform_fees: 0\n"
            "  allocation_method: per_run\n\n"
            "error_costs:\n"
            "  default_error_cost: 5.00\n"
            "  escalation_cost: 25.00\n"
        )
        click.echo(f"✓ Minimal config written to {output}")


@cli.group()
def mcp():
    """MCP server for exposing AgentPnL data to AI assistants."""
    pass


@mcp.command("serve")
@click.option("--db", default="agentpnl.db", help="Path to SQLite database")
def mcp_serve(db):
    """Start the AgentPnL MCP server (stdio transport)."""
    try:
        from agentpnl.mcp_server import run_server
    except ImportError:
        raise click.ClickException(
            "MCP dependencies not installed. Run: pip install 'agentpnl[mcp]'"
        )
    run_server(db_path=db)



@cli.command()
@click.option("--output", "-o", default="agentpnl_demo_report.html", help="Output report path")
def demo(output):
    """Run AgentPnL with sample data — see a P&L report in 10 seconds."""
    import random
    import tempfile
    import uuid
    from datetime import datetime, timedelta

    from agentpnl.config import (
        AgentPnLConfig,
        ErrorCostConfig,
        OutcomeRule,
        OverheadConfig,
    )
    from agentpnl.engine.contribution import build_agent_pnl
    from agentpnl.engine.cost_calculator import (
        allocate_overhead,
        calculate_run_costs,
        persist_costs,
    )
    from agentpnl.engine.outcome_engine import calculate_outcomes, persist_outcomes
    from agentpnl.models.database import Database
    from agentpnl.reports.generator import generate_html_report

    click.echo("🏗️  Generating sample agent fleet...\n")

    # Sample agents representing a realistic enterprise deployment
    sample_agents = [
        ("cs-agent-04", "CS-Agent-04", "customer-support", "support"),
        ("invoice-bot-02", "Invoice-Bot-02", "invoice-processing", "finance"),
        ("code-review-07", "Code-Review-07", "code-review", "engineering"),
        ("research-agent-11", "Research-Agent-11", "research", "strategy"),
        ("data-entry-03", "Data-Entry-03", "data-entry", "operations"),
        ("onboarding-assist", "Onboarding-Assist", "customer-support", "support"),
        ("doc-summarizer", "Doc-Summarizer", "research", "legal"),
    ]

    models = [
        "gpt-4o", "claude-sonnet-4", "gpt-4o-mini", "claude-haiku-3.5",
        "gpt-4o", "claude-sonnet-4", "gpt-4o-mini",
    ]

    config = AgentPnLConfig(
        company="Acme Corp",
        currency="USD",
        reporting_period="monthly",
        outcome_rules=[
            OutcomeRule(
                agent_type="customer-support",
                method="cost_replacement",
                params={"benchmark": 4200, "expected_monthly_runs": 500},
            ),
            OutcomeRule(
                agent_type="code-review",
                method="time_saving",
                params={"hourly_rate": 150, "avg_time_saved_minutes": 30},
            ),
            OutcomeRule(
                agent_type="invoice-processing",
                method="per_unit",
                params={"value_per_completion": 3.50},
            ),
            OutcomeRule(
                agent_type="research",
                method="cost_replacement",
                params={"benchmark": 2500, "expected_monthly_runs": 100},
            ),
            OutcomeRule(
                agent_type="data-entry",
                method="per_unit",
                params={"value_per_completion": 1.25},
            ),
            OutcomeRule(
                agent_type="default",
                method="cost_only",
                params={},
            ),
        ],
        overhead=OverheadConfig(monthly_platform_fees=350, allocation_method="per_run"),
        error_costs=ErrorCostConfig(default_error_cost=5.0, escalation_cost=25.0),
    )

    # Use a temp database
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        db_path = tmp.name

    with Database(db_path) as db:
        now = datetime.now()
        random.seed(42)  # Reproducible results

        total_runs = 0
        for i, (agent_id, name, agent_type, cost_center) in enumerate(sample_agents):
            first_seen = now - timedelta(days=random.randint(30, 90))
            db.insert_agent(
                agent_id=agent_id,
                agent_name=name,
                agent_type=agent_type,
                cost_center=cost_center,
                source_platform="demo",
                first_seen=first_seen.isoformat(),
                last_seen=now.isoformat(),
            )

            # Generate realistic run counts per agent type
            run_counts = {
                "customer-support": random.randint(400, 600),
                "invoice-processing": random.randint(150, 300),
                "code-review": random.randint(50, 100),
                "research": random.randint(30, 70),
                "data-entry": random.randint(200, 400),
            }
            num_runs = run_counts.get(agent_type, random.randint(50, 150))

            for _ in range(num_runs):
                started = now - timedelta(
                    days=random.randint(0, 29),
                    hours=random.randint(0, 23),
                    minutes=random.randint(0, 59),
                )
                # 5-15% error rate depending on agent type
                error_rate = {"customer-support": 0.08, "code-review": 0.05,
                              "invoice-processing": 0.06, "research": 0.12,
                              "data-entry": 0.04}.get(agent_type, 0.10)
                is_error = random.random() < error_rate

                model = models[i % len(models)]
                prompt_tokens = random.randint(500, 8000)
                completion_tokens = random.randint(200, 4000)

                db.insert_run(
                    run_id=str(uuid.uuid4()),
                    agent_id=agent_id,
                    started_at=started.isoformat(),
                    ended_at=(started + timedelta(seconds=random.randint(2, 120))).isoformat(),
                    status="error" if is_error else "success",
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    total_tokens=prompt_tokens + completion_tokens,
                    model=model,
                    latency_ms=random.randint(500, 15000),
                    error_type="tool_call_failed" if is_error else None,
                    source_trace_id=f"demo-{uuid.uuid4().hex[:8]}",
                )
                total_runs += 1

        click.echo(f"  {len(sample_agents)} agents, {total_runs} runs generated")

        # Run the full financial pipeline
        click.echo("\n📊 Running financial analysis...")

        costs = calculate_run_costs(db, config)
        costs = allocate_overhead(costs, config)
        persist_costs(db, costs)
        click.echo(f"  ✓ Cost calculation ({len(costs)} runs)")

        outcomes = calculate_outcomes(db, config)
        persist_outcomes(db, outcomes)
        click.echo(f"  ✓ Outcome attribution ({len(outcomes)} runs)")

        portfolio = build_agent_pnl(db, config)
        click.echo(f"  ✓ P&L assembly ({len(portfolio.agents)} agents)")

        path = generate_html_report(portfolio, output)

        click.echo(f"\n{'='*55}")
        click.echo(f"  📋 Report: {path}")
        click.echo(f"  🏢 Company: {portfolio.company}")
        click.echo(f"  🤖 Agents:  {len(portfolio.agents)}")
        click.echo(f"  📈 Value:   ${portfolio.total_value:,.2f}")
        click.echo(f"  📉 Cost:    ${portfolio.total_cost:,.2f}")
        click.echo(f"  💰 Net:     ${portfolio.net_contribution:,.2f}")
        click.echo(f"  📊 ROI:     {portfolio.portfolio_roi:.1f}%")
        click.echo(f"  ✅ Profitable: {portfolio.profitable_agents}")
        click.echo(f"  ❌ Unprofitable: {portfolio.unprofitable_agents}")
        click.echo(f"{'='*55}")
        click.echo(f"\n  Open {path} in your browser to view the full report.")

    # Clean up temp db
    Path(db_path).unlink(missing_ok=True)


if __name__ == "__main__":
    cli()
