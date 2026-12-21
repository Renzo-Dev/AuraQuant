import json
from decimal import Decimal as D

import pytest

from auraquant.research import load_config, load_candles, run_backtest, write_report


def config(tmp_path, **changes):
    values = dict(symbol='SYNTHETIC-SPOT', timeframe_seconds=3600, initial_cash='1000', fast_window=2, slow_window=3, fee_bps='0', slippage_bps='0', risk_fraction='0.01', max_position_fraction='0.5', stop_fraction='0.1', quantity_step='0.1')
    values.update(changes)
    path = tmp_path / 'config.json'
    path.write_text(json.dumps(values))
    return load_config(path)


def candles(tmp_path, rows=None):
    rows = rows or [(3,3,3,3),(2,2,2,2),(1,1,1,1),(4,4,4,4),(5,5,5,5),(6,6,6,6)]
    path = tmp_path / 'data.csv'
    path.write_text('timestamp,open,high,low,close,volume\n' + ''.join(f'2026-01-01T{i:02}:00:00Z,{o},{h},{l},{c},1\n' for i,(o,h,l,c) in enumerate(rows)))
    return load_candles(path,3600)


@pytest.mark.parametrize('change', [dict(fast_window=True),dict(risk_fraction='NaN'),dict(fee_bps='10000'),dict(extra='x'),dict(quantity_step='0'),dict(stop_fraction=0.1)])
def test_invalid_config(tmp_path, change):
    with pytest.raises(ValueError):
        config(tmp_path, **change)


def test_next_open_and_accounting(tmp_path):
    cfg = config(tmp_path)
    bars, digest = candles(tmp_path)
    result = run_backtest(bars,cfg,digest)
    assert len(result['fills']) == 1
    assert result['fills'][0]['timestamp'].endswith('04:00:00+00:00')
    assert D(result['fills'][0]['price']) == 5
    assert D(result['quantity']) == 20
    assert D(result['final_equity']) == 1020
    assert D(result['realized_pnl']) + D(result['unrealized_pnl']) == D(result['final_equity']) - 1000
    assert run_backtest(bars,cfg,digest) == result


@pytest.mark.parametrize('last,reason,price', [((5,5,4,5),'STOP',D('4.5')),((4,5,4,5),'GAP_STOP',D('4'))])
def test_stop(tmp_path,last,reason,price):
    cfg=config(tmp_path)
    bars,digest=candles(tmp_path,[(3,3,3,3),(2,2,2,2),(1,1,1,1),(4,4,4,4),(5,5,5,5),last])
    result=run_backtest(bars,cfg,digest)
    assert result['fills'][-1]['reason']==reason
    assert D(result['fills'][-1]['price'])==price
    assert D(result['quantity'])==0


def test_reject_invalid_csv(tmp_path):
    path=tmp_path/'bad.csv'
    path.write_text('timestamp,open,high,low,close,volume\n2026-01-01,1,1,1,1,0\n')
    with pytest.raises(ValueError,match='line 2'):
        load_candles(path,3600)


def test_no_clobber(tmp_path):
    path=tmp_path/'report.json'
    write_report(path,{'test':'ok'})
    before=path.read_bytes()
    with pytest.raises(FileExistsError):
        write_report(path,{'test':'changed'})
    assert path.read_bytes()==before


def test_cli_reproducible(tmp_path):
    from auraquant.cli import main
    config(tmp_path)
    candles(tmp_path)
    args=['backtest','--data',str(tmp_path/'data.csv'),'--config',str(tmp_path/'config.json')]
    a,b=tmp_path/'a.json',tmp_path/'b.json'
    assert main(args+['--output',str(a)])==0
    assert main(args+['--output',str(b)])==0
    assert a.read_bytes()==b.read_bytes()
    assert main(args+['--output',str(a)])==2
    assert main(args+['--output',str(tmp_path/'data.csv')])==2


@pytest.mark.parametrize('change', ['duplicate','gap','nan','ohlc','empty'])
def test_csv_validation(tmp_path,change):
    candles(tmp_path)
    path=tmp_path/'data.csv'
    text=path.read_text()
    if change=='duplicate': text=text.replace('01:00:00Z','00:00:00Z')
    elif change=='gap': text=text.replace('05:00:00Z','07:00:00Z')
    elif change=='nan': text=text.replace(',3,3,3,3,1',',NaN,3,3,3,1')
    elif change=='ohlc': text=text.replace(',3,3,3,3,1',',3,2,3,3,1')
    else: text=text.splitlines()[0]+'\n'
    path.write_text(text)
    with pytest.raises(ValueError): load_candles(path,3600)


