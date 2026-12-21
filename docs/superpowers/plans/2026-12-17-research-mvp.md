# Research MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Локальный детерминированный spot-бэктест с риск-контролем, издержками и воспроизводимым JSON-отчётом.

**Architecture:** Чистое вычислительное ядро отделено от CSV/JSON и CLI. Неизменяемые domain types и Decimal связывают загрузчик, стратегию, risk sizing и последовательный bar simulator. Сеть, AI и live execution отсутствуют.

**Tech Stack:** Python >=3.12, standard library, pytest; setuptools build backend.

**Spec:** `docs/superpowers/specs/2026-12-17-research-mvp-design.md`

## Execution status (2026-12-17)

Baseline changed: native worktree starts at 056a2ad with 64 existing tests, not an empty scaffold. See spec compatibility amendment. Implementation is in `research.py`, `research_engine.py`, integration in existing `cli.py`, tests in `tests/test_research.py`. Python 3.11 compatibility preserved; no commits requested.

- Input contracts, causal simulator, risk sizing, report writer and opt-in CLI implemented.
- 90 tests pass (64 legacy plus 26 new checks); compileall passes.
- Real synthetic CLI example executed; two report files compare byte-for-byte.
- Additional flags rejected in strict mode, Decimal exceptions converted to CLI exit 2.
- Independent final review completed: malformed CSV header and rounding-induced negative cash reproduced by failing tests and fixed. Numeric limit violations reject the fill as `NUMERIC_LIMIT_EXCEEDED`; no step-by-step decrement loop. Original task checkboxes below describe the proposed breakdown; file-level changes follow the compatibility amendment rather than overwriting existing modules.

## Global Constraints

- Python >=3.12, стандартная библиотека для runtime; pytest для тестов.
- Один инструмент на запуск, spot long-only, одна позиция, без реальных ордеров и сети.
- Денежные значения Decimal; фиксированный Decimal context (precision 28, ROUND_HALF_EVEN).
- Сигнал на close исполняется не раньше следующего open; без принудительной ликвидации в конце.
- Fixtures явно синтетические; пример config не является одобренной live risk policy.
- Входные файлы и существующий output не перезаписываются.
- Коммиты и push только по отдельному запросу пользователя; существующие untracked документы сохраняются.

## Review Focus

1. Неверные числа, bool вместо int, неизвестные config keys: понятная ошибка до симуляции (Task 1).
2. Разные timezone обозначают одинаковый момент: дубли отклоняются после UTC normalization (Task 1).
3. Короткая история и отсутствие crossover: нулевые сделки, неизменный cash (Task 2).
4. Gap через stop и stop на свече входа: правильные fill price, fee и порядок событий (Task 3).
5. Output совпадает с input/config, уже существует или каталог недоступен: исходники сохраняются, нет частичного отчёта (Task 4).

## File Map

- `pyproject.toml`: packaging, pytest config, dev dependency.
- `.gitignore`: Python/venv/build artifacts; не скрывать исходные документы.
- `src/auraquant/__init__.py`: version.
- `src/auraquant/domain.py`: frozen Candle, Config, Fill, Trade, Rejection, Result records и InputError.
- `src/auraquant/data.py`: строгая CSV/JSON валидация, raw bytes hash.
- `src/auraquant/strategy.py`: causal SMA crossover.
- `src/auraquant/risk.py`: pure position sizing и причины отказа.
- `src/auraquant/backtest.py`: lifecycle позиции, fills, mark-to-market, PnL, equity/drawdown.
- `src/auraquant/report.py`: canonical JSON serialization и безопасная публикация output.
- `src/auraquant/__main__.py`: argparse CLI и обработка пользовательских ошибок.
- `tests/test_data.py`, `test_strategy.py`, `test_risk.py`, `test_backtest.py`, `test_cli.py`: unit/integration tests.
- `examples/synthetic_candles.csv`, `examples/research_config.json`: offline demo.
- `README.md`: установка, запуск, семантика и ограничения.

## Task 1: Validated input and domain contracts

**Files:** create `pyproject.toml`, `.gitignore`, `src/auraquant/{__init__,domain,data}.py`, `tests/test_data.py`.

**Interfaces:** `load_config(path: Path) -> Config`; `load_candles(path: Path, timeframe_seconds: int) -> tuple[list[Candle], str]` возвращает свечи и SHA-256; `InputError(ValueError)`. Config содержит поля спецификации, Decimal для всех нецелочисленных параметров. Candle: `timestamp: datetime`, `open/high/low/close/volume: Decimal`. Все доменные типы frozen dataclasses.

- [ ] Написать тесты: valid config/CSV; wrong header; empty data; NaN/Infinity; nonpositive price; negative volume; invalid OHLC; duplicate UTC timestamp с разными timezone; reversed order; gap; naive timestamp; missing/unknown/duplicate JSON keys; bool вместо int; fast >= slow; fraction bounds; invalid quantity_step. Ошибка CSV содержит номер строки.
- [ ] Запустить `python -m pytest tests/test_data.py -q`, убедиться в ожидаемом падении из-за отсутствующего package.
- [ ] Реализовать packaging, domain types, config loader и CSV loader. Парсить bytes ровно один раз для hash и content; не перечитывать изменившийся файл между вычислениями. Не сортировать и не исправлять данные.
- [ ] Установить editable package в локальный venv, выполнить `python -m pytest tests/test_data.py -q`; все тесты проходят.

## Task 2: Causal strategy and risk sizing

**Files:** create `src/auraquant/{strategy,risk}.py`, `tests/{test_strategy,test_risk}.py`.

