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
   - Official page changes: items in `site/snapshot.json` with origin `Page watch` (FCDO travel pages and organiser news pages, checked every two hours). Treat each as a lead to investigate first.
   - Regional security, aviation and weather news near the venues.
3. For each meeting that has not yet run, decide whether any factor's likelihood or impact should move, whether a factor should be added or retired, and whether the verdict, summary, scenarios, storylines, things worth preparing or signals to watch are out of date.
4. Do the standing jobs below: lead story, racecards and results, track record, base-rate gaps, source tiers.
5. Make the edits, log them, run the tests, and push to a review branch (see Finish). Nothing goes to `main` until the independent check has approved it.

Meetings that are more than 120 days away need only a light check. A meeting that is under 21 days away or rated Severe gets the closest look.

## Reading sources

Your session may not be able to open web pages directly. If a page will not open, do not fall back to headlines: use the source fetcher, which runs on GitHub's servers.

1. Check whether a page is already saved: `python3 scripts/read_source.py <url>`. Every URL cited in `data/` is fetched automatically within a day.
2. To fetch new pages, create your review branch early, add entries to `data/source_queue.json`, then commit and push:
   ```json
   {"url": "https://...", "check": ["Ka Ying Rising", "nine rivals", "13 December"], "by": "review", "requested": "YYYY-MM-DD"}
   ```
   `check` lists the names, figures and dates you need to confirm. The fetcher saves the page title, its publication date and the sentences that contain each term.
3. Wait about three minutes, then `git pull`. Poll `https://api.github.com/repos/Froyo32/racesignal/actions/runs?branch=<your branch>&per_page=1` if you need to know when it has finished.
4. Read the results with `python3 scripts/read_source.py <url>`. A term marked "not found on the page" is not confirmed. A page that is blocked (HTTP 403 or 429) or has very little text cannot be used as confirmation: find another source. The Hong Kong Jockey Club's news site blocks the fetcher; its race-week articles are republished by DRF (drf.com/news) and reported by the South China Morning Post and The Standard, which can be fetched.

The fetcher stores short extracts only, never whole articles. Paraphrase in your own words; never paste an extract into the site's text.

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

Keep each meeting summary to about six sentences: what's true now first, the most likely outcome last. The page shows the first two sentences and the last one, and folds the rest. Replace older incidents rather than adding one more; the full list lives in the evidence. The same goes for factor details.

Travel advice: `travel.level` in `data/races.json` must match the areas the official page lists (the watcher stores them under `advice` in `site/snapshot.json`). A forecast trigger that is already true can't fire, so reword or apply it. The Saudi advice has been nationwide since 16 October 2026.

Security headlines can be old stories with a new date. Before using one, find the date of the event itself. If it's old, add it to `data/resurfaced.json` with the event date and a source, and the site drops it.

Other governments' advice and European airspace warnings are collected into `data/advice.json` (don't edit it). Read it first each morning. A government raising its level is evidence for that meeting even if UK advice hasn't moved, because horses, staff and guests travel under their own government's advice. Australia's site ignores automated requests, so each morning open its page for Saudi Arabia and the UAE (weekly for the others), and update `level`, `text`, `updated` and `read` in `data/advice_manual.json`. Public interest is in `data/history/interest.json` (collected daily, don't edit). `data/history/japan_betting.json` holds the JRA's yearly table of betting on overseas races: add the 2026 figures when the JRA publishes its 2026 statistics PDF, and check that the rows add up to the printed total.

## Logging

For every material change, append an entry to `data/changelog.json`:

```json
{"date": "YYYY-MM-DD", "race_id": "saudi", "summary": "One plain sentence saying what changed and why.", "kind": "rating", "risk_before": 96, "risk_after": 97, "source": "https://..."}
```

- `kind` is `rating`, `evidence`, `dates`, `field` or `review`.
- Get `risk_before` and `risk_after` by running `python3 -c "import monitor as m; print({k: m.assess(v)['risk'] for k, v in m.read('analysis.json')['races'].items()})"` before and after your edits. Include them only for rating changes.
- If nothing material changed for any meeting, add one entry with `race_id` null, `kind` `review` and the summary "Daily review: no material changes."
- Keep the newest 200 entries.

## Standing jobs

### Lead story

Pick the single most important verified story of the last 24 hours for someone working in international racing and add it to the top of `data/lead.json`:

```json
{"date": "YYYY-MM-DD", "race_id": "saudi", "title": "...", "summary": "Two sentences, paraphrased.", "why": "One or two sentences on what it changes for the meeting.", "source": "https://...", "publisher": "...", "evidence_id": "id of the matching item in seed.json"}
```

The source must be one you opened in this run, and it must also be added to `seed.json`. Prefer official sources. If nothing in the last 24 hours is worth leading on, do not add an entry; the site says so. Keep the newest 30 entries.

### Racecards and results

When an organiser publishes the racecard for a meeting, add it to `data/racecards.json`:

```json
{"race_id": "hkir", "date": "2026-12-13", "published": "YYYY-MM-DD", "source": "official racecard URL", "races": [{"name": "Hong Kong Vase", "local_time": "14:30", "distance": "2400m", "runners": [{"no": 1, "horse": "...", "draw": 5, "jockey": "...", "trainer": "..."}], "result": []}]}
```

