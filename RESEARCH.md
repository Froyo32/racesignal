# Daily research review

This file is the standing brief for the automated analyst that re-researches RaceSignal every morning. Edit it to change how the review works. The scheduled task reads it at the start of every run.

## Goal

Keep every meeting's dossier, risk ratings, evidence and key dates current, so the site reflects what is true this morning. A change must be earned by new evidence. "No material change" is a valid and common outcome.

## Order of work

1. Read `data/analysis.json`, `data/seed.json`, `data/races.json`, `data/key_dates.json`, `data/horses.json`, `data/changelog.json` and the automated headlines in `site/snapshot.json` (items with origin `Google News` or `GDELT`) to see the current state.
2. Check the sources that matter most, in this order:
   - FCDO travel advice for Saudi Arabia and the UAE (gov.uk). Note the "latest update" date and summary.
   - Organisers: Jockey Club of Saudi Arabia, Hong Kong Jockey Club, Dubai Racing Club, Gulfstream Park / Pegasus World Cup, The Jockey Club (Cheltenham, Aintree).
   - Racing press for each meeting within 120 days: fields, defections, targets of the horses in `horses.json`, race times, broadcast windows.
   - Anything in the automated headlines that looks material. Open the original before using it; a headline alone is never evidence.
   - Regional security, aviation and weather news near the venues.
3. For each meeting that has not yet run, decide whether any factor's likelihood or impact should move, whether a factor should be added or retired, and whether the verdict, summary, scenarios, storylines, things worth preparing or signals to watch are out of date.
4. Make the edits, log them, run the tests, commit and push.

Meetings that are more than 120 days away need only a light check. A meeting that is under 21 days away or rated Severe gets the closest look.

## Evidence rules

- Every new or changed fact needs a source you opened in this run. Add it to `data/seed.json` with a unique `id`, the `race_id` (or `global`), `category`, `priority` (`Critical`, `Review` or `Info`), `title`, `fact`, `implication`, `source`, `publisher`, `date` (the publication date; if none is shown, use today's date and add "publication date not shown, checked date used" to `evidence`) and `evidence` (what kind of source it is).
- Paraphrase. Do not copy article text.
- Prefer official sources (governments, organisers, regulators) over press, and press over aggregators.
- If a source contradicts an existing item, update or remove the old item rather than keeping both.
- Never invent a figure, date, quote, runner or race time. If you cannot confirm something, leave it out.

## Rating rules

- Likelihood and impact are integers from 1 to 5. Move a rating by one step at a time unless the evidence is decisive (for example an official cancellation, or a change in FCDO advice).
- Every factor's `evidence` list may only reference ids that exist in `data/seed.json`.
- Set `trend` to `rising`, `stable` or `easing` to match the direction of travel over the last week.
- Update `confidence` (`High`, `Medium`, `Low`) if the picture has become clearer or murkier.
- Set the meeting's `reviewed` field to today's date whenever you check it, even if nothing changed.
- Set `as_of` at the top of `data/analysis.json` to today's date.
- Write without relative time phrases such as "twelve days out" or "this week"; the site computes countdowns itself.

## Logging

For every material change, append an entry to `data/changelog.json`:

```json
{"date": "YYYY-MM-DD", "race_id": "saudi", "summary": "One plain sentence saying what changed and why.", "kind": "rating", "risk_before": 96, "risk_after": 97, "source": "https://..."}
```

- `kind` is `rating`, `evidence`, `dates`, `field` or `review`.
- Get `risk_before` and `risk_after` by running `python3 -c "import monitor as m; print({k: m.assess(v)['risk'] for k, v in m.read('analysis.json')['races'].items()})"` before and after your edits. Include them only for rating changes.
- If nothing material changed for any meeting, add one entry with `race_id` null, `kind` `review` and the summary "Daily review: no material changes."
- Keep the newest 200 entries.

## Housekeeping

- Add newly announced key dates to `data/key_dates.json` and remove ones more than 14 days in the past.
- Update `data/horses.json` when a listed horse's target changes, or when a new horse becomes central to a meeting. Remove horses whose meeting has run.
- When official race times or broadcast windows are published, update `window` in `data/races.json` and set `confirmed` to true.
- When a meeting has run, change its verdict to a one-line result summary with a source and stop rating it.
- Do not change `template.html`, `monitor.py`, the workflow or the tests.

## Finish

```sh
python3 -m unittest discover -s tests
python3 monitor.py --offline   # checks the data builds; do not commit site/ from this
git checkout site/
git add data RESEARCH.md
git commit -m "Daily review YYYY-MM-DD: <one-line summary>"
git push
```

If the tests fail, fix the data. Never push failing data. If you cannot fix it, push nothing and say why.
