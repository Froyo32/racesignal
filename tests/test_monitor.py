import json
import unittest, datetime as dt, sys, pathlib, json
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import monitor as m


class TestOverlap(unittest.TestCase):
    def test_overlap_timezone(self):
        self.assertEqual(m.overlap('2026-12-13T15:00:00+08:00', '2026-12-13T17:00:00+08:00', '2026-12-13T08:30:00+00:00', '2026-12-13T10:00:00+00:00'), 30)

    def test_no_overlap(self):
        self.assertEqual(m.overlap('2026-12-13T07:00:00+00:00', '2026-12-13T09:00:00+00:00', '2026-12-13T09:00:00+00:00', '2026-12-13T11:00:00+00:00'), 0)

    def test_missing_zone_rejected(self):
        with self.assertRaises(ValueError): m.overlap('2026-12-13T07:00', '2026-12-13T09:00', '2026-12-13T08:00', '2026-12-13T10:00')


class TestClashes(unittest.TestCase):
    def setUp(self):
        self.c = m.clashes(m.read('races.json'), m.read('fixtures.json'))

    def find(self, race, fixture):
        return next(x for x in self.c if x['race_id'] == race and x['fixture_id'] == fixture)

    def test_hanshin_overlaps_hkir_in_japan(self):
        x = self.find('hkir', 'hanshin-jf'); self.assertEqual(x['status'], 'Overlap'); self.assertEqual(x['markets'], ['Japan']); self.assertTrue(x['estimated'])

    def test_six_nations_close_to_saudi_cup(self):
        x = self.find('saudi', '6n-fra-wal'); self.assertEqual(x['status'], 'Overlap'); self.assertEqual(x['overlap_minutes'], 80)

    def test_nfl_is_adjacent_not_clash(self):
        self.assertEqual(self.find('pegasus', 'nfl-conf')['status'], 'Adjacent day')

    def test_ucl_does_not_overlap_cheltenham(self):
        x = self.find('cheltenham', 'ucl-r16'); self.assertEqual(x['overlap_minutes'], 0); self.assertEqual(x['minutes_apart'], 25)

    def test_masters_overlaps_national_in_us(self):
        x = self.find('national', 'masters-r3'); self.assertEqual(x['status'], 'Overlap'); self.assertIn('US', x['markets'])

    def test_cultural_dates(self):
        self.assertEqual(self.find('saudi', 'cny')['status'], 'Cultural date')
        self.assertEqual(self.find('saudi', 'ramadan')['status'], 'Cultural date nearby')

    def test_unrelated_market_ignored(self):
        self.assertFalse(any(x['race_id'] == 'pegasus' and x['fixture_id'] == 'hanshin-jf' for x in self.c))


class TestScoring(unittest.TestCase):
    def f(self, l, i, t='risk'): return dict(type=t, likelihood=l, impact=i, title='x')

    def test_bounds(self):
        self.assertEqual(m.combine([]), 0)
        self.assertLessEqual(m.combine([self.f(5, 5)] * 20), 100)

    def test_more_risk_scores_higher(self):
        self.assertGreater(m.combine([self.f(4, 5), self.f(2, 2)]), m.combine([self.f(4, 5)]))

    def test_invalid_rating(self):
        with self.assertRaises(ValueError): m.combine([self.f(6, 1)])

    def test_bands(self):
        self.assertEqual([m.band(x) for x in (10, 35, 55, 80)], ['Low', 'Moderate', 'High', 'Severe'])

    def test_saudi_is_highest_risk(self):
        a = m.read('analysis.json')['races']; s = {k: m.assess(v)['risk'] for k, v in a.items()}
        self.assertEqual(max(s, key=s.get), 'saudi')

    def test_evidence_ids_exist(self):
        ids = {x['id'] for x in m.read('seed.json')}
        for race in m.read('analysis.json')['races'].values():
            for f in race['factors']:
                for e in f['evidence']: self.assertIn(e, ids)
        for t in m.read('themes.json'):
            for e in t['evidence']: self.assertIn(e, ids)

    def test_changelog_shape(self):
        ids = {r['id'] for r in m.read('races.json')}
        for c in m.read('changelog.json'):
            m.day(c['date']); self.assertTrue(c['summary'])
            self.assertTrue(c['race_id'] is None or c['race_id'] in ids)

    def test_reviewed_dates(self):
        for v in m.read('analysis.json')['races'].values(): m.day(v['reviewed'])

    def test_sources_are_urls(self):
        for x in m.read('seed.json') + m.read('fixtures.json') + m.read('races.json') + m.read('key_dates.json') + m.read('horses.json'): self.assertTrue(m.url_ok(x['source']), x.get('id') or x.get('name') or x.get('title'))


