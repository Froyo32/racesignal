"""Travel advice from several governments, and European airspace warnings, for each host country.

Why: teams, crews and guests travel under their own government's advice, and governments disagree.
Official, free, keyless feeds:
- United States: State Department Consular Affairs data API
- Canada: Global Affairs Canada open data
- Australia: Smartraveller, read by the daily review into data/advice_manual.json (its server ignores GitHub)
- Japan: Ministry of Foreign Affairs overseas safety open data
- Europe: EASA Conflict Zone Information Bulletins (advice to airlines, not travellers)
UK advice is read separately by the page watcher in monitor.py.

Nothing is inferred: levels are the government's own. A failed source keeps its last good reading,
with the date it was read, and records the error.
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / 'data' / 'advice.json'
UA = {'User-Agent': 'RaceSignal/1.0 (https://github.com/Froyo32/racesignal)', 'Accept': 'application/json, text/html'}
HOSTS = {'hkir': ('Hong Kong', 'HK'), 'pegasus': ('United States', 'US'), 'saudi': ('Saudi Arabia', 'SA'),
         'cheltenham': ('United Kingdom', 'GB'), 'dubai': ('United Arab Emirates', 'AE'), 'national': ('United Kingdom', 'GB')}
AIRSPACE = {'saudi': r'saudi', 'dubai': r'persian gulf|emirates'}
AU = {'exercise normal safety precautions': 1, 'exercise a high degree of caution': 2, 'reconsider your need to travel': 3, 'do not travel': 4}
CA = {0: (1, 'Take normal security precautions'), 1: (2, 'Exercise a high degree of caution'), 2: (3, 'Avoid non-essential travel'), 3: (4, 'Avoid all travel')}
MIN_HOURS = 5
# Japan: 4-digit country code, Japanese name (checked against the file) and the name of the area the course is in.
JP = {'hkir': ('0852', '香港', None), 'pegasus': ('1000', 'アメリカ', None), 'saudi': ('0966', 'サウジアラビア', 'リヤド州'),
      'cheltenham': ('0044', '英国', None), 'dubai': ('0971', 'アラブ首長国連邦', None), 'national': ('0044', '英国', None)}
# Japan's four steps against the shared scale here: its Level 3 already means stop all travel.
JP_LEVEL = {0: (1, 'No travel warning in force'), 1: (2, 'Level 1 of 4: exercise caution'), 2: (3, 'Level 2 of 4: avoid non-essential travel'),
            3: (4, 'Level 3 of 4: do not travel'), 4: (4, 'Level 4 of 4: evacuate, do not travel')}


def get(url, tries=2):
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=45) as r:
                return r.read().decode('utf-8', 'replace')
        except TimeoutError:
            if n == tries - 1: raise


def norm(name):
    return re.sub(r'[^a-z ]', '', re.sub(r'^the |\(.*?\)', '', name.lower())).strip()


def parse_us(raw):
    out = {}
    for x in json.loads(raw):
        m = re.match(r'(.+?)\s*[-–]+\s*Level (\d):?\s*(.+)', x.get('Title', ''))
        if m: out[norm(m[1])] = dict(level=int(m[2]), text=m[3].strip(), updated=(x.get('Updated') or x.get('Published') or '')[:10], url=x.get('Link'))
    return out


def parse_au(raw):
    out = {}
    for x in json.loads(raw):
        t = html.unescape(re.sub(r'<[^>]+>', '', x.get('field_overall_advice_level') or '')).strip(); d = re.search(r'\d{4}-\d\d-\d\d', x.get('changed') or '')
        if t: out[norm(html.unescape(x.get('title', '')))] = dict(level=AU.get(t.lower()), text=t, updated=d[0] if d else None, url=x.get('field_url'))
    return out


def parse_ca(raw):
    out = {}
    j = json.loads(raw); rows = j.get('data', j)
    for code, x in (rows.items() if isinstance(rows, dict) else ((r.get('country-iso'), r) for r in rows)):
        if not isinstance(x, dict): continue
        e = x.get('eng') or {}; st = x.get('advisory-state'); name = e.get('name') or x.get('country-eng') or ''
        try: level, label = CA[int(st)]
        except (KeyError, TypeError, ValueError): continue
        d = x.get('date-published') or {}; d = d.get('date') if isinstance(d, dict) else d
        slug = e.get('url-slug')
        out[norm(name)] = dict(level=level, text=label, regional=bool(x.get('has-regional-advisory')), updated=str(d or '')[:10] or None,
                               url=f'https://travel.gc.ca/destinations/{slug}' if slug else 'https://travel.gc.ca/travelling/advisories')
    return out


def tag(raw, name):
    m = re.search(rf'<{name}>(.*?)</{name}>', raw, re.S)
    return html.unescape(re.sub(r'<!\[CDATA\[|\]\]>', '', m[1])).strip() if m else ''


def area_level(text, area):
    """Level Japan gives one area. The notice lists areas on one line and their level on the next."""
    names = ''
    for part in re.split(r'(レベル\s*[1-4１-４])', text):
        m = re.match(r'レベル\s*([1-4１-４])', part)
        if m:
            if area in names: return int(m[1])
            names = ''
        else: names = part.rsplit('。', 1)[-1] if '●' not in part else part[part.index('●'):]
    return None


def parse_jp(raw, country, area=None):
    head = raw[:raw.find('<wideareaSpot>')] if '<wideareaSpot>' in raw else raw
    if country not in head: raise ValueError(f'file is not for {country}')
    if 'riskLevel1' not in head: raise ValueError('no risk levels in file')
    if not re.search(r'<risk\w*date[^>]*>', head, re.I): print('Japan fields:', sorted(set(re.findall(r'<(\w+)>', head)))[:40])
    flags = [n for n in (4, 3, 2, 1) if tag(head, f'riskLevel{n}') in ('1', 'Y')]
    here = area_level(tag(head, 'riskSubText') or tag(head, 'riskLead'), area) if area and flags else None
    own = here or (flags[0] if flags else 0); level, text = JP_LEVEL[own]
    if here: text += ' (Riyadh province)'
    d = re.match(r'(\d{4})[/-](\d\d)[/-](\d\d)', next(iter(re.findall(r'<risk\w*date[^>]*>\s*([^<]+)', head, re.I)), '').strip())
    return dict(level=level, text=text, own_level=own, regional=not here and len(flags) > 1, updated='-'.join(d.groups()) if d else None,
                url=(tag(head, 'riskUrl') or 'https://www.anzen.mofa.go.jp/').replace('http://', 'https://'))


def iso(d):
    return '-'.join(reversed(d.split('/')))


def parse_easa(raw):
    """Active bulletins: subject, number, last revision and expiry."""
    links = {re.sub(r'[^a-z0-9]', '', h.lower().rsplit('/', 1)[-1]): h for h in re.findall(r'href="([^"]*/czibs/[^"#]+)"', raw)}
    t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', raw)))
    out = []
    D = r'(\d\d/\d\d/\d{4})'
    for m in re.finditer(D + r'\s+(?:' + D + r'\s+)?' + D + r'\s+((?:(?!\d\d/\d\d/\d{4}).){4,200}?)\s+((?:CZIB-)?20\d\d-\d+(?:[- ]?R\d+)?)\s+Status:\s*(\w+)', t):
        issued, revised, until, subject, num, status = m.groups()
        if status.lower() != 'active': continue
        h = links.get(re.sub(r'[^a-z0-9]', '', num.lower())) or '/en/domains/air-operations/czibs'
        out.append(dict(subject=subject.strip(), number=num, issued=iso(issued), revised=iso(revised or issued), until=iso(until), url=h if h.startswith('http') else 'https://www.easa.europa.eu' + h))
    return out


FEEDS = {'us': ('United States', 'https://cadataapi.state.gov/api/TravelAdvisories', parse_us),
         'ca': ('Canada', 'https://data.international.gc.ca/travel-voyage/index-alpha-eng.json', parse_ca)}


def main():
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0); old = json.loads(OUT.read_text()) if OUT.exists() else {}
    if old.get('collected') and all('jp' in m['governments'] and (m['governments']['jp'].get('updated') or m['governments']['jp'].get('own_level') == 0) for m in old['meetings'].values()) and '--force' not in sys.argv and not old.get('errors') and now - dt.datetime.fromisoformat(old['collected']) < dt.timedelta(hours=MIN_HOURS):
        manual = json.loads((ROOT / 'data' / 'advice_manual.json').read_text())
        if all(old['meetings'][r]['governments'].get(k, {}).get('read') == x['read'] and old['meetings'][r]['governments'][k]['level'] == x['level'] for k, m in manual.items() for r, x in m['meetings'].items()):
            print('Advice is recent'); return 0
    res = dict(collected=now.isoformat(), meetings={k: dict(country=v[0], governments={}) for k, v in HOSTS.items()}, airspace={}, errors=[])
    for key, (gov, url, parse) in FEEDS.items():
        try:
            rows = parse(get(url))
            if len(rows) < 50: raise ValueError(f'only {len(rows)} countries read')
        except Exception as e:
            res['errors'].append(f'{gov}: {type(e).__name__}: {e}'[:200]); rows = None
        for rid, (country, _) in HOSTS.items():
            if country == gov: continue
            hit = (rows or {}).get(norm(country)) or next((v for k, v in (rows or {}).items() if k.startswith(norm(country) + ' ')), None)
            if hit: res['meetings'][rid]['governments'][key] = dict(hit, name=gov, read=now.date().isoformat())
            else:
                prev = ((old.get('meetings') or {}).get(rid, {}).get('governments') or {}).get(key)
                if prev: res['meetings'][rid]['governments'][key] = prev
                if rows is not None: res['errors'].append(f'{gov}: nothing found for {country}')
    for rid, (code, country, area) in JP.items():
        try: res['meetings'][rid]['governments']['jp'] = dict(parse_jp(get(f'https://www.ezairyu.mofa.go.jp/opendata/country/{code}A.xml'), country, area), name='Japan', read=now.date().isoformat())
        except Exception as e:
            res['errors'].append(f'Japan {rid}: {type(e).__name__}: {e}'[:200])
            prev = ((old.get('meetings') or {}).get(rid, {}).get('governments') or {}).get('jp')
            if prev: res['meetings'][rid]['governments']['jp'] = prev
    manual = json.loads((ROOT / 'data' / 'advice_manual.json').read_text())
    for key, m in manual.items():
        for rid, x in m['meetings'].items(): res['meetings'][rid]['governments'][key] = dict(x, name=m['name'], by_hand=True)
    try:
        bulletins = parse_easa(get('https://www.easa.europa.eu/en/domains/air-operations/czibs'))
        if not bulletins: raise ValueError('no active bulletins read')
        for rid, pat in AIRSPACE.items():
            res['airspace'][rid] = [dict(b, read=now.date().isoformat()) for b in bulletins if re.search(pat, b['subject'], re.I)]
    except Exception as e:
        res['errors'].append(f'EASA: {type(e).__name__}: {e}'[:200]); res['airspace'] = old.get('airspace', {})
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1) + '\n')
    print(json.dumps(res)[:3000])
    return 0


if __name__ == '__main__':
    sys.exit(main())
