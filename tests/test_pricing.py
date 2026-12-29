"""Tests for model price lookup and for reporting models that have no price."""

import pytest
from click.testing import CliRunner

from agentpnl.cli import cli
from agentpnl.config import load_default_pricing
from agentpnl.models.database import Database
from agentpnl.models.pricing import DEFAULT_MODEL_PRICING, get_model_cost, list_known_models

MILLION = 1_000_000


@pytest.mark.parametrize(("model", "expected"), [
    ("gpt-4o-2024-08-06", 12.50),
    ("gpt-4o-mini-2024-07-18", 0.75),
    ("claude-haiku-4-5-20251001", 6.00),
    ("claude-opus-4-5@20251101", 30.00),
    ("claude-opus-4-20250514", 90.00),
    ("claude-opus-5-6", 24.00),
    ("mistral-large-latest", 8.00),
])
def test_price_for_id_and_snapshots(model, expected):
    assert get_model_cost(model, MILLION, MILLION) == pytest.approx(expected)


@pytest.mark.parametrize("model", ["claude-opus-4-99", "o1-pro", "gpt-4o-audio-preview", ""])
def test_other_versions_and_variants_are_not_guessed(model):
    assert get_model_cost(model, MILLION, MILLION) is None


@pytest.mark.parametrize(("run_date", "expected"), [
    ("2026-12-31T23:59:59Z", 4.50),
    ("2027-01-01T00:00:00Z", 9.00),
    (None, 9.00),
])
def test_price_follows_the_run_date(run_date, expected):
    cost = get_model_cost("gemini-3.8-flash", MILLION, MILLION, run_date)
    assert cost == pytest.approx(expected)


def test_registry_loads_from_the_yaml_file():
    assert set(load_default_pricing()) == set(DEFAULT_MODEL_PRICING) == set(list_known_models())


class TestUnpricedModels:
    @pytest.fixture
    def report(self, tmp_path):
        with Database(tmp_path / "test.db") as db:
            db.insert_agent("a", "bot", "csv", first_seen="2026-12-01", last_seen="2026-12-01")
            for run_id, model in [("1", "gpt-4o"), ("2", "new-model"), ("3", "new-model")]:
                db.insert_run(
                    run_id=run_id, agent_id="a", started_at="2026-12-01T10:00:00", model=model,
                    prompt_tokens=MILLION, completion_tokens=0, total_tokens=MILLION,
                )

        def run(pricing=""):
            config = tmp_path / "agentpnl.yaml"
            config.write_text(
                f"company: Test Corp\noverhead:\n  monthly_platform_fees: 30\n{pricing}"
            )
            output = tmp_path / "report.html"
            result = CliRunner().invoke(cli, [
                "report", "-c", str(config), "--db", str(tmp_path / "test.db"), "-o", str(output),
            ])
            assert result.exit_code == 0, result.output
            return result.output, output.read_text()

        return run

    def test_warns_in_terminal_and_html(self, report):
        output, html = report()
        assert "new-model (2 runs counted at $0 inference cost)" in output
        assert "gpt-4o" not in output
        assert "Total cost is understated" in html
        assert "new-model (2 runs)" in html
        assert "Total Cost:  $32.50" in output

    def test_adding_a_price_corrects_earlier_runs(self, report):
        report()
        output, html = report("model_pricing:\n  new-model:\n    input_per_1m: 5\n")
        assert "No price" not in output
        assert "Total cost is understated" not in html
        assert "2 earlier runs priced" in output
        assert "Total Cost:  $42.50" in output  # 2.50 + 2 x 5.00 + 30 overhead, not re-allocated

    def test_a_price_of_zero_is_not_unpriced(self, report):
        output, _ = report(
            "model_pricing:\n  new-model:\n    input_per_1m: 0\n    output_per_1m: 0\n"
        )
        assert "No price" not in output