class TestNewFeatures(unittest.TestCase):
    def test_tiers(self):
        self.assertEqual(m.tier_of({'source': 'https://www.gov.uk/foreign-travel-advice/saudi-arabia'}), 1)
        self.assertEqual(m.tier_of({'source': 'https://www.racingpost.com/news/x'}), 2)
        self.assertEqual(m.tier_of({'source': 'https://www.bbc.co.uk/sport/x'}), 3)
        self.assertEqual(m.tier_of({'source': 'https://unknown-blog.example/x'}), 4)
        self.assertEqual(m.tier_of({'source': 'https://news.google.com/rss/x', 'source_domain': 'www.sportinglife.com'}), 2)

    def test_story_grouping_best_source_first(self):
        d = '2026-12-02'
        items = [dict(id='a', race_id='hkir', title='Ka Ying Rising pleases trainer Hayes with impressive gallop', date=d, tier=4),
                 dict(id='b', race_id='hkir', title='Ka Ying Rising pleases Hayes with impressive gallop', date=d, tier=2),
                 dict(id='c', race_id='hkir', title='Benvenuto Cellini arrives in Hong Kong', date=d, tier=1),
                 dict(id='d', race_id='saudi', title='Ka Ying Rising pleases trainer Hayes with impressive gallop', date=d, tier=3)]
        st = m.group_stories(items, today=m.day(d))
        grouped = next(s for s in st if 'a' in s['members'])
        self.assertEqual(grouped['lead'], 'b'); self.assertEqual(sorted(grouped['members']), ['a', 'b'])
        self.assertEqual(len(st), 3)

    def test_page_links(self):
        html = '<a href="/english/2026/12/02/story">Overseas contenders arrive for the big day</a><a href="/x">Home</a>'
        self.assertEqual(m.page_links(html, 'https://racingnews.hkjc.com/english/'), {'Overseas contenders arrive for the big day': 'https://racingnews.hkjc.com/english/2026/12/02/story'})

    def test_watch_baseline_then_change(self):
        w = dict(id='t', race_id='hkir', name='Test page', kind='links', url='https://example.com/news', priority='Review')
        with patch.object(m, 'fetch_text', return_value='<a href="/a">First headline on the news page</a>'):
            st, al = m.check_watch(w, {}, '2026-12-02'); self.assertEqual(al, [])
        with patch.object(m, 'fetch_text', return_value='<a href="/a">First headline on the news page</a><a href="/b">Second brand new headline appears today</a>'):
            st2, al2 = m.check_watch(w, st, '2026-12-02')
        self.assertEqual([a['title'] for a in al2], ['Second brand new headline appears today']); self.assertEqual(al2[0]['tier'], 1)

    def test_govuk_change(self):
        w = dict(id='f', race_id='saudi', name='FCDO travel advice: Saudi Arabia', kind='govuk', url='u', page='https://www.gov.uk/x', priority='Critical')
        import json as j
        with patch.object(m, 'fetch_text', return_value=j.dumps({'public_updated_at': '2026-12-05T10:00:00Z', 'details': {'change_description': 'Removed advice against travel to Riyadh.'}})):
            st, al = m.check_watch(w, {'key': '2026-11-18T16:32:22Z'}, '2026-12-05')
        self.assertEqual(al[0]['priority'], 'Critical'); self.assertIn('Riyadh', al[0]['fact'])

    def test_racecard_confirms_window(self):
        races = m.apply_racecards(m.read('races.json'), [{'race_id': 'hkir', 'races': [{'name': 'Vase', 'local_time': '14:30'}, {'name': 'Cup', 'local_time': '16:40'}]}])
        w = next(r for r in races if r['id'] == 'hkir')['window']
        self.assertTrue(w['confirmed']); self.assertEqual(w['start'], '2026-12-13T14:30:00+08:00'); self.assertEqual(w['end'], '2026-12-13T16:55:00+08:00')

    def test_predictions_shape(self):
        ids = {r['id'] for r in m.read('races.json')}
        for p in m.read('predictions.json'):
            self.assertIn(p['race_id'], ids); m.day(p['logged']); self.assertTrue(p['claims'])
            for c in p['claims']:
                self.assertIn(c['outcome'], (None, True, False))
                if c['outcome'] is not None: self.assertTrue(m.url_ok(c['source']), c['id'])

    def test_base_rates_shape(self):
        for b in m.read('base_rates.json'):
            self.assertLessEqual(b['ran'], b['editions'])
            for x in b['disrupted']: self.assertTrue(m.url_ok(x['source']))
            if b['favourite']: self.assertLessEqual(b['favourite']['won'], b['favourite']['of']); self.assertTrue(m.url_ok(b['favourite']['source']))

    def test_lead_story(self):
        for l in m.read('lead.json'):
            m.day(l['date']); self.assertTrue(m.url_ok(l['source'])); self.assertTrue(l['why'])

    def test_no_hba_mentions(self):
        import pathlib as pl
        # The history archive may cite HBA Media press releases as sources (agreed with the owner); nothing else may mention HBA.
        for f in list((pl.Path(m.ROOT) / 'data').glob('*.json')) + [pl.Path(m.ROOT) / 'template.html']:
            self.assertNotIn('hba', f.read_text().lower(), f.name)


