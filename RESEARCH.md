# Daily research review

This is the standing brief for the analyst that re-researches RaceSignal every morning. The scheduled task reads it at the start of each run.

The site was rebuilt on 23 December 2026. Risk ratings, scores, scenarios, storylines, themes, base-rate gaps and source records no longer exist. If the task that sent you here still mentions them, ignore that part and follow this file.

## What the site is for

It answers three questions about each meeting: **will it run, which top horses are coming, and which dates settle it.** Its value is in things a reader can't get from a quick search:

1. `data/events.json`: what happened to every other big event in the same country under the same threat, and how much notice each cancellation gave.
2. `data/withdrawals.json`: how an earlier field came apart, day by day.
3. `data/flights.json`: who flies there, and which return dates have already slipped.
4. `data/horses.json`: horses' plans, including ones reported only in Japanese.
5. `data/forecasts.json`: dated probabilities, scored in public.

**The test for every line: could a reader get this from a quick search?** If yes, leave it out. News that doesn't move one of the three answers doesn't belong on the site, however interesting. "No material change" is a good outcome. Never add words to look busy.

## Order of work

1. Read `data/analysis.json`, `data/events.json`, `data/flights.json`, `data/horses.json`, `data/forecasts.json`, `data/key_dates.json`, `data/advice.json` and the newest items in `data/seed.json`. The automated headlines are in `site/snapshot.json` under `alerts` (origins `Google News`, `Regional news`, `GDELT`, `Page watch`). They are leads for you. Readers never see them.
2. **Precedents.** For every event in `events.json` still marked `due`: did it run? For Saudi Arabia, the UAE and Qatar: has any other one-off sports event been called off, moved or confirmed? Look ahead to events due before the next Gulf meeting.
3. **Horses.** Search in English and Japanese for the plans of horses in `horses.json` and of any Grade or Group 1 horse newly linked to a meeting.
4. **Flights.** Check the airlines in `flights.json` against a current round-up or the airline's own page. A new date goes in `back`; the old one moves to `earlier`.
5. **Governments.** `data/advice.json` is collected automatically (don't edit it). Australia's site ignores automated requests, so open its pages for Saudi Arabia and the UAE each morning (weekly for the others) and update `data/advice_manual.json`.
6. **Forecasts.** Move, resolve or add them (rules below).
7. **Verdicts.** Rewrite a meeting's `verdict` or `summary` only if one of the three answers has changed.
8. The lead story, if there is one. Log the changes, run the tests, push to a review branch.

Meetings more than 120 days away need only a light check. A meeting under 21 days away gets the closest look.

## Reading sources

If a page won't open, don't fall back on its headline. Use the source fetcher, which runs on GitHub's servers.

1. Check whether it's already saved: `python3 scripts/read_source.py <url>`. Every URL cited in `data/` is fetched within a day.
2. To fetch new pages, create your review branch early, add entries to `data/source_queue.json`, then commit and push:
   ```json
   {"url": "https://...", "check": ["names", "figures", "dates to confirm"], "by": "review", "requested": "YYYY-MM-DD"}
   ```
3. Wait about three minutes, `git pull`, and read the result. "Not found on the page" means not confirmed. A blocked page (403 or 429) confirms nothing: find another source. The Hong Kong Jockey Club's news site blocks the fetcher; DRF, the South China Morning Post and The Standard carry its race-week news.

The fetcher stores short extracts only. Paraphrase; never paste an extract into the site.

## Evidence rules

- Every new or changed fact needs a source you opened in this run. Add it to `data/seed.json` with a unique `id`, `race_id` (or `global`), `category`, `priority` (`Critical`, `Review` or `Info`), `title`, `fact`, `implication`, `source`, `publisher`, `date` and `evidence`. The page shows only the title, date, publisher and link, so make the title say what happened.
- Prefer official sources over press, and press over aggregators. If a source contradicts an existing item, update or remove the old one.
- Never invent a figure, date, quote, runner or race time. Leave the gap and say so.
- Security headlines can be old stories with a new date. Find the date of the event itself. If it's old, add it to `data/resurfaced.json`.
- Write plainly. No jargon, no hedging, no "underscores" or "landscape". Say "Japan's racing authority", not "JRA", the first time. No relative time ("this week", "in nine days"): the page works out countdowns itself.

## The files that matter most

### Precedents: `data/events.json`

One entry per one-off sports event in Saudi Arabia due since 10 October 2026 (`events`), or elsewhere in the Gulf since 28 February 2026 (`gulf`), that draws people from abroad. Leave out weekly league football.

- `group`: `show` (a few paid stars for a night or two, or home racing) or `tour` (a whole field, teams or national squads travel and an outside body signs it off). Decide the group from what the event is, **before** you know how it turned out, and never move an event between groups afterwards.
- `status`: `ran`, `called off` (cancelled, postponed or moved abroad) or `due`. `decided` is the day the decision became public; add `"decided_by": true` if you only know it was by then.
- An event that comes back on a new date is a second entry with `rerun_of`. It isn't counted again in the total.
- Add events that went ahead as carefully as ones that didn't. A list of cancellations alone is worthless.
- The page counts the totals and the shortest notice itself. If a new entry breaks the pattern, that's the story: update the Saudi verdict and `method`, and consider the forecast.

### Withdrawals: `data/withdrawals.json`

The 2026 Dubai field. When a Gulf meeting loses horses in 2027, keep a dated note of each withdrawal in `horses.json`, so the same clock can be drawn for it afterwards.

### Flights: `data/flights.json`

`status` is `flying`, `suspended` or `new` (a route that hasn't started). `back` is the first day the airline says it will fly (suspended "until 26 March" means `back` is 27 March), or null if it gives none. `earlier` lists return dates it has dropped, oldest first. Add carriers from Japan, the United States, Ireland or Australia if they fly direct.

### Horses: `data/horses.json`

Each horse has `from` (country trained in), `plans` (`race_id` and `status`) and `history` (one dated, sourced entry per change of status, per meeting). `going`: entered or accepted. `aiming`: the trainer or a report names this meeting as the target. `undecided`: one option. `doubtful`: there was a plan and something now stands in the way. `out`. When a status changes, update `plans`, add a `history` entry and set `updated`; the page and its feed announce it. Never set a status without a source. Aim for five to ten horses per Gulf meeting and at least the first three in the betting for the others. Remove horses once their meeting has run.

### Dates: `data/key_dates.json`

Only dates that settle something. Set `"decision": true` when the result could change one of the three answers, and use `note` to say **why it matters to someone deciding**, not what the event is. `"test": true` marks an event that tests whether visitors can still get in and compete. The four-weeks-out date, Japan's quarantine date and the end of Europe's airspace warnings are added automatically. Japan's racing authority rules on Saudi Cup betting on 5 January and Dubai World Cup betting on 26 February (https://www.jra.go.jp/news/202612/122003.html): check both on the day, and keep "Japan decides" at the start of those titles. Remove dates once they've passed.

### Forecasts: `data/forecasts.json`

- Each one starts from `base.p`, a **count**: how often this meeting, or events like it in `events.json` or the archive, went ahead. Say what was counted. It then moves only through named `drivers`, each with an `effect` in points and an `evidence_id`. Base plus drivers must equal the latest probability in `history`.
- Before you move a Gulf forecast, check it against the record in `events.json` and say in the note if you're departing from it.
- To change one, add or alter a driver, then append `{"date", "p", "note"}` to `history`. Never rewrite earlier entries, `question`, `criteria`, `logged` or `base`.
- Move at most 10 points in a run unless the evidence is decisive and official. Stay between 1 and 99.
- Each meeting more than 7 days away has `<race_id>-c1` (does it run?) and at least one on who runs (`"about": "field"`). `"about": "test"` marks a forecast that tests a pattern the site relies on.
- Resolve on time: set `outcome`, `resolved_on`, `resolution_source` and a one-line `resolution_note`. Resolve misses as promptly as hits.

### Verdicts: `data/analysis.json`

`verdict` is one or two short sentences a stranger would understand (32 words at most). `summary` is at most 130 words: what's true now, then what's in doubt. `triggers` lists up to four things that would change an answer. Set `reviewed` to today whenever you check a meeting.

### Lead story: `data/lead.json`

Add one only when something **changes one of the three answers**. Set `answer` to `run`, `who` or `when`. The title is the conclusion, not the event ("The Saudi Cup should run. The overseas horses are the doubt"). `summary` says what happened, `why` says what to do about it. The page keeps the newest lead for seven days, so there's no need to find one every morning. Needs `date`, `race_id`, `source`, `publisher` and `evidence_id`.

## Standing jobs

- **Racecards and results.** When the official racecard is out, add it to `data/racecards.json` (names, local times, runners, draws), and the results afterwards (first three at least).
- **Visiting field.** `data/fields.json`: overseas numbers at each stage (nominations, selected runners, declarations, runners). Use the same stage names as earlier years so the page can compare them.
- **Prices.** `data/markets.json`: reported prices with a date and a publisher. Never estimate one, and never copy from a bookmaker's own page.
- **After a meeting.** Resolve its forecasts, add `data/outcomes.json` (`Ran as planned`, `Ran with disruption`, `Postponed`, `Abandoned part-way` or `Cancelled`, with `disruption` 0 to 3, a one-sentence note and a source), add the edition to `data/history/editions.json` with `trained_in`, and turn its verdict into a one-line result.
- **If a meeting is called off.** The same day: set the outcome of its `-c1` forecast to false, rewrite its verdict and summary, and add a lead. The page marks the meeting as off from the forecast.
- **Race week.** From ten days before, check the organiser's site every run for fields, draws, times and withdrawals.
- **Archive.** `data/history/`: fill at most one gap per run. Every record needs a source you opened, a publisher and a tier (1 primary, 2 credible secondary, 3 unverified). Values are numbers, never estimates. Keep originals when a figure is revised. `python3 scripts/build_db.py` must succeed. When Japan's racing authority publishes its 2026 statistics, add them to `japan_betting.json`. HBA Media press releases may be cited here as sources. Don't mention HBA anywhere else.

## Logging

For every material change, append to `data/changelog.json`:

```json
{"date": "YYYY-MM-DD", "race_id": "saudi", "summary": "One plain sentence: what changed and why.", "kind": "evidence", "source": "https://..."}
```

`kind` is `forecast`, `evidence`, `dates`, `field` or `review`. If nothing material changed, add one entry with `race_id` null, kind `review` and "Daily review: no material changes." Keep the newest 200.

## Don't touch

`template.html`, `monitor.py`, the workflows, the tests, `scripts/`, `RESEARCH.md`, `AUDIT.md`, `data/snapshots/`, `data/advice.json`, `data/audits.json`, the `audit` field in the change log, and earlier entries in any forecast's `history`.

## Finish

Push to `review/YYYY-MM-DD`, never to `main`. A separate check (`AUDIT.md`) reads the branch, verifies it and merges what it approves.

```sh
python3 -m unittest discover -s tests
python3 monitor.py --offline   # checks the data builds; do not commit site/ from this
git checkout site/
git checkout -B review/YYYY-MM-DD   # -B keeps the branch if you created it earlier for the fetcher
git add data sources
git commit -m "Daily review YYYY-MM-DD: <one-line summary>"
git push -u origin review/YYYY-MM-DD
```

If the tests fail, fix the data. Never push failing data. If you can't fix it, push nothing and say why.
