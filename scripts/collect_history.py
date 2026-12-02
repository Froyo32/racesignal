"""Collect historical race-day weather and same-day football fixtures for every past edition.

Runs in GitHub Actions (the hosts are not reachable from every environment). It only fetches
what is missing, so repeated runs are cheap. Nothing here is estimated: a failed fetch is
recorded as an error and retried on the next run.

Sources
- Weather: Open-Meteo historical archive (ERA5 reanalysis), https://open-meteo.com. Free for
  non-commercial use with attribution.
- Football: openfootball/football.json (public domain), https://github.com/openfootball/football.json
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
HIST = ROOT / 'data' / 'history'
LEAGUES = {'en.1': 'Premier League', 'es.1': 'La Liga', 'de.1': 'Bundesliga', 'it.1': 'Serie A', 'fr.1': 'Ligue 1'}
UA = {'User-Agent': 'RaceSignal history collector (github.com/Froyo32/racesignal)'}


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            if i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(5 * (i + 1))


def load(name, default):
    p = HIST / name
    return json.loads(p.read_text()) if p.exists() else default


def save(name, data):
    (HIST / name).write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n')


def weather(ed, race):
    d = dt.date.fromisoformat(ed['date'])
    q = dict(latitude=race['lat'], longitude=race['lon'], start_date=(d - dt.timedelta(days=7)).isoformat(), end_date=d.isoformat(),
             daily='temperature_2m_max,temperature_2m_min,precipitation_sum,wind_gusts_10m_max,weather_code', timezone=race['timezone'])
    j = get('https://archive-api.open-meteo.com/v1/archive?' + urllib.parse.urlencode(q))
    dl = j['daily']; i = dl['time'].index(d.isoformat())
    return dict(date=d.isoformat(), temp_max=dl['temperature_2m_max'][i], temp_min=dl['temperature_2m_min'][i], rain_mm=dl['precipitation_sum'][i],
                gust_kmh=dl['wind_gusts_10m_max'][i], weather_code=dl['weather_code'][i],
                rain_prior_7d_mm=round(sum(x or 0 for x in dl['precipitation_sum'][:i]), 1),
                source='https://open-meteo.com/en/docs/historical-weather-api', method='ERA5 reanalysis at the racecourse coordinates', collected=dt.date.today().isoformat())


def season(d):
    y = d.year if d.month >= 7 else d.year - 1
    return f'{y}-{(y + 1) % 100:02d}'


_cache = {}


def fixtures(code, seas):
    key = (code, seas)
    if key not in _cache:
        url = f'https://raw.githubusercontent.com/openfootball/football.json/master/{seas}/{code}.json'
        try:
            j = get(url)
            ms = j.get('matches') or [m for r in j.get('rounds', []) for m in r.get('matches', [])]
            _cache[key] = (ms, url)
        except urllib.error.HTTPError:
            _cache[key] = ([], None)
    return _cache[key]


def football(ed):
    d = dt.date.fromisoformat(ed['date']); out = []
    for code, name in LEAGUES.items():
        ms, url = fixtures(code, season(d))
        for m in ms:
            if m.get('date') == d.isoformat():
                out.append(dict(competition=name, time=m.get('time'), home=m.get('team1'), away=m.get('team2'), source=url))
    return out


def main():
    races = {r['id']: r for r in json.loads((ROOT / 'data' / 'races.json').read_text())}
    eds = [e for e in load('editions.json', []) if e['status'] == 'ran' and e.get('date')]
    wx = load('weather.json', {}); fb = load('clashes_auto.json', {}); errors = []
    for e in eds:
        if e['id'] not in wx or wx[e['id']].get('date') != e['date']:
            try:
                wx[e['id']] = weather(e, races[e['race_id']])
            except Exception as ex:
                errors.append(f"weather {e['id']}: {type(ex).__name__}: {ex}")
        if e['id'] not in fb or fb[e['id']].get('date') != e['date']:
            try:
                fb[e['id']] = dict(date=e['date'], matches=football(e), leagues=list(LEAGUES.values()), collected=dt.date.today().isoformat())
            except Exception as ex:
                errors.append(f"football {e['id']}: {type(ex).__name__}: {ex}")
    save('weather.json', wx); save('clashes_auto.json', fb)
    save('collect_log.json', dict(run=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), weather=len(wx), football=len(fb), errors=errors[:50]))
    print(f'Weather {len(wx)}/{len(eds)}, football {len(fb)}/{len(eds)}, errors {len(errors)}')
    for x in errors[:10]:
        print(' ', x)


if __name__ == '__main__':
    sys.exit(main())