class TestMarket(unittest.TestCase):
    def test_implied(self):
        self.assertAlmostEqual(m.implied('9/4'), 4 / 13); self.assertAlmostEqual(m.implied('8-5'), 5 / 13)
        self.assertAlmostEqual(m.implied('6.5'), 1 / 6.5); self.assertEqual(m.implied('Evs'), 0.5)
        with self.assertRaises(ValueError): m.implied('0.9')

    def test_market_view_moves(self):
        data = {'markets': [{'race_id': 'national', 'race': 'Grand National', 'quotes': [
            dict(date='2026-10-01', horse='A', price='12/1', publisher='P', source='https://x.example/1'),
            dict(date='2026-11-20', horse='A', price='9/1', publisher='P', source='https://x.example/2'),
            dict(date='2026-11-20', horse='B', price='16/1', publisher='P', source='https://x.example/2')]}]}
        v = m.market_view(data, m.day('2026-12-02'))
        rows = v['races'][0]['rows']
        self.assertEqual(rows[0]['horse'], 'A'); self.assertEqual(rows[0]['change'], 2.3); self.assertIsNone(rows[1]['change'])
        self.assertEqual([x['horse'] for x in v['movers']], ['A'])
        self.assertEqual(m.market_view(data, m.day('2027-03-01'))['movers'], [])

    def test_markets_file(self):
        ids = {r['id'] for r in m.read('races.json')}; d = m.read('markets.json')
        for mk in d['markets']:
            self.assertIn(mk['race_id'], ids); self.assertTrue(mk['quotes'])
            for q in mk['quotes']:
                m.day(q['date']); self.assertTrue(m.url_ok(q['source'])); self.assertTrue(q['publisher'])
                self.assertTrue(0 < m.implied(q['price']) < 1, q)
        for u in d['unpriced']:
            self.assertIn(u['race_id'], ids); m.day(u['checked'])