Local times are 24-hour venue time. The site then replaces the estimated broadcast window with the real one. Add draws when they are published. After the meeting, fill `result` with finishing order (at least the first three) from the official results page.

### Forecasts

`data/forecasts.json` holds RaceSignal's forecasts: specific questions with a probability, a clear test and a resolve-by date. They are the core of the site and they are scored, so treat them with care.

- Each forecast starts from a base rate (`base.p`, what history alone says) and moves only through named `drivers`, each with an `effect` in percentage points and, where possible, an `evidence_id` from `seed.json`. The base plus the drivers must equal the latest probability in `history` (the tests check this).
- To change a forecast: add, change or remove a driver, then append `{"date": "YYYY-MM-DD", "p": <new>, "note": "one line on why"}` to `history`. Never rewrite earlier history entries.
- Move a forecast by at most 10 points in one run, unless the evidence is decisive and official (a cancellation, postponement, change of venue or a government travel-advice change). Prefer several small moves as evidence builds over one big jump.
- Probabilities stay between 1 and 99. Never write 0 or 100 before resolution.
- When a `trigger` condition is met (the site flags "Page changed" on triggers linked to watched pages), check the change, and if the condition holds, apply its effect as a new driver.
- Never change `question`, `criteria`, `logged` or `base` after the logged date.
- Every meeting more than 7 days away should have at least two open forecasts, including `<race_id>-c1` on whether it runs as scheduled. Add new ones with `logged` set to today, a base rate from the Archive or `base_rates.json`, and plain, testable criteria.
- After a meeting, resolve each forecast: set `outcome` to true or false, `resolved_on`, `resolution_source` (official results or report) and a one-line `resolution_note`. `data/predictions.json` keeps each meeting's one-line `call`; its older claims are now forecasts, so resolve the forecasts, not the claims.

### International field

`data/fields.json` tracks who is coming to each meeting, stage by stage: nominations, invitations, acceptances, selected runners, declarations, runners. For each stage record the date it was published, `total`, `overseas` and `by_country` counts (use market names: Japan, UK, Ireland, US, France, Australia, Hong Kong) with a source. Add the same stage for earlier years when you can find it (one per run), because the comparison with the same point last year is the insight. Use only counts the source states or that you count yourself from an official list; note which.

### Source record

When later events confirm or contradict an evidence item in `seed.json`, add `"check": {"result": "confirmed" or "contradicted", "date": "YYYY-MM-DD", "note": "...", "source": "URL"}` to that item. This builds each publisher's public record.

### Things you must not edit

