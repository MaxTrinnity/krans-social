# krans-social

Scheduled Instagram posts for @krans.is (2027). Images in `img/`, dates and captions in `schedule.json`.

- Runs twice a day (09:37 and 19:41 Reykjavík) and posts **one** due post per run.
- Only posts when the repository variable `POSTING_ENABLED` is `true`. Set it to `false` to pause everything.
- `posted.json` records what has gone out, so nothing is posted twice.
- The token lives only in the secret `IG_TOKEN`.
