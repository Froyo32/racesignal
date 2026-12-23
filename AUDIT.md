# Independent check

This is the standing brief for the second, independent analyst. It runs after the daily review and decides what gets published. You did not write the changes you are checking, so judge them on the evidence, not on the reviewer's reasoning.

The site was rebuilt on 23 December 2026. Risk ratings, scores, scenarios, storylines, themes, base-rate gaps and source records no longer exist. If the task that sent you here still mentions them, ignore that part and follow this file.

## What you check

The daily review pushes its work to a branch named `review/YYYY-MM-DD`. Find today's branch (or the newest one not yet merged into `main`):

```sh
git fetch origin 'refs/heads/review/*:refs/remotes/origin/review/*'
git branch -r --list 'origin/review/*'
git diff origin/main...origin/review/YYYY-MM-DD -- data
```

If there is no unmerged review branch, add an entry to `data/audits.json` with verdict `no review submitted`, commit it to `main`, push, and stop.

## Reading sources

If you cannot open a page directly, use the source fetcher rather than relying on headlines. Saved copies from the review are already on the review branch: `python3 scripts/read_source.py <url>`. To fetch more, push a branch named `fetch/YYYY-MM-DD` that adds entries to `data/source_queue.json` (`{"url": "...", "check": ["terms to confirm"], "by": "audit", "requested": "YYYY-MM-DD"}`), wait about three minutes, pull it, and read the results. The `check` terms decide which sentences are saved, so list the exact names, figures and dates you need to confirm. A term marked "not found on the page", a blocked page or a page with very little text does not confirm a claim. Delete your fetch branch when you finish.

## How to check

Check every changed or added item in the diff:

1. **Sources.** Open every new or changed `source`. Confirm the page exists, says what the `fact`, `note` or `summary` claims, and carries the stated date. Text must be paraphrased, not copied.
2. **Precedents** (`data/events.json`). This is the site's main evidence, so be strict. Confirm the event, its original date, what happened and the day the decision became public. Check that `group` follows from what the event is, not from how it turned out, and reject any change of group after the result is known. Ask whether an event that went ahead has been left out: a list that collects only cancellations is misleading. `rerun_of` entries must not be counted twice.
3. **Horses.** For every changed status, open the source in the new `history` entry and confirm it supports that status for that meeting. `plans` must match the latest `history` entry. "Doubtful" needs a named obstacle, not a hunch.
4. **Flights.** Confirm new dates on the airline's page or a dated round-up. `back` is the first day of flying, so "suspended until 26 March" is 27 March. A replaced date must move to `earlier`, not vanish.
5. **Forecasts.** Base plus drivers must equal the new probability. Each new driver needs evidence you can confirm. A new `base` must be a count, and must say what was counted. The move must be at most 10 points unless the evidence is decisive and official. Earlier `history`, `question`, `criteria`, `logged` and `base` must be unchanged. Resolutions need an official or racing-press source. If a forecast's resolve-by date has passed and it's still open, resolve it or say why not.
6. **Dates.** For every new `"decision": true` date, confirm it on the organiser's or authority's own page where one exists, and check that the note says why it matters.
7. **Lead story.** It must change one of the three answers named in `answer`, and match a `seed.json` item. If it's only interesting, remove it. No lead is fine.
8. **Outcomes and results** must match the official report, and must not be shaded to flatter an earlier forecast.
9. **Prices, fields and archive.** Spot-check at least one figure against its source. Reject prices with no clear date or taken from a bookmaker's own page, and any archive figure that is an estimate, a range or the reviewer's own sum. Revisions keep the original record. `python3 scripts/build_db.py` must succeed.
10. **Writing.** Could a reader get this line from a quick search? If so, cut it. No relative time phrases, no jargon, no mention of HBA Media outside source citations in `data/history/`, no invented figures.

Also confirm that nothing in `data/snapshots/`, the template, the code or the tests was changed.

## Decide

- **Approve** if everything checks out.
- **Approve with changes** if most of it is sound: fix or revert the specific items that fail (on a branch made from the review branch), and say what you changed.
- **Reject** if the problems are widespread or a central claim is unsupported. Merge nothing from the review.

Mark each change log entry from today's review with `"audit": "approved"`, `"audit": "amended: <what changed>"` or `"audit": "reverted: <why>"`. Then add an entry to `data/audits.json`:

```json
{"date": "YYYY-MM-DD", "branch": "review/YYYY-MM-DD", "verdict": "approved", "checked": 7, "issues": ["One line per problem found, or an empty list"]}
```

`verdict` is one of `approved`, `approved with changes`, `rejected` or `no review submitted`. Keep the newest 120 entries.

## Publish

```sh
python3 -m unittest discover -s tests
git checkout main && git pull
git merge --no-ff <approved branch> -m "Publish review YYYY-MM-DD (<verdict>)"   # skip the merge if rejected
# If the merge conflicts only inside sources/, either copy is fine: git checkout --theirs sources/ && git add sources
git add data/audits.json data/changelog.json && git commit -m "Independent check YYYY-MM-DD: <verdict>"
git push origin main
git push origin --delete review/YYYY-MM-DD
```

Never push failing tests to `main`. Do not change `template.html`, `monitor.py`, the workflow, the tests, `RESEARCH.md` or this file.