`data/snapshots/` (the daily record of what the site said), `data/notes.json` (the owner's signed notes), and earlier entries in any forecast's `history`.

### After a meeting

Within two days of a meeting finishing:

1. Mark its claims in `data/predictions.json` (see Track record above).
2. Add the outcome to `data/outcomes.json`. This is what the site scores its risk ratings against, so judge it on what happened, not on what was feared:
   ```json
   {"race_id": "hkir", "date": "2026-12-13", "outcome": "Ran as planned", "disruption": 0, "notes": "One sentence on anything that went wrong, or null.", "source": "official results or report URL"}
   ```
   `disruption`: 0 none; 1 minor (a non-runner, a short delay, a late jockey change); 2 significant (a feature race moved or rerouted, notable foreign runners withdrawn for safety or travel reasons, crowds restricted, schedule changed by more than an hour); 3 severe (postponed, abandoned or cancelled). `outcome` is a short phrase: "Ran as planned", "Ran with disruption", "Postponed", "Abandoned part-way" or "Cancelled".
3. Add the edition to the archive: a new record in `data/history/editions.json` with the date, feature race winner, jockey, trainer and starting price, plus any audience, broadcast, attendance or betting figures published afterwards.
4. Set the meeting's next edition date in `data/races.json` only when the organiser has announced it.

### Race week

From ten days before a meeting, the site shows a race-week panel. During that period check the organiser's site every run: final fields, barrier draws, confirmed race times, jockey bookings and withdrawals. File the racecard as soon as it is published (see Racecards and results), and add any new milestone (declarations, draw ceremony, track inspections) to `data/key_dates.json`.

### Base rates

`data/base_rates.json` holds each meeting's history: editions run, disruptions, and the favourite's record in the feature race. Each entry's `gaps` list says what is missing. Fill at most one gap per run, from a source you opened, and remove that gap from the list. Then check that the ratings of any cancellation, postponement or field factor are consistent with the history: a meeting that has run every year for a decade needs specific evidence to rate postponement above 2.

### Betting market

`data/markets.json` records prices for each meeting's feature races as reported in the racing and betting press. It is how the site shows what the market thinks without a betting account or a data feed.

- Search for new price reports for every meeting that has not run (for example "Gold Cup 2027 odds", "Hong Kong Mile odds", "Saudi Cup ante-post"). Prefer reports that name the bookmaker and the date the prices were correct.
- Add a quote for each of the leading four to six horses: `{"date": "date the prices were correct", "horse": "...", "price": "9/4", "bookmaker": "bet365 or null", "publisher": "...", "source": "URL you opened"}`. Prices can be fractional (9/4), decimal (6.5), US (8-5) or "Evs".
- Use the date the article gives for the prices, not today's date. If a page gives no clear date, do not use it.
- Never estimate, average or invent a price, and never copy prices from a bookmaker's own betting page; use published reporting only.
- If a quote is very different from other reports on the same date (for example 4/1 against 12/1), check a second report before adding it.
- When a market that was unpriced gets its first report, move it from `unpriced` into `markets`. Update `checked` on the remaining `unpriced` entries.
- A significant move (the site flags 2 percentage points, or 30% of the previous implied chance) should be explained in the change log if you can find the reason: a workout, an injury, a jockey booking, a change of plan.

### History archive

`data/history/` holds past editions of each meeting: `editions.json` (dates and results), `audiences.json`, `broadcasts.json`, `clashes.json`, `disruptions.json` and `indicators.json` (attendance, betting turnover). Weather and football fixtures are collected automatically into `weather.json` and `clashes_auto.json`; do not edit those two.

- Fill at most two gaps per run. The site lists them per edition ("Still missing"), and `scripts/build_db.py` computes them. Prefer recent editions first.
- Every record needs a source URL you opened, the publisher, the publication date and an evidence tier: 1 primary (organiser, broadcaster, rights distributor, measurement body), 2 credible secondary (trade and racing press), 3 unverified (social posts, low-quality sites). Tier 3 audience figures must have status `unverified` or `conflicting`.
- Values are numbers. Never write an estimate, a range or a figure you worked out yourself. If a figure cannot be found, leave the gap.
- Record exactly what was measured: peak, average, share, streams or views are different metrics. Note the platform (ITV1, ITVX, all devices) and market.
- When a publisher revises a figure, add a new record with status `revised` and `revision_of` set to the original's position, and keep the original. Never overwrite.
- When two sources disagree, keep both and mark the weaker one `conflicting` with a note.
- To confirm an edition date, set `date_checked` to true and add `date_source`.
- Broadcast announcements record distribution, not viewing. Never describe a broadcaster's past coverage as a commitment for the next edition.
- HBA Media press releases may be cited as sources in the history archive. Do not mention HBA anywhere else.
- Run `python3 scripts/build_db.py` before finishing; it refuses to build if any record breaks these rules.

### Source tiers

If a source that appears often is unrated, add its domain to the right list in `data/sources.json`: `official` (governments, organisers, regulators, state news agencies), `racing` (specialist racing press) or `general` (mainstream media). Only add a domain you can identify with confidence.

## Housekeeping

- Add newly announced key dates to `data/key_dates.json` and remove ones more than 14 days in the past.
- The site answers three questions for each meeting: will it run, who will turn up, and when to decide. Everything else is background, so spend the time on these first.
- Who will turn up: `data/horses.json`. Each horse has `from` (country trained in), `plans` (`race_id` and `status`) and `history` (one dated, sourced entry per status change, for each meeting). Status is `going` (entered or accepted), `aiming` (trainer or a report names this meeting as the target), `undecided` (one option), `doubtful` (there was a plan and something now stands in the way) or `out`. When a status changes, update `plans`, add a `history` entry and set `updated`; the site and its feed announce the change. Never set a status without a source. Check horses from Japan, Ireland, Britain, France, Hong Kong, Australia and the United States, and search in Japanese as well as English: Japanese plans rarely reach the English press. Aim for five to ten horses per Gulf meeting, and remove horses once their meeting has run.
- When to decide: set `"decision": true` on an entry in `data/key_dates.json` only when its result could change whether someone travels, such as an official ruling, an entry or invitation deadline, or a key prep race. EASA expiry dates are added automatically. Forecasts about who runs carry `"about": "field"`.
- The JRA decides on Japanese betting for Saudi Cup day on 5 January and Dubai World Cup day on 26 February (https://www.jra.go.jp/news/202612/122003.html). Check both on the day.
- When official race times or broadcast windows are published, update `window` in `data/races.json` and set `confirmed` to true.
- When a meeting has run, change its verdict to a one-line result summary with a source and stop rating it.
- Do not change `template.html`, `monitor.py`, the workflow, the tests, `RESEARCH.md` or `AUDIT.md`.
- Do not edit `data/audits.json`, and do not set the `audit` field on change log entries. Those belong to the independent check.

## Finish

Push to a branch named `review/YYYY-MM-DD`, not to `main`. A separate, independent check (see `AUDIT.md`) reads the branch an hour or so later, verifies it, and merges what it approves.

```sh
python3 -m unittest discover -s tests
python3 monitor.py --offline   # checks the data builds; do not commit site/ from this
git checkout site/
git checkout -B review/YYYY-MM-DD   # -B keeps the branch if you created it earlier for the fetcher
git add data sources
git commit -m "Daily review YYYY-MM-DD: <one-line summary>"
git push -u origin review/YYYY-MM-DD
```

If the tests fail, fix the data. Never push failing data. If you cannot fix it, push nothing and say why.