**Interfaces:** `SmaCross(fast_window: int, slow_window: int).on_close(close: Decimal) -> str | None`, значения `BUY`, `EXIT`, `None`; `size_position(cash: Decimal, entry: Decimal, stop: Decimal, config: Config) -> Decimal`, zero означает отказ `BELOW_QUANTITY_STEP` на уровне simulator.

- [ ] Написать тесты: slow=3/fast=2, closes `[3,2,1,4,5]` дают первый BUY только на четвёртом close; равенство средних допускает следующее пересечение; история короче slow не даёт сигналов. Risk example: cash=1000, entry=100, stop=90, fee/slippage=0, risk=.01, max_position=.5, step=.1 дают quantity=1. Ограничение cash=.5 position fraction даёт максимум 5 единиц при увеличенном risk; комиссия снижает доступное количество; step превышает quantity даёт zero; Decimal context пользователя не меняет результат.
- [ ] Запустить `python -m pytest tests/test_strategy.py tests/test_risk.py -q`, подтвердить ожидаемые failures.
- [ ] Реализовать rolling SMA, сохранение предыдущей пары только после полного warmup, strict crossover относительно предыдущего weak inequality. Risk формула строго из spec, положительный quantity округляется вниз до step.
- [ ] Запустить оба test files и regression Task 1, получить PASS.

## Task 3: Bar simulator and auditable accounting

**Files:** create `src/auraquant/backtest.py`, `tests/test_backtest.py`; extend domain result types.

**Interfaces:** `run_backtest(candles: list[Candle], config: Config, data_sha256: str) -> Result`. Result содержит нормализованную config, provenance, fills, trades, rejections, cash/quantity и summary поля spec. Fills имеют side, timestamp, reference_price, price, quantity, fee, reason; Trade имеет entry/exit fills и net_pnl. Rejection имеет timestamp, reason. State хранится только внутри одного запуска.

- [ ] Написать тесты: BUY close t исполняется open t+1; изменение будущего close не меняет предшествующие fills; изменение high/low текущей свечи не меняет entry quantity; no trades; последний сигнал не исполняется; long position не удваивается.
- [ ] Добавить ручной accounting fixture: cash 1000, BUY qty 1 по 100, fee 1%, EXIT 110 с fee 1% дают cash 1007.90, fees 2.10, realized=7.90. Проверить отдельно через fill/accounting путь без зависимости от случайного crossover.
- [ ] Добавить тесты: gap stop по open; intrabar stop по stop; entry-bar stop; gap stop при pending EXIT; открытая в конце позиция; risk rejection zero quantity; adverse slippage обеих сторон; max drawdown от initial_cash; realized + unrealized == final_equity - initial_cash; repeated run не сохраняет state. Проверить, что sequence не может уйти в отрицательный cash/quantity.
- [ ] Запустить `python -m pytest tests/test_backtest.py -q`, подтвердить ожидаемое падение.
- [ ] Реализовать симулятор с точным порядком spec: existing gap stop, pending signal, intrabar stop, close mark, next signal. BUY игнорировать при уже открытой позиции, EXIT без позиции не исполнять. Локальный Decimal context охватывает все вычисления. Не вычислять Sharpe или другие не оговорённые метрики.
- [ ] Выполнить `python -m pytest -q`; все тесты проходят.

## Task 4: Reproducible CLI delivery

**Files:** create `src/auraquant/{report,__main__}.py`, `tests/test_cli.py`, `examples/{synthetic_candles.csv,research_config.json}`; modify `README.md`.

**Interfaces:** `serialize_report(result: Result) -> str`; `write_report(path: Path, content: str) -> None`; `main(argv: list[str] | None = None) -> int`. CLI `backtest --data PATH --config PATH --output PATH`; exit codes 0/2. Decimal сериализуется как строка, timestamps UTC, JSON sorted keys, без timestamp запуска.

- [ ] Написать subprocess tests: success; byte-identical reports из двух запусков; schema/version/hash fields; invalid input exit 2 без traceback/output; existing output неизменён; output=input/config отклонён; отсутствующий parent; write error; исходные bytes сохранены. Использовать tmp_path и sys.executable.
- [ ] Запустить `python -m pytest tests/test_cli.py -q`, подтвердить ожидаемые failures.
- [ ] Реализовать argparse, serialization и fail-safe запись: временный файл в output directory; полностью записать/закрыть; опубликовать без возможности overwrite через atomic hard link; удалить temp в finally. Ошибка link/write не оставляет новый конечный файл. Сверять resolved paths и существующий output до работы, race на публикации закрывается no-clobber link. Ограничение: требуется файловая система с hard-link support, иначе понятная ошибка.
- [ ] Добавить синтетический CSV с crossover/exit и пример config: symbol=SYNTHETIC-SPOT, timeframe_seconds=3600, initial_cash="10000", fast_window=2, slow_window=3, fee_bps="10", slippage_bps="5", risk_fraction="0.01", max_position_fraction="0.20", stop_fraction="0.05", quantity_step="0.001".
- [ ] Обновить README: статус research-only, venv/install, CLI command, конфигурация и правила CSV, execution assumptions и предупреждение о synthetic data. Команда output использует временный/новый файл; live возможностей нет.
- [ ] Выполнить `python -m pytest -q`, `python -m compileall -q src`, реальный CLI example дважды с разными новыми output, сравнить bytes и проверить accounting identity в JSON. Результаты и ограничения сообщить пользователю. После этого независимый whole-change review, исправления и повторная проверка.

## Self-review

Spec coverage: CSV/config, strategy, risk, lifecycle, accounting, reproducibility, safe CLI и документация распределены по Tasks 1–4. Interfaces используют одни названия. Review Focus покрыт тестами соответствующих задач. Нет коммитов, публикации данных или подключения к внешним сервисам. Временные оценки не выдаются без измеренной скорости команды.