def test_entry_stop_fees_and_context(tmp_path):
    from decimal import localcontext
    cfg=config(tmp_path,fee_bps='100',slippage_bps='50')
    bars,digest=candles(tmp_path,[(3,3,3,3),(2,2,2,2),(1,1,1,1),(4,4,4,4),(5,5,4,5)])
    result=run_backtest(bars,cfg,digest)
    assert [x['side'] for x in result['fills']]==['BUY','SELL']
    assert result['fills'][-1]['reason']=='STOP'
    assert D(result['fills'][0]['price'])==D('5.025')
    with localcontext() as ctx:
        ctx.prec=6
        assert run_backtest(bars,cfg,digest)==result
    assert D(result['cash'])==D('1000')+D(result['realized_pnl'])


def test_no_trade_and_rejection(tmp_path):
    cfg=config(tmp_path,quantity_step='1000000')
    bars,digest=candles(tmp_path)
    result=run_backtest(bars,cfg,digest)
    assert not result['fills']
    assert result['risk_rejections'][0]['reason']=='BELOW_QUANTITY_STEP'
    assert D(result['final_equity'])==1000
    result=run_backtest(bars[:3],cfg,digest)
    assert not result['fills'] and not result['risk_rejections']


def test_closed_trade_hand_calculated_fees(tmp_path):
    cfg = config(tmp_path, fee_bps='100', risk_fraction='0.5', max_position_fraction='0.101', stop_fraction='0.99', quantity_step='1')
    bars, digest = candles(tmp_path, [(3,3,3,3), (2,2,2,2), (1,1,1,1), (4,4,4,4), (100,100,100,100), (2,2,2,2), (2,2,2,2), (110,110,110,110)])
    result = run_backtest(bars, cfg, digest)
    assert [D(fill['quantity']) for fill in result['fills']] == [D('1'), D('1')]
    assert result['fills'][-1]['reason'] == 'CROSSOVER'
    assert D(result['cash']) == D('1007.90')
    assert D(result['fees']) == D('2.10')
    assert D(result['realized_pnl']) == D('7.90')


def test_no_lookahead_and_last_signal_not_executed(tmp_path):
    from dataclasses import replace
    cfg = config(tmp_path)
    bars, digest = candles(tmp_path)
    assert not run_backtest(bars[:4], cfg, digest)['fills']
    before = run_backtest(bars[:5], cfg, digest)['fills']
    altered = bars[:4] + [replace(bars[4], high=D('500'), low=D('4.6'), close=D('200'))] + bars[5:]
    assert run_backtest(altered, cfg, digest)['fills'][0] == before[0]


def test_cli_rejects_ignored_strategy_flags(tmp_path, capsys):
    from auraquant.cli import main
    config(tmp_path)
    candles(tmp_path)
    args = ['backtest', '--data', str(tmp_path/'data.csv'), '--config', str(tmp_path/'config.json'), '--fast-window=10']
    assert main(args) == 2
    assert not capsys.readouterr().out


def test_cli_reports_decimal_overflow(tmp_path, capsys):
    from auraquant.cli import main
    config(tmp_path, slippage_bps='100')
    candles(tmp_path)
    path = tmp_path / 'data.csv'
    path.write_text(path.read_text().replace(',5,5,5,5,1', ',1e1000000,1e1000000,1e1000000,1e1000000,1'))
    assert main(['backtest', '--data', str(path), '--config', str(tmp_path/'config.json')]) == 2
    assert not capsys.readouterr().out


def test_failed_publication_cleans_temp(tmp_path, monkeypatch):
    import os
    def fail_link(*args):
        raise OSError('unsupported filesystem')
    monkeypatch.setattr(os, 'link', fail_link)
    with pytest.raises(OSError):
        write_report(tmp_path/'report.json', {'ok': True})
    assert list(tmp_path.iterdir()) == []


def test_malformed_header_is_cli_input_error(tmp_path, capsys):
    from auraquant.cli import main
    config(tmp_path)
    path = tmp_path/'data.csv'
    path.write_text('"timestamp,open,high,low,close,volume\n')
    output = tmp_path/'report.json'
    assert main(['backtest', '--data', str(path), '--config', str(tmp_path/'config.json'), '--output', str(output)]) == 2
    captured = capsys.readouterr()
    assert 'line 1' in captured.err
    assert not captured.out and not output.exists()


def test_rounding_cannot_spend_more_than_cash(tmp_path):
    cfg = config(tmp_path, fee_bps='98', risk_fraction='0.9', max_position_fraction='0.999', quantity_step='1e-26')
    bars, digest = candles(tmp_path, [(3,3,3,3),(2,2,2,2),(1,1,1,1),(4,4,4,4),(95,95,95,95)])
    result = run_backtest(bars, cfg, digest)
    assert D(result['cash']) >= 0
    assert all(D(fill['price'])*D(fill['quantity']) + D(fill['fee']) <= 1000 for fill in result['fills'])
    assert result['fills'] or result['risk_rejections']

