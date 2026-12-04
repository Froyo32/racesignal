"""Fetch source pages so the daily review and the independent check can verify claims.

Runs in GitHub Actions, which has open internet access. For each URL it saves a small record
in sources/: final URL, HTTP status, title, publication date, a hash of the page text, and
short verification extracts (the sentences that mention the requested check terms).

It deliberately does NOT save full article text: the repository is public, and copying whole
articles would republish other people's journalism. Extracts are capped at a few sentences.

Usage
  python scripts/fetch_sources.py            # queue first, then up to AUTO_LIMIT cited sources not yet cached
  python scripts/fetch_sources.py --queue    # queue only (used on review branches)

Queue: data/source_queue.json, a list of {"url": "...", "check": ["term", ...], "by": "review", "requested": "YYYY-MM-DD"}.
"""
import datetime as dt
import gzip
import hashlib
import html
import html.parser
import json
import pathlib
import re
import sys
import time
import urllib.error
import urllib.request
import zlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
CACHE = ROOT / 'sources'
QUEUE = ROOT / 'data' / 'source_queue.json'
UA = 'Mozilla/5.0 (compatible; RaceSignalBot/1.0; +https://github.com/Froyo32/racesignal)'
AUTO_LIMIT = 40
MAX_WORDS = 50          # per extract
MAX_PER_TERM = 3
MAX_EXTRACTS = 12
SKIP = {'script', 'style', 'noscript', 'nav', 'footer', 'header', 'aside', 'form', 'svg', 'button'}
BLOCK = {'p', 'h1', 'h2', 'h3', 'h4', 'li', 'td', 'th', 'blockquote', 'figcaption', 'div', 'section', 'article', 'br', 'time', 'span'}


def key(url):
    return hashlib.sha1(url.strip().encode()).hexdigest()[:16]


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = 0; self.parts = []; self.title = ''; self._in_title = False; self.meta = {}; self.times = []; self.ld = []; self._in_ld = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in SKIP: self.skip += 1
        if tag == 'title': self._in_title = True
        if tag == 'meta':
            k = (a.get('property') or a.get('name') or a.get('itemprop') or '').lower()
            if k and a.get('content'): self.meta.setdefault(k, a['content'])
        if tag == 'time' and a.get('datetime'): self.times.append(a['datetime'])
        if tag == 'script' and (a.get('type') or '').lower() == 'application/ld+json': self._in_ld = True
        if tag in BLOCK: self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in SKIP and self.skip: self.skip -= 1
        if tag == 'title': self._in_title = False
        if tag == 'script': self._in_ld = False
        if tag in BLOCK: self.parts.append('\n')

    def handle_data(self, data):
        if self._in_ld: self.ld.append(data); return
        if self._in_title: self.title += data
        elif not self.skip: self.parts.append(data)


def published(p):
    for k in ('article:published_time', 'og:published_time', 'datepublished', 'publishdate', 'pubdate', 'date', 'dc.date', 'article:modified_time'):
        if p.meta.get(k): return p.meta[k][:25]
    for blob in p.ld:
        m = re.search(r'"datePublished"\s*:\s*"([^"]+)"', blob)
        if m: return m.group(1)[:25]
    return p.times[0][:25] if p.times else None


def sentences(text):
    text = re.sub(r'[ \t\r\f\v]+', ' ', text)
    out = []
    for block in text.split('\n'):
        block = block.strip()
        if len(block) < 25: continue
        out += [s.strip() for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“‘(])', block) if len(s.strip()) >= 25]
    return out


def clip(s):
    w = s.split()
    return s if len(w) <= MAX_WORDS else ' '.join(w[:MAX_WORDS]) + ' …'


def extracts(sents, terms):
    out = []; seen = set()
    for t in terms:
        t = str(t).strip()
        if not t: continue
        rx = re.compile(re.escape(t), re.I); n = 0
        for s in sents:
            if rx.search(s):
                out.append(dict(term=t, text=clip(s) if s not in seen else '(same sentence as an earlier extract) ' + clip(s)[:120])); seen.add(s); n += 1
                if n >= MAX_PER_TERM or len(out) >= MAX_EXTRACTS: break
        if not n: out.append(dict(term=t, text=None))
        if len(out) >= MAX_EXTRACTS: break
    return out


