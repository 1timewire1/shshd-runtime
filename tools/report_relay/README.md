# Report a Problem's relay

The app's Report a Problem (`packages/player/src/exp_runtime/problem_report.py`) sends its report to this Cloudflare Worker, which
makes an issue of it in a **private** repository, with the picture kept as a file there. The app holds only the Worker's
address; the GitHub key is the Worker's secret.

## Setting it up

1. A private repository with a README (`REPO` in `worker.js`).
2. A Worker with `worker.js` as its code. Cloudflare Access stays off: the app can't sign in.
3. A KV namespace bound to it as `LIMITS` (the counts behind the limits).
4. A fine-grained GitHub key for that repository alone, with Issues and Contents read and write, as the secret `GITHUB_TOKEN`.
5. The Worker's address in `problem_report.REPORT_ADDRESS`. While that is `None`, the page saves a copy instead of sending.

## Limits and the off switch

1.5 MB a report, 6 an hour from one network address (kept only as a daily hash), 100 a day from everyone. Past them, or with the
variable `CLOSED` set to `yes`, the Worker turns reports away and the app keeps them for another day. Text from a report is shown
as written: it can't mention anyone or add markup.

## Trying it

`node stand_in.mjs FOLDER PORT` runs the Worker on this computer with a stand-in GitHub that writes the issues and the picture to
FOLDER. An app whose `settings.json` has `"report_address": "http://127.0.0.1:PORT"` sends there (`""` sends nowhere).
`tests/test_problem_report.py` does the same.
