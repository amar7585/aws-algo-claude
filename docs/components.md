# Components

← [Back to root README](../README.md) · [Architecture](architecture.md) · [Flow charts](flow.md)

## Register

| Component | Kind | Cadence | Status | Docs |
|---|---|---|---|---|
| `instrument-master-loader` | Lambda function | monthly | **built, running** | [README](../instrument-master-loader/README.md) |
| `auth-dhan-broker` | Lambda function | daily, weekdays 07:30 Mon → 08:30 Fri — also the holiday gate; its last step starts an order server: zone 1b, else 1c | **built, running** (`HKz2623b…` since 2027-01-01 10:27, rollback version 3) | [README](../auth-dhan-broker/README.md) |
| `trading-calendar` | reference data, no Lambda | seeded by hand, yearly | **seeded** | [README](../trading-calendar/README.md) |
| `daily-market-sentiment` | Lambda function | weekdays 09:35 (daily read + morning brief) and 15:45 (evening brief, since 2026-11-23; it also stops both order servers) | **built, running** (`965GA3B/…` since 2027-01-01 10:27 - both order servers stopped, rollback version 11; before it: `FYjTO03Q…` 2026-12-25 10:29 - the PDH / PDL cut at 15:30 for sessions from 2026-12-07, rollback version 8 = `tJQoYh6h…`; the order server's stop 2026-12-28 21:18, rollback version 9 = `FYjTO03Q…`; **`7DaJ+euF…` since 2026-12-29 21:31 - the gamma blast in the evening brief, rollback version 10 = `1k8rn6hg…`**) | [README](../daily-market-sentiment/README.md) |
| `neon-db-driver` | Lambda layer | — | **built** | [README](../layers/neon-db-driver/README.md) |
| `neon-access` | Lambda layer | — | **built** | [README](../layers/neon-access/README.md) |
| `intraday-data-loader` | Lambda function | after every quarter hour, 09:45–15:35, **last** (about 80 s after it, since 2026-12-30), as three rules; it invokes nothing | **built, running** | [README](../intraday-data-loader/README.md) |
| `error-notifier` | Lambda function | on failure only | **built, running** | [README](../error-notifier/README.md) |
| `market-classifier` (layer) | Lambda layer | — | **built** | [README](../layers/market-classifier/README.md) |
| `intraday-market-sentiment` | Lambda function | its own three rules, 5 s after every quarter hour, 24×/day (since 2026-12-30) — **measures** | **built, running** | [README](../intraday-market-sentiment/README.md) |
| `market-classifier` (function) | Lambda function | invoked by sentiment, 24×/day — **judges**; it invokes nothing since 2026-12-30 | **built, running** | [README](../market-classifier/README.md) |
| `pattern-recorder` | Lambda function | invoked by `intraday-fno-poller` as its last step, 71×/day — v2.1 patterns (rules v2.2 since 2026-11-19, v2.3 since 2026-12-20, v2.4 since 2026-12-25) → `pattern_events`, alerts on to the strategy plane once each (to Telegram as well until 2026-11-23 23:33, when that code was removed); since 2026-11-14 also hands **every** tick on — to strategy-manager until 2026-11-23 17:22, to `risk-manager` since; since 2026-12-09 each handed-over index candle carries `vwap`, `fut_close`, `fut_vwap` | **built, running** (v2.1 live since 2026-11-09 16:04; v2.0 from 2026-11-06 09:45; no Telegram since 2026-11-23 23:33; `K+UvjoKq…` 2026-12-09 17:51 - the VWAPs; **`lgqjUXzi…` since 2026-12-20 19:27** - rules v2.3, PDH / PDL without the closing auction, rollback version 5 = `K+UvjoKq…`; **`UkmJzP7m…` since 2026-12-25 10:29** - rules v2.4, that cut at 15:30 for sessions from 2026-12-07, rollback version 6 = `lgqjUXzi…`) | [README](../pattern-recorder/README.md) |
| `risk-manager` | Lambda function | on each v2.1 alert and every 5-min tick, invoked by `pattern-recorder` — the kill switch, the hard rules (15:00, the 15:15 time exit), the limits (since 2026-11-28 the daily loss in option rupees, ₹20,000, from the paper option record + one batched Dhan quote while an option is open); hands strategy-manager the payload + `run`; since 2026-12-01 `run` also carries the **trend confidence score** (per side; record only until 2026-12-09; since 2026-12-09 structure + levels + VWAP, −3..+3, with each side's lots - +3 → 3, 0..+2 → 2, below 0 → 1 - which size the trend's entries); since 2026-12-12 one open trade per playbook (the trend and the sweep can each hold one); since 2026-12-20 at most 3 trades a day for the 5 EMA short; since 2026-12-26 17:34 +1 in the score when price is moving away from VWAP (−3..+4), and since 18:10 that day no trend and no sweep on an expiry day; since 2026-12-30, on a day with a real order, compares our table with Dhan's own position on every 5-minute run ([the rules](../risk-manager/README.md#our-table-against-dhan-reconcilepy--deployed-2026-12-30-1631-ist)) | **built, running** (P2b, live 2026-11-23 17:22 IST; first session 2026-11-25; `hcXjKr4u…` 2026-11-28 18:08; `xPSb//xD…` 2026-12-01 08:53; `zQs9B+QN…` 2026-12-02 09:38 (lots by room, run v2); `rCP+lkWq…` 2026-12-05 15:09 (one trade at a time); `9gCgIbkB…` 2026-12-09 17:51 (VWAP in the score, lots by score); `kLkaNbe5…` 2026-12-12 19:39 (one open trade per playbook); `Orn2Tmst…` 2026-12-20 13:38 (the 5 EMA's 3 a day); `UkeBz+kS…` 2026-12-26 17:34 (+1 away from VWAP); `j0QI9Mk6…` 2026-12-26 18:10 (trend and sweep off on expiry days); `lgP0wUp4…` 2026-12-29 21:31 (answers the gamma blast); **`lU7r8M1M…` since 2026-12-30 16:31** (our table against Dhan), rollback version 12 = `lgP0wUp4…`; **`eWhzFc7b…` since 2026-12-31 16:49 IST** (no 5 EMA entry after 12:00), rollback version 13 = `lU7r8M1M…`) | [README](../risk-manager/README.md) |
| `strategy-manager` | Lambda function | on each v2.1 alert, invoked by `risk-manager` since 2026-11-23 (context v4: each playbook gets the risk manager's mode) — a pure router: `day_trend` up/down → the trend playbook, `none` → nothing (registry removed with bias, 2026-11-19); on **every 5-min tick** (since 2026-11-14) → `TICK_PLAYBOOKS` | **built, running** (`8EFZ9y+5…` since 2026-12-02 09:38 - accepts run v2, rollback version 2 = `jqV8KvNo…`) | [README](../strategy-manager/README.md) |
| `strategy-range-liquidity-sweep` | Lambda function | on **every 5-min tick**, via the manager's `TICK_PLAYBOOKS` (since 2026-11-14; before that on a no-trend `sideways\|range-bound` alert) — one rule set since 2026-11-19, trade follow-up (since 2026-11-22: 2 of 3 lots booked at T1, the 15-min range midpoint; the last lot to T2), alert register → `playbook_alerts`; trades recorded through `order-manager` since P2a (2026-11-22), messages through it since P2b (2026-11-23) | **built, running** (sending since 2026-11-14 18:25; register on since 22:01; first live session 2026-11-16; `LEjjCOfb…` 2026-12-02 09:38 (lots by room); **`e4aCxyFT…` since 2026-12-05 15:09** - one trade at a time, never opens late; rollback version 16 = `LEjjCOfb…`; since 2026-12-12 19:39 it also runs while the trend holds a trade - one open trade per playbook, a risk-manager change only; not run on an expiry day since 2026-12-26 18:10, also a risk-manager change only) | [README](../strategy-range-liquidity-sweep/README.md) |
| `strategy-trend-pullback` | Lambda function | on an alert whose `day_trend` is up or down — the trend-day hold playbook; since P2b (2026-11-23) also on every tick while it holds a position: entries through `order-manager`, the decided trail after entry; since 2026-12-09 the VWAP entry check (index and future) and the score's lots | **built, running** (sending since 2026-11-11 16:56; shadow from 2026-11-09 22:33; `TNPmQWKJ…` 2026-12-02 09:38 (lots by room); `wfjjQNt1…` 2026-12-05 15:35 (the early protect); **`r5wmb68y…` since 2026-12-09 17:51** - the VWAP check + lots by score, rollback version 8 = `wfjjQNt1…`; not run on an expiry day since 2026-12-26 18:10, a risk-manager change only) | [README](../strategy-trend-pullback/README.md) |
| `strategy-five-ema-short` | Lambda function | on **every 5-min tick**, via the manager's `TICK_PLAYBOOKS` (since 2026-12-20) — the 5 EMA short, **Amar's own rule since 2026-12-31 16:50 IST**: a candle wholly above the 5 EMA at the 15-min high / low, PDH or PDL, then a short when the next candle closes below its low, only while more of the Nifty 50 stocks are down than up; the SL counts on a 5-min close and moves down to each new swing high, no target; 1 lot, its own one position; every step through `order-manager` | **built, live**, on paper from 2026-12-20, **real Dhan orders since 2026-12-29 22:27 IST** (an order-manager switch); `IS+TC7MH…` from 2026-12-20 13:20; **`lIUkAcSZ…` since 2026-12-31 16:50 IST** (his rule and the stocks' count), rollback version 1 = `IS+TC7MH…`, together with order-manager and risk-manager | [README](../strategy-five-ema-short/README.md) |
| `strategy-gamma-blast` | Lambda function | **every minute 13:59 to 15:19 IST, Mon to Fri**, its own schedules (since 2026-12-29); leaves at once unless the option expires today — the expiry-day gamma blast: the ATM option up 20% in one minute, 1 lot; asks `risk-manager`, buys and sells through `order-manager` | **built, live on paper** (`U4a4QBp4…` since 2026-12-29 22:28; first expiry day Tue 2027-01-05) | [README](../strategy-gamma-blast/README.md) |
| `order-manager` | Lambda function | synchronous invoke, one signal per call — from the sweep (P2a, since 2026-11-22 22:16), trend and risk-manager (P2b, since 2026-11-23). The only writer of `position_master` and the only sender of trade messages. Since 2026-11-28 also the paper 1 ITM option (`OPTION_PAPER=on`, from Mon 2026-11-30) → `option_paper_position`, priced live from Dhan (data reads only), one option line on the message. Since 2026-12-01 it stores the risk manager's confidence score on each opening row (`position_master.confidence`) with one line on the entry message (record only until 2026-12-09; since then the line shows the VWAP part). **Since 2026-12-29 the 5 EMA's trades are real Dhan orders** (`LIVE_PLAYBOOK`) → `order_master`, sent through `dhan-order-sender` | **built, running** (P1 2026-11-22 21:16 IST; the kept connection + 256 MB since 2026-11-23 15:32; `0b6JDpBs…` 2026-11-28 18:08; `S+ZcDcpZ…` 2026-12-01 08:52; `/NbCNtDU…` 2026-12-09 17:51 (the confidence line); the phone message format `0mHG9CmQ…` 2026-12-23 10:53 and `0Sj+Rgo5…` 2026-12-24 11:43; real orders `g09FWfcg…` 2026-12-29 21:24, rollback version 7 = `0Sj+Rgo5…`; `oRcw9r7L…` 2026-12-29 21:31 (the gamma blast's contract); **`gY8SwsdD…` since 2026-12-29 23:15** (real orders at the ask / the bid), rollback version 9 = `oRcw9r7L…`; **`BrC4t9qo…` since 2026-12-30 09:58** (one try for a real buy), rollback version 10 = `gY8SwsdD…`; **`kEqeZPOM…` since 2026-12-30 11:08** (its buy limit follows the 5-second start), rollback version 11 = `BrC4t9qo…`; `X6ccjU+C…` 2026-12-30 12:27 (120 s for a real buy at a quarter hour), rollback version 12 = `kEqeZPOM…`; **`vGW9hSyL…` since 2026-12-30 16:31** (the step `SOLD OUTSIDE`), rollback version 13 = `X6ccjU+C…`; **`EM7PfEb+…` since 2026-12-31 16:49 IST** (a real trade's SL can move, and it can be sold on it), rollback version 14 = `vGW9hSyL…`) | [README](../order-manager/README.md) |
| `dhan-order-sender` | Lambda function | synchronous invoke by `order-manager` only, for a real trade: check, place, modify, cancel. The only function that can place a Dhan order; it runs in the order server's private subnet | **built, running** (`riVRpL40…` since 2026-12-29 21:20; no real order yet) | [README](../dhan-order-sender/README.md) |
| the two order servers, one on at a time | EC2 `t4g.nano`, ap-south-1b and ap-south-1c | on a trading day, from the morning token to the evening brief | **built, running** (1b since 2026-12-28 21:18, 1c since 2027-01-01 10:17) | [how a real order reaches Dhan](architecture.md#how-a-real-order-reaches-dhan) |

Everything above the divider exists and runs. See
[architecture.md](architecture.md) for why none of these sit inside a state
machine: each runs on its own clock, and a failure in one should raise its own
alarm rather than fail a session.

**There is no Step Functions state machine and no History/Regime split.** An
earlier design recorded both; what got built instead is `daily-market-sentiment`
doing the daily fetch and the daily read in one function on one schedule, and
three intraday timers — the sentiment, the 5-minute reading that starts the
playbooks, the candle loader — in a fixed order at every quarter hour.

**The schedules.** Monthly for the instrument master, one per weekday for the
token (07:30 Monday, fifteen minutes later each day to 08:30 Friday), 09:35 for
the daily read and the morning brief, 15:45 for the evening brief (since
2026-11-23, the same function), the expiry-day playbook's own three
(`strategy-gamma-blast`, every minute 13:59 to 15:19, since 2026-12-29), and the
three intraday trios. Since 2026-12-30 a quarter hour runs in this order
(Amar: "if there is run for 15min sentiment it should happen before playbook run"):

1. `intraday-market-sentiment-open/-session/-close` — 5 seconds after every
   quarter hour from 09:45 to 15:15, and in the 15:30 minute, 24 runs a day. It
   invokes `market-classifier`, which saves the judgement about 33 seconds after
   the quarter hour.
2. `intraday-fno-poller-open/-session/-close` — 71 runs a day: 5 seconds after
   every five-minute close since 2026-12-30, the first three (09:36-09:46) and
   15:31 in the minute after it, none at 15:26 (it would re-stamp the 15:25
   bar). At a quarter hour it waits for step 1's row, 60 seconds at most. It hands
   each committed tick to `pattern-recorder`, which hands the alerts and the tick —
   through `risk-manager` since 2026-11-23 — to `strategy-manager`, which invokes
   the playbooks; see [intraday-fno-poller](../intraday-fno-poller/README.md).
3. `intraday-data-loader-open/-session/-close` — about 80 seconds after every
   quarter hour, plus the sweep after 15:35, 25 runs a day. It invokes nothing.

Until 2026-12-30 the loader ran first and started the sentiment, and the playbooks'
run did not wait for either. `pattern-detector`, the first version of the recorder,
ran behind the classifier until then; it had only written a log since 2026-11-09 and
was deleted.

**One classification, two frames.** `daily-market-sentiment` and
`intraday-market-sentiment` both call the `market-classifier` layer — the same
rules on daily candles and on 5-minute candles. Before it, the daily path
ported `detect_market_regime` (±7 score, TREND/RANGE/TRANSITION) and the
intraday path a different legacy builder (±3, TREND/RANGE), so `regime` meant
two different things depending on which table it was read from.

**The strategy plane is the one exception to "everything on its own cron", and
deliberately so.** `strategy-manager` has no schedule: its input *is*
`intraday-market-sentiment`'s snapshot, so that function invokes it
asynchronously once the row is written, and it in turn invokes the strategies
valid for the regime it classifies. A schedule there would have to guess how
long the snapshot takes, read the row back, and decide what to do when it is
not there yet. Failure domains still stay apart — every invoke is `Event`, so
no function can be failed by something downstream of it, and each has its own
log group with `error-notifier` watching.

## Built

### instrument-master-loader

Refreshes `algo.instrument_master` from Dhan's public scrip master.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 5 modules |
| Layers | `neon-db-driver` + `neon-access` |
| Package contents | `handler`, `config`, `db`, `rules`, `scrip_master` — everything outside the layer is stdlib |
| Dependencies | pg8000 (from the layer). No pandas, no `dhanhq`, no compiled wheels |
| Reads | `https://images.dhan.co/api-data/api-scrip-master.csv` (public, unauthenticated) |
| Writes | `algo.instrument_master` |
| Secrets | `NEON_CONNECTION_STRING` only — no broker credentials needed |

Full configuration, deployment notes and the known `FUTIDXBSE` rule gap are in
its [README](../instrument-master-loader/README.md).

### neon-db-driver layer

Carries [pg8000](https://github.com/tlocke/pg8000), the Postgres driver every
function here uses to reach Neon.

Chosen because it is **pure Python**: no libpq, no compiled extension. The layer
builds with a plain `pip install` on any machine, works unchanged on `x86_64`
and `arm64`, and stays inside Lambda's zip limits. psycopg2 would need a binary
matched to the Lambda runtime, and `psycopg2-binary` is explicitly not
recommended for production.

Build and publish steps are in its [README](../layers/neon-db-driver/README.md).

### auth-dhan-broker

Keeps a live DhanHQ v2 access token in SSM Parameter Store, so no session
function has to authenticate itself and no token is refreshed by hand.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 8 modules |
| Layer | `neon-db-driver`, `neon-access` — for the holiday read only |
| Package contents | `handler`, `config`, `params`, `dhan`, `db`, `notify`, `schedules`, `server` (starts an order server: 1b, else 1c) |
| Schedule | `auth-dhan-broker-mon` … `-fri`, `Asia/Kolkata`: 07:30, 07:45, 08:00, 08:15, 08:30, each with retries at +5 and +10 min (from 2026-11-09; until then `cron(0 8 ? * MON-FRI *)`) |
| Reads | `algo.trading_holiday`, `/algo/neon/connection`, `/algo/telegram/brief` |
| Writes | `/algo/dhan/token` (SSM `SecureString`) |
| Switches | `daily-market-sentiment-daily`, `intraday-data-loader-session`, `intraday-data-loader-close`, `intraday-data-loader-open`, `intraday-fno-poller-session`, `intraday-fno-poller-close`, `intraday-fno-poller-open`, `daily-market-sentiment-evening` (since 2026-11-23), `strategy-gamma-blast-first`, `strategy-gamma-blast-session`, `strategy-gamma-blast-close` (since 2026-12-29), `intraday-market-sentiment-open`, `intraday-market-sentiment-session`, `intraday-market-sentiment-close` (since 2026-12-30) — all fourteen, by name, from `MANAGED_SCHEDULE_NAMES` (each also needs its ARN in the role's policy, and a schedule with its own target role needs that role in `iam:PassRole`) |
| Secrets | `DHAN_CLIENT_ID`, `DHAN_PIN`, `DHAN_TOTP_SECRET` as env vars |

Mints a token from client id + PIN + TOTP and writes it to the parameter. An
"Invalid TOTP" refusal is retried in-run, five minutes apart, up to twice —
Dhan gives that answer to correct codes, in spells lasting minutes. Any other
failure raises; there is no fallback path.

**It also decides whether the trading day happens at all.** A holiday is a
weekday, so that weekday's schedule still fires on one: this is the only thing that
runs before every session, which makes it the one symmetric decision point.
On a holiday it disables all eleven session schedules, sends a Telegram notice and
mints nothing; otherwise it mints, stores, and enables them. The session
functions are therefore never invoked on a holiday rather than invoked and
skipping. The calendar is [`algo.trading_holiday`](../trading-calendar/README.md),
where a row means closed and absence means a normal session.

That is also why this function now carries two layers, having needed none: the
holiday read is the whole reason.

**There is deliberately no renew step.** `/v2/RenewToken` would have let one
TOTP login carry a week, but it refuses TOTP-minted tokens outright —
`"Renewal of token not allowed for this token type"`, measured 2026-09-10. The
branch was built, tested live and removed. A token lives 24 hours, so one
morning run covers the 09:15–15:30 session with hours to spare.

Full configuration, IAM, the measured API findings and what remains unknown are
in its [README](../auth-dhan-broker/README.md).

### daily-market-sentiment

Fetches daily candles for NIFTY and INDIA VIX into `algo.candle_daily`, computes
the daily read into `algo.daily_market_sentiment`, and sends the **morning brief**
to Telegram (since 2026-11-22: the gap and the first 15 minutes, the open daily
levels and FVGs, today's option-chain pain points read live, the VIX move against
its last 20 sessions). Since 2026-11-12 it then builds **today's width profile** into
`algo.intraday_width_profile` — the median 5-min candle width at each clock slot
over the previous 20 sessions, the yardstick `intraday-market-sentiment` judges
its last 30 minutes against. Seven Dhan calls at 09:35 (27.5 s on 2026-11-23).

A second schedule at 15:45 (since 2026-11-23) runs it with `{"brief": "evening"}`:
the **evening brief** — the close against PDC, VIX, the levels filled today, the
option chain, the day's trend, the paper trades from `position_master`, tomorrow's
levels (its ALERTS line went with the raw alerts, 2026-11-23). That run writes nothing (three Dhan
calls); it also stops both order servers, and the brief says so. Both briefs are always sent: a missing input becomes a marked line,
logged at ERROR, never raised (a raise would make the retries re-send the brief).

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 14 modules |
| Layers | `neon-db-driver`, `neon-access`, `market-classifier` |
| Schedule | `daily-market-sentiment-daily`, `cron(35 9 ? * MON-FRI *)`; `daily-market-sentiment-evening`, `cron(45 15 ? * MON-FRI *)` with input `{"brief": "evening"}` — both in `auth-dhan-broker`'s holiday gate |
| Switches | `MORNING_BRIEF_V2=on`, `EVENING_BRIEF=on` (unset = shadow: built and logged, not sent) |
| Secrets | `/algo/dhan/token`, `/algo/telegram/brief`, `/algo/neon/connection` |

It reads the Dhan token from `/algo/dhan/token` rather than holding broker
credentials of its own. It does **not** invoke `auth-dhan-broker` on demand —
that path cannot fire in practice, since the morning refresh (07:30–08:30, its
last retry by ~08:41) precedes the 09:35 run by at least 54 minutes and a token lives
24 hours.

Its README carries the measured facts that make it work: `fromDate` keeps only
what is stamped after it (so intraday fetches start at 00:00), the daily
endpoint lags a session, `security_id` alone is not unique, and the old sentiment
score (removed with bias, 2026-11-19) was **not** predictive of forward return.

### intraday-data-loader

Fills `algo.candle_5min`, `algo.candle_15min` and `algo.candle_1hr` for NIFTY
and the current-month NIFTY future, through the session. It computes nothing.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 5 modules |
| Layers | `neon-db-driver` + `neon-access` |
| Schedule | about 80 s after every quarter hour 09:45–15:30, behind the sentiment and the playbooks (since 2026-12-30), + a sweep after 15:35, `Asia/Kolkata` — 25 invocations a day, as three EventBridge rules (`-open` 09:47, `-session` 10:01–14:46, `-close` 15:01, 15:16, 15:32, 15:36). It invokes nothing |
| Secrets | `/algo/dhan/token`, `/algo/neon/connection` — no environment variables at all |

Which intervals a run fetches follows one rule — **fetch interval *I* when
`(run time − 09:15)` is a whole multiple of *I* minutes** — because Dhan's
intraday buckets are session-aligned from 09:15, not clock-aligned. That was
measured, not assumed, and is asserted at runtime.

The current-month future is never hardcoded: the nearest option expiry's month
names the contract, which rolls itself at each expiry. It belongs here rather
than in the daily function because its daily series is a rolled continuous one
that changes meaning at each expiry, while its intraday series is
contract-specific and safe to store per `security_id`. Each roll therefore
cold-starts the new contract, and that backfill is deliberately only 3 days
deep (`FUTURES_COLD_START_DAYS`): the 90-day one reached thin far-month bars
off the 09:15 grid and stopped the whole chain on 2026-09-30.

**Partial candles are stored on purpose** — Dhan returns the in-progress bucket
and the primary-key upsert corrects it on a later pass. A consumer tells the two
apart with `candle_ts + interval_seconds <= now`; only the newest bar per table
is ever partial. Its README carries the reasoning and the measured facts.

**Every run fetches from 00:00 IST of the newest stored day** and re-writes the
day so far. The earlier window, one interval behind the newest bar, landed on a
bucket boundary, where Dhan returns the current day's bucket missing its first
minute — and so stored short volume and wrong open/high/low on one 5-minute bar
in three, almost every 15-minute bar and six hourly bars of seven, in every
session from 2026-09-15 until the fix. Those stored bars are not repaired; see
[its README](../intraday-data-loader/README.md#the-window-start-bug).

### error-notifier

Pushes failures from every other function to Telegram. It computes nothing and
stores nothing.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 3 modules |
| Layers | **none** — stdlib plus the runtime's boto3 |
| Trigger | CloudWatch Logs subscription filters on every other log group |
| Secrets | `/algo/telegram/brief` |

**Why a log subscription rather than a `try/except` in each function.** A
timeout kills the process before any `except` runs, and an import error fires
before the handler module loads — the two failures most likely to go unnoticed.
Both still reach the log. It also touches none of the existing functions.

**Why not a CloudWatch alarm.** An alarm can only say `Errors >= 1`; the log
event carries the exception, so the message names the instrument, the interval
and the HTTP status.

Its own log group must never be subscribed to it — that is a billing loop. The
handler refuses payloads from its own log group so the mistake is inert rather
than expensive.

Deliberately no `neon-access` layer: that package imports pg8000, and this
function never touches the database.

### intraday-market-sentiment

Writes one row describing the market every fifteen minutes — futures basis and
open-interest buildup, INDIA VIX, the option-chain read (straddle, PCR, OI
walls, max pain, IV skew) for the nearest **and** monthly expiries at once, and
the advance/decline breadth of the NIFTY 50 and NIFTY 500 — plus the ten raw
option legs behind it.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 11 modules |
| Layers | `neon-db-driver`, `neon-access`, `market-classifier` |
| Schedule | its own three EventBridge rules, 5 s after every quarter hour 09:45–15:15 and in the 15:30 minute — 24 invocations a day (since 2026-12-30; before that invoked by `intraday-data-loader`) |
| Reads | `algo.instrument_master`, `algo.index_constituents` (breadth rosters), its own previous row, `algo.daily_market_sentiment`, `algo.intraday_width_profile` (today's, since 2026-11-12) |
| Writes | `algo.intraday_fno_data`, `algo.option_chain_snapshot` (the classification now lives on `algo.intraday_sentiments`, written by `market-classifier`) |
| Secrets | `/algo/dhan/token`, `/algo/neon/connection` — no environment variables required |

**It shares no tables with `intraday-data-loader`.** Everything comes from the
Dhan API — its own candles, its own chains — so a stalled loader cannot feed it
stale inputs. The single exception is **its own previous row**, read back to
provide the baseline for every `*_change_pct`: Dhan serves only a live option
chain and has no historical-chain endpoint, so an intraday OI delta cannot be
had any other way.

**`snapshot_ts` is the newest bar Dhan returns, the forming one included.** At
a 10:00 run the bucket stamped 10:00 has just opened, so the row is stamped
10:00 and `spot` is the live price — and it joins directly to the `candle_5min`
row the loader completes after 10:15. At 15:30 there is no 15:30 bucket, so the
day's last snapshot is stamped 15:25 without a special case. What is genuinely
partial on that bar — its own high, low and volume — is read by nothing: the
classification reads closes, and the session aggregates span every bar of the
day. The primary key still makes a re-run idempotent.

**It also reads `daily_market_sentiment` and passes it on**, so the manager can
stay a router with no database. The lookup is the newest row stamped *before*
today, not today's row: a daily row describes the previous session, so a row
stamped today never exists.

**It measures the last 30 minutes' width for the classifier's volatility test**
(2026-11-12): the last six closed 5-min candles' width, and that over today's
`intraday_width_profile` normal for those slots, as `recent_range_pct` /
`recent_range_vs_normal` / `recent_range_from_ts`. Without the ratio the row is
still written and dispatched — its option chain cannot be fetched again — and
the run then raises.

Two strike widths, not interchangeable: aggregates over ATM ±20, raw legs
stored for ATM ±2 (10 rows a snapshot). Both expiries sit on one row as
`near_*` / `mth_*` column pairs, and the monthly is the first monthly
*strictly after* the nearest so the two can never name the same contract.

**Breadth** (advance/decline) is measured off one `marketfeed/ohlc` fetch of
the NIFTY 500 roster — the NIFTY 50 is a subset, so both are counted from the
same payload with no extra call. The rosters live in `algo.index_constituents`,
maintained by hand because Dhan exposes no index-membership endpoint; the NIFTY
50 also has a built-in fallback list used when its DB roster is empty. Breadth
always runs, and a broken fetch raises rather than degrading to NULL. Like the
chain aggregates, breadth is stored but not yet fed to the classifier.

Its README carries the measured facts: the chain is at the flat
`/v2/optionchain` while `expirylist` is nested, futures open interest returns
as `open_interest` rather than `oi`, and IV and the greeks arrive as `0` when
Dhan did not compute them — stored as `NULL`, because `0` poisons any skew.

### strategy-manager

Decides which playbooks are valid for the market as it stands, and invokes
them. It evaluates no playbook, emits no signal and writes nothing.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 3 modules |
| Layers | `neon-db-driver` + `neon-access` |
| Trigger | **asynchronous invoke from `risk-manager`** since 2026-11-23 17:22 (P2b), which `pattern-recorder` hands each v2.1 alert and every tick; before that from `pattern-recorder` directly, once per v2.1 alert (since 2026-11-09 16:04; before that from `pattern-detector` on a confirmed turn), and on **every 5-min tick** since 2026-11-14 18:28 - no schedule |
| Writes | **nothing** |
| Secrets | `/algo/dhan/token`, `/algo/neon/connection` |

**It reads the loader's candle tables, which is a departure.**
`intraday-market-sentiment` shares no tables with `intraday-data-loader` so a
stall cannot feed it stale inputs; that reason does not transfer here, because a
snapshot row is never revisited while this function persists nothing - a stale
**It is now a pure router.** It opens no database connection, calls no API,
computes no indicator and writes no row — everything it decides on arrives in
the payload. Two things moved out of it:

- **the classification moved up**, into the `market-classifier` layer, and is
  *stored* on the snapshot row by the function that computes it. The manager
  used to recompute a 15-minute classification of its own, so the rules lived
  in two places and the regime a strategy acted on was never persisted.
- **the data fetch moved down**, into the playbooks. A playbook knows which
  bars it needs; the manager was fetching a fixed window on their behalf.

Its Dhan call for a live price went with them — the only playbook built never
read it, because a sweep is confirmed by a *closed* bar.

**Trend days route on `day_trend` first** (since 2026-11-09 22:37). The alert
arrives as `detection`; `day_trend` up or down goes to `TREND_PLAYBOOKS`
(`strategy-trend-pullback`). `none`, or no `detection`, routes nothing.
`detection`, `index_bars` and `source` pass through to the playbooks;
`context_version` is 4 since 2026-11-23 (P2b: the risk manager's `run`) and was 3
from 2026-11-19 (bias, score, max_score and confidence left the snapshot).

**Behind the risk manager since 2026-11-23 17:22 (P2b).** `risk-manager` adds `run` — its
decision per playbook: `entry_exit`, `exit_only` with the reason, or `force_exit` (the 15:15 time
exit, the daily-loss exit). A payload without `run` raises, so no playbook can run without the
kill-switch and limit check. A playbook the risk manager left out is not invoked; on a tick, the
trend playbook is invoked when `run` lists it (it holds a position). Each playbook gets its own
entry of `run`, one dispatch each. On an expiry day (since 2026-12-26) `run` leaves out the trend and
the sweep, so only the 5 EMA short is invoked; nothing changed in this function.

**Every tick goes to `TICK_PLAYBOOKS`** (since 2026-11-14 18:28). `pattern-recorder`
hands each tick over (`TICK_HANDOFF_ENABLED=on`, unset = off) and the manager sends it
to `strategy-range-liquidity-sweep` — and, since 2026-12-20, to `strategy-five-ema-short` — whatever the
regime, so an open trade keeps being followed after the context changes; each playbook applies its
own entry rules.
A playbook in `TICK_PLAYBOOKS` is taken out of alert routing, so it is never invoked
twice for one candle. (That left the old `regime|bias` registry's one filled cell
routing nothing; the registry was removed with bias on 2026-11-19.)

Full reasoning, the measured payload size and the IAM shape are in
its [README](../strategy-manager/README.md).

### strategy-range-liquidity-sweep

The 15-minute opening-range liquidity sweep: price runs a pool of resting stops,
fails to hold, closes back inside, and rotates back across the range.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 13 modules (`record.py` + `ordermgr.py` since P2a; `notify.py` removed 2026-11-25) |
| Layers | `neon-db-driver`, `neon-access`, `market-classifier` - the last for Wilder ATR only |
| Trigger | asynchronous invoke from `strategy-manager` - on **every 5-min tick** since 2026-11-14 (before that, on a no-trend `sideways\|range-bound` alert); since 2026-11-23 with the risk manager's mode in `run` |
| Reads | today's closed 5-min index candles from the payload, `candle_daily` for ATR, today's 15-min rows (`intraday_fno_data` + `intraday_sentiments`) - no broker API |
| Writes | `playbook_alerts` - the alert register (on since 2026-11-14 22:01, `REGISTER_ENABLED=on`). Every entered trade goes to `order-manager` since P2a (2026-11-22), every message since P2b (2026-11-23): order-manager writes `position_master` and sends the text. Its own other output is its log |
| Secrets | `/algo/neon/connection` |

The regime context arrives in the payload, and on every-tick runs so do today's
closed candles; the 15-min rows it judges each candle by are read from Neon. It
still calls no broker API - a sweep is confirmed by a *closed* bar, so a live tick
is exactly what it must not act on. There is still no `signal` table: the one table
it writes is its **alert register** - every level it watched today, each touch,
and whether it was entered, blocked by the gate, missed, invalid or ended - rebuilt
on every run and never read back (Amar, 2026-11-14: "re-derive and record").
`error-notifier` is the one function here that genuinely carries no layers.

**It has no memory and needs none.** The playbook caps attempts at one re-entry
per side per session, which looks like cross-invocation state; a candidate is a
deterministic function of the bars, so re-deriving the day's whole sweep sequence
each run reproduces the attempt count exactly and a re-run cannot double-count.

**The rules and the trade after entry** (since 2026-11-14; one rule set since
2026-11-19). A 2+ close push is judged structurally at its close back inside
(with one more look on the next candle since 2026-11-16), one live idea per
side, and an exit / watch / re-entry after entry. Until 2026-11-19 the
playbook's original rules ("current") ran beside these and every Telegram
message said which set produced it; Amar removed the old set on 2026-11-19
(replayed over 45 sessions: 9 trades +318 points against the old set's 5 for
+98), and its rows in `playbook_alerts` were deleted.

Its README records three places where the playbook's explicit rules and its
worked examples disagree - the sweep-band floor, the stop buffer, and the
bias-adjusted target. The third was a real bug: targeting the *nearest* cluster
member instead of the cluster's far edge would have rejected one of the
playbook's own illustrated setups on risk-reward.

Verified against the real 2026-09-11 session, which it correctly stands down:
the day spent 1.27× its true ATR14 against a 0.78× limit.

### strategy-trend-pullback

The trend-day playbook: on a day the classifier's `day_trend` reads up or down,
a key level held in the trend's direction — the trade is the hold, with the
trend. It is not a sweep and not a fade; sweeps stay with
`strategy-range-liquidity-sweep` on no-trend days (Amar, 2026-11-09).

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 7 modules (P2b added `exits.py`, `record.py`, `ordermgr.py`; `notify.py` removed 2026-11-25), **no layers**; 30 s, 128 MB |
| Trigger | asynchronous invoke from `strategy-manager` (`TREND_PLAYBOOKS`), for a v2.1 alert whose `day_trend` is up or down; since P2b (2026-11-23) also on every tick while it holds a position |
| Reads | **nothing** - the context carries the alert, today's closed index candles, the 15-min snapshot and the daily read; on a tick, its own open positions (the risk manager's `run`) |
| Writes | **no table itself** - since P2b every entry and step goes to `order-manager`, which records it in `position_master` and sends the message; its log |
| Secrets | **none** - its unused Telegram code and the role's `/algo/telegram/brief` grant were removed 2026-11-25 (order-manager sends since P2b) |
| Switch | `TELEGRAM_ENABLED=on` since 2026-11-11 16:56; unset = shadow (logged `WOULD SEND`) |

The rules, all on the index: a v2 **C2** (retest/hold) or **R1** (hold candle)
with the trend at PDH/PDL/ORH/ORL — or, since C1 (2026-11-23), at the call / put wall —
its trigger candle closing 09:45–14:30. C1
breaks and R2 sweeps stand down. Entry is the trigger candle's close. The stop is
a 5-min close back inside the opening range — below its high for a long, above its
low for a short — the line where the day trend turns off, in the classifier and the
playbook alike (rule G, 2026-11-19: the day trend is on only while price trades
outside the 15-min range; inside it is no trend). A trigger candle that has itself
closed back inside the range stands down. No risk-reward gate. **Since P2b (2026-11-23) the trade after entry is the decided
"Previous-candle trail"** (Amar 2026-11-22): 3 lots; T1 = entry + 2R, 2 of 3 sold there; the stop
moves to entry once price touches +1R and then trails the previous closed 5-min candle; the range
close stays the stop; the risk manager's time exit closes the rest at the 15:10 close. Before P2b,
T1 was the session extreme before the trigger, then break-even, T2 the rest to 15:10 - in the
message only, nothing followed. It raises rather than guessing when the trigger candle, the
opening range or a fresh daily read is missing.

Its first full session, 2026-11-11 (in shadow), had 5 dispatches: 3 candidates
(R1 holds at ORL, 12:40 / 12:45 / 13:15) and 2 stand-downs (a C1 break at 09:40,
and a 15:10 hold outside the window). The offline recompute equalled the live
log on all 5. The reference trade is 2026-11-06's PDH hold (n = 1) — not a
calibration. The rules, the replay and the reference session are in its
[README](../strategy-trend-pullback/README.md).

### strategy-five-ema-short

Its own playbook, shorts only, all four levels, 1 lot (Amar, 2026-12-20). **Since 2026-12-31 16:50 IST it is his own rule:** a candle stands
above the 5 EMA at one of the levels, the next candle closes below its low, and more of the Nifty 50 stocks are down than up.
The SL counts on a 5-min close and moves down to each new swing high; no target. On paper from 2026-12-20; **real Dhan orders
since 2026-12-29 22:27 IST** (Amar: "no shadow mode make 5 ema live"), a switch of `order-manager`.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 8 modules; 60 s, 256 MB |
| Layers | `neon-db-driver`, `neon-access` |
| Trigger | asynchronous invoke from `strategy-manager` on every 5-min tick (`TICK_PLAYBOOKS`), with the risk manager's mode in `run` |
| Reads | today's closed 5-min index candles and the daily read from the payload; the last 75 candles of `candle_5min` before today, only while it holds nothing; at an entry also `index_constituents` and one live Dhan quote of the 50 stocks |
| Writes | **no table itself** - its entry, SL moves and exit go to `order-manager` |
| Secrets | `/algo/neon/connection`, `/algo/dhan/token` (since 2026-12-31) |
| Switch | `TELEGRAM_ENABLED=on`; unset = shadow (the trade is still recorded, the message only logged) |

It decides nothing about when it runs, its last entry (12:00), how many trades it takes (3 a day) or how much the day may lose: that is the
risk manager's. Its rules,
the checks and the deploy are in its [README](../strategy-five-ema-short/README.md).

### strategy-gamma-blast

The expiry-day gamma blast (Amar, 2026-12-29): on the day an option expires, buy the ATM call or put of that contract when its
price jumps 20% in one minute. Option prices only, paper, 1 lot.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 8 modules; 120 s, 256 MB |
| Layers | `neon-db-driver`, `neon-access` |
| Trigger | `strategy-gamma-blast-first`, `strategy-gamma-blast-session`, `strategy-gamma-blast-close`: every minute 13:59 to 15:19 IST, Mon to Fri; on the holiday gate |
| Reads | `near_expiry_ts` in `intraday_fno_data`, its own trades, `option_1m`; Dhan: one option chain, then one quote a minute |
| Writes | `algo.option_1m`; the trades go to `order-manager` |
| Invokes | `risk-manager` (sync: may I buy, must I get out), `order-manager` (sync) |
| Secrets | `/algo/neon/connection`, `/algo/dhan/token` |
| Switch | `MODE`: `off` (default), `rehearse` (prices only), `paper` (live value) |

It runs outside the 5-min chain because a jump lasts a minute or two. Every limit stays with the risk manager. Its rules and the
checks are in its [README](../strategy-gamma-blast/README.md).

### dhan-order-sender

The only function that can place, change or cancel a Dhan order (since 2026-12-29). It sends what `order-manager` hands it and
says what Dhan answered; it holds no trading logic.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 4 modules, no layer; 30 s, 256 MB |
| Trigger | synchronous invoke by `order-manager`, the only role with the right |
| Network | the order server's private subnet: out over IPv6 on 443, through the server, nothing in |
| Reads | `/algo/dhan/token` |
| Writes | no table - `order-manager` keeps `order_master` |
| Limits | a buy of at most 1 lot (`MAX_BUY_UNITS` 65); NIFTY options, intraday limit orders only |

The path and the order server: [architecture.md](architecture.md#how-a-real-order-reaches-dhan). The answers and the checks are in
its [README](../dhan-order-sender/README.md).

## Planned

What is still open:

- **Dhan's own kill switch: not built.** Its own plan and approval. (Dhan orders, parked with it on 2026-11-28, are live for the 5 EMA since 2026-12-29.)
- **Market structure as its own playbook: on hold since 2026-11-30** (Amar: structure is a confirmation, not the decider). It is part of the confidence score instead.
- **The futures' 15:30 / 15:35 candles: not decided.** F&O trades to 15:40, but every component stops at 15:30, so they are never stored. See [the closing auction](architecture.md#the-closing-auction-the-index-stops-at-1515).
- **Backtesting** the playbooks under this architecture: neither agreed nor designed. `trading-algo/backtest/`
  is its own runner, position tracker and report builder, and folding it in
  would have tripled the scope of the round that built `strategy-manager` and the sweep.
- **A `short-into-liquidity` playbook:** neither agreed nor designed. It exists only
  as a skill, with no Lambda.

### Agreed on 2026-11-20, live since 2026-11-23

- **The closing-auction rule for every playbook:** no new trade after 15:00, any live trade out at 15:15. `risk-manager` owns both (P2b). The sweep had an interim of its own from 2026-11-20 22:48.
- **The risk manager:** one place for open trades, new-trade limits and the kill switch.
- **Trade management**, which it reads positions from: a position record, written only by `order-manager`: paper only until 2026-12-29, since then also the 5 EMA's real Dhan orders.

What was built, in order (section 5 of [future-implementation.md](future-implementation.md) has the decisions and the numbers):
- P1: `order-manager` and `algo.position_master` (2026-11-22 21:16);
- P2a: the sweep records every entered trade through it (2026-11-22 22:16);
- P2b: `risk-manager` in front of strategy-manager with `risk_control`; trend follows its trades; every trade message goes through `order-manager` (2026-11-23, live from 17:22; first session 2026-11-25);
- P3: the O1 limits in `risk_control` (max open 4 / 8 trades a day / daily loss 500 point-lots), in force since 2026-11-23 18:42 IST — one row, no code change; first session 2026-11-25;
- **Paper on the option, deployed 2026-11-28 18:08 IST (live since Mon 2026-11-30; the first day validated ALL PASS, option ₹+8,482.73):** order-manager buys / sells the 1 ITM option on each applied step into `option_paper_position`; risk-manager's daily loss is ₹20,000 on that record, replacing the 500 point-lots. Max open / max trades unchanged; exits still decided on the index;
- **The trend confidence score, record only, deployed 2026-12-01 08:52–08:54 IST** (Amar: market structure is a confirmation, not the decider; "yes in risk manager"; "Yes, structure base"; "build righ away"): risk-manager works out structure + levels per side on every run and hands it to every playbook; trend and the sweep carry it on their entries; order-manager stores it (`position_master.confidence`) and shows one line. Lots stayed fixed until 2026-12-09, when VWAP joined the score and its lots began to size the trend (below);
- **Lots by the daily-loss room, deployed 2026-12-02 09:38 IST** (Amar, after 12-01 ended at ₹-23,794 against the ₹20,000 limit: "Cut lots", "Cut lots, as built", "deploy now"): risk-manager hands every playbook `max_lots` = (₹20,000 + the day's option result) // ₹2,392 (`risk_control.loss_per_lot_rupees`; run v2); an entry / re-entry takes at most that many of its 3 lots, T1 sells all but the last; 0 = exit only. Measured on 93 days: 3 trades cut, +₹4,263, days past -₹20,000 2 -> 1. The room budgets only the new trade, not further loss on open ones;
- **One trade at a time, deployed Sat 2026-12-05 15:09 IST** (Amar, after 12-03's two stacked shorts: "it should run only playbook which has entered into trade", "Deploy now"): while a position is OPEN or a sweep is WATCHING, risk-manager routes only the holding playbook (ticks only; an alert invokes nothing); the sweep never opens an idea late. Measured on 91 sessions: -₹109,994, 54 entries skipped (26 won); worst day -18.4k -> -10.9k, max DD -31.2k -> -25.8k. Runner section H checks it;
- **One open trade per playbook, deployed Sat 2026-12-12 19:39 IST** (Amar, after seeing both playbooks valid while one held a trade: "yes measure one open trade per playbook", "we are going to implement that", "ok then go ahead"): replaces one trade at a time - a playbook holding a trade (or a sweep watching) manages it and opens no other; the other playbook still runs and may open its own. risk-manager only (`kLkaNbe5…`, rollback version 6). Replayed on 18 clean + 10 live days: only 11-25 changes (the trend's 10:25 long, blocked by the watching sweep, +₹12,532); the live days identical. Runner section H checks it per playbook;
- **Trend early protect, deployed Sat 2026-12-05 15:35 IST** (Amar, after 12-03's 12:00 short went 57 pts its way and bled to the loss limit: "if market move one way then the nearest swing or entry point", "Approve as planned", "Deploy now"): once a trend trade has moved 1.5 x the day's average 5-min candle its way, the stop goes to entry and then to any newer clear swing nearer to price, before +1R; from +1R as before. Measured on top of one trade at a time: +₹22,970 / 91 sessions [95% +2.9k, +54k], ≈ +₹26k with the live days. Runner section X checks it;
- **VWAP entry check + lots by the confidence score, deployed 2026-12-09 17:51 IST** (Amar, after the 12-08 13:40 long below VWAP: "add vwap check to trend entry ... in both index as well as future use vwamp and allocate it in confidance score as well", "Option 2", "Yes, deploy"): pattern-recorder hands every candle with the index's and the future's session VWAP; the trend stands down unless the trigger candle closes beyond both; the score = structure + levels + VWAP (−3..+3) and gives the trend's lots (+3 → 3, 0..+2 → 2, below 0 → 1; still cut by the room; the sweep keeps 3). Judged losses first on clean data (Amar: "we need to focus on lossess not on profit"): 18 sessions 11-02..11-27 max drawdown −₹10,106 vs −₹11,816, worst trade −₹6,545 vs −₹8,851 (total +₹53,573 vs +₹70,507); 7 live days (index ₹) drawdown −₹7,468 vs −₹25,574, worst day −₹6,266 vs −₹14,800. Runner section V + L check it;
- **The 5 EMA short, deployed Sun 2026-12-20 13:22 IST** on paper, 1 lot, with at most 3 trades a day of its own (risk-manager, 13:38 IST): see [strategy-five-ema-short](#strategy-five-ema-short).
- **+1 in the confidence score when price is moving away from VWAP, deployed Sat 2026-12-26 17:34 IST** (Amar: "dont change rules just add +1 confidance score in existing trade thats it"): risk-manager only (`UkeBz+kS…`, rollback version 9); score −3..+4, the lots rule unchanged. Numbers in its [README](../risk-manager/README.md);
- **Trend and sweep off on expiry days, deployed Sat 2026-12-26 18:10 IST** (Amar: "we will disable sweep and trend playbook on expiry keep 5ema for now", "Yes, deploy it"): risk-manager only (`j0QI9Mk6…`, rollback version 10). Replayed on 37 sessions 11-02..12-24, losses first: worst day −₹11,463 -> −₹9,828, drawdown −₹25,631 -> −₹17,461, losing days 16 -> 16, total +₹77,829 -> +₹70,239. First expiry day live Tue 2026-12-29. Runner section H4 checks it;
- **Real Dhan orders for the 5 EMA, deployed Tue 2026-12-29 21:24 IST, switched on by Amar 22:27 IST** (Amar: "so 5 ema signal will trigger the real order no paper trading order", "no shadow mode make 5 ema live"): `order-manager` (`g09FWfcg…`, rollback version 7), the new `dhan-order-sender` and the table `order_master`, through the order server of 2026-12-28. Same rules and limits, 1 lot. Since 23:15 a buy is priced at the ask and a sale at the bid (Amar: "i dont want +2", "Use ask and bid"; `gY8SwsdD…`, rollback version 9). Since 2026-12-30 09:58 a buy that cannot be sent is given up at once, never tried again later (Amar 2026-12-30). 51 of 51 deliberate faults caught offline. **First real order Wed 2026-12-30 09:52 IST:** 25500 PE x65, limit = ask ₹133.45, filled ₹133.15; the first possible one is Wed 2026-12-30;
- **The expiry-day gamma blast, deployed Tue 2026-12-29 22:30 IST** on paper, 1 lot: see [strategy-gamma-blast](#strategy-gamma-blast).
- **The 5-minute run starts 5 seconds after the close, deployed Wed 2026-12-30 11:08 IST** (Amar: "instead of waiting 1 min wait for 5 sec"): `intraday-fno-poller` and its timers; a real order goes out about 45 s after the close. See [its README](../intraday-fno-poller/README.md#5-seconds-after-the-close).
- **The order at a quarter hour: sentiment, playbooks, candle loader, deployed Wed 2026-12-30 12:37 IST** (Amar: "if there is run for 15min sentiment it should happen before playbook run right it should depend on that not the indivual entity", "deploy now"): `intraday-market-sentiment`, `market-classifier`, `intraday-fno-poller`, `intraday-data-loader`, `order-manager`; three new timers for the sentiment. `pattern-detector` deleted the same day (Amar: "Remove it"). See [the 5-minute run](../intraday-fno-poller/README.md#at-a-quarter-hour-the-sentiment-comes-first).
- **Our table is compared with Dhan, deployed Wed 2026-12-30 16:31 IST** (Amar: "it should recociliate open position with table", "Deploy now"): `order-manager` (`vGW9hSyL…`, rollback version 13), then `risk-manager` (`lU7r8M1M…`, rollback version 12). A real trade sold in the Dhan app is closed in the table at its own sale price; any other difference is a phone alert and no new real trade. It sends no order. Not yet seen on the real account: a position while it is open. See [risk-manager](../risk-manager/README.md#our-table-against-dhan-reconcilepy--deployed-2026-12-30-1631-ist).
- **Two order servers, deployed Fri 2027-01-01 10:27 IST** (Amar: "on both zone we will keep server off and in morning we will start one if fail then try second that is also failed then send message and at end of day stop both", "make it live NOW"): AWS had no free machine for the one server in zone 1b from 08:35 on. `auth-dhan-broker` (`HKz2623b…`, rollback version 3) and `daily-market-sentiment` (`965GA3B/…`, rollback version 11), a second server in 1c with its own address, registered by Amar as Dhan's primary. See [the order servers](../auth-dhan-broker/README.md#the-order-servers-2026-12-28-two-since-2027-01-01).
- **The 5 EMA short is Amar's own rule, deployed 2026-12-31 16:50 IST** (Amar: "update the live rule as per the finalization and build it we will monitor in live", "Build from 9:40"): entry on the next candle's close below the alert candle's low, more Nifty 50 stocks down than up, SL on a 5-min close trailing to each swing high, no target, entries 09:40 to 12:00. `order-manager` (`EM7PfEb+…`, rollback version 14), `risk-manager` (`eWhzFc7b…`, rollback version 13), `strategy-five-ema-short` (`lIUkAcSZ…`, rollback version 1); go back with all three together. Two years offline: 119 trades, +509 Nifty points, 39.5% won, worst drawdown -424 (the rule before: 856, +1,079, 35.5%, -750); without its best 3 trades it is -329. First session Fri 2027-01-01. See [strategy-five-ema-short](../strategy-five-ema-short/README.md).

### Older entries, done

- ~~Retire the sweep's old pieces~~ — **done 2026-11-19** (Amar: "we have enough
  validation"): the old ("current") rule set and its message tags removed
  (deployed 20:37 IST), its 12 rows in `playbook_alerts` backed up and deleted,
  Lambda versions 1–6 deleted (version 7 kept as a rollback copy).
- ~~Remove the bias logic system-wide~~ — **done 2026-11-19** (Amar): the layer
  (v4), both writers, every reader and the routing registry; the four columns
  backed up and dropped (`migrations/2026-11-19-drop-bias.sql`). Deployed
  2026-11-19 20:49-20:50 IST after the migration: layer `market-classifier:4`
  (`gnbkn6/6…`, on market-classifier and daily-market-sentiment), market-classifier
  `c4BKKZW3…`, daily-market-sentiment `ONNju0RJ…`, intraday-market-sentiment
  `xTZeJSPc…`, strategy-manager `r5D73Twk…` (payload v3), pattern-recorder
  `pUdG7CGU…`, pattern-detector `M0EHlDzX…`, strategy-trend-pullback `DVj+KKye…`,
  strategy-range-liquidity-sweep `HVmgAGjN…`. Checked: `classify()` identical on
  every remaining output over 20,000 random inputs; the manager dispatches the same
  playbooks on all 45 payload shapes; pattern-recorder's handler check passes on
  1,490 stored ticks. The note below is the backlog entry as it stood.
  Measured 2026-11-14: as an entry gate or target rule bias made the sweep worse,
  and for trend trades "bias agrees" was the worst group (22 trades, −195 pts) —
  so it is gone from the sweep (2026-11-14 22:58). It is still calculated by the
  `market-classifier` layer (a cheap score: SMA alignment, RSI, swing, VWAP side)
  and used by: `strategy-manager`'s `regime|bias` alert routing (routes nothing
  since the sweep moved to every tick), `pattern-detector`'s required inputs, the
  Telegram text of `pattern-recorder` and `strategy-trend-pullback`,
  `intraday_sentiments.bias`, `daily_market_sentiment.bias` and the 09:35 brief.
  Needs a plan: which consumers drop it, what happens to the two columns and to
  `score`/`confidence`, and whether the brief keeps it.

## Shared conventions

Any new component in this repo is expected to hold to these. They are covered
in more depth in [architecture.md](architecture.md#invariants).

- **Epoch seconds** for every stored time value.
- **`Asia/Kolkata` in every schedule.** EventBridge Scheduler stores and
  reports it as `Asia/Calcutta`, the older IANA name for the same zone. They
  are not two settings and the difference is cosmetic — do not "fix" a console
  reading of `Asia/Calcutta` back to `Asia/Kolkata`, and do not treat it as
  drift.
- **Raw Dhan segment codes** in `exchange_segment`.
- **`(security_id, instrument_type)`** as the instrument identity.
- **Prefer pure Python** — a compiled dependency needs a stated reason and a
  measured package size, not a default yes.
- **Fail loudly.** Raise on error so Lambda records a failure; never return a
  500-shaped success. Never let a schema change degrade into a silent 0-row
  write.
- **Secrets from environment variables**, sourced from Secrets Manager or
  encrypted SSM at deploy time. Never committed.

## Source lineage

This is a rewrite, not a greenfield design. Two repos outside this one hold
context that is not derivable from the code here.

| Repo | What it holds |
|---|---|
| `trading-algo` | The legacy production system being ported. Source of truth for `INSTRUMENT_RULES` (`brokers/implementations/dhan/dhan_broker.py`), `ExchangeSegment` (`bin/enums/dhan.py`), and the monthly reload rule (`data/database_service.py`). |
| `AIML` | Architecture notes and the component register the naming here follows, plus a separate Postgres port of the legacy schema that targets a **different** Neon project and is not compatible with this one. |

Agreed scope for the loader is to replicate **all 9** `INSTRUMENT_RULES`, not to
narrow them to Nifty-only — even though most are irrelevant to index trading.
