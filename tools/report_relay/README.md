# Report a Problem's relay

The app's Report a Problem (`packages/player/src/exp_runtime/problem_report.py`) sends its report to this Cloudflare Worker, which
makes an issue of it in a **private** repository, with the picture and the story's save kept as files there. The app holds only the Worker's
address; the GitHub key is the Worker's secret.

An episode or add-on the project doesn't have can follow its report (`PUT /files/SHA256?report=ID`). The Worker streams it into
the month's release of the same repository (`files-YYYY-MM`, made the first time) as `SHA256.exp`, and the issue links it. The
same file is stored once a month.

## Setting it up

1. A private repository with a README (`REPO` in `worker.js`).
2. A Worker with `worker.js` as its code. Cloudflare Access stays off: the app can't sign in.
3. A KV namespace bound to it as `LIMITS` (the counts behind the limits).
4. A fine-grained GitHub key for that repository alone, with Issues and Contents (which covers releases) read and write, as the
   secret `GITHUB_TOKEN`.
5. The Worker's address in `problem_report.REPORT_ADDRESS`. While that is `None`, the page saves a copy instead of sending.

## Limits and the off switch

1.5 MB a report, 6 an hour from one network address (kept only as a daily hash), 100 a day from everyone. Past them, when a count
can't be kept, or with the variable `CLOSED` set to `yes`, the Worker turns reports away; the app keeps them and
tries again at its next starts (5 reports at most, for 30 days).
Reports sent all at once are counted in the Worker's memory too, since the KV store is read and written a moment apart. Each of
Cloudflare's places runs its own copy, so the day's 100 is also counted by the repository's own issue numbers, which all of them
see. `CLOSED` stops everything. Only `application/json` is read, so a web page can't send one from its visitors' browsers.

Files: only what an accepted report named, at the size it named; one episode of up to 50 MB, 50 MB for a report's other files
together, 40 files a day. Labels are the two games and the five systems, nothing else. Text from a report is shown as written:
it can't mention anyone or add markup.

## Trying it

`node stand_in.mjs FOLDER PORT` runs the Worker on this computer with a stand-in GitHub that writes the issues, the picture and the
save to FOLDER. An app whose `settings.json` has `"report_address": "http://127.0.0.1:PORT"` sends there (`""` sends nowhere).
`tests/test_problem_report.py` does the same.

`tools/open_report.py list | show NUMBER | open NUMBER` reads the reports back and opens the app where the player was.
`tools/known_files.py find INDEX ID` says which of the maintainer's files a report's episode is.
