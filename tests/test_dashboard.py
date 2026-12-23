import json
from datetime import datetime, timezone

from auraquant.dashboard import render

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def test_feed_text_is_escaped_and_unsafe_links_dropped(tmp_path):
    journal = tmp_path / 'j.jsonl'
    rows = [dict(source='bbc-world', key='1', title='<script>x</script>', url='javascript:alert(1)',
                 published='2026-12-23T10:00:00Z'),
            dict(source='fed-press', key='2', title='Rates', url='https://x/2', published=None),
            dict(source='DFF', key='2026-12-22', value='4.00')]
    journal.write_text(''.join(json.dumps(r) + '\n' for r in rows))
    page = render(journal, [], [], [], NOW)
    assert '<script>' not in page and '&lt;script&gt;' in page and 'javascript:' not in page
    assert 'href="https://x/2"' in page and '4.00' in page


def test_shadow_and_hypotheses_are_listed(tmp_path):
    root = tmp_path / 'r'
    root.mkdir()
    (root / 'registry.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in [
        dict(type='hypothesis', hypothesis_id='H-001', family='sma'),
        dict(type='run', hypothesis_id='H-001', development_criterion_met=True),
        dict(type='holdout', hypothesis_id='H-001', verdict='fail')]))
    shadow = tmp_path / 's'
    shadow.mkdir()
    (shadow / 'plan.json').write_text(json.dumps(dict(configs={'BTC/a': {}})))
    page = render(tmp_path / 'none', [shadow], [root], ['источник x: молчит'], NOW)
    assert 'H-001' in page and 'не прошла holdout' in page and 'BTC/a' in page and 'источник x' in page


def test_headline_follows_the_data(tmp_path):
    day = dict(price='100', trend=-1, composite=-1, composite_risk=.8, geo_risk=.5)
    signals, premium = tmp_path / 's.json', tmp_path / 'p.json'
    row = dict(symbol='BTCUSDT', expiry='2027-03-26', spot=100, future=101, premium=.01, gain=.003, yearly=.012, large=False)
    page = lambda now=NOW: render(tmp_path / 'none', [], [], [], now, signals, premium)
    signals.write_text(json.dumps(dict(day='2026-12-23', symbols={'BTCUSDT': [day, dict(day, price='90')]})))
    assert 'ещё не пришли' in page()
    premium.write_text(json.dumps(dict(day='2026-12-23', cash=.04, rows=[row])))
    assert 'делать ничего не нужно' in page() and 'Шорт' in page() and '<dd>+1.2%</dd>' in page()
    premium.write_text(json.dumps(dict(day='2026-12-23', cash=.04, rows=[dict(row, large=True)])))
    assert 'Большая разница цен: BTC' in page()
    assert 'ещё не пришли' in page(NOW.replace(day=24))


def test_virtual_account_is_shown(tmp_path):
    history = tmp_path / 'h.jsonl'
    page = lambda: render(tmp_path / 'none', [], [], [], NOW, tmp_path / 'x', tmp_path / 'y', history)
    write = lambda prices: history.write_text(''.join(json.dumps(dict(
        day=f'2026-12-{23 + n}', symbol='BTCUSDT', price=p, composite=-1, size=1)) + '\n' for n, p in enumerate(prices)))
    write(['100'])
    assert 'Первая сделка' in page() and '10\u00a0000 $' in page()
    write(['100', '100', '90'])
    assert 'Первая сделка' not in page() and '10\u00a0982 $' in page() and '9\u00a0000 $' in page()
