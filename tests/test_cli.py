"""Tests for the CLI commands."""

from __future__ import annotations

from pathlib import Path

from click.testing import CliRunner

from agentpnl.cli import cli


class TestDemoCommand:
    """Test the demo command generates a report successfully."""

    def test_demo_generates_report(self, tmp_path):
        runner = CliRunner()
        output_path = str(tmp_path / "test_demo_report.html")
        result = runner.invoke(cli, ["demo", "--output", output_path])

        assert result.exit_code == 0
        assert "agents" in result.output.lower()
        assert "runs generated" in result.output.lower()
        assert "P&L assembly" in result.output
        assert Path(output_path).exists()

        # Verify the HTML report has content
        html = Path(output_path).read_text()
        assert "Acme Corp" in html
        assert len(html) > 1000  # Not an empty file

    def test_demo_default_output(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        runner = CliRunner()
        result = runner.invoke(cli, ["demo"])
        assert result.exit_code == 0
        # Clean up default output
        (tmp_path / "agentpnl_demo_report.html").unlink(missing_ok=True)

    def test_demo_shows_financials(self, tmp_path):
        runner = CliRunner()
        output_path = str(tmp_path / "test_report.html")
        result = runner.invoke(cli, ["demo", "--output", output_path])

        assert "Value:" in result.output
        assert "Cost:" in result.output
        assert "Net:" in result.output
        assert "ROI:" in result.output
        assert "Profitable:" in result.output


class TestConfigureCommand:
    """Test the configure command creates a config file."""

    def test_configure_creates_yaml(self, tmp_path):
        runner = CliRunner()
        output_path = str(tmp_path / "test_config.yaml")
        result = runner.invoke(cli, ["configure", "--output", output_path])

        assert result.exit_code == 0
        assert Path(output_path).exists()

    def test_version_flag(self):
        runner = CliRunner()
        result = runner.invoke(cli, ["--version"])
        assert result.exit_code == 0
        assert "agentpnl" in result.output.lower()
