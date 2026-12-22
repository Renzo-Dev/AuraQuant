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
