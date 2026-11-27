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
@click.option("--source", "-s", required=True, type=click.Choice(["langfuse", "csv"]),
              help="Data source to ingest from")
@click.option("--file", "-f", "file_path", help="Path to CSV/JSON file (for csv source)")
@click.option("--langfuse-public-key", envvar="LANGFUSE_PUBLIC_KEY", help="Langfuse public key")
@click.option("--langfuse-secret-key", envvar="LANGFUSE_SECRET_KEY", help="Langfuse secret key")
@click.option("--langfuse-host", default="https://cloud.langfuse.com", help="Langfuse host URL")
def ingest(config, db, source, file_path, langfuse_public_key, langfuse_secret_key, langfuse_host):
    """Ingest agent run data from a source into the local database."""
    from agentpnl.config import load_config
    from agentpnl.models.database import Database

    cfg = load_config(config)

    with Database(db) as database:
        if source == "langfuse":
            if not langfuse_public_key or not langfuse_secret_key:
                raise click.ClickException(
                    "Langfuse requires --langfuse-public-key and --langfuse-secret-key "
                    "(or set LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY env vars)"
                )
            from agentpnl.adapters.langfuse import LangfuseAdapter
            adapter = LangfuseAdapter(langfuse_public_key, langfuse_secret_key, langfuse_host)

        elif source == "csv":
            if not file_path:
                raise click.ClickException("CSV source requires --file path")
            from agentpnl.adapters.csv_import import CSVAdapter
            adapter = CSVAdapter(file_path)

        else:
            raise click.ClickException(f"Unknown source: {source}")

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

        if hasattr(adapter, "close"):
            adapter.close()


@cli.command()
@click.option("--config", "-c", default="agentpnl.yaml", help="Path to config file")
@click.option("--db", default="agentpnl.db", help="Path to SQLite database")
@click.option("--output", "-o", default="agentpnl_report.html", help="Output report path")
def report(config, db, output):
    """Generate a P&L report from ingested data."""
    from agentpnl.config import load_config
    from agentpnl.engine.contribution import build_agent_pnl
    from agentpnl.engine.cost_calculator import allocate_overhead, calculate_run_costs, persist_costs
    from agentpnl.engine.outcome_engine import calculate_outcomes, persist_outcomes
    from agentpnl.models.database import Database
    from agentpnl.reports.generator import generate_html_report

    cfg = load_config(config)

    with Database(db) as database:
        # Step 1: Calculate costs
        click.echo("Calculating costs...")
        costs = calculate_run_costs(database, cfg)
        costs = allocate_overhead(costs, cfg)
        written = persist_costs(database, costs)
        click.echo(f"✓ {written} run costs calculated")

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


if __name__ == "__main__":
    cli()


@cli.command()
def demo():
    """Run a demo with sample data — see AgentPnL in action with zero setup."""
    import shutil
    import tempfile

    from agentpnl.config import load_config
    from agentpnl.engine.contribution import build_agent_pnl
    from agentpnl.engine.cost_calculator import allocate_overhead, calculate_run_costs, persist_costs
    from agentpnl.engine.outcome_engine import calculate_outcomes, persist_outcomes
    from agentpnl.models.database import Database
    from agentpnl.reports.generator import generate_html_report

    data_dir = Path(__file__).parent.parent / "examples"
    csv_path = data_dir / "demo_data.csv"
    config_path = data_dir / "demo_config.yaml"

    if not csv_path.exists():
        raise click.ClickException(
            f"Demo data not found at {csv_path}. "
            "Make sure you're running from the agentpnl repo root."
        )

    cfg = load_config(str(config_path))

    # Use a temp database so we don't pollute the working directory
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    try:
        with Database(db_path) as database:
            # Ingest
            from agentpnl.adapters.csv_import import CSVAdapter

            click.echo("🤖 AgentPnL Demo — Acme SaaS Corp")
            click.echo("=" * 50)
            click.echo()

            adapter = CSVAdapter(str(csv_path))
            agents = adapter.fetch_agents()
            for agent in agents:
                database.insert_agent(
                    agent_id=agent.agent_id,
                    agent_name=agent.agent_name,
                    agent_type=agent.agent_type,
                    source_platform=agent.source_platform,
                    first_seen=agent.first_seen,
                    last_seen=agent.last_seen,
                )
            click.echo(f"  Agents loaded: {len(agents)}")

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
            click.echo(f"  Runs ingested: {len(runs)}")

            # Calculate
            costs = calculate_run_costs(database, cfg)
            costs = allocate_overhead(costs, cfg)
            persist_costs(database, costs)

            outcomes = calculate_outcomes(database, cfg)
            persist_outcomes(database, outcomes)

            portfolio = build_agent_pnl(database, cfg)

            # Report
            output = "agentpnl_demo_report.html"
            generate_html_report(portfolio, output)

            click.echo()
            click.echo("  Agent P&L Summary")
            click.echo("  " + "-" * 46)
            for agent in sorted(portfolio.agents, key=lambda a: a.net_contribution, reverse=True):
                status = "✅" if agent.is_profitable else "❌"
                click.echo(
                    f"  {status} {agent.agent_name:<25} "
                    f"Net: ${agent.net_contribution:>8,.2f}  "
                    f"ROI: {agent.roi:>6.1f}%"
                )

            click.echo()
            click.echo(f"  {'=' * 46}")
            click.echo(f"  Portfolio: {len(portfolio.agents)} agents, {portfolio.total_runs} runs")
            click.echo(f"  Total Value:  ${portfolio.total_value:>10,.2f}")
            click.echo(f"  Total Cost:   ${portfolio.total_cost:>10,.2f}")
            click.echo(f"  Net:          ${portfolio.net_contribution:>10,.2f}")
            click.echo(f"  ROI:          {portfolio.portfolio_roi:>10.1f}%")
            click.echo()
            click.echo(f"  📊 Report: {output}")
            click.echo(f"     Open it in your browser to see the full P&L.")

    finally:
        Path(db_path).unlink(missing_ok=True)
