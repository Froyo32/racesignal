"""Public interest in each meeting, from Wikipedia readership (Wikimedia Pageviews API).

Why: no one publishes comparable audience figures for these meetings across countries. Wikipedia
publishes exact daily readership for every article and language since July 2015, free to use. It is
a measured count, made the same way for every meeting and year, so it can be compared. It is a
signal of public interest, not a TV audience, and the site says so.

- Language editions stand in roughly for markets: Japanese for Japan, Arabic for the Gulf and wider
  Arab world, French for France. English is worldwide.
- Counts exclude bots (agent type "user").
- Runs once a day in GitHub Actions; nothing is estimated and a failed fetch keeps the last good data.
API: https://doc.wikimedia.org/generated-data-platform/aqs/analytics-api/
"""
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'history' / 'interest.json'
UA = {'User-Agent': 'RaceSignal/1.0 (https://github.com/Froyo32/racesignal)'}
ARTICLES = {'hkir': ['Hong Kong International Races', 'Hong Kong Cup'], 'pegasus': ['Pegasus World Cup'], 'saudi': ['Saudi Cup'],
            'cheltenham': ['Cheltenham Festival', 'Cheltenham Gold Cup'], 'dubai': ['Dubai World Cup'], 'national': ['Grand National']}
LANGS = {'en': 'English', 'ja': 'Japanese', 'ar': 'Arabic', 'fr': 'French', 'zh': 'Chinese'}
START = '2015070100'
WEEK = 3             # race week = race day plus or minus this many days


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read().decode('utf-8'))


def titles(name):
    """English title plus the matching article in each other language, followed from Wikipedia's own language links."""
    j = get('https://en.wikipedia.org/w/api.php?' + urllib.parse.urlencode(dict(action='query', prop='langlinks', titles=name, lllimit='max', redirects=1, format='json')))
    page = next(iter(j['query']['pages'].values()))
    if 'missing' in page: return {}
    return dict({'en': page['title']}, **{l['lang']: l['*'] for l in page.get('langlinks', []) if l['lang'] in LANGS})


def daily(lang, title, end):
    t = urllib.parse.quote(title.replace(' ', '_'), safe='')
    j = get(f'https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/{lang}.wikipedia/all-access/user/{t}/daily/{START}/{end:%Y%m%d}00')
    return {f"{i['timestamp'][:4]}-{i['timestamp'][4:6]}-{i['timestamp'][6:8]}": i['views'] for i in j.get('items', [])}


def total(days, end, n):
    """Readers over the n days ending on `end`, or None if any day is missing."""
    v = [days.get((end - dt.timedelta(days=i)).isoformat()) for i in range(n)]
    return None if any(x is None for x in v) else sum(v)


def summarise(days, editions, today):
    """Race-week total for each edition that has finished."""
    out = []
    for year, date in editions:
        d0 = dt.date.fromisoformat(date)
        out.append(dict(year=year, date=date, race_week=total(days, d0 + dt.timedelta(days=WEEK), 2 * WEEK + 1) if (today - d0).days > WEEK else None))
    return out


def pace(days, editions, latest):
    """The last seven days against the same days-to-go before the previous edition: like with like."""
    nxt = [d for _, d in editions if d > latest]; prev = [d for _, d in editions if d <= latest]
    if not nxt or not prev: return None
    now, then = dt.date.fromisoformat(latest), dt.date.fromisoformat(prev[-1])
    out = (dt.date.fromisoformat(nxt[0]) - now).days
    a, b = total(days, now, 7), total(days, then - dt.timedelta(days=out), 7)
    return None if a is None or not b else dict(days_out=out, now=a, then=b, previous=prev[-1][:4], change=round(100 * (a / b - 1)))


def feature_day(r):
    return {'saudi': '2027-02-06', 'cheltenham': '2027-03-19', 'national': '2027-04-10'}.get(r['id']) if r['start'].startswith('2027') and r['start'] != r['end'] else r['end']


def main():
    today = dt.datetime.now(dt.timezone.utc).date(); old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get('collected') == today.isoformat() and '--force' not in sys.argv:
        print('Interest already collected today'); return 0
    eds = json.loads((ROOT / 'data' / 'history' / 'editions.json').read_text()); races = json.loads((ROOT / 'data' / 'races.json').read_text())
    res = dict(collected=today.isoformat(), source='https://pageviews.wmcloud.org/', method='Wikipedia daily readership, people only (bots excluded)', meetings={}, errors=[])
    for r in races:
        rid = r['id']; when = {e['year']: e['date'] for e in eds if e['race_id'] == rid and e['status'] == 'ran' and e.get('date')}
        when.setdefault(int(r['end'][:4]), feature_day(r))
        prev = (old.get('meetings') or {}).get(rid, {}); langs = {}
        try:
            names = {}
            for n in ARTICLES[rid]:
                names = titles(n)
                if names: break
        except Exception as e:
            res['errors'].append(f'{rid}: titles: {type(e).__name__}: {e}'[:200]); names = {k: v['title'] for k, v in (prev.get('langs') or {}).items()}
        for lang, title in names.items():
            try:
                days = daily(lang, title, today)
                recent = sorted(days)[-7:]
                langs[lang] = dict(title=title, url=f'https://{lang}.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_')), latest=recent[-1] if recent else None, pace=pace(days, sorted(when.items()), recent[-1]) if recent else None,
                                   last7=sum(days[k] for k in recent), editions=summarise(days, sorted(when.items()), today))
            except Exception as e:
                res['errors'].append(f'{rid} {lang}: {type(e).__name__}: {e}'[:200])
                if lang in (prev.get('langs') or {}): langs[lang] = prev['langs'][lang]
            time.sleep(0.5)
        res['meetings'][rid] = dict(langs=langs)
    OUT.write_text(json.dumps(res, ensure_ascii=False, separators=(',', ':')) + '\n')
    print('Interest:', {k: list(v['langs']) for k, v in res['meetings'].items()}, 'errors', res['errors'][:5])
    return 0


if __name__ == '__main__':
    sys.exit(main())