class TestHistory(unittest.TestCase):
    def bd(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('build_db', pathlib.Path(m.ROOT) / 'scripts' / 'build_db.py'); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

    def test_history_valid(self):
        self.assertEqual(self.bd().validate(), [])

    def test_editions_shape(self):
        eds = self.bd().load('editions.json')
        for e in eds:
            if e.get('date'): m.day(e['date'])
            self.assertEqual(e['year'], int(e['date'][:4]) if e.get('date') else e['year'])
        self.assertTrue(any(e['status'] == 'cancelled' for e in eds))

    def test_validator_rejects_bad_records(self):
        bd = self.bd(); orig = bd.load
        def fake(name, default=None):
            if name == 'audiences.json':
                return [dict(edition_id='national-2025', metric='Peak', value='about 5m', unit='viewers', source='https://x.example', tier=3, status='reported')]
            return orig(name, default)
        with patch.object(bd, 'load', side_effect=fake):
            probs = bd.validate()
        self.assertTrue(any('never an estimate' in p for p in probs)); self.assertTrue(any('unverified or conflicting' in p for p in probs))

    def test_gaps_listed(self):
        bd = self.bd(); g = bd.gaps([dict(id='x-2020', status='ran', date_checked=False)], {}, [], [], {}, [])
        self.assertEqual({x['dataset'] for x in g}, {'weather', 'broadcast', 'audience', 'clashes', 'indicators', 'date'})


class TestSourcesAndOutcomes(unittest.TestCase):
    def fs(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('fs', pathlib.Path(m.ROOT) / 'scripts' / 'fetch_sources.py'); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

    def test_extracts_are_short_and_marked_when_missing(self):
        fs = self.fs(); p = fs.Page()
        p.feed('<html><head><meta property="article:published_time" content="2026-12-03"></head><body><nav>Skip me please, navigation text</nav><p>' + 'word ' * 80 + 'Ka Ying Rising will face nine rivals.</p><p>Second paragraph mentions Puro Magic from Australia today.</p></body></html>')
        sents = fs.sentences(''.join(p.parts)); ex = fs.extracts(sents, ['nine rivals', 'Puro Magic', 'Satono Reve'])
        self.assertEqual(fs.published(p), '2026-12-03')
        self.assertTrue(all(e['text'] is None or len(e['text'].split()) <= fs.MAX_WORDS + 1 for e in ex))
        self.assertIsNone([e for e in ex if e['term'] == 'Satono Reve'][0]['text'])
        self.assertFalse(any('navigation' in (e['text'] or '') for e in ex))

    def test_fetch_handles_blocked_page(self):
        fs = self.fs()
        import urllib.error
        with patch.object(fs, 'download', side_effect=urllib.error.HTTPError('u', 403, 'Forbidden', {}, None)):
            r = fs.fetch('https://blocked.example/x', ['a'])
        self.assertFalse(r['ok']); self.assertEqual(r['http_status'], 403); self.assertIn('Blocked', r['note'])

    def test_queue_shape(self):
        for q in m.read('source_queue.json'):
            self.assertTrue(q['url'].startswith('http')); self.assertIsInstance(q.get('check', []), list)

    def test_outcomes_shape(self):
        ids = {r['id'] for r in m.read('races.json')}
        for o in m.read('outcomes.json'):
            self.assertIn(o['race_id'], ids); m.day(o['date']); self.assertIn(o['disruption'], (0, 1, 2, 3)); self.assertTrue(m.url_ok(o['source']))

    def test_rating_history_shape(self):
        h = m.read('rating_history.json')
        for d, v in h.items():
            m.day(d)
            for rid, x in v.items(): self.assertTrue(0 <= x['risk'] <= 100)


class TestForecastsAndExports(unittest.TestCase):
    def test_forecasts_valid(self):
        ids = {r['id'] for r in m.read('races.json')}; seen = set(); seed = {s['id'] for s in m.read('seed.json')}
        for f in m.read('forecasts.json'):
            self.assertNotIn(f['id'], seen); seen.add(f['id']); self.assertIn(f['race_id'], ids)
            m.day(f['logged']); m.day(f['resolves_by']); self.assertTrue(f['criteria'] and f['question'])
            h = sorted(f['history'], key=lambda x: x['date']); self.assertTrue(h)
            for x in h: m.day(x['date']); self.assertTrue(1 <= x['p'] <= 99, f['id'])
            # the reasoning must add up to the published probability
            self.assertLessEqual(abs(f['base']['p'] + sum(d['effect'] for d in f['drivers']) - h[-1]['p']), 1, f['id'])
            for d in f['drivers']:
                if d.get('evidence_id'): self.assertIn(d['evidence_id'], seed)
            if f['outcome'] is not None:
                self.assertIn(f['outcome'], (True, False)); self.assertTrue(m.url_ok(f['resolution_source'])); m.day(f['resolved_on'])

    def test_forecast_scoring(self):
        f = dict(id='x', race_id='hkir', question='q', criteria='c', logged='2026-12-01', resolves_by='2026-12-20', base=dict(p=50, note=''), drivers=[dict(label='a', effect=30)], triggers=[],
                 history=[dict(date='2026-12-01', p=70), dict(date='2026-12-10', p=80)], outcome=True, resolved_on='2026-12-14', resolution_source='https://x.example')
        v = m.forecast_view([f], m.day('2026-12-14'))
        self.assertEqual(v['items'][0]['p'], 80); self.assertAlmostEqual(v['items'][0]['brier'], 0.04); self.assertAlmostEqual(v['score']['base_brier'], 0.25)
        self.assertEqual(v['items'][0]['change_7d'], 10)

    def test_fields_and_notes(self):
        ids = {r['id'] for r in m.read('races.json')}
        for e in m.read('fields.json'):
            self.assertIn(e['race_id'], ids); self.assertIsInstance(e['edition'], int)
            for s in e['stages']:
                if s.get('date'): m.day(s['date'])
                self.assertTrue(m.url_ok(s['source'])); self.assertIsInstance(s.get('by_country', {}), dict)
        for n in m.read('notes.json'):
            m.day(n['date']); self.assertTrue(n['text'] and n['author'])

    def test_value_map_and_exports(self):
        races = m.read('races.json'); import importlib.util
        spec = importlib.util.spec_from_file_location('build_db', pathlib.Path(m.ROOT) / 'scripts' / 'build_db.py'); bd = importlib.util.module_from_spec(spec); spec.loader.exec_module(bd)
        hist = dict(editions=bd.load('editions.json'), broadcasts=bd.load('broadcasts.json'), audiences=bd.load('audiences.json'))
        vm = m.value_map(races, m.read('fields.json'), hist, m.read('fixtures.json'))
        uk = next(x for x in vm['national'] if x['market'] == 'UK'); self.assertEqual(uk['slot'], 'Prime'); self.assertTrue(uk['audience'])
        cal = m.ics(races, m.read('key_dates.json')); self.assertTrue(cal.startswith('BEGIN:VCALENDAR')); self.assertEqual(cal.count('BEGIN:VEVENT'), cal.count('END:VEVENT'))
        snap = dict(generated_at='2026-12-04T10:00:00Z', analysis=dict(races=dict(hkir=dict(verdict='v', scores=dict(risk=20, opportunity=60)))), forecasts=dict(items=[dict(id='a', p=60)]), lead=[], changelog=[])
        c = m.compact(snap); self.assertEqual(c['races']['hkir']['risk'], 20); self.assertEqual(c['forecasts'], {'a': 60})

    def test_source_record(self):
        seed = [dict(publisher='A', check=dict(result='confirmed')), dict(publisher='A', check=dict(result='contradicted')), dict(publisher='B')]
        r = m.source_record(seed, [dict(audit='reverted: weak', publisher='B')])
        a = next(x for x in r if x['publisher'] == 'A'); self.assertEqual((a['confirmed'], a['contradicted'], a['resolved']), (1, 1, 2))
        self.assertEqual(next(x for x in r if x['publisher'] == 'B')['overreach'], 1)

    def test_snapshots_immutable_shape(self):
        for f in (pathlib.Path(m.ROOT) / 'data' / 'snapshots').glob('*.json'):
            d = json.loads(f.read_text()); self.assertEqual(d['date'], f.stem); self.assertIn('races', d)


class TestFeeds(unittest.TestCase):
    def test_outlook_parses_multi_venue(self):
        races = m.read('races.json')[:2]
        mock = [{'current': {'temperature_2m': 20}, 'daily': {'time': ['2026-12-01']}}, {'current': {'temperature_2m': 25}, 'daily': {'time': ['2026-12-01']}}]
        with patch.object(m, 'fetch', return_value=mock):
            o = m.outlook(races); self.assertEqual(o['pegasus']['current']['temperature_2m'], 25)

    def test_combined_headlines_split_by_meeting(self):
        races = m.read('races.json')
        mock = {'articles': [{'title': 'Ka Ying Rising primed for Sprint', 'url': 'https://example.com/a', 'seendate': '20261201T080000Z'},
                             {'title': 'Cheltenham Festival tickets on sale', 'url': 'https://example.com/b', 'seendate': '20261201T080000Z'},
                             {'title': 'Unrelated football story', 'url': 'https://example.com/c', 'seendate': '20261201T080000Z'}]}
        with patch.object(m, 'fetch', return_value=mock) as f:
            out = m.headlines(races); self.assertEqual(f.call_count, 1)
        self.assertEqual(sorted(a['race_id'] for a in out), ['cheltenham', 'hkir'])

    def test_retry_on_rate_limit(self):
        import urllib.error
        err = urllib.error.HTTPError('u', 429, 'Too Many Requests', {}, None)
        with patch.object(m, 'fetch', side_effect=[err, {'articles': []}]), patch.object(m.time, 'sleep'):
            self.assertEqual(m.fetch_retry('u', {}), {'articles': []})

    def test_google_news_parse(self):
        xml = b'''<rss><channel><item><title>Ka Ying Rising on track for Sprint - SCMP</title><link>https://news.google.com/x</link>
        <pubDate>Tue, 01 Dec 2026 07:00:00 GMT</pubDate><source url="https://scmp.com">SCMP</source></item></channel></rss>'''
        class R:
            def __enter__(s): return s
            def __exit__(s, *a): pass
            def read(s, n): return xml
        with patch.object(m.urllib.request, 'urlopen', return_value=R()):
            a = m.google_news(m.read('races.json')[0])[0]
        self.assertEqual(a['title'], 'Ka Ying Rising on track for Sprint'); self.assertEqual(a['publisher'], 'SCMP'); self.assertEqual(a['date'], '2026-12-01')

    def test_rumour_never_confirmation(self):
        self.assertEqual(m.classify('Saudi Cup cancellation rumours')[1], 'Review')

    def test_security_headline_flagged(self):
        self.assertEqual(m.classify('Drone strike reported near Riyadh')[0], 'Geopolitical')

    def test_bad_url(self): self.assertFalse(m.url_ok('javascript:alert(1)'))

    def test_weather_outside_horizon(self):
        now = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
        with patch.object(m, 'fetch') as f:
            self.assertEqual(m.weather(m.read('races.json')[1], now)['status'], 'Outside forecast window'); f.assert_not_called()

    def test_weather_thresholds(self):
        now = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc); r = m.read('races.json')[0]
        mock = {'daily': {'time': ['2026-12-13'], 'temperature_2m_max': [35], 'temperature_2m_min': [0], 'precipitation_sum': [30], 'wind_gusts_10m_max': [65]}}
        with patch.object(m, 'fetch', return_value=mock): self.assertEqual(len(m.weather(r, now)['days'][0]['flags']), 4)

    def test_headline_metadata(self):
        r = m.read('races.json')[0]; mock = {'articles': [{'title': 'Hong Kong International Races cancellation rumour', 'url': 'https://example.com/test', 'seendate': '20261201T120000Z'}]}
        with patch.object(m, 'fetch', return_value=mock):
            a = m.articles(r)[0]; self.assertEqual(a['priority'], 'Review'); self.assertIn('unverified', a['evidence']); self.assertEqual(a['date'], '2026-12-01')


class SiteQuality(unittest.TestCase):
    def test_old_results_and_index_pages_are_not_news(self):
        for t in ('Grand National 2022 LIVE RESULTS as Noble Yeats wins', 'Cheltenham Festival latest news and results - Page 7',
                  'Grand National previous winners through the years', 'Gold Cup 2025 LIVE RESULTS from Cheltenham today'):
            self.assertFalse(m.racing_headline(t), t)

    def test_stale_year(self):
        d = dt.date(2026, 12, 22)
        self.assertTrue(m.stale_year('Gold Cup 2025 results in full', d))
        self.assertFalse(m.stale_year('Gold Cup 2025 winner aims for 2027 repeat', d))
        self.assertFalse(m.stale_year('Saudi Cup invitations go out', d))

    def test_advice_lines_come_from_the_official_page(self):
        page = {'details': {'parts': [{'body': [{'content_type': 'text/html', 'content': '<ul><li>all travel to within 10km of the border with Yemen</li><li>all but essential travel to the <a href="#">rest of Saudi Arabia</a></li><li>keep your passport safe</li></ul>'}]}]}}
        self.assertEqual(m.advice_lines(page), ['all travel to within 10km of the border with Yemen', 'all but essential travel to the rest of Saudi Arabia'])
        page['details']['parts'][0]['body'] = '<li>all but essential travel to Riyadh</li>'
        self.assertEqual(m.advice_lines(page), ['all but essential travel to Riyadh'])

    def test_changed_advice_areas_raise_a_critical_alert(self):
        import unittest.mock as mock
        w = dict(id='x', kind='govuk', name='Advice', url='https://e.test', page='https://e.test', race_id='saudi')
        page = lambda area: json.dumps({'public_updated_at': '2026-12-20T00:00:00Z', 'details': {'alert_status': ['a'], 'parts': [{'body': f'<li>all but essential travel to {area}</li>'}]}})
        with mock.patch.object(m, 'fetch_text', return_value=page('Riyadh')): st, al = m.check_watch(w, {}, '2026-12-22')
        self.assertFalse([a for a in al if a['id'].startswith('watch-x-level')])
        with mock.patch.object(m, 'fetch_text', return_value=page('the whole country')): st, al = m.check_watch(w, st, '2026-12-22')
        self.assertEqual([a['priority'] for a in al if a['id'].startswith('watch-x-level')], ['Critical'])

    def test_regional_query_has_no_nested_brackets(self):
        for q in m.REGION_TERMS.values(): self.assertNotIn('(', q)

    def test_venue_hospitality_is_not_news(self):
        self.assertTrue(m.PROMO.search('C2S Business Breakfast at Cheltenham Racecourse'))
        self.assertFalse(m.PROMO.search('Cheltenham Gold Cup entries revealed'))


class Collectors(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(pathlib.Path(m.ROOT) / 'scripts'))

    def test_government_parsers(self):
        import collect_advice as c
        us = c.parse_us(json.dumps([{'Title': 'Saudi Arabia - Level 3: Reconsider Travel', 'Updated': '2026-10-23T00:00:00', 'Link': 'https://x'}]))
        self.assertEqual((us['saudi arabia']['level'], us['saudi arabia']['updated']), (3, '2026-10-23'))
        au = c.parse_au(json.dumps([{'title': 'Bahrain', 'field_overall_advice_level': 'Reconsider your need to travel', 'changed': 'Wed, 2026-12-02 15:01', 'field_url': 'https://x'}]))
        self.assertEqual((au['bahrain']['level'], au['bahrain']['updated']), (3, '2026-12-02'))
        ca = c.parse_ca(json.dumps({'data': {'SA': {'advisory-state': 1, 'has-regional-advisory': 1, 'date-published': {'date': '2026-10-29 10:00'}, 'eng': {'name': 'Saudi Arabia', 'url-slug': 'saudi-arabia'}}}}))
        self.assertEqual((ca['saudi arabia']['level'], ca['saudi arabia']['regional']), (2, True))

    def test_airspace_bulletins(self):
        import collect_advice as c
        page = '<tr><td>30/09/2026</td><td>16/11/2026</td><td>31/01/2027</td><td>Airspace of Saudi Arabia <a href="/en/domains/air-operations/czibs/czib-2026-09-r2">CZIB-2026-09-R2</a> Status: Active</td></tr><tr><td>16/01/2026</td><td>12/02/2026</td><td>31/03/2026</td><td>Iran 2026-02-R1 Status: Withdrawn</td></tr>'
        b = c.parse_easa(page)
        self.assertEqual([(x['number'], x['until']) for x in b], [('CZIB-2026-09-R2', '2027-01-31')])
        self.assertTrue(b[0]['url'].endswith('czib-2026-09-r2'))

    def test_interest_pace_compares_the_same_days_to_go(self):
        import collect_interest as c
        days = {(dt.date(2026, 1, 1) + dt.timedelta(days=i)).isoformat(): 10 if i < 200 else 20 for i in range(355)}
        eds = [(2026, '2026-04-10'), (2027, '2027-04-10')]
        p = c.pace(days, eds, '2026-12-21'); self.assertEqual(p, None)  # the same point last year is before the data starts
        eds = [(2026, '2026-07-01'), (2027, '2027-01-10')]
        p = c.pace(days, eds, '2026-12-20'); self.assertEqual((p['days_out'], p['now'], p['then'], p['change']), (21, 140, 70, 100))
        self.assertIsNone(c.total({'2026-01-01': 5}, dt.date(2026, 1, 2), 2))

    def test_a_government_moving_its_level_raises_an_alert(self):
        g = lambda n: {'meetings': {'dubai': {'country': 'United Arab Emirates', 'governments': {'us': dict(name='United States', level=n, text='x', url='https://x')}}}, 'airspace': {'saudi': [dict(subject='Airspace of Saudi Arabia', number='A', until='2027-01-31' if n == 3 else '2027-04-30', url='https://x')]}}
        self.assertEqual(m.advice_alerts({}, g(3), '2026-12-22'), [])
        self.assertEqual(m.advice_alerts(g(3), g(3), '2026-12-22'), [])
        self.assertEqual([a['race_id'] for a in m.advice_alerts(g(3), g(4), '2026-12-23')], ['dubai', 'saudi'])

    def test_japanese_betting_rows_are_sourced_and_within_the_printed_totals(self):
        j = json.loads((pathlib.Path(m.ROOT) / 'data/history/japan_betting.json').read_text())
        for y, t in j['totals'].items(): self.assertLess(sum(r['value'] for r in j['rows'] if str(r['year']) == y), t)
        self.assertTrue(all(r['source'].startswith('https://japanracing.jp/') for r in j['rows']))

    def test_hand_read_advice_is_complete(self):
        j = json.loads((pathlib.Path(m.ROOT) / 'data/advice_manual.json').read_text())
        for g in j.values():
            for rid, x in g['meetings'].items():
                self.assertIn(x['level'], (1, 2, 3, 4)); self.assertTrue(x['url'].startswith('https://')); dt.date.fromisoformat(x['read']); dt.date.fromisoformat(x['updated'])

    def test_horse_tracker(self):
        ids = {r['id'] for r in m.read('races.json')}; names = set()
        for h in m.read('horses.json'):
            self.assertNotIn(h['name'], names); names.add(h['name']); self.assertTrue(h['from'] and h['note'] and h['target'] and m.url_ok(h['source']))
            self.assertEqual(h['race_id'], h['plans'][0]['race_id'])
            for p in h['plans']:
                self.assertIn(p['race_id'], ids); self.assertIn(p['status'], m.HORSE_WORDS)
                past = sorted((x for x in h['history'] if x['race_id'] == p['race_id']), key=lambda x: x['date'])
                self.assertEqual(past[-1]['status'], p['status'], h['name'])  # the published status is the latest sourced one
            for x in h['history']: m.day(x['date']); self.assertTrue(m.url_ok(x['source']) and x['note'])

    def test_answer_changes_and_feed(self):
        import xml.etree.ElementTree as ET
        races = [dict(id='saudi', name='Saudi Cup')]
        f = dict(id='saudi-c1', race_id='saudi', question='It runs.', outcome=None, drivers=[], history=[dict(date='2026-12-02', p=80), dict(date='2026-12-09', p=75, note='why')])
        h = dict(name='A & B', history=[dict(date='2026-12-01', race_id='saudi', status='aiming', note='n', source='https://x'), dict(date='2026-12-20', race_id='saudi', status='out', note='n', source='https://x')])
        c = m.answer_changes([f], [h], [], races)
        self.assertEqual([x['title'] for x in c], ['A & B is out of the Saudi Cup', 'It runs: 80% to 75%'])
        self.assertEqual(len(ET.fromstring(m.atom(c).encode()).findall('{http://www.w3.org/2005/Atom}entry')), 2)

    def test_japanese_advice(self):
        import collect_advice as c
        t = '●リヤド州、東部州（イエメンとの国境地帯を除く）\nレベル3：渡航は止めてください。\n●カシーム州\nレベル2：不要不急の渡航は止めてください。'
        x = f'<name>サウジアラビア</name><riskLevel4>N</riskLevel4><riskLevel3>Y</riskLevel3><riskLevel2>Y</riskLevel2><riskLevel1>N</riskLevel1><riskLeaveDate keyCd="2026T096">2026/10/22 10:00:00</riskLeaveDate><riskSubText>{t}</riskSubText>'
        a = c.parse_jp(x, 'サウジアラビア', 'リヤド州'); self.assertEqual((a['level'], a['own_level'], a['updated']), (4, 3, '2026-10-22'))
        self.assertEqual(c.area_level(t, 'カシーム州'), 2)
        with self.assertRaises(ValueError): c.parse_jp(x, 'アラブ首長国連邦')


if __name__ == '__main__': unittest.main()
