#!/usr/bin/env python3
"""RaceSignal collector and site builder.

Standard library only: no API keys, no paid services. Run `python3 monitor.py`
to collect headlines and forecasts, or `python3 monitor.py --offline` to rebuild
the site from the research files without network calls.
"""
import html as html_lib, email.utils, xml.etree.ElementTree as ET, urllib.error, argparse, datetime as dt, hashlib, json, math, pathlib, re, time, urllib.request, urllib.parse, concurrent.futures
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent
UTC = dt.timezone.utc

# Time zone used to show times and judge "same day" in each monitoring market.
MARKET_TZ = {
    'UK': 'Europe/London', 'Ireland': 'Europe/Dublin', 'US': 'America/New_York',
    'Hong Kong': 'Asia/Hong_Kong', 'Japan': 'Asia/Tokyo', 'Saudi Arabia': 'Asia/Riyadh',
    'UAE': 'Asia/Dubai', 'Australia': 'Australia/Sydney',
}


def read(name): return json.loads((ROOT / 'data' / name).read_text())
def iso(): return dt.datetime.now(UTC).isoformat(timespec='seconds')
def url_ok(url): return isinstance(url, str) and urllib.parse.urlsplit(url).scheme in ('https', 'http') and bool(urllib.parse.urlsplit(url).netloc)


def fetch(base, params):
    url = base + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'User-Agent': 'RaceSignalPrototype/2.0', 'Accept': 'application/json'})
    with urllib.request.urlopen(req, timeout=20) as r:
        body = r.read(2_000_000)
    try: return json.loads(body)
    except ValueError: raise ValueError('Not JSON: ' + body[:140].decode('utf-8', 'replace').strip())


def day(value): return dt.date.fromisoformat(value)
def local_date(now, race): return now.astimezone(ZoneInfo(race['timezone'])).date()
def days_until(now, race): return (day(race['start']) - local_date(now, race)).days
def parse(ts): return dt.datetime.fromisoformat(ts)


# ---------------------------------------------------------------- scoring

def factor_weight(f):
    """Chance-weighted severity of one factor, 0 to 0.8.
    Impact is squared so a likely-but-minor factor (4 x 2) weighs far less than
    a possible-but-serious one (3 x 5)."""
    l, i = int(f['likelihood']), int(f['impact'])
    if not (1 <= l <= 5 and 1 <= i <= 5): raise ValueError('Likelihood and impact must be 1-5')
    return 0.8 * (l / 5) * (i / 5) ** 2


def combine(factors):
    """Combine factors like independent events: 100 * (1 - product(1 - w)).
    Several moderate factors add up, but the score can never pass 100."""
    p = 1.0
    for f in factors: p *= 1 - factor_weight(f)
    return round(100 * (1 - p))


def band(score, kind='risk'):
    names = ('Severe', 'High', 'Moderate', 'Low') if kind == 'risk' else ('Strong', 'Good', 'Modest', 'Thin')
    return names[0] if score >= 70 else names[1] if score >= 50 else names[2] if score >= 30 else names[3]


def assess(entry):
    risks = [f for f in entry['factors'] if f['type'] == 'risk']
    opps = [f for f in entry['factors'] if f['type'] == 'opportunity']
    r, o = combine(risks), combine(opps)
    top = sorted(entry['factors'], key=factor_weight, reverse=True)
    return dict(risk=r, opportunity=o, net=o - r, risk_band=band(r), opportunity_band=band(o, 'opportunity'),
                top_risk=next((f['title'] for f in top if f['type'] == 'risk'), None),
                top_opportunity=next((f['title'] for f in top if f['type'] == 'opportunity'), None))


# ---------------------------------------------------------------- clashes

def overlap(a, b, c, d):
    vals = [parse(x) for x in (a, b, c, d)]
    if any(v.tzinfo is None for v in vals) or vals[1] <= vals[0] or vals[3] <= vals[2]:
        raise ValueError('Require valid timezone-aware windows')
    return max(0, (min(vals[1], vals[3]) - max(vals[0], vals[2])).total_seconds() / 60)


def clashes(races, fixtures):
    """Compare each race's feature window with competing fixtures in shared markets.
    Same-day checks use the market's own clock, not the venue's."""
    out = []
    for r in races:
        w = r.get('window') or {}
        if not (w.get('start') and w.get('end')): continue
        rs, re_ = parse(w['start']), parse(w['end'])
        race_days = {day(r['start']) + dt.timedelta(days=n) for n in range((day(r['end']) - day(r['start'])).days + 1)}
        for f in fixtures:
            shared = [m for m in f['markets'] if m in r['markets']]
            if not shared: continue
            fs, fe = parse(f['start']), parse(f['end'])
            if f.get('kind') == 'cultural':
                venue_tz = ZoneInfo(r['timezone'])
                span = {fs.astimezone(venue_tz).date() + dt.timedelta(days=n) for n in range(max(1, (fe - fs).days))}
                gap = min(abs((d - x).days) for d in race_days for x in span)
                if gap > 3: continue
                status = 'Cultural date' if gap == 0 else 'Cultural date nearby'
                out.append(dict(race_id=r['id'], fixture_id=f['id'], markets=shared, overlap_minutes=None, status=status, gap_days=gap,
                                estimated=f.get('timing') != 'confirmed' or not w.get('confirmed')))
                continue
            mins = overlap(w['start'], w['end'], f['start'], f['end'])
            gaps = []
            for m in shared:
                tz = ZoneInfo(MARKET_TZ.get(m, 'UTC'))
                gaps.append(abs((fs.astimezone(tz).date() - rs.astimezone(tz).date()).days))
            gap = min(gaps)
            if fs.astimezone(ZoneInfo(r['timezone'])).date() in race_days: gap = 0
            if mins > 0: status = 'Overlap'
            elif gap == 0: status = 'Same day'
            elif gap == 1: status = 'Adjacent day'
            else: continue
            between = None
            if mins == 0 and gap == 0 and fs.date() == rs.date():
                between = round(min(abs((fs - re_).total_seconds()), abs((rs - fe).total_seconds())) / 60)
            out.append(dict(race_id=r['id'], fixture_id=f['id'], markets=shared, overlap_minutes=round(mins), status=status, gap_days=gap,
                            minutes_apart=between, estimated=f.get('timing') != 'confirmed' or not w.get('confirmed')))
    return out


# ---------------------------------------------------------------- news

