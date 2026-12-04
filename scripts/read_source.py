"""Show what the fetcher saved for a source URL.

  python3 scripts/read_source.py https://example.com/article     # one source
  python3 scripts/read_source.py --pending                       # queued URLs not fetched yet
"""
import hashlib
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main(args):
    if args and args[0] == '--pending':
        q = json.loads((ROOT / 'data' / 'source_queue.json').read_text()) if (ROOT / 'data' / 'source_queue.json').exists() else []
        for x in q:
            if not x.get('done'): print(x['url'], x.get('check', []))
        return 0
    for url in args:
        f = ROOT / 'sources' / (hashlib.sha1(url.strip().encode()).hexdigest()[:16] + '.json')
        if not f.exists():
            print(f'NOT FETCHED: {url}\n  Add it to data/source_queue.json with check terms, commit and push, then wait for the fetch run.'); continue
        r = json.loads(f.read_text())
        print(f"{url}\n  fetched {r['fetched']}  ok={r['ok']}  status={r.get('http_status')}  final={r.get('final_url')}")
        print(f"  title: {r.get('title')}\n  published: {r.get('published')}  words: {r.get('words')}")
        if r.get('error'): print(f"  error: {r['error']}")
        if r.get('note'): print(f"  note: {r['note']}")
        for e in r.get('extracts', []):
            print(f"  [{e['term']}] {e['text'] if e['text'] else '(term not found on the page)'}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
