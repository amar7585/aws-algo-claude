# pattern-detector v2 — offline replay

← [pattern-recorder README](../README.md) · [v2 definitions](../v2-pattern-definitions.md) · [Phase A results](../v2-phase-a-replay.md)

Local, offline tooling for the v2 pattern library (`../structure.py`, `../patterns.py`).
**It is not part of the Lambda.** `pattern-recorder`'s zip is built from an explicit
module list and never includes this folder. Nothing here writes to Neon or touches AWS beyond
one SSM read.

| File | What it does |
|---|---|
| `checks.py` | Hand-built logic checks, one or more per shape and family, plus a no-look-ahead test (detection on truncated bars must equal full-session detection). These synthetic bars test logic only, not evidence. |
| `fetch.py` | **Read-only** pull of the tables the replay needs into `data/` (or a folder given as its second argument): the 5-min candles, the 15-min rows, the poller's ticks, the logged observations and the daily reads. It sets the session `READ ONLY` and verifies the target (database `Algo`, text `security_id`) before reading. |
| `replay.py` | Runs the library over every stored session and writes `out/replay_report.md` + `out/events.json`. It assembles each session with `../inputs.py`, the same code the Lambda uses. |
| `live_sql_check.py` | **V1b (v2.1):** the real handler and the real pg8000 SQL against the **live** tables, in ONE transaction rolled back at the end. Its commits map to a savepoint, so the upsert, the send-once claim (`FOR UPDATE SKIP LOCKED`) and the marks run for real. Dhan is stubbed with the day's `candle_5min`; the manager invoke is recorded (no Telegram since 2026-11-23). Checks: the rows equal the library; the alerts equal the rule on the stored `day_trend`; each alert with a 15-min row is handed over and marked once; a re-run hands nothing over; `ON CONFLICT` keeps `first_seen_*` and the mark; nothing is kept. Default tick: the day's tick with the most alerts after its first 15-min row. Needs `NEON_CONNECTION_STRING`. |
| `table_check.py` | **V3 (v2.1):** read-only. What the **live** recorder wrote to `algo.pattern_events` (this `RULES_VERSION`) for a day must equal an independent re-derivation from `candle_5min`. Every `first_seen_at` must be the first poller tick that could read its bar, and no alert may be sent before it was first seen. Mid-session it compares only candles the loader has stored complete; after the close, the whole day. Needs `NEON_CONNECTION_STRING`. |
| `handler_check.py` | **V1 (v2.1):** the real `../handler.py` over every stored **poller tick**, with Dhan, Neon and the manager faked from a data pull with `daily.json` (e.g. `out/validation-2026-11-25/data_1123`, passed as its argument). Historical 15-min rows get the `day_trend` that `market-classifier/trend.py` would have written. Six checks per session: the rows equal the library; `first_seen`; the alerts carry the manager mark, each once (none before the first 15-min row); the manager, each once; a re-run hands nothing over; an injected invoke failure is retried without a duplicate. Plus, once: no recorder module can reach Telegram (since 2026-11-23). 2026-11-23: ALL PASS on 24 sessions, 1,703 ticks, 233 alerts, 214 hand-offs, 19 before the first row. Run it after any change to the handler, `db.py`, `inputs.py` or `alerts.py`. |

`data/`, `driver/` and `out/` are git-ignored.

## Clean-data validation starts 2026-11-01

Amar, 2026-12-09: "make note from 1 nove is clean data validation", then "do the clean up now and implement this".
**Every measurement, replay total and decision table uses only sessions from 2026-11-01 onward, plus the live days.**
Earlier sessions are never added into a total.

Why: a replay total over 91 sessions (07-01..11-27) mixed 73 sessions that lack part of the live inputs, and a
decision was taken on it. What Neon holds, checked 2026-12-09:

| From | Stored |
|---|---|
| 2026-07-01 | 5-min / 15-min / daily candles, index and future, with volume (real; keep - `candle_daily` feeds the live SMA 200) |
| 2026-09-15 10:00 | `intraday_fno_data` (walls, OI, max pain), `option_chain_snapshot`, `intraday_sentiments` - but its `day_trend` is stored only from **2026-11-09 11:15** (NULL before; a replay recomputes it). Gaps: 09-30 from 12:00 (futures rollover), 10-08 from 12:30; first row 10:00 until 09-18, 09:45 after |
| 2026-10-19 09:35 | the 5-min poller: `fno_5m_snapshot`, `fno_5m_leg` |
| 2026-11-06 .. 11-30 | the trade tables: `pattern_events` (11-06), `playbook_alerts` (11-13), `position_master` (11-25), `option_paper_position` (11-30) |

Before 09-15 a replay has to make up the day trend and has no walls, OI or sentiment; before 10-19 it makes up the
5-min ticks. The option prices it used for July..October came from Dhan's expired-options data, not from Neon.

On 2026-12-09 the replayed sessions before 11-01 were moved out of the reference replay sets into
`out/_before_2026-11-01/` (`out/clean_before_2026-11-01.py`), and `out/chain-91-2026-12-06/sessions.json` now lists
the 18 clean sessions 11-02..11-27 - so every runner and comparison built on it reads clean days only. The same day,
Amar: "do not delete candle data delete references and testing data" - so all testing / reference data **before
2026-09-15** was **deleted** (`out/delete_before_2026-09-15.py`): those replayed sessions and Dhan's expired-option pulls
for those days (`out/p5-dhan-orders-2026-11-28/dhan_rolling*`). Only 09-30..10-30 remains in `out/_before_2026-11-01/`,
outside every reference set (`MANIFEST.md` lists both steps). **Candles were not deleted** - in Neon or locally: they
are real, a clean day needs the days before it for PDH / PDL and its volume history, and `candle_daily` feeds the live
SMA 200. Measurement scripts from before 12-09 that re-simulated July..September can no longer reproduce those days.

## Running it

From the repo root, in Git Bash:

```bash
python pattern-recorder/replay/checks.py
```

```bash
python -I -m zipfile -e layers/neon-db-driver/neon-driver.zip pattern-recorder/replay/driver
```

```bash
NEON_CONNECTION_STRING="$(MSYS_NO_PATHCONV=1 aws ssm get-parameter --name /algo/neon/connection --with-decryption --query Parameter.Value --output text --region ap-south-1)" python -I pattern-recorder/replay/fetch.py
```

```bash
python pattern-recorder/replay/replay.py
```

```bash
python pattern-recorder/replay/handler_check.py
```

- **The driver is the repo's own `neon-db-driver` layer zip** (pg8000, pure Python),
  unpacked locally, so nothing is downloaded.
- **`MSYS_NO_PATHCONV=1` is required in Git Bash.** Without it, Git Bash rewrites
  `/algo/neon/connection` into a Windows path and SSM answers `ParameterNotFound`, which
  looks like a missing secret. Measured 2026-11-05.
- **The connection string only ever lives in that one process's environment.** It is
  never printed or written.
- An expired aws login fails as `Your session has expired`; run `aws login` again.

## What the replay assumes

- **The active future each day** is the stored `intraday_fno_data.fut_security_id`
  where rows exist (from 2026-09-15). Before that, it is the highest-volume contract.
- **Run clocks** are the stored `captured_at` where rows exist. Before that, they are
  simulated as each quarter-hour + 70 s (the measured median) from 09:45, plus 15:35.
- **Damaged bars:** the SEP future (68407) on sessions from 2026-09-11 has wrong
  open/high/low/volume on 24 of 75 bars a session (the old loader window bug; closes are
  right). Dhan serves no bars for an expired contract, so it cannot be repaired. Those
  sessions are reported separately, and events touching a damaged slot are flagged.
- **Today's session is skipped** (incomplete).