def classify(title, regional=False):
    t = title.lower()
    if regional or re.search(r'\b(drone|missile|houthi|attack|strike|airspace|evacuat\w*|travel advice)\b', t):
        return 'Geopolitical', 'Review', 'Check distance from the venue, affected routes and whether official advice has changed. A headline alone does not confirm disruption.'
    if re.search(r'\b(cancel(?:led|ed|lation)|postpon(?:ed|ement)|abandon(?:ed|ment)|suspend(?:ed|sion)|inspection|relocat\w*)\b', t):
        return 'Race operations', 'Review', 'Possible operational change. Verify the meeting and date with the organiser before escalating.'
    if re.search(r'\b(broadcast|broadcaster|television|streaming|media rights|coverage|viewers)\b', t):
        return 'Broadcast', 'Review', 'Check for distribution or scheduling implications.'
    if re.search(r'\b(weather|storm|flood|heat|frost|rain|typhoon|waterlogged)\b', t):
        return 'Weather', 'Review', 'Check official warnings and racecourse updates; a headline cannot establish race risk.'
    if re.search(r'\b(confirmed|entries|entry|runner|runners|jockey|retire\w*|tickets|perform|favourite|favorite)\b', t):
        return 'Field', 'Info', 'Review for editorial or promotional use.'
    return 'Race news', 'Info', 'Read the original to judge relevance; no impact inferred.'


def articles(race, regional=False):
    q = race['region_query' if regional else 'query']; cfg = read('config.json')
    result = fetch('https://api.gdeltproject.org/api/v2/doc/doc', dict(query=q, mode='ArtList', format='json', timespan=cfg['news_lookback'], maxrecords=cfg['max_news_per_query'], sort='DateDesc'))
    if not isinstance(result.get('articles'), list): raise ValueError('Unexpected GDELT response')
    return parse_articles(race, result['articles'], regional)


def parse_articles(race, items, regional=False):
    out = []
    for a in items:
        title = str(a.get('title', '')).strip()[:350]; url = a.get('url', ''); seen = str(a.get('seendate', ''))
        if not title or not url_ok(url): continue
        try: stamp = dt.datetime.strptime(seen, '%Y%m%dT%H%M%SZ').date().isoformat()
        except ValueError: stamp = 'Unknown'
        cat, p, imp = classify(title, regional)
        key = hashlib.sha256((race['id'] + '|' + re.sub(r'\W+', ' ', title.lower()).strip()).encode()).hexdigest()[:20]
        out.append(dict(id=key, race_id=race['id'], category=cat, priority=p, title=title, fact='Indexed headline: ' + title, implication=imp, source=url,
                        publisher=a.get('domain') or urllib.parse.urlsplit(url).netloc, date=stamp, evidence='GDELT index date; headline only, unverified', origin='GDELT', collected_at=iso()))
    return out


# Title patterns used to assign a combined search's results to a meeting.
EVENT_MATCH = {'hkir': r'hong kong international|ka ying|sha tin|hkir', 'pegasus': r'pegasus world cup|gulfstream',
               'saudi': r'saudi cup|king abdulaziz racecourse', 'cheltenham': r'cheltenham', 'dubai': r'dubai world cup|meydan',
               'national': r'grand national|aintree'}
REGION_MATCH = {'hkir': r'hong kong|sha tin', 'pegasus': r'gulfstream|hallandale|south florida', 'saudi': r'saudi|riyadh|houthi',
                'cheltenham': r'cheltenham|gloucestershire', 'dubai': r'dubai|emirates|\buae\b', 'national': r'aintree|liverpool|merseyside'}


EVENT_QUERY = '("Hong Kong International Races" OR "Ka Ying Rising" OR "Pegasus World Cup" OR "Saudi Cup" OR "Cheltenham Festival" OR "Dubai World Cup" OR "Grand National" OR Meydan OR Aintree) sourcelang:english'
REGION_QUERY = '(Riyadh OR Dubai OR "Sha Tin" OR Cheltenham OR Aintree OR "Gulfstream Park") (drone OR missile OR Houthi OR flooding OR typhoon OR "flight cancellations" OR "airspace" OR "rail strike") sourcelang:english'


def fetch_retry(base, params, tries=3, wait=30):
    """GDELT allows about one request every five seconds and often answers shared
    cloud runners with HTTP 429, so back off and retry a few times."""
    for n in range(tries):
        try: return fetch(base, params)
        except urllib.error.HTTPError as e:
            if e.code != 429 or n == tries - 1: raise
            time.sleep(wait * (n + 1))


def headlines(races, regional=False):
    """One combined GDELT search for all meetings (or all venue regions), split back out by title."""
    cfg = read('config.json'); match = REGION_MATCH if regional else EVENT_MATCH
    # GDELT rejects nested brackets, so build flat OR groups.
    q = REGION_QUERY if regional else EVENT_QUERY
    result = fetch_retry('https://api.gdeltproject.org/api/v2/doc/doc', dict(query=q, mode='ArtList', format='json', timespan=cfg['news_lookback'], maxrecords=75, sort='DateDesc'))
    if not isinstance(result.get('articles'), list): raise ValueError('Unexpected GDELT response')
    out = []
    for a in result['articles']:
        title = str(a.get('title', '')).strip()[:350]
        rid = next((r['id'] for r in races if re.search(match.get(r['id'], '$^'), title, re.I)), None)
        if rid: out.extend(parse_articles(next(r for r in races if r['id'] == rid), [a], regional))
    return out


NEWS_TERMS = {'hkir': '"Hong Kong International Races" OR "Ka Ying Rising" OR "Hong Kong Cup"', 'pegasus': '"Pegasus World Cup"',
              'saudi': '"Saudi Cup"', 'cheltenham': '"Cheltenham Festival" OR "Cheltenham Gold Cup"', 'dubai': '"Dubai World Cup" OR "Dubai Racing Carnival" OR "Meydan racecourse"',
              'national': '"Grand National" Aintree'}


RACING_WORDS = re.compile(r'\b(rac\w*|horse\w*|jockey\w*|trainer\w*|stakes|derby|handicap|gold cup|sprint|vase|mile|carnival|festival|chase|hurdle|novice|ride|rider|stud|thoroughbred|g1|grade 1|group 1|furlong\w*|gallop\w*|world cup|grand national|ka ying|winner|odds|tipster|tips|nap)\b', re.I)


RACING_PLACES = re.compile(r'\b(gulfstream|hkir|sha tin|happy valley|ballydoyle|aintree|cheltenham|meydan|pegasus|riyadh racing|king abdulaziz|longines|g[123]|gi{1,3}|grade [123]|group [123])\b', re.I)
OFF_TOPIC = re.compile(r'\b(premier league|arsenal|man city|manchester|football|soccer|league round|free zone|cricket|boxing|orchestra|benidorm|film|actor)\b', re.I)
# Old results pages, index pages and promos that news search re-surfaces with a fresh date.
JUNK = re.compile(r'(live results|previous winners|race history|racecards? (?:&|and) free bets|free bets|sweepstake kit|news, tips, results|pictures and news|\bpage \d+\b|^save on )', re.I)
PROMO = re.compile(r'(breakfast|hospitality|networking|afternoon tea|conference|exhibition|wedding|christmas part|supper|book now|gift)', re.I)
HORSE_NAMES = None


