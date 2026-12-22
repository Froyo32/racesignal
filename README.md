# RaceSignal v2

Will it run, who's coming, and when to decide, for this winter's international meetings: Hong Kong International Races, Pegasus World Cup, Saudi Cup, Cheltenham Festival, Dubai World Cup and the Grand National. It shows what could change each meeting, how much it matters, and what is coming up, for anyone who works in or follows the sport.

Independent project built from public sources.

## Open it

Open `site/index.html` in a browser. It works offline (fonts fall back to system serif/sans without a connection).

Built to be opened every morning before work. Views:

- **Today**: date and next meeting, the road to each meeting (countdown drawn as a racecourse straight), things to note today (generated fresh on every visit from travel advice, countdowns, forecasts, clashes, key dates and new evidence), status board, latest news, going and weather at every venue, the next 30 days of the racecard, and horses to follow.
- **Meetings**: one dossier per meeting with storylines, rated factors, scenarios, things worth preparing, signals to watch, broadcast times in each market and your own time zone, clashes, weather and evidence.
- **Racecard**: season timeline, month-by-month diary, clashes by meeting, overlap checker.
- **Going and weather**: current conditions, 7-day outlook, last week's rainfall as a ground guide, race-day forecasts from 16 days out.
- **News and evidence**: live headlines plus 47 hand-checked research items.
- **Themes** and **About the data**.

Weather (Open-Meteo) loads live in the browser and is cached for 30 minutes. Headlines are collected every two hours by the GitHub workflow: Google News RSS for each meeting and one combined GDELT search for security and weather news near the venues.

Live site: https://froyo32.github.io/racesignal/

## Where the analysis lives

All judgement is in plain JSON so an analyst can update it without touching code.

| File | Contents |
| --- | --- |
| `data/analysis.json` | For each meeting: verdict, summary, confidence, storylines, rated factors, scenarios, things worth preparing, signals to watch |
| `data/seed.json` | Sourced evidence items. Every factor cites items from here by id |
| `data/races.json` | Meeting dates, venue, organiser, feature broadcast window, monitoring markets, news queries |
| `data/fixtures.json` | Rival fixtures and cultural dates with start and end times |
| `data/themes.json` | Cross-portfolio themes and per-meeting exposure (0 to 3) |
| `data/key_dates.json` | Trial days, feature days and other dates that feed the racecard and daily notes |
| `data/horses.json` | Horses to follow, with targets and sources |
| `data/changelog.json` | Every change made by the daily review, with sources and before/after risk scores |

## Daily review

A scheduled analyst run re-researches every meeting each morning and pushes updated ratings, evidence and key dates. Its standing instructions are in `RESEARCH.md`; edit that file to change how it works. Each change is logged in `data/changelog.json` and shown on the site, and the collector keeps a daily history of each meeting's risk score for the trend lines.
| `data/config.json` | Feed lookbacks and weather thresholds |

To update a call: change a factor's `likelihood` or `impact` (1 to 5), add evidence to `seed.json`, and rebuild. Scores recalculate.

## Scoring

Factor weight = 0.8 × (likelihood ÷ 5) × (impact ÷ 5)². Score = 100 × (1 − product of (1 − weight)). Impact is squared so a possible-but-serious factor outweighs a likely-but-minor one. Bands: under 30 low, 30–49 moderate, 50–69 high, 70+ severe. Scores rank exposure; they are not probabilities or audience forecasts.

## Rebuild

```sh
python3 -m unittest discover -s tests -v   # 24 tests
python3 monitor.py --offline                # rebuild from the JSON files only
python3 monitor.py                          # also fetch GDELT headlines and Open-Meteo forecasts
```

Standard library only; no keys. The GitHub Actions workflow in `.github/workflows/monitor.yml` runs tests, collects and publishes to GitHub Pages every two hours if you push this folder to a public repository and enable Pages (Settings → Pages → Source → GitHub Actions). Public Pages exposes everything in the folder, so keep confidential material out.

## Limits

- Research snapshot dated 1 December 2026. The Saudi Cup situation is moving weekly; recheck FCDO advice and organiser statements before acting.
- Broadcast windows marked "estimated" are based on prior-year timings. Replace them when 2027 schedules are published.
- Monitoring markets are the main broadcast and betting markets for each meeting, chosen by the analyst.
- Rival fixtures are a hand-picked list of the biggest events, not complete schedules.
- Automated headlines (GDELT) are unverified and labelled as such.
- Not a safety or travel advice service.
