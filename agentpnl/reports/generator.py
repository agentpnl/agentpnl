"""Report assembly — renders PortfolioPnL into HTML."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from agentpnl.engine.contribution import PortfolioPnL

TEMPLATE_DIR = Path(__file__).parent / "templates"


def generate_html_report(
    portfolio: PortfolioPnL,
    output_path: str | Path = "agentpnl_report.html",
    template_name: str = "report.html",
) -> Path:
    """Render a full HTML P&L report from portfolio data."""
    output_path = Path(output_path)

    env = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=True,
    )
    env.filters["currency"] = lambda v, sym="$": f"{sym}{v:,.2f}"
    env.filters["pct"] = lambda v: f"{v:,.1f}%"
    env.filters["number"] = lambda v: f"{v:,}"

    template = env.get_template(template_name)

    # Sort agents for different views
    by_contribution = sorted(portfolio.agents, key=lambda a: a.net_contribution, reverse=True)
    underperformers = [a for a in portfolio.agents if not a.is_profitable]
    top_spenders = sorted(portfolio.agents, key=lambda a: a.total_cost, reverse=True)[:5]

    html = template.render(
        portfolio=portfolio,
        agents=portfolio.agents,
        by_contribution=by_contribution,
        underperformers=underperformers,
        top_spenders=top_spenders,
        generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        report_period=portfolio.reporting_period,
    )

    output_path.write_text(html)
    return output_path
