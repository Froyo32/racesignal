"""Build database/racesignal.sqlite from data/history/*.json, after validating every record.

Run: python scripts/build_db.py   (fails with a list of problems instead of building bad data)
"""
import json
import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HIST = ROOT / 'data' / 'history'
DB = ROOT / 'database' / 'racesignal.sqlite'
DATASETS = ('weather', 'broadcast', 'audience', 'clashes', 'indicators')


def load(name, default=None):
    p = HIST / name
    return json.loads(p.read_text()) if p.exists() else (default if default is not None else [])


def validate():
    """Return a list of problems. Empty list means the history data is fit to publish."""
    problems = []; eds = load('editions.json'); ids = {e['id'] for e in eds}
    races = {r['id'] for r in json.loads((ROOT / 'data' / 'races.json').read_text())}
    if len(ids) != len(eds): problems.append('Duplicate edition ids')
    for e in eds:
        if e['race_id'] not in races: problems.append(f"{e['id']}: unknown race")
        if e['id'] != f"{e['race_id']}-{e['year']}": problems.append(f"{e['id']}: id must be race-year")
        if e['status'] == 'ran' and not e.get('winner'): problems.append(f"{e['id']}: ran but no winner")
        if e.get('date_checked') and not str(e.get('date_source', '')).startswith('http'): problems.append(f"{e['id']}: checked date without source")
        if not str(e.get('result_source', '')).startswith('http'): problems.append(f"{e['id']}: no result source")
    for name in ('audiences', 'broadcasts', 'clashes', 'disruptions', 'indicators'):
        seen = set()
        for i, r in enumerate(load(f'{name}.json')):
            tag = f'{name}[{i}]'
            if r['edition_id'] not in ids: problems.append(f'{tag}: unknown edition {r["edition_id"]}')
            if not str(r.get('source', '')).startswith('http'): problems.append(f'{tag}: no source URL')
            if r.get('tier') not in (1, 2, 3): problems.append(f'{tag}: tier must be 1, 2 or 3')
            if name in ('audiences', 'indicators'):
                if not isinstance(r.get('value'), (int, float)): problems.append(f'{tag}: value must be a number, never an estimate in text')
                if r.get('tier') == 3 and name == 'audiences' and r.get('status') not in ('unverified', 'conflicting'):
                    problems.append(f'{tag}: tier 3 audience figures must be marked unverified or conflicting')
                key = (r['edition_id'], r['metric'], r.get('platform'), r.get('source'))
                if key in seen: problems.append(f'{tag}: duplicate record')
                seen.add(key)
            if name == 'audiences' and r.get('status') == 'revised' and r.get('revision_of') is None:
                problems.append(f'{tag}: a revised figure must point at the original it replaces')
    return problems


def gaps(eds, wx, bc, au, cl, ind):
    out = []
    for e in eds:
        if e['status'] != 'ran': continue
        have = dict(weather=e['id'] in wx, broadcast=any(b['edition_id'] == e['id'] for b in bc),
                    audience=any(a['edition_id'] == e['id'] and a['tier'] < 3 for a in au),
                    clashes=e['id'] in cl, indicators=any(i['edition_id'] == e['id'] for i in ind))
        for k in DATASETS:
            if not have[k]: out.append(dict(edition_id=e['id'], dataset=k, note=None))
        if not e.get('date_checked'): out.append(dict(edition_id=e['id'], dataset='date', note='Date not yet confirmed against a cited source'))
    return out


