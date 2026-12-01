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


if __name__ == '__main__': unittest.main()
