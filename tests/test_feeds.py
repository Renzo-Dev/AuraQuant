import json

import pytest

from auraquant.feeds import collect, parse_fred, parse_rss

RSS = b'''<?xml version="1.0"?><rss><channel><item><title>Rate decision</title><link>https://x/1</link>
<guid>g1</guid><pubDate>Tue, 22 Dec 2026 15:00:00 GMT</pubDate></item></channel></rss>'''
CSV = b'observation_date,DFF\n2026-12-20,4.00\n2026-12-21,.\n'
SOURCES = [dict(name='fed', kind='rss', url='https://x/rss'), dict(name='DFF', kind='fred', url='https://x/csv')]


def test_parsers():
    assert parse_rss(RSS) == [dict(key='g1', title='Rate decision', url='https://x/1',
                                   published='2026-12-22T15:00:00Z')]
    assert parse_fred(CSV) == [dict(key='2026-12-20', value='4.00')]  # '.' means missing
    for bad in (b'<!DOCTYPE x []><rss/>', b'not xml'):
        with pytest.raises(ValueError):
            parse_rss(bad)
    with pytest.raises(ValueError):
        parse_fred(b'<html>blocked</html>')


def test_collect_keeps_first_seen_and_records_revisions(tmp_path):
    journal, pages = tmp_path / 'j.jsonl', {'https://x/rss': RSS, 'https://x/csv': CSV}
    assert collect(SOURCES, journal, pages.__getitem__) == (2, [])
    assert collect(SOURCES, journal, pages.__getitem__) == (0, [])
    pages['https://x/csv'] = CSV.replace(b'4.00', b'4.25')
    assert collect(SOURCES, journal, pages.__getitem__) == (1, [])
    rows = [json.loads(line) for line in journal.read_text().splitlines()]
    assert [r.get('value') for r in rows] == [None, '4.00', '4.25']
    assert [r['backfill'] for r in rows] == [True, True, False]
    assert all(r['first_seen_at'].endswith('Z') for r in rows)


def test_one_broken_source_does_not_block_the_others(tmp_path):
    def fetch(url):
        if url.endswith('rss'):
            raise TimeoutError('timed out')
        return CSV

    added, errors = collect(SOURCES, tmp_path / 'j.jsonl', fetch)
    assert added == 1 and errors == ['fed: timed out']