def build():
    probs = validate()
    if probs:
        print('History data failed validation:'); [print(' -', p) for p in probs]; return 1
    eds = load('editions.json'); au = load('audiences.json'); bc = load('broadcasts.json'); cl = load('clashes.json')
    di = load('disruptions.json'); ind = load('indicators.json'); wx = load('weather.json', {}); fb = load('clashes_auto.json', {})
    DB.parent.mkdir(exist_ok=True)
    if DB.exists(): DB.unlink()
    con = sqlite3.connect(DB); con.executescript((ROOT / 'database' / 'schema.sql').read_text())
    for e in eds:
        con.execute('INSERT INTO editions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)', (e['id'], e['race_id'], e['year'], e['date'], int(bool(e['date_checked'])), e.get('date_source'), e['feature'], e['status'],
                    e.get('winner'), e.get('jockey'), e.get('trainer'), e.get('sp'), None if e.get('favourite_won') is None else int(e['favourite_won']), e['result_source'], e.get('result_tier'), e.get('note')))
    for a in au:
        con.execute('INSERT INTO audiences (edition_id,market,metric,value,unit,platform,publisher,published,source,tier,status,revision_of,note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (a['edition_id'], a.get('market'), a['metric'], a['value'], a['unit'], a.get('platform'), a.get('publisher'), a.get('published'), a['source'], a['tier'], a['status'], a.get('revision_of'), a.get('note')))
    for b in bc:
        cur = con.execute('INSERT INTO broadcasts (edition_id,broadcasters,territories,publisher,published,source,tier,note) VALUES (?,?,?,?,?,?,?,?)',
                          (b['edition_id'], b.get('broadcasters'), b.get('territories'), b.get('publisher'), b.get('published'), b['source'], b['tier'], b.get('note')))
        for p in b.get('partners', []):
            con.execute('INSERT INTO broadcast_partners VALUES (?,?,?,?)', (cur.lastrowid, b['edition_id'], p['name'], p.get('market')))
    for c in cl:
        con.execute('INSERT INTO clashes (edition_id,kind,event,sport,date,local_time,territories,note,source,tier) VALUES (?,?,?,?,?,?,?,?,?,?)',
                    (c['edition_id'], 'researched', c['event'], c.get('sport'), c.get('date'), None, c.get('territories'), c.get('note'), c['source'], c.get('tier')))
    for eid, f in fb.items():
        for m in f.get('matches', []):
            con.execute('INSERT INTO clashes (edition_id,kind,event,sport,date,local_time,territories,note,source,tier) VALUES (?,?,?,?,?,?,?,?,?,?)',
                        (eid, 'fixture', f"{m['home']} v {m['away']} ({m['competition']})", 'Football', f['date'], m.get('time'), None, None, m['source'], 2))
    for d in di:
        con.execute('INSERT INTO disruptions (edition_id,type,summary,source,tier) VALUES (?,?,?,?,?)', (d['edition_id'], d['type'], d['summary'], d['source'], d['tier']))
    for i in ind:
        con.execute('INSERT INTO indicators (edition_id,metric,value,unit,publisher,published,source,tier,note) VALUES (?,?,?,?,?,?,?,?,?)',
                    (i['edition_id'], i['metric'], i['value'], i.get('unit'), i.get('publisher'), i.get('published'), i['source'], i['tier'], i.get('note')))
    for eid, w in wx.items():
        con.execute('INSERT INTO weather VALUES (?,?,?,?,?,?,?,?,?,?,?)', (eid, w['date'], w['temp_max'], w['temp_min'], w['rain_mm'], w['rain_prior_7d_mm'], w['gust_kmh'], w['weather_code'], w['source'], w['method'], w['collected']))
    for p in json.loads((ROOT / 'data' / 'predictions.json').read_text()):
        con.execute('INSERT INTO assessments (race_id,logged,kind,text,outcome,source) VALUES (?,?,?,?,?,?)', (p['race_id'], p['logged'], 'call', p['call'], None, None))
        for c in p['claims']:
            con.execute('INSERT INTO assessments (race_id,logged,kind,text,outcome,source) VALUES (?,?,?,?,?,?)', (p['race_id'], p['logged'], 'claim', c['text'], None if c['outcome'] is None else int(c['outcome']), c.get('source')))
    for c in json.loads((ROOT / 'data' / 'changelog.json').read_text()):
        con.execute('INSERT INTO assessments (race_id,logged,kind,text,outcome,source) VALUES (?,?,?,?,?,?)', (c.get('race_id') or 'all', c['date'], 'change', c['summary'], None, c.get('source')))
    for g in gaps(eds, wx, bc, au, fb, ind):
        con.execute('INSERT INTO gaps VALUES (?,?,?)', (g['edition_id'], g['dataset'], g['note']))
    con.commit(); n = con.execute('SELECT COUNT(*) FROM editions').fetchone()[0]; con.close()
    print(f'Built {DB.relative_to(ROOT)}: {n} editions')
    return 0


if __name__ == '__main__':
    sys.exit(build())
