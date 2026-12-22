import json
from datetime import datetime, timedelta, timezone

from auraquant.watch import check, problems

NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


def stamp(hours):
    return (NOW - timedelta(hours=hours)).isoformat().replace('+00:00', 'Z')


def setup(tmp_path, feed_age, shadow_age):
    health = tmp_path / 'health.json'
    health.write_text(json.dumps({'fed': stamp(feed_age)}))
    root = tmp_path / 'shadow'
    root.mkdir()
    (root / 'plan.json').write_text(json.dumps(dict(start=stamp(48), configs={'BTC/a': {}})))
    (root / 'log.jsonl').write_text(json.dumps(dict(name='BTC/a', recorded_at=stamp(shadow_age))) + '\n')
    return health, [root]


def test_fresh_is_quiet_and_stale_is_named(tmp_path):
    health, roots = setup(tmp_path, 1, 4)
    assert problems(health, roots, ['fed'], NOW) == []
    assert problems(health, roots, ['fed', 'ecb'], NOW) == ['источник ecb: ни разу не отработал']


def test_alerts_once_a_day(tmp_path):
    health, roots = setup(tmp_path, 7, 10)
    sent, state = [], tmp_path / 'alert.json'
    for later in (0, 1, 25):
        check(health, roots, ['fed'], state, sent.append, NOW + timedelta(hours=later))
    assert len(sent) == 2 and 'fed' in sent[0] and 'BTC/a' in sent[0]


def test_missing_files_are_problems(tmp_path):
    assert len(problems(tmp_path / 'no.json', [tmp_path / 'none'], ['fed'], NOW)) == 2