def download(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml', 'Accept-Language': 'en-GB,en;q=0.8', 'Accept-Encoding': 'gzip, deflate'})
    with urllib.request.urlopen(req, timeout=25) as r:
        raw = r.read(4_000_000); enc = r.headers.get('Content-Encoding', '')
        if enc == 'gzip': raw = gzip.decompress(raw)
        elif enc == 'deflate': raw = zlib.decompress(raw)
        cs = r.headers.get_content_charset() or 'utf-8'
        return r.status, r.geturl(), raw.decode(cs, 'replace'), r.headers.get('Content-Type', '')


def fetch(url, terms):
    rec = dict(url=url, fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), check=list(terms))
    try:
        status, final, body, ctype = download(url)
        rec.update(http_status=status, final_url=final, ok=True)
        if 'html' not in ctype and not body.lstrip().startswith('<'):
            rec.update(title=None, published=None, extracts=[], note=f'Not an HTML page ({ctype or "unknown type"})')
            rec['content_hash'] = hashlib.sha256(body.encode()).hexdigest()[:16]; return rec
        p = Page(); p.feed(body)
        text = html.unescape(''.join(p.parts)); sents = sentences(text)
        rec.update(title=(p.meta.get('og:title') or p.title or '').strip()[:300] or None, published=published(p),
                   words=len(text.split()), content_hash=hashlib.sha256(' '.join(text.split()).encode()).hexdigest()[:16],
                   extracts=extracts(sents, terms))
        if rec['words'] < 120: rec['note'] = 'Very little text found: the page may need JavaScript, be paywalled or be blocking automated access.'
    except urllib.error.HTTPError as e:
        rec.update(ok=False, http_status=e.code, error=f'HTTP {e.code}', note='Blocked or missing. Verify another way or use a different source.' if e.code in (401, 403, 429, 451) else None)
    except Exception as e:
        rec.update(ok=False, error=f'{type(e).__name__}: {str(e)[:160]}')
    return rec


def cited_urls():
    urls = set()
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ('source', 'date_source', 'result_source') and isinstance(v, str) and v.startswith('http'): urls.add(v)
                else: walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    for f in list((ROOT / 'data').glob('*.json')) + list((ROOT / 'data' / 'history').glob('*.json')):
        if f.name in ('source_queue.json', 'clashes_auto.json', 'weather.json'): continue
        try: walk(json.loads(f.read_text()))
        except Exception: pass
    return urls


def main(queue_only=False):
    CACHE.mkdir(exist_ok=True)
    cached = lambda u: (CACHE / f'{key(u)}.json').exists()
    queue = json.loads(QUEUE.read_text()) if QUEUE.exists() else []
    today = dt.date.today().isoformat(); done = 0; failed = 0

    def store(url, terms):
        nonlocal done, failed
        rec = fetch(url, terms)
        (CACHE / f'{key(url)}.json').write_text(json.dumps(rec, indent=1, ensure_ascii=False) + '\n')
        done += 1; failed += 0 if rec['ok'] else 1
        time.sleep(1.5)

    for q in queue:
        if q.get('done'): continue
        url = q['url'].strip(); prev_terms = set()
        if cached(url):
            prev_terms = set(json.loads((CACHE / f'{key(url)}.json').read_text()).get('check', []))
        terms = sorted(prev_terms | set(q.get('check', [])))
        store(url, terms); q['done'] = today

    if not queue_only:
        todo = [u for u in sorted(cited_urls()) if not cached(u)][:AUTO_LIMIT]
        for u in todo: store(u, [])

    cutoff = (dt.date.today() - dt.timedelta(days=30)).isoformat()
    queue = [q for q in queue if not q.get('done') or q['done'] >= cutoff]
    QUEUE.write_text(json.dumps(queue, indent=1, ensure_ascii=False) + '\n')
    print(f"Fetched {done} ({failed} failed); {len(list(CACHE.glob('*.json')))} sources cached")


if __name__ == '__main__':
    sys.exit(main('--queue' in sys.argv))