def resurfaced(title):
    return any(x['match'] in title.lower() for x in read('resurfaced.json'))


def stale_year(title, today=None):
    """True when a headline is about a past season only, e.g. 'Gold Cup 2023 LIVE RESULTS'."""
    y = (today or dt.date.today()).year; ys = [int(x) for x in re.findall(r'\b(20[0-3]\d)\b', title)]
    return bool(ys) and max(ys) < y


def racing_headline(title):
    global HORSE_NAMES
    if HORSE_NAMES is None:
        names = [h['name'] for h in read('horses.json') if any(p['status'] != 'out' for p in h.get('plans', []))]  # 'Magnitude' matched earthquakes
        HORSE_NAMES = re.compile('|'.join(re.escape(n) for n in names), re.I) if names else re.compile('$^')
    if len(title.split()) < 4 or OFF_TOPIC.search(title) or JUNK.search(title) or stale_year(title): return False
    return bool(RACING_WORDS.search(title) or RACING_PLACES.search(title) or HORSE_NAMES.search(title))


# Plain search words: Google's feed silently returns nothing for nested brackets.
REGION_TERMS = {'saudi': 'Riyadh missile OR drone OR airspace', 'dubai': 'Dubai missile OR drone OR airspace OR flooding'}


def regional_news(race, days=3):
    """Security and travel headlines near a venue. Kept apart from racing news and always marked unverified."""
    return [dict(a, category='Geopolitical', priority='Review', origin='Regional news', implication=classify(a['title'], True)[2])
            for a in google_news(race, days, REGION_TERMS[race['id']], lambda t: bool(re.search(REGION_MATCH[race['id']], t, re.I)) and not stale_year(t) and not re.search(r'drone shows?\b|fireworks|shopping', t, re.I))][:12]


def google_news(race, days=7, terms=None, keep=None):
    """Recent headlines for one meeting from the Google News RSS search feed (no key needed)."""
    q = f"{terms} when:{days}d" if terms else f"({NEWS_TERMS.get(race['id'], race['name'])}) when:{days}d"
    url = 'https://news.google.com/rss/search?' + urllib.parse.urlencode(dict(q=q, hl='en-GB', gl='GB', ceid='GB:en'))
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 RaceSignalPrototype/2.1'})
    with urllib.request.urlopen(req, timeout=20) as r: root = ET.fromstring(r.read(3_000_000))
    out = []
    for item in root.iter('item'):
        title = (item.findtext('title') or '').strip(); link = (item.findtext('link') or '').strip()
        src = item.find('source'); publisher = (src.text if src is not None and src.text else '').strip()
        src_url = src.get('url', '') if src is not None else ''
        if publisher and title.endswith(' - ' + publisher): title = title[: -len(publisher) - 3].strip()
        if not title or not url_ok(link) or not (keep or racing_headline)(title): continue
        try: stamp = email.utils.parsedate_to_datetime(item.findtext('pubDate')).date().isoformat()
        except Exception: stamp = 'Unknown'
        cat, p, imp = classify(title)
        key = hashlib.sha256((race['id'] + '|' + re.sub(r'\W+', ' ', title.lower()).strip()).encode()).hexdigest()[:20]
        out.append(dict(id=key, race_id=race['id'], category=cat, priority=p, title=title[:350], fact='', implication=imp, source=link, source_domain=urllib.parse.urlsplit(src_url).netloc, publisher=publisher or 'Google News',
                        date=stamp, evidence='Google News search result; headline only, unverified', origin='Google News', collected_at=iso()))
    return out[:15]


# ---------------------------------------------------------------- source tiers and story grouping

def host(url):
    h = urllib.parse.urlsplit(url or '').netloc.lower().split(':')[0]
    return h[4:] if h.startswith('www.') else h


def tier_of(item, cfg=None):
    """1 official, 2 specialist racing press, 3 general media, 4 unrated."""
    cfg = cfg or read('sources.json')
    for h in (item.get('source_domain') or '', host(item.get('source'))):
        h = h.lower().removeprefix('www.')
        if not h or h == 'news.google.com': continue
        for n, key in ((1, 'official'), (2, 'racing'), (3, 'general')):
            if any(h == d or h.endswith('.' + d) for d in cfg[key]): return n
    return cfg['publishers'].get(item.get('publisher', ''), 4)


STOP = set('the a an and or of to in on at for with by from as is are was be after before over into his her their its new says said will can could may than more up out ahead set his this that it'.split())


def tokens(title):
    return {w for w in re.findall(r"[a-z0-9']+", title.lower()) if len(w) > 2 and w not in STOP}


def group_stories(items, days=5, today=None, threshold=0.45):
    """Cluster near-duplicate headlines about the same meeting. Each story lists the best
    source first (lowest tier, then earliest), so ten outlets on one trial show as one item."""
    today = today or dt.date.today()
    cut = (today - dt.timedelta(days=days)).isoformat()
    pool = [a for a in items if a.get('date', '') >= cut and a.get('date') != 'Unknown' and 'checked date' not in (a.get('evidence') or '')]
    stories = []
    for a in sorted(pool, key=lambda x: (x.get('tier', 4), x.get('date', ''))):
        t = tokens(a['title'])
        for st in stories:
            if st['race_id'] != a.get('race_id'): continue
            u = st['_tok']
            if t and len(t & u) / len(t | u) >= threshold:
                st['members'].append(a['id']); st['_tok'] = u | t; st['latest'] = max(st['latest'], a.get('date', '')); break
        else:
            stories.append(dict(id='story-' + a['id'], race_id=a.get('race_id'), lead=a['id'], members=[a['id']], latest=a.get('date', ''), _tok=t))
    for st in stories: st.pop('_tok')
    return sorted(stories, key=lambda s: s['latest'], reverse=True)


# ---------------------------------------------------------------- page watchers

def fetch_text(url, limit=3_000_000):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (RaceSignal page watcher)', 'Accept': 'text/html,application/json'})
    with urllib.request.urlopen(req, timeout=25) as r: return r.read(limit).decode('utf-8', 'replace')


