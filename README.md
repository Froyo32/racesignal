# RaceSignal

Will it run, which top horses are coming, and which dates settle it, for six big race meetings: Hong Kong International Races, Pegasus World Cup, Saudi Cup, Cheltenham Festival, Dubai World Cup and the Grand National.

Live site: https://froyo32.github.io/racesignal/

Independent, and built from public sources.

## What's in it that you can't look up

| File | Contents |
| --- | --- |
| `data/events.json` | What happened to every other big sports event in Saudi Arabia since Riyadh's airport was hit, and in the rest of the Gulf since the Iran war began: ran, or called off, and with how much notice |
| `data/withdrawals.json` | How the 2026 Dubai World Cup field came apart, day by day |
| `data/flights.json` | Who is flying to Riyadh and Dubai, and the return dates already dropped |
| `data/horses.json` | Horses' plans, each with a dated source, including ones reported only in Japanese |
| `data/advice.json` | Five governments' travel advice and Europe's airspace warnings, collected automatically |
| `data/forecasts.json` | Dated probabilities, their reasons, and how they turned out |
| `data/history/` | Ten years of results, audiences, attendance and Japanese betting |

The rest of `data/` supports those: verdicts (`analysis.json`), sourced evidence (`seed.json`), dates (`key_dates.json`), prices (`markets.json`), racecards and results.

## How it runs

- `monitor.py` checks official pages and headlines every two hours and builds `site/`. The headlines are leads for the review and aren't shown to readers.
- Each morning a research review follows `RESEARCH.md` and pushes to a `review/` branch. A second, separate check follows `AUDIT.md` and merges what it can verify.
- The page (`template.html`) is one file with no libraries. The Atom feed (`changes.xml`), calendar (`racesignal.ics`) and CSV files are built with it.

```sh
python3 -m unittest discover -s tests   # check the data and code
python3 monitor.py --offline            # rebuild from the files, no network
```

Standard library only, no keys. Everything in this repository is public, so keep confidential material out.

## Limits

A small record can mislead. The groups in `events.json` were drawn after seeing the first results. Airline dates change without warning. The horse list covers reported plans, not whole fields. None of this is travel, safety or betting advice.
