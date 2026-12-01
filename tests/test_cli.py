import json
from pathlib import Path

from auraquant.cli import main


def test_backtest_cli_prints_json_without_credentials(capsys) -> None:
    result = main(["backtest", "--csv", "tests/fixtures/btcusdt-4h.csv"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert result == 0
    assert payload["mode"] == "backtest"
    assert payload["symbol"] == "BTCUSDT"
    assert payload["interval"] == "4h"
    assert payload["metrics"]["trade_count"] == 0
    assert "api_key" not in captured.out.lower()


def test_paper_cli_labels_simulated_execution(capsys) -> None:
    result = main(["paper", "--csv", "tests/fixtures/btcusdt-4h.csv"])
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert payload["mode"] == "paper"
    assert payload["execution"] == "simulated"


def test_cli_rejects_csv_that_does_not_match_requested_interval(capsys) -> None:
    result = main(["backtest", "--csv", "tests/fixtures/btcusdt-4h.csv", "--interval", "1h"])
    captured = capsys.readouterr()

    assert result == 2
    assert captured.out == ""
    assert "requested 1h interval" in captured.err


def test_cli_reports_malformed_csv_on_stderr(capsys, tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    path.write_text("wrong,header\n", encoding="utf-8")

    result = main(["backtest", "--csv", str(path)])
    captured = capsys.readouterr()

    assert result == 2
    assert captured.out == ""
    assert "CSV header" in captured.err


def test_cli_can_write_report_to_file(tmp_path: Path, capsys) -> None:
    output = tmp_path / "report.json"
    result = main(["backtest", "--csv", "tests/fixtures/btcusdt-4h.csv", "--output", str(output)])

    assert result == 0
    assert json.loads(output.read_text(encoding="utf-8"))["mode"] == "backtest"
    assert capsys.readouterr().out == ""


def test_cli_rejects_unsafe_cost_values(capsys) -> None:
    result = main(["backtest", "--csv", "tests/fixtures/btcusdt-4h.csv", "--fee-rate", "-1"])
    captured = capsys.readouterr()

    assert result == 2
    assert "fee_rate" in captured.err
