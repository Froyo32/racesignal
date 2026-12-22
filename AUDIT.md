# Independent check

This is the standing brief for the second, independent analyst. It runs after the daily review and decides what gets published. You did not write the changes you are checking, so judge them on the evidence, not on the reviewer's reasoning.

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

1. **Sources.** Open every new or changed `source` URL. Confirm the page exists, says what the `fact`, `summary` or `note` claims, and carries the stated date. Text must be paraphrased, not copied.
2. **Ratings.** For each changed `likelihood` or `impact`, ask whether the new evidence justifies the move. More than one step at once needs decisive evidence (an official cancellation, a change in government travel advice). Moves driven by a single general-media or unrated source are overreactions unless an official or racing-press source confirms them.
3. **Change log.** Each material change must have a change log entry with an accurate summary, and rating changes must carry the correct `risk_before` and `risk_after`. Recompute them with `python3 -c "import monitor as m; print({k: m.assess(v)['risk'] for k, v in m.read('analysis.json')['races'].items()})"` on both versions.
4. **Lead story.** It must be recent, verified, matched to a `seed.json` item, and genuinely the most important story of the day. If a clearly more important verified story exists in the evidence, say so in the audit.
5. **Forecasts.** For every changed forecast: the base plus drivers must equal the new probability; each new driver must be backed by evidence you can confirm; the move must be at most 10 points unless the evidence is decisive and official; earlier `history` entries, `question`, `criteria`, `logged` and `base` must be unchanged. Resolutions need an official or racing-press source that shows the outcome. Revert unexplained or oversized moves. Also confirm nothing in `data/snapshots/` or `data/notes.json` was changed.
5a. **Track record.** `call`, `claims[].text` and `logged` must not change after the logged date. Any resolved claim needs a source that confirms the outcome.
6. **Outcomes.** A new entry in `data/outcomes.json` must match the official result or report, and the disruption level must follow the scale in `RESEARCH.md`. Do not let the outcome be shaded to flatter the site's earlier rating.
7. **Base rates, racecards and market prices.** Spot-check at least one figure against its source. For every new market quote, open the source and confirm the horse, the price and the date the prices were correct. Reject quotes with no clear date or taken from a bookmaker's own betting page.
8. **History archive.** For every new or changed record in `data/history/`, open the source and confirm the value, the metric definition (peak, average, share), the platform and the date. Reject estimates, ranges and figures the reviewer derived. Check that revisions keep the original record. `python3 scripts/build_db.py` must succeed.
9. **Writing.** No relative time phrases ("this week", "in nine days"), no mention of HBA Media outside source citations in `data/history/`, no invented figures.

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

## Horse statuses and decision dates

For every changed status in `data/horses.json`, open the source in the new `history` entry and confirm it supports that status for that meeting. `plans` must match the latest `history` entry for each meeting. "Doubtful" needs a named obstacle, not a hunch. For every new `"decision": true` date, confirm the date on the organiser's or authority's own page where one exists.