def page_links(html, base):
    """Visible link texts of five or more words: on news pages these are the headlines."""
    out = {}
    for href, inner in re.findall(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', html, re.I | re.S):
        text = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', inner)).strip()
        text = re.sub(r'&amp;', '&', text); text = re.sub(r'&#0?39;|&rsquo;|&lsquo;', "'", text); text = re.sub(r'&[a-z]+;', ' ', text).strip()
        if len(text.split()) < 5 or len(text) > 200: continue
        url = urllib.parse.urljoin(base, href)
        if url_ok(url): out.setdefault(text, url)
    return out


def advice_lines(data):
    """The exact 'all travel to ...' and 'all but essential travel to ...' lines from a GOV.UK travel advice page."""
    out = []
    for part in (data.get('details') or {}).get('parts') or []:
        body = part.get('body') or ''
        if not isinstance(body, str): body = ' '.join(b.get('content', '') for b in body if isinstance(b, dict))
        for li in re.findall(r'<li[^>]*>(.*?)</li>', body, re.S):
            t = re.sub(r'\s+', ' ', html_lib.unescape(re.sub(r'<[^>]+>', '', li))).strip()
            if re.match(r'all (but essential )?travel to ', t, re.I) and t not in out and len(t) < 220: out.append(t)
    return out[:8]


def check_watch(w, prev, today):
    """Return (new_state, alerts). The first successful check only records a baseline."""
    alerts = []
    if w['kind'] == 'govuk':
        data = json.loads(fetch_text(w['url']))
        stamp = data.get('public_updated_at') or data.get('updated_at')
        note = (data.get('details') or {}).get('change_description') or data.get('change_note') or 'Page updated.'
        lines = advice_lines(data)
        state = dict(key=stamp, note=note.strip(), advice=lines, alert_status=(data.get('details') or {}).get('alert_status') or [], checked_at=iso(), ok=True)
        if 'advice' in prev and (lines != prev['advice'] or state['alert_status'] != prev.get('alert_status')):
            alerts.append(dict(id=f"watch-{w['id']}-level-{today}", watch_id=w['id'], race_id=w['race_id'], category='Geopolitical', priority='Critical',
                               title=f"{w['name']}: the areas covered have changed", fact='Now: ' + ('; '.join(lines) or 'no areas listed') + '.', implication='The areas listed on the official page changed. Read it, then apply any matching forecast trigger today.',
                               source=w['page'], publisher='FCDO', date=today, evidence='Official page change detected automatically', origin='Page watch', tier=1))
        if prev.get('key') and stamp and stamp != prev.get('key'):
            alerts.append(dict(id=f"watch-{w['id']}-{stamp[:19]}", watch_id=w['id'], race_id=w['race_id'], category='Geopolitical', priority=w['priority'],
                               title=f"{w['name']} changed", fact=f"Updated {stamp[:10]}: {note.strip()}", implication='Official advice changed. Read the full page and recheck the travel factor in the dossier.',
                               source=w['page'], publisher='FCDO', date=stamp[:10], evidence='Official page change detected automatically', origin='Page watch', tier=1))
        return state, alerts
    links = page_links(fetch_text(w['url']), w['url'])
    seen = set(prev.get('items', []))
    state = dict(items=sorted(set(links) | seen)[-400:], checked_at=iso(), ok=True, count=len(links))
    if prev.get('items'):
        for text in [t for t in links if t not in seen and not PROMO.search(t)][:6]:
            alerts.append(dict(id='watch-' + hashlib.sha256((w['id'] + text).encode()).hexdigest()[:18], watch_id=w['id'], race_id=w['race_id'], category='Organiser', priority=w['priority'],
                               title=text, fact=f"New on {w['name']}.", implication='New item on an official page. Open it to see whether it changes fields, times or the meeting itself.',
                               source=links[text], publisher=w['name'], date=today, evidence='Official page change detected automatically', origin='Page watch', tier=1))
    return state, alerts


def advice_alerts(prev, cur, today):
    """Raise an alert when any government moves its level, or an airspace warning appears, changes date or ends."""
    out = []
    def add(rid, key, title, fact, url, publisher):
        out.append(dict(id=f'watch-{key}-{today}', watch_id=key, race_id=rid, category='Geopolitical', priority='Critical', title=title, fact=fact,
                        implication='Official advice changed. Check who it affects: horses, staff and guests travel under their own government\'s advice.',
                        source=url, publisher=publisher, date=today, evidence='Official page change detected automatically', origin='Page watch', tier=1))
    for rid, m in (cur.get('meetings') or {}).items():
        was = ((prev.get('meetings') or {}).get(rid) or {}).get('governments') or {}
        for k, g in m['governments'].items():
            o = was.get(k)
            if o and o.get('level') and g.get('level') and o['level'] != g['level']:
                add(rid, f'advice-{k}-{rid}', f"{g['name']} {'raises' if g['level'] > o['level'] else 'lowers'} its advice for {m['country']}", f"Now level {g['level']} of 4: {g['text']}. It was level {o['level']}: {o['text']}.", g['url'], g['name'] + ' government')
    if prev.get('airspace') and cur.get('airspace'):
        for rid, bs in cur['airspace'].items():
            old = {b['subject']: b for b in prev['airspace'].get(rid, [])}; new = {b['subject']: b for b in bs}
            for n, b in new.items():
                if n not in old: add(rid, f'easa-{rid}-new', f'New European airspace warning: {n}', f"{b['number']}, valid until {b['until']}.", b['url'], 'EASA')
                elif old[n]['until'] != b['until']: add(rid, f'easa-{rid}-dates', f'European airspace warning extended or changed: {n}', f"Now valid until {b['until']}. It was {old[n]['until']}.", b['url'], 'EASA')
            for n, b in old.items():
                if n not in new: add(rid, f'easa-{rid}-ended', f'European airspace warning no longer listed: {n}', f"{b['number']} has left the active list.", b['url'], 'EASA')
    return out


# ---------------------------------------------------------------- history
def history_view():
    """Everything the Archive tab needs, read from data/history. Validation lives in scripts/build_db.py."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('build_db', ROOT / 'scripts' / 'build_db.py'); bd = importlib.util.module_from_spec(spec); spec.loader.exec_module(bd)
    eds = bd.load('editions.json'); au = bd.load('audiences.json'); bc = bd.load('broadcasts.json'); ind = bd.load('indicators.json')
    wx = bd.load('weather.json', {}); fb = bd.load('clashes_auto.json', {})
    return dict(editions=eds, audiences=au, broadcasts=bc, clashes=bd.load('clashes.json'), disruptions=bd.load('disruptions.json'), indicators=ind,
                weather=wx, fixtures={k: v.get('matches', []) for k, v in fb.items()}, gaps=bd.gaps(eds, wx, bc, au, fb, ind),
                interest=bd.load('interest.json', {}), japan=bd.load('japan_betting.json', {}), problems=bd.validate(), collect=bd.load('collect_log.json', {}))


# ---------------------------------------------------------------- forecasts, fields, value map, exports
def forecast_view(fcs, today=None):
    """Current probability, movement and score for every forecast."""
    today = today or dt.date.today(); out = []
    for f in fcs:
        h = sorted(f['history'], key=lambda x: x['date']); cur = h[-1]['p']
        week = [x for x in h if (today - day(x['date'])).days >= 7]
        brier = base_brier = None
        if f.get('outcome') is not None:
            o = 1 if f['outcome'] else 0
            brier = round((cur / 100 - o) ** 2, 4); base_brier = round((f['base']['p'] / 100 - o) ** 2, 4)
        out.append(dict(f, p=cur, first=h[0]['p'], change_7d=(cur - week[-1]['p']) if week else None, brier=brier, base_brier=base_brier))
    res = [x for x in out if x['brier'] is not None]
    score = dict(resolved=len(res), brier=round(sum(x['brier'] for x in res) / len(res), 4) if res else None,
                 base_brier=round(sum(x['base_brier'] for x in res) / len(res), 4) if res else None,
                 bins=[dict(lo=lo, hi=lo + 20, n=len(b), hit=sum(1 for x in b if x['outcome'])) for lo in range(0, 100, 20)
                       for b in [[x for x in res if lo <= x['p'] < lo + 20 or (lo == 80 and x['p'] == 100)]]])
    return dict(items=out, score=score)


MARKET_NAMES = {'UK': ('united kingdom', 'uk ', 'uk and', 'britain'), 'Ireland': ('ireland',), 'US': ('united states',), 'Japan': ('japan',), 'Hong Kong': ('hong kong',),
                'Australia': ('australia',), 'France': ('france',), 'Saudi Arabia': ('saudi',), 'UAE': ('mena', 'uae', 'united arab emirates')}


def slot(local):
    h = local.hour; wk = local.weekday() >= 5
    if 5 <= h < 9: return 'Early morning'
    if h >= 23 or h < 5: return 'Overnight'
    if wk or h >= 18: return 'Prime'
    return 'Working hours'


def value_map(races, fields, hist, fixtures):
    """Per meeting and market: local time, home runners, last broadcaster, last audience, same-window clashes. Facts only, no invented score."""
    from zoneinfo import ZoneInfo
    out = {}
    eds = {e['id']: e for e in hist['editions']}
    for r in races:
        st = dt.datetime.fromisoformat(r['window']['start']); en = dt.datetime.fromisoformat(r['window']['end'])
        latest_field = next((e for e in sorted(fields, key=lambda e: -e['edition']) if e['race_id'] == r['id']), None)
        by = {}
        if latest_field:
            for s in latest_field['stages']:
                by.update(s.get('by_country') or {})
        past = sorted([e for e in hist['editions'] if e['race_id'] == r['id']], key=lambda e: -e['year'])
        rows = []
        for m in r.get('markets', []):
            tz = MARKET_TZ.get(m)
            loc = st.astimezone(ZoneInfo(tz)) if tz else None; loc_end = en.astimezone(ZoneInfo(tz)) if tz else None
            keys = MARKET_NAMES.get(m, (m.lower(),))
            bc = None
            for e in past:
                for b in hist['broadcasts']:
                    if b['edition_id'] != e['id']: continue
                    names = [p['name'] for p in b.get('partners', []) if any(k in (p.get('market') or '').lower() for k in keys)]
                    if names: bc = dict(edition=e['year'], names=names, source=b['source']); break
                if bc: break
            au = None
            for e in past:
                xs = [a for a in hist['audiences'] if a['edition_id'] == e['id'] and a['tier'] < 3 and any(k in (a.get('market') or '').lower() for k in keys) and a['unit'] == 'viewers']
                if xs:
                    a = max(xs, key=lambda a: a['value']); au = dict(edition=e['year'], value=a['value'], metric=a['metric'], source=a['source']); break
            clashes = [dict(name=f['name'], sport=f.get('sport'), source=f.get('source')) for f in fixtures
                       if m in f.get('markets', []) and dt.datetime.fromisoformat(f['start']) < en and dt.datetime.fromisoformat(f['end']) > st]
            rows.append(dict(market=m, local_start=loc.isoformat() if loc else None, local_end=loc_end.isoformat() if loc_end else None,
                             slot=slot(loc) if loc else None, confirmed=r['window'].get('confirmed', False), home_runners=by.get(m),
                             broadcaster=bc, audience=au, clashes=clashes))
        out[r['id']] = rows
    return out


def compact(snap):
    """What the site said on a given day: enough to compare later, small enough to keep for years."""
    an = snap.get('analysis', {}).get('races', {})
    fc = (snap.get('forecasts') or {}).get('items', [])
    return dict(date=snap['generated_at'][:10],
                races={rid: dict(verdict=a.get('verdict'), risk=(a.get('scores') or {}).get('risk'), opportunity=(a.get('scores') or {}).get('opportunity')) for rid, a in an.items()},
                forecasts={f['id']: f['p'] for f in fc}, lead=(snap.get('lead') or [None])[0],
                changes=[c for c in snap.get('changelog', []) if c.get('date') == snap['generated_at'][:10]])


def ics(races, key_dates):
    def esc(t): return str(t).replace('\\', '\\\\').replace(',', '\\,').replace(';', '\\;').replace('\n', '\\n')
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%SZ'); ev = []
    for r in races:
        end = (day(r['end']) + dt.timedelta(days=1)).strftime('%Y%m%d')
        ev.append(('race-' + r['id'], day(r['start']).strftime('%Y%m%d'), end, r['name'], f"{r['venue']}. {r.get('prize', '')}", r.get('source')))
    for k in key_dates:
        d = day(k['date']); ev.append(('kd-' + hashlib.sha1((k['date'] + k['title']).encode()).hexdigest()[:10], d.strftime('%Y%m%d'), (d + dt.timedelta(days=1)).strftime('%Y%m%d'), k['title'], k.get('note') or '', k.get('source')))
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//RaceSignal//Key dates//EN', 'CALSCALE:GREGORIAN', 'X-WR-CALNAME:RaceSignal key dates']
    for uid, a, b, title, desc, url in ev:
        lines += ['BEGIN:VEVENT', f'UID:{uid}@racesignal', f'DTSTAMP:{now}', f'DTSTART;VALUE=DATE:{a}', f'DTEND;VALUE=DATE:{b}', 'SUMMARY:' + esc(title), 'DESCRIPTION:' + esc(desc)] + ([f'URL:{url}'] if url else []) + ['END:VEVENT']
    return '\r\n'.join(lines + ['END:VCALENDAR']) + '\r\n'


HORSE_WORDS = {'going': 'is confirmed for', 'aiming': 'is aimed at', 'undecided': 'is undecided about', 'doubtful': 'is now doubtful for', 'out': 'is out of'}


def answer_changes(forecasts, horses, alerts, races):
    """Every time one of the three answers moved: will it run, who will turn up, when to decide. Newest first."""
    names = {r['id']: r['name'] for r in races}; out = []
    for f in forecasts:
        if f.get('outcome') is not None or not (f['id'].endswith('-c1') or f.get('about') == 'field'): continue
        h = sorted(f['history'], key=lambda x: x['date'])
        for a, b in zip(h, h[1:]):
            if a['p'] != b['p']:
                ev = next((d['evidence_id'] for d in reversed(f['drivers']) if d.get('evidence_id')), None)
                out.append(dict(date=b['date'], race_id=f['race_id'], kind='run' if f['id'].endswith('-c1') else 'who', title=f"{f['question'].rstrip('.')}: {a['p']}% to {b['p']}%", detail=b.get('note') or '', evidence_id=ev, source=None))
    for h in horses:
        for rid in dict.fromkeys(x['race_id'] for x in h.get('history', [])):
            hs = sorted((x for x in h['history'] if x['race_id'] == rid), key=lambda x: x['date'])
            for i, x in enumerate(hs):
                if (i and hs[i - 1]['status'] != x['status']) or (not i and x['status'] in ('out', 'going')):
                    out.append(dict(date=x['date'], race_id=rid, kind='who', title=f"{h['name']} {HORSE_WORDS[x['status']]} the {names[rid]}", detail=x['note'], source=x['source']))
    for a in alerts:
        if str(a.get('id', '')).startswith(('watch-advice-', 'watch-easa-')) or '-level-' in str(a.get('id', '')):
            out.append(dict(date=a['date'], race_id=a['race_id'], kind='run', title=a['title'], detail=a['fact'], source=a['source']))
    return sorted(out, key=lambda x: (x['date'], x['title']), reverse=True)[:60]


def atom(changes, base='https://froyo32.github.io/racesignal/'):
    """A feed of answer changes for any feed reader, or a service that turns feeds into email."""
    e = html_lib.escape; last = changes[0]['date'] if changes else dt.date.today().isoformat()
    items = ''.join(f"<entry><id>tag:racesignal,2026:{hashlib.sha1((c['date'] + c['title']).encode()).hexdigest()[:16]}</id><title>{e(c['title'])}</title><updated>{c['date']}T12:00:00Z</updated>"
                    f"<link href=\"{e(base)}#meetings/{e(c['race_id'])}\"/><summary>{e(c['detail'])}</summary></entry>" for c in changes[:30])
    return f'<?xml version="1.0" encoding="utf-8"?><feed xmlns="http://www.w3.org/2005/Atom"><id>{base}changes.xml</id><title>RaceSignal: answers that changed</title><updated>{last}T12:00:00Z</updated><author><name>RaceSignal</name></author><link href="{base}"/><link rel="self" href="{base}changes.xml"/>{items}</feed>\n'


def source_record(seed, changelog):
    """How often each publisher's claims held up, from checks recorded on evidence items and audit verdicts."""
    rec = {}
    def add(pub, kind):
        if not pub: return
        r = rec.setdefault(pub, dict(publisher=pub, confirmed=0, contradicted=0, overreach=0)); r[kind] += 1
    for s in seed:
        c = (s.get('check') or {}).get('result')
        if c in ('confirmed', 'contradicted'): add(s.get('publisher'), c)
    for c in changelog:
        if str(c.get('audit', '')).startswith('reverted') and c.get('publisher'): add(c['publisher'], 'overreach')
    out = [dict(r, resolved=r['confirmed'] + r['contradicted'] + r['overreach']) for r in rec.values()]
    return sorted(out, key=lambda r: (-r['resolved'], r['publisher']))


# ---------------------------------------------------------------- market
def implied(price):
    """Implied chance (0-1) from a fractional (9/4), US (8-5), decimal (6.5) or evens price. Ignores the bookmaker's margin."""
    t = str(price).strip().lower()
    if t in ('evs', 'evens', 'even', 'ev'): return 0.5
    m = re.fullmatch(r'(\d+(?:\.\d+)?)\s*[/-]\s*(\d+(?:\.\d+)?)', t)
    if m:
        a, b = float(m.group(1)), float(m.group(2))
        return b / (a + b)
    d = float(t)
    if d <= 1: raise ValueError(f'Bad price: {price}')
    return 1 / d


def market_view(data, today=None, recent_days=45):
    """Per race: each horse's price history, latest implied chance and the move since the previous report."""
    today = today or dt.date.today(); out = []; movers = []
    for mk in data.get('markets', []):
        by = {}
        for q in sorted(mk['quotes'], key=lambda q: q['date']):
            by.setdefault(q['horse'], []).append(dict(q, pct=round(100 * implied(q['price']), 1)))
        rows = []
        for h, hist in by.items():
            last = hist[-1]; prev = hist[-2] if len(hist) > 1 else None
            ch = round(last['pct'] - prev['pct'], 1) if prev else None
            rows.append(dict(horse=h, price=last['price'], pct=last['pct'], date=last['date'], source=last['source'], publisher=last['publisher'],
                             bookmaker=last.get('bookmaker'), change=ch, prev_price=prev['price'] if prev else None, prev_date=prev['date'] if prev else None,
                             history=[dict(date=x['date'], pct=x['pct'], price=x['price']) for x in hist]))
            if ch is not None and (abs(ch) >= 2 or abs(ch) >= 0.3 * prev['pct']) and (today - day(last['date'])).days <= recent_days:
                movers.append(dict(race_id=mk['race_id'], race=mk['race'], **rows[-1]))
        rows.sort(key=lambda r: -r['pct'])
        out.append(dict(race_id=mk['race_id'], race=mk['race'], latest=max(q['date'] for q in mk['quotes']), rows=rows))
    movers.sort(key=lambda r: -abs(r['change']))
    return dict(note=data.get('note', ''), races=out, movers=movers, unpriced=data.get('unpriced', []))


# ---------------------------------------------------------------- racecards

def apply_racecards(races, cards):
    """Once an organiser publishes race times, replace the estimated feature window with the real one."""
    by = {c['race_id']: c for c in cards}
    for r in races:
        c = by.get(r['id'])
        times = [x['local_time'] for x in (c or {}).get('races', []) if x.get('local_time')]
        if not times: continue
        d = c.get('date') or r['start']; tz = ZoneInfo(r['timezone'])
        first = dt.datetime.fromisoformat(f"{d}T{min(times)}").replace(tzinfo=tz)
        last = dt.datetime.fromisoformat(f"{d}T{max(times)}").replace(tzinfo=tz) + dt.timedelta(minutes=15)
        r['window'] = dict(start=first.isoformat(), end=last.isoformat(), confirmed=True,
                           basis=f"Official race times from the published racecard ({len(times)} races, first {min(times)}, last {max(times)} local).")
    return races


# ---------------------------------------------------------------- weather

def weather(race, now):
    cfg = read('config.json'); delta = days_until(now, race)
    if delta >= cfg['forecast_days'] or day(race['end']) < local_date(now, race): return dict(status='Outside forecast window', days=[])
    data = fetch('https://api.open-meteo.com/v1/forecast', dict(latitude=race['lat'], longitude=race['lon'], daily='temperature_2m_max,temperature_2m_min,precipitation_sum,wind_gusts_10m_max', timezone=race['timezone'], forecast_days=cfg['forecast_days'], wind_speed_unit='kmh', precipitation_unit='mm'))
    daily = data['daily']; rows = []; rules = cfg['weather_rules']
    for i, d in enumerate(daily['time']):
        if not race['start'] <= d <= race['end']: continue
        row = {k: daily[k][i] for k in ('temperature_2m_max', 'temperature_2m_min', 'precipitation_sum', 'wind_gusts_10m_max')}; flags = []
        for key, threshold, op, label in [('temperature_2m_max', rules['max_temp_c'], 'ge', 'Heat'), ('temperature_2m_min', rules['min_temp_c'], 'le', 'Frost'), ('precipitation_sum', rules['rain_mm'], 'ge', 'Heavy rain'), ('wind_gusts_10m_max', rules['wind_gust_kmh'], 'ge', 'Strong gusts')]:
            v = row[key]
            if v is not None and (v >= threshold if op == 'ge' else v <= threshold): flags.append(label)
        rows.append(dict(date=d, flags=flags, **row))
    return dict(status='Forecast screening' if rows else 'No event-day forecast returned', days=rows, checked_at=iso(), source='https://open-meteo.com/', note='Model forecast at approximate venue coordinates; thresholds are screening rules, not official warnings.')


def outlook(races):
    """Current conditions, last 7 days' rain and a 16-day outlook for every venue, in one request."""
    data = fetch('https://api.open-meteo.com/v1/forecast', dict(
        latitude=','.join(str(r['lat']) for r in races), longitude=','.join(str(r['lon']) for r in races),
        current='temperature_2m,weather_code,wind_speed_10m', daily='weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,wind_gusts_10m_max,precipitation_probability_max',
        past_days=7, forecast_days=16, timezone='auto', wind_speed_unit='kmh'))
    if isinstance(data, dict): data = [data]
    return {r['id']: dict(current=d.get('current'), daily=d.get('daily'), checked_at=iso()) for r, d in zip(races, data)}


# ---------------------------------------------------------------- build

def build(snapshot):
    (ROOT / 'site').mkdir(exist_ok=True)
    safe = json.dumps(snapshot, ensure_ascii=True).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    html = (ROOT / 'template.html').read_text().replace('/*__DATA__*/null', safe)
    (ROOT / 'site' / 'index.html').write_text(html)
    (ROOT / 'site' / 'snapshot.json').write_text(json.dumps(snapshot, indent=2))


def run(offline=False):
    now = dt.datetime.now(UTC); races = apply_racecards(read('races.json'), read('racecards.json')); cfg = read('config.json'); fixtures = read('fixtures.json')
    analysis = read('analysis.json'); themes = read('themes.json')
    for rid, entry in analysis['races'].items(): entry['scores'] = assess(entry)
    path = ROOT / 'site' / 'snapshot.json'; previous = json.loads(path.read_text()) if path.exists() else {}
    history = {a['id']: a for a in previous.get('alerts', []) if a.get('origin') in ('GDELT', 'Google News', 'Regional news', 'Page watch')}
    status = []; forecasts = {}; alerts = [dict(a, origin='Research snapshot') for a in read('seed.json')]; old_weather = previous.get('weather', {})
    jobs = []
    for r in races:
        if day(r['end']) < local_date(now, r): continue
        jobs.append((r, 'weather', None))

    def execute(job):
        r, kind, arg = job
        if kind == 'weather' and days_until(now, r) >= cfg['forecast_days']: return job, dict(status='Outside forecast window', days=[]), None
        if offline: return job, None, 'Not run (offline build)'
        try:
            if kind == 'weather': return job, weather(r, now), None
            return job, articles(r, arg), None
        except Exception as e: return job, None, f'{type(e).__name__}: {str(e)[:180]}'

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        for job in jobs:
            j, result, error = pool.submit(execute, job).result(); r, kind, arg = j
            if kind == 'weather':
                if error and not (result or {}).get('status') == 'Outside forecast window':
                    prior = old_weather.get(r['id'], {}); forecasts[r['id']] = dict(prior, status='Stale / unavailable' if prior.get('days') else 'Unavailable', days=prior.get('days', []), error=error)
                else: forecasts[r['id']] = result
            elif not error:
                for a in result: history[a['id']] = a
            if kind == 'weather' and result and result.get('status') == 'Outside forecast window': error = None
            status.append(dict(race_id=r['id'], feed=kind, state=('Not run' if offline else 'Error') if error else (result['status'] if kind == 'weather' else f'OK · {len(result)} headlines'), checked_at=iso() if not offline else None, error=error))
            if not offline and kind != 'weather' and not error: time.sleep(6)
    for rid, w in forecasts.items():
        if w.get('status') != 'Forecast screening': continue
        for row in w.get('days', []):
            if not row.get('flags'): continue
            alerts.append(dict(id='weather-' + rid + '-' + row['date'], race_id=rid, category='Weather', priority='Review', title='Forecast crosses a screening threshold', fact=f"Model forecast for {row['date']}: {', '.join(row['flags'])}. High {row['temperature_2m_max']} C, low {row['temperature_2m_min']} C, rain {row['precipitation_sum']} mm, gusts {row['wind_gusts_10m_max']} km/h.", implication='Check official warnings and organiser updates; review contingency plans. No disruption confirmed.', source='https://open-meteo.com/', publisher='Open-Meteo', date=now.date().isoformat(), evidence='Model forecast; screening thresholds', origin='Weather screening'))
    watched = [r for r in races if day(r['end']) >= local_date(now, r) and days_until(now, r) <= cfg['news_horizon_days']]
    for r in ([] if offline else watched):
        try:
            found = google_news(r)
            if not found: raise ValueError('no headlines returned')  # an empty answer is a fault to fall back from, not good news
            for a in found: history[a['id']] = a
            status.append(dict(race_id=r['id'], feed='news', state=f'OK · {len(found)} headlines', checked_at=iso(), error=None))
        except Exception as e:
            status.append(dict(race_id=r['id'], feed='news', state='Error', checked_at=iso(), error=f'{type(e).__name__}: {str(e)[:180]}'))
        time.sleep(2)
    regional_failed = []
    for r in ([] if offline else [r for r in watched if r['id'] in REGION_TERMS]):
        try:
            found = regional_news(r)
            for a in found: history[a['id']] = a
            status.append(dict(race_id=r['id'], feed='regional', state=f'OK · {len(found)} headlines', checked_at=iso(), error=None))
        except Exception: regional_failed.append(r['id'])
        time.sleep(2)
    # GDELT rate-limits shared servers heavily, so it is only the fallback.
    for kind, regional in ((('regional', True),) if regional_failed or offline else ()):
        if offline or not watched: status.append(dict(race_id=None, feed=kind, state='Not run (offline build)' if offline else 'Nothing in horizon', checked_at=None)); continue
        try:
            found = headlines(watched, regional)
            for a in found: history[a['id']] = a
            status.append(dict(race_id=None, feed=kind, state=f'OK · {len(found)} headlines', checked_at=iso(), error=None))
        except Exception as e:
            status.append(dict(race_id=None, feed=kind, state='Error', checked_at=iso(), error=f'{type(e).__name__}: {str(e)[:180]}'))
        time.sleep(20)
    watch_state = previous.get('watch_state', {})
    for w in read('watch.json'):
        if offline: break
        prev = watch_state.get(w['id'], {})
        try:
            st, found = check_watch(w, prev, now.date().isoformat())
            for x in found: history[x['id']] = x
            watch_state[w['id']] = st
            status.append(dict(race_id=w['race_id'], feed='watch:' + w['name'], state=f'OK · {len(found)} changes' if prev else 'Baseline recorded', checked_at=iso(), error=None))
        except Exception as e:
            watch_state[w['id']] = dict(prev, ok=False, error=f'{type(e).__name__}: {str(e)[:160]}', checked_at=iso())
            status.append(dict(race_id=w['race_id'], feed='watch:' + w['name'], state='Error', checked_at=iso(), error=f'{type(e).__name__}: {str(e)[:160]}'))
    advice = read('advice.json') if (ROOT / 'data' / 'advice.json').exists() else {}
    for a in advice_alerts(previous.get('advice') or {}, advice, now.date().isoformat()): history[a['id']] = a
    watch_state = {k: v for k, v in watch_state.items() if k in {w['id'] for w in read('watch.json')}}
    for r in races:  # the banner follows the official page, not a date typed in weeks ago
        live = watch_state.get({'saudi': 'fcdo-saudi', 'dubai': 'fcdo-uae'}.get(r['id']), {})
        if r.get('travel') and live.get('key'): r['travel'].update(updated=live['key'][:10], areas=live.get('advice') or [], checked=(live.get('checked_at') or '')[:10])
    venue_outlook = previous.get('outlook', {})
    if not offline:
        try:
            venue_outlook = outlook(races); status.append(dict(race_id=None, feed='outlook', state='OK', checked_at=iso(), error=None))
        except Exception as e:
            status.append(dict(race_id=None, feed='outlook', state='Error', checked_at=iso(), error=f'{type(e).__name__}: {str(e)[:180]}'))
    history = {k: a for k, a in history.items() if a.get('origin') != 'Google News' or racing_headline(a['title'])}
    cutoff = (now.date() - dt.timedelta(days=30)).isoformat()
    history = {k: a for k, a in history.items() if a.get('date', '') >= cutoff or a.get('date') == 'Unknown'}
    history = {k: a for k, a in history.items() if a.get('origin') != 'Page watch' or not PROMO.search(a.get('title', ''))}
    # Old stories that news search has re-dated, confirmed by hand in data/resurfaced.json.
    for k in [k for k, a in history.items() if resurfaced(a.get('title', ''))]: del history[k]
    # Keep the page light: the newest 60 automated headlines per meeting are plenty.
    per = {}
    for a in sorted(history.values(), key=lambda a: a.get('date', ''), reverse=True):
        if a.get('origin') != 'Page watch' and len(per.setdefault(a.get('race_id'), [])) >= 60: continue
        per.setdefault(a.get('race_id'), []).append(a); alerts.append(a)
    src_cfg = read('sources.json')
    for a in alerts: a['tier'] = a.get('tier') or tier_of(a, src_cfg)
    alerts.sort(key=lambda a: (a.get('date', ''), -a['tier']), reverse=True)
    stories = group_stories(alerts, today=now.date())
    # Rating history is kept for good in data/rating_history.json so ratings can be scored against outcomes.
    hp = ROOT / 'data' / 'rating_history.json'
    score_history = json.loads(hp.read_text()) if hp.exists() else {}
    for k, v in previous.get('score_history', {}).items(): score_history.setdefault(k, v)
    score_history[now.date().isoformat()] = {rid: dict(risk=e['scores']['risk'], opportunity=e['scores']['opportunity']) for rid, e in analysis['races'].items()}
    score_history = dict(sorted(score_history.items()))
    if not offline: hp.write_text(json.dumps(score_history, indent=1) + '\n')
    snapshot = dict(generated_at=iso(), score_history=score_history, changelog=read('changelog.json'), stories=stories, watch_state=watch_state, watch=read('watch.json'),
                    lead=read('lead.json'), advice=advice, predictions=read('predictions.json'), base_rates=read('base_rates.json'), racecards=read('racecards.json'), outcomes=read('outcomes.json'), market=market_view(read('markets.json'), now.date()), history=history_view(), audits=read('audits.json'), tiers=src_cfg['tiers'], mode='Offline build' if offline else 'Collection attempted', snapshot_date=cfg['snapshot_date'], races=races, analysis=analysis, themes=themes,
                    fixtures=fixtures, key_dates=read('key_dates.json'), horses=read('horses.json'), outlook=venue_outlook, market_tz=MARKET_TZ, alerts=alerts, weather=forecasts, clashes=clashes(races, fixtures), feed_status=status, config=cfg)
    fc_items = read('forecasts.json'); flds = read('fields.json')
    snapshot.update(forecasts=forecast_view(fc_items, now.date()), fields=flds, valuemap=value_map(races, flds, snapshot['history'], fixtures),
                    notes=read('notes.json'), source_record=source_record(read('seed.json'), snapshot['changelog']))
    # Daily record of what the site said, kept for good so anyone can look back.
    snapdir = ROOT / 'data' / 'snapshots'; snapdir.mkdir(exist_ok=True)
    if not offline: (snapdir / f"{now.date().isoformat()}.json").write_text(json.dumps(compact(snapshot), ensure_ascii=False) + '\n')
    snapshot['snapshot_days'] = sorted(f.stem for f in snapdir.glob('*.json'))
    snapshot['answer_changes'] = answer_changes(snapshot['forecasts']['items'], snapshot['horses'], alerts, races)
    build(snapshot)
    out = ROOT / 'site'; (out / 'snapshots').mkdir(exist_ok=True); (out / 'data').mkdir(exist_ok=True)
    for f in snapdir.glob('*.json'): (out / 'snapshots' / f.name).write_text(f.read_text())
    (out / 'changes.xml').write_text(atom(snapshot['answer_changes']))
    (out / 'racesignal.ics').write_text(ics(races, snapshot['key_dates']))
    for r in races:
        a = analysis['races'].get(r['id'], {})
        (out / 'data' / f"{r['id']}.json").write_text(json.dumps(dict(generated_at=snapshot['generated_at'], meeting=r, verdict=a.get('verdict'), summary=a.get('summary'), scores=a.get('scores'),
            forecasts=[f for f in snapshot['forecasts']['items'] if f['race_id'] == r['id']], field=[e for e in flds if e['race_id'] == r['id']], markets=snapshot['valuemap'].get(r['id'])), indent=1, ensure_ascii=False))
    print(f"Built {len(races)} races, {len(alerts)} evidence items, {len(snapshot['clashes'])} calendar comparisons; {sum(s['state'] == 'Error' for s in status)} feed errors.")
    return snapshot


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--offline', action='store_true', help='Build without network calls'); args = p.parse_args(); run(args.offline)
