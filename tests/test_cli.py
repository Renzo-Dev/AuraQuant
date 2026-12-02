import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from auraquant.cli import main
from auraquant.data import load_csv
from auraquant.domain import Candle


def test_backtest_cli_prints_json_without_credentials(capsys) -> None:
    result = main(["backtest", "--csv", "tests/fixtures/btcusdt-4h.csv"])
    captured = capsys.readouterr()
    payload = json.loads(captured.out)

    assert result == 0
    assert payload["mode"] == "backtest"
    assert payload["symbol"] == "BTCUSDT"
    assert payload["interval"] == "4h"
    assert payload["metrics"]["trade_count"] == 0
    assert payload["benchmark"]["name"] == "buy_and_hold"
    assert "final_equity" in payload["benchmark"]["metrics"]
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


def test_backtest_cli_uses_requested_public_date_range(monkeypatch, capsys) -> None:
    calls = {}

    def fake_load_range(symbol, interval, start_time, end_time):
        calls.update(symbol=symbol, interval=interval, start_time=start_time, end_time=end_time)
        return load_csv(Path("tests/fixtures/btcusdt-4h.csv"))

    monkeypatch.setattr("auraquant.cli.load_binance_klines_range", fake_load_range)
    result = main(
        [
            "backtest",
            "--start-time",
            "2026-01-01T00:00:00Z",
            "--end-time",
            "2026-01-02T00:00:00Z",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert calls["symbol"] == "BTCUSDT"
    assert calls["interval"] == "4h"
    assert calls["start_time"].isoformat() == "2026-01-01T00:00:00+00:00"
    assert calls["end_time"].isoformat() == "2026-01-02T00:00:00+00:00"
    assert payload["source"] == "binance:public-klines-range"


def test_walk_forward_cli_emits_oos_folds_and_fixed_configuration(monkeypatch, capsys) -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    closes = ["10", "10", "10", "9", "12", "13", "14"]
    candles = [
        Candle(
            open_time=start + timedelta(hours=4 * index),
            open=Decimal(close),
            high=Decimal(close) + Decimal("1"),
            low=Decimal(close) - Decimal("1"),
            close=Decimal(close),
            volume=Decimal("10"),
        )
        for index, close in enumerate(closes)
    ]
    monkeypatch.setattr("auraquant.cli.load_csv", lambda path: candles)

    result = main(
        [
            "walk-forward",
            "--csv",
            "candles.csv",
            "--fast-window",
            "2",
            "--slow-window",
            "3",
            "--folds",
            "2",
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert payload["mode"] == "walk_forward"
    assert payload["config"]["fast_window"] == 2
    assert payload["config"]["slow_window"] == 3
    assert len(payload["folds"]) == 2
    assert payload["folds"][1]["trades"][0]["fill_time"] == candles[5].open_time.isoformat().replace("+00:00", "Z")


def test_backtest_cli_requires_both_range_bounds(capsys) -> None:
    result = main(["backtest", "--start-time", "2026-01-01T00:00:00Z"])
    captured = capsys.readouterr()

    assert result == 2
    assert "both --start-time and --end-time" in captured.err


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


def test_backtest_cli_can_save_replayable_candles(tmp_path: Path, capsys) -> None:
    candles_output = tmp_path / "candles.csv"

    result = main(
        [
            "backtest",
            "--csv",
            "tests/fixtures/btcusdt-4h.csv",
            "--candles-output",
            str(candles_output),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert payload["source"] == "csv:tests/fixtures/btcusdt-4h.csv"
    assert load_csv(candles_output) == load_csv(Path("tests/fixtures/btcusdt-4h.csv"))


def test_walk_forward_cli_saves_exact_candles_after_valid_run(tmp_path: Path, monkeypatch, capsys) -> None:
    candles_output = tmp_path / "candles.csv"
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    source_candles = [
        Candle(
            open_time=start + timedelta(hours=4 * index),
            open=Decimal(str(100 + index)),
            high=Decimal(str(101 + index)),
            low=Decimal(str(99 + index)),
            close=Decimal(str(100 + index)),
            volume=Decimal("10"),
        )
        for index in range(6)
    ]
    monkeypatch.setattr("auraquant.cli.load_csv", lambda path: source_candles)

    result = main(
        [
            "walk-forward",
            "--csv",
            "candles.csv",
            "--fast-window",
            "1",
            "--slow-window",
            "2",
            "--folds",
            "2",
            "--candles-output",
            str(candles_output),
        ]
    )
    payload = json.loads(capsys.readouterr().out)

    assert result == 0
    assert payload["mode"] == "walk_forward"
    assert load_csv(candles_output) == source_candles


def test_cli_rejects_colliding_json_and_candle_output_paths(tmp_path: Path, capsys) -> None:
    output = tmp_path / "result"

    result = main(
        [
            "backtest",
            "--csv",
            "tests/fixtures/btcusdt-4h.csv",
            "--output",
            str(output),
            "--candles-output",
            str(output),
        ]
    )
    captured = capsys.readouterr()

    assert result == 2
    assert captured.out == ""
    assert "must be different" in captured.err
    assert not output.exists()


def test_cli_rejects_unsafe_cost_values(capsys) -> None:
    result = main(["backtest", "--csv", "tests/fixtures/btcusdt-4h.csv", "--fee-rate", "-1"])
    captured = capsys.readouterr()

    assert result == 2
    assert "fee_rate" in captured.err
