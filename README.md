# aws-algo-claude

The **data layer** of an Indian-index algo trading system, built on AWS Lambda
and Neon Postgres.

Its first job is to keep a correct, replayable picture of the market in Postgres
so the decision layers above it have something deterministic to read. Those
layers live here too: the playbooks, the risk manager and the order manager.

**Since Tue 2026-12-29 22:27 IST the 5 EMA short trades with real Dhan orders**
(switched on by Amar; the first one was Wed 2026-12-30, 09:52). Every other
playbook trades on paper.

## Status

| Component | Status |
|---|---|
| [instrument-master-loader](instrument-master-loader/README.md) | **running** — monthly, 16,656 instruments in the 2026-12-01 load |
| [auth-dhan-broker](auth-dhan-broker/README.md) | **running** — TOTP token to SSM, weekdays 07:30 Mon → 08:30 Fri; also the holiday gate that arms the day's schedules. Its last step starts an order server: zone 1b, else 1c (two servers since 2027-01-01) |
| [trading-calendar](trading-calendar/README.md) | **live** — `algo.trading_holiday`, 26 NSE weekday holidays: 16 for 2026, 10 for 2027 |
| [daily-market-sentiment](daily-market-sentiment/README.md) | **running** — daily candles + daily read + the morning brief, weekdays 09:35; the evening brief, 15:45 (since 2026-11-23), which since 2026-12-28 also stops the order servers. Since 2026-12-20 PDH / PDL leave out the closing auction |
| [neon-db-driver layer](layers/neon-db-driver/README.md) | **built** — pg8000 |
| [neon-access layer](layers/neon-access/README.md) | **built** — shared epoch/IST, Neon connection, SSM reads |
| [market-classifier layer](layers/market-classifier/README.md) | **built** — ONE classification, run on daily candles and on 5-minute candles |
| [intraday-data-loader](intraday-data-loader/README.md) | **running** — 5/15/60-min candles, after every quarter hour 09:45–15:35, **last**: behind the sentiment and the playbooks (since 2026-12-30). It invokes nothing |
| [error-notifier](error-notifier/README.md) | **running** — failures from every function to Telegram |
| [intraday-fno-poller](intraday-fno-poller/README.md) | **running** (live since 2026-10-19) — stores the 5-minute F&O reading (futures price/OI/volume, per-bar OI change, both option chains, ATM ±2 legs) → `fno_5m_snapshot` / `fno_5m_leg`. Own cron, 71×/day. At a quarter hour it waits for the sentiment first (since 2026-12-30). Since 2026-11-09 it hands each committed tick to `pattern-recorder` (unset = off) ([plan](docs/phase-1-fno-5m-poller-plan.md)) |
| [intraday-market-sentiment](intraday-market-sentiment/README.md) | **deployed** — **measures** basis/OI, VIX, two option chains and SMA/RSI → `intraday_fno_data`. Its own timer, 5 s after every quarter hour, 24×/day (since 2026-12-30; before that invoked by the loader) |
| [market-classifier](market-classifier/README.md) | **deployed** — **judges**: runs the shared layer over the measurement → regime/structure/buildup/day_trend on `intraday_sentiments`. The 5-minute run waits for that row at a quarter hour |
| [pattern-recorder](pattern-recorder/README.md) | **v2.1 live since 2026-11-09 16:04, rules v2.2 since 2026-11-19 18:07, v2.3 since 2026-12-20 19:27 (PDH / PDL without the closing auction), v2.4 since 2026-12-25 10:29 (that cut at 15:30 for sessions from 2026-12-07), no Telegram since 2026-11-23 23:33** (v2.0 recorded from 2026-11-06) — pattern-detector v2: candle patterns at levels (index PDH/PDL and opening range, 15-min swings, option walls) on the future → `pattern_events`. On each 5-min poller tick; key-level alerts filtered by the classifier's `day_trend` go on to the strategy plane, once each. They also went to Telegram from 2026-11-09 to 2026-11-23; that send, and its `telegram_sent_at` column, are removed — the phone gets the briefs and the trade messages, not the raw alerts. Since 2026-11-14 it also hands **every** tick on (`TICK_HANDOFF_ENABLED=on`). Both went to strategy-manager until 2026-11-23 17:22; since then they go to **risk-manager**. Since 2026-12-09 17:51 IST every handed-over index candle also carries its session VWAP and the future's close + session VWAP, for the trend's VWAP check and the score |
| [risk-manager](risk-manager/README.md) | **live since 2026-11-23 17:22 IST** (P2b; first session Wed 2026-11-25) — **the one risk manager**, in front of strategy-manager on every alert and tick. It reads `risk_control` (the kill switch, which resets each morning; the limits: max open 4, 8 trades a day since P3, 2026-11-23 18:42 IST, and **since 2026-11-28 18:08 IST a daily loss of ₹20,000 on the paper option record**, which replaced the 500 point-lot index limit; live since Mon 2026-11-30) and today's `position_master` + `option_paper_position`, with one batched Dhan quote while an option is open (a data read). Kill switch on: it closes every open position through order-manager and no playbook runs. Otherwise it sets each playbook's mode — `entry_exit`, `exit_only` (after 15:00, or a limit), `force_exit` (the 15:15 time exit at the 15:10 close, or the daily-loss exit) — and hands the payload on with it as `run`. **Since 2026-12-01 08:53 IST it also works out the trend confidence score, record only**: per side, every run, structure (the agreed clear swings) + levels (ORH / PDH / call wall broken), −2..+2, handed to every playbook in `run`; changed no mode, lot or limit until 2026-12-09. **Since 2026-12-02 09:38 IST, lots by the daily-loss room**: a new entry or re-entry takes room // ₹2,392 lots (room = ₹20,000 + the day's option result; at most the playbook's 3; 0 = exit only), and T1 sells all but the last lot - `risk_control.loss_per_lot_rupees`, NULL = off; `run` v2 carries `max_lots`. **Since 2026-12-12 19:39 IST, one open trade per playbook** (Amar 2026-12-12, "we are going to implement that"; it replaced 2026-12-05's one trade at a time): a playbook holding a position (or a sweep WATCHING for its one re-entry) manages it and opens no other, while the other playbook still runs and may open its own - the trend and the sweep can each hold one trade at the same time, never two of one playbook; the limits cover both together; the sweep never opens an idea late. **Since 2026-12-09 17:51 IST the score includes VWAP and sizes the trend's lots** (Amar, "Option 2"): + VWAP (the close beyond session VWAP on both the index and the future, VWAPs from pattern-recorder), −3..+3; each side carries lots, +3 → 3, 0..+2 → 2, below 0 → 1. The trend opens that many, still cut by the room; the sweep keeps 3. **Since 2026-12-26 17:34 IST** price moving away from the index's VWAP adds +1 to the score (−3..+4; same lots rule). **Since 2026-12-26 18:10 IST, trend and sweep off on expiry days** (Amar: "we will disable sweep and trend playbook on expiry keep 5ema for now"): on the day the nearest option contract expires - the stored `near_expiry_ts`, never the weekday - those two get no run; the 5 EMA short runs as usual. **Since 2026-12-30 16:31 IST, our table against Dhan** (Amar: "it should recociliate open position with table"): on a day with a real order every 5-minute run compares the units open in our table with the units Dhan holds; a trade sold in the Dhan app is closed at its own sale price, anything else that differs is a phone alert and no new real trade. It sends no order. Writes no table |
| [strategy-manager](strategy-manager/README.md) | **built** — a **pure router**, behind risk-manager since 2026-11-23 (context v4: it refuses a payload without `run`, and each playbook gets its own mode), on each v2.1 alert: `day_trend` up/down → `TREND_PLAYBOOKS` (`strategy-trend-pullback`); `none` → nothing (the regime\|bias registry went with bias, 2026-11-19); on **every 5-min tick** (since 2026-11-14) → `TICK_PLAYBOOKS` (`strategy-range-liquidity-sweep`, and `strategy-five-ema-short` since 2026-12-20) whatever the regime |
| [strategy-range-liquidity-sweep](strategy-range-liquidity-sweep/README.md) | **sending since 2026-11-14 18:25** (first live session 2026-11-16) — the 15-min opening-range sweep playbook, run on **every 5-min tick**: re-derives the session (one rule set since 2026-11-19 — the old `current` set was removed), follows each trade after entry (exit, watch, re-entry; out at 15:15 before the closing auction since 2026-11-20 22:48; since 2026-11-22 15:44, 3 lots with 2 booked at T1, the 15-min range midpoint, and the last lot to T2 on an unmoved stop), takes entries only when price is **within the levels** (PDH/PDL, 15-min high/low) and volatility is not high (regime not `volatile-expansion`) — no bias, no trend test (since 2026-11-15 09:33) — and records its **alert register** to `playbook_alerts` (since 2026-11-14 22:01). Since P2a (2026-11-22 22:16) every entered trade is recorded in `position_master` through order-manager; since P2b (2026-11-23) its messages go through order-manager too, and after 15:00 / at 15:15 it acts on the risk manager's mode. Not run on an expiry day since 2026-12-26 |
| [strategy-trend-pullback](strategy-trend-pullback/README.md) | **sending since 2026-11-11 16:56** (shadow from 2026-11-09 22:33) — the trend-day hold playbook: a v2 hold (C2/R1) at PDH/PDL/ORH/ORL — or, since C1 (2026-11-23), at the call / put wall — with the day trend → entry, stop on the trend-off line, to Telegram and its log. **Since P2b (2026-11-23) it follows its trades:** the entry goes through order-manager (3 lots, T1 = entry + 2R with 2 sold there), and on every tick while it holds a position it applies the decided "Previous-candle trail" (stop to entry at +1R, then the previous 5-min candle). **Since 2026-12-05 15:35 IST, the early protect:** once a trade has moved 1.5 x the day's average 5-min candle its way, the stop goes to entry and then to any newer clear swing nearer to price, before +1R. **Since 2026-12-09 17:51 IST, the VWAP check and lots by score:** the trigger candle must close beyond session VWAP on both the index and the near-month future (above both for a long, below both for a short), or it stands down; the entry opens the risk manager's score lots (+3 → 3, 0..+2 → 2, below 0 → 1), cut by the daily-loss room. Not run on an expiry day since 2026-12-26. Reads and writes no table itself |
| [strategy-five-ema-short](strategy-five-ema-short/README.md) | **live since 2026-12-20 13:22 IST, 1 lot: on paper first, real Dhan orders since 2026-12-29 22:27 IST** (first session Mon 2026-12-21, first real order Wed 2026-12-30) — the 5 EMA short, run on **every 5-min tick** beside the sweep: **since 2026-12-31 16:50 IST Amar's own rule**: a candle wholly above the 5 EMA at the 15-min high / low, PDH or PDL, then a short when the next candle closes below its low, only while more of the Nifty 50 stocks are down than up; the SL counts on a 5-min close and moves down to each new swing high, no target. Entries up to 12:00. Its own one position; the risk manager owns when it runs and every limit (12:00, 3 trades a day for this playbook). Since 2026-12-26 it is the only 5-minute playbook that runs on an expiry day |
| [strategy-gamma-blast](strategy-gamma-blast/README.md) | **live since 2026-12-29 22:30 IST, paper, 1 lot** (first expiry day Tue 2027-01-05) — the expiry-day gamma blast: between 14:00 and 15:00 on the day the option expires it buys the ATM call or put whose price jumps 20% in one minute; sold below the price the jump began from, or at 15:15. Option prices only. **Its own timer, every minute 13:59 to 15:19**, not the 5-min tick; it asks `risk-manager` before every buy and every minute while it holds |
| [order-manager](order-manager/README.md) | **running** — deployed 2026-11-22 21:16 IST (P1); called by the sweep since P2a (2026-11-22 22:16), by trend and risk-manager since P2b (2026-11-23) — the one common order manager. One signal per synchronous call → `position_master` (on paper no order is placed, the step updates the position) + the caller's own message, sent once in the same transaction. The only writer of `position_master` and, since P2b, the only sender of trade messages. **Since 2026-11-28 18:08 IST (`OPTION_PAPER=on`, from Mon 2026-11-30) it also paper-trades the 1 ITM option** on every applied step that changes quantity: CE one strike below ATM for a long, PE one strike above for a short, nearest weekly expiry (the next on its expiry day), priced live from Dhan (data reads only, no order) → `option_paper_position`, with one option line added to the playbook's message. **Since 2026-12-01 08:52 IST it stores the risk manager's confidence score** on each opening row (`position_master.confidence`, record only) and adds one `confidence …` line to the entry message; since 2026-12-09 17:51 IST that line shows the VWAP part and no longer says record only (the trend's lots follow the score). **Since 2026-12-29 the 5 EMA's trades are real Dhan orders instead of paper** (the switch is `LIVE_PLAYBOOK`, on since 22:27 IST): sent through `dhan-order-sender`, each stored in `order_master` before it is sent. **Since 2026-12-30** a real trade that was sold in the Dhan app is closed at that sale's price (`SOLD OUTSIDE`, asked by risk-manager; no order is sent) |
| [dhan-order-sender](dhan-order-sender/README.md) | **running** — deployed 2026-12-29 21:20 IST — the only function that can place, change or cancel a Dhan order. It sends what order-manager hands it and says what Dhan answered; no trading logic, no database. No real order has gone through it yet (2026-12-29) |
| [order servers](docs/architecture.md#how-a-real-order-reaches-dhan) | **one runs in market hours** since 2026-12-29, two to choose from since 2027-01-01 — small EC2 machines (`t4g.nano`) in zones 1b and 1c, each only holding its own fixed address registered at Dhan. Started with the morning token (1b, else 1c), both stopped with the evening brief, so they stay off on holidays |

## Documentation

| | |
|---|---|
| [**Architecture**](docs/architecture.md) | System context, the two planes, data store, invariants, why it is Lambda and not containers |
| [**Flow charts**](docs/flow.md) | A trading day end to end, each plane in detail, how a failure reaches you |
| [**Components**](docs/components.md) | Component register, what is built vs planned, shared conventions, source lineage |
| [**Future implementation**](docs/future-implementation.md) | Agreed 2026-11-20: the closing-auction rule for every playbook, the risk manager (open trades, new-trade limits, kill switch), trade management. Since 2026-11-22: the paper-position plan decided. P1 (`order-manager` + `position_master`), P2a (the sweep records its trades) and P2b (`risk-manager` in front, trend follows its trades, messages through `order-manager`) are live by 2026-11-23. Since 2026-11-28: paper trading on the 1 ITM option with a ₹20,000 daily-loss limit (live since Mon 2026-11-30; the first day validated ALL PASS). Live Dhan orders were parked that day and are built since 2026-12-29, for the 5 EMA; Dhan's own kill switch is not built. Since 2026-12-01: the trend confidence score (structure + levels), record only — lot sizing by it later. Since 2026-12-02: lots cut by the daily-loss room (after 12-01, the first live DAILY LOSS EXIT, ended at ₹-23,794). Since 2026-12-05: one trade at a time - only the holding playbook ran; since 2026-12-12: one open trade per playbook |

### Component docs

| | |
|---|---|
| [instrument-master-loader](instrument-master-loader/README.md) | Configuration, deployment, porting notes, the known `FUTIDXBSE` rule gap |
| [auth-dhan-broker](auth-dhan-broker/README.md) | Token refresh flow, why the holiday decision lives here, why `UpdateSchedule` replaces rather than patches, IAM, measured API findings |
| [trading-calendar](trading-calendar/README.md) | Why a row means closed and absence means trading, why `trade_date` is a `date` and not epoch, reseeding, the 2027-12-31 coverage cliff |
| [daily-market-sentiment](daily-market-sentiment/README.md) | The measured Dhan API facts, why `expected_move` comes from VIX, why the score is not a forecast |
| [intraday-data-loader](intraday-data-loader/README.md) | The one-line schedule rule, why partial candles are stored, how the current-month future resolves itself |
| [error-notifier](error-notifier/README.md) | Why a log subscription beats a catch block, the feedback-loop guard, noise suppression |
| [intraday-market-sentiment](intraday-market-sentiment/README.md) | Why the five-minute offset, the one thing it reads back from Postgres, the two strike widths, the `open_interest` naming trap |
| [strategy-manager](strategy-manager/README.md) | Why it is invoked and not scheduled, why it reads nothing at all, the payload contract (v4 since P2b, 2026-11-23: the risk manager's `run`; v3 since bias was removed, 2026-11-19) |
| [strategy-range-liquidity-sweep](strategy-range-liquidity-sweep/README.md) | The gate and why 0.9 became 0.78, three disagreements inside the playbook, why it needs no memory, every-tick runs with the trade after entry (one rule set since 2026-11-19; 2 of 3 lots booked at the range midpoint since 2026-11-22, with the split replay behind it), and the alert register (`playbook_alerts`) |
| [strategy-trend-pullback](strategy-trend-pullback/README.md) | The 2026-11-06 reference session, the rules (setup, window, S3 stop, T1/T2, no RR gate), the replay behind them, the shadow switch, and since P2b the trade after entry (the decided trail, reproduced on all 166 replayed trades) |
| [strategy-five-ema-short](strategy-five-ema-short/README.md) | Amar's rule, the stocks' count, what was measured and its weak side, how it was checked, the deploy and its rollback |
| [strategy-gamma-blast](strategy-gamma-blast/README.md) | The expiry-day rules Amar set, what happens when something fails, the timers, how it was checked, how to switch it off |
| [order-manager](order-manager/README.md) | The contract (one signal per synchronous call), the state machine (a step applies only if it moves the position forward), units = lots × the near-month NIFTY future's lot size, the offline and Neon verification, the measured time per call (~1.5 s at P1; 1.33 s warm with the connection kept, P2b), the option paper (the contract rule, the `OPTION_PAPER` switch and its cut-over, a Dhan failure raises, the offline / real-position / Neon checks), and the real Dhan orders for the 5 EMA (the on / off commands, the buy, the sale, why there is never a double order, the evening check, the rollback) |
| [dhan-order-sender](dhan-order-sender/README.md) | The four actions and what each answer means, what it lets through (1 lot at most on a buy), its network, what was checked |
| [risk-manager](risk-manager/README.md) | The hard rules and limits it owns, the kill switch that resets each morning, the `run` block, the INSERTs that set them, the daily-loss limit in option rupees (2026-11-28), the deploys and their rollbacks |
| [journal](journal/README.md) | Price-behaviour journal, by hand, outside the live flow: how price moves, possible trades, how it can help. One topic per file and per `algo.trading_journal` row. Not for a day's trades |
| [layers/neon-db-driver](layers/neon-db-driver/README.md) | Why pg8000 over psycopg2, build and publish steps, connecting to Neon |
| [layers/neon-access](layers/neon-access/README.md) | What is shared and why, and the cost of layer version pinning |
| [layers/market-classifier](layers/market-classifier/README.md) | The taxonomy, the swing read, the volatility tests, the score terms removed with bias (2026-11-19, kept as the record), and the decisions deferred until sessions accumulate |

## Layout

```
aws-algo-claude/
├── README.md                     you are here
├── docs/
│   ├── architecture.md           system context, invariants
│   ├── flow.md                   flow charts
│   └── components.md             component register
├── instrument-master-loader/     Lambda: monthly reference-data refresh
│   ├── handler.py                entry point
│   ├── config.py rules.py        tunables; the 9 instrument rules
│   ├── scrip_master.py db.py     CSV download/parse; the upsert
│   ├── requirements.txt
│   └── README.md
├── auth-dhan-broker/             Lambda: keeps a live Dhan token in SSM
│   ├── handler.py                entry point
│   ├── dhan.py params.py         the TOTP login; the token in SSM
│   ├── db.py schedules.py        the holiday read; switches the day's schedules
│   ├── server.py notify.py       starts an order server, 1b else 1c; Telegram
│   ├── config.py
│   └── README.md
├── daily-market-sentiment/       Lambda: daily candles, daily read, morning + evening brief
│   ├── handler.py                entry point
│   ├── config.py params.py       tunables; the Dhan and Telegram parameters
│   ├── dhan.py db.py             charts client; Neon upserts
│   ├── sentiment.py chain.py     the daily read; the option-chain numbers
│   ├── brief.py evening.py       the morning brief; the evening brief
│   ├── phone.py server.py        the briefs' phone layout; stops both order servers
│   ├── pd_levels.py              PDH / PDL without the closing auction
│   ├── width_profile.py          the normal 5-min width per clock slot
│   ├── notify.py                 Telegram
│   ├── schema.sql                algo.daily_market_sentiment, algo.intraday_width_profile
│   └── README.md
├── error-notifier/               Lambda: failures from every function to Telegram
│   ├── handler.py                decode, loop guard, suppression, formatting
│   ├── config.py notify.py       tunables; Telegram
│   └── README.md
├── intraday-data-loader/         Lambda: 5/15/60-min candles through the session
│   ├── handler.py                entry point, schedule rule, resume, alignment guard
│   ├── config.py params.py       tunables; the Dhan token and client id
│   ├── dhan.py db.py             charts + expiry client; the candle upsert
│   ├── requirements.txt
│   └── README.md
├── intraday-market-sentiment/    Lambda: the 15-minute market read
│   ├── handler.py                entry point, alignment, the one baseline read
│   ├── config.py params.py       tunables; the Dhan token and client id
│   ├── dhan.py                   charts + expiry list + option chain
│   ├── expiry.py chain.py        nearest/monthly selection; ATM, PCR, max pain
│   ├── sentiment.py              session stats, the buildup label
│   ├── db.py schema.sql          the two-table write; the schema
│   ├── requirements.txt
│   └── README.md
├── risk-manager/            Lambda: the one risk manager, in front of strategy-manager (P2b)
│   ├── handler.py                entry point: kill switch -> close all; else hand on with `run`
│   ├── rules.py                  the decision (pure): kill reset, 15:00, the time exit, limits
│   ├── db.py ordermgr.py         the reads (risk_control, positions, option rows, holidays); the sync call
│   ├── dhan.py params.py         the batched option quote; the Dhan token + client id (2026-11-28)
│   ├── config.py schema.sql      the run version, the hard-rule times; algo.risk_control
│   ├── iam/                      its own role's policies
│   └── README.md
├── order-manager/           Lambda: the one common order manager - the only writer of position_master
│   ├── handler.py                one signal per call, one transaction, the kept connection
│   ├── positions.py              the state machine (pure)
│   ├── option.py                 the paper option: 1 ITM contract, buys / sells, the message line (2026-11-28)
│   ├── live.py order.py          a real trade step at Dhan; the order as data (2026-12-29)
│   ├── broker.py                 Dhan's side of it: orders through dhan-order-sender, reads direct
│   ├── dhan.py params.py         option-chain + quote reads, paced; the Dhan token + client id
│   ├── db.py notify.py           the row lock + insert / update; the Telegram send
│   ├── phone.py                  the phone message of every trade step
│   ├── config.py schema.sql      the switches; algo.position_master, option_paper_position, order_master
│   ├── iam/                      its own role's policies
│   └── README.md
├── dhan-order-sender/           Lambda: the only function that can place a Dhan order (2026-12-29)
│   ├── handler.py                entry point: check, place, modify, cancel
│   ├── dhan.py                   the request to Dhan, sent once, and what its answer means
│   ├── params.py config.py       the Dhan token; the address, the limits on an order
│   ├── iam/                      its own role's policies
│   └── README.md
├── strategy-manager/        Lambda: a pure router - reads, computes and writes nothing
│   ├── handler.py                entry point: tick -> TICK_PLAYBOOKS, alert -> day_trend
│   ├── config.py                 the payload contract, TREND_PLAYBOOKS, TICK_PLAYBOOKS
│   ├── registry.py               the trend shortlist and the async invoke
│   └── README.md
├── strategy-range-liquidity-sweep/  Lambda: the opening-range sweep playbook, every 5-min tick
│   ├── handler.py                entry point: reads, derive, messages, then the register write
│   ├── session.py                the session candle by candle, the messages
│   ├── manage.py                 the new rules' trade after entry: exit, watch, re-entry
│   ├── register.py               the alert register: what became of every level touched
│   ├── config.py                 every threshold, which are not from the playbook, REGISTER_ENABLED
│   ├── levels.py                 the liquidity pools, and which of them stack
│   ├── sweep.py                  detection, acceptance, push sweeps, Case A/B/C triage
│   ├── trade.py                  entry, stop, targets, risk-reward, grade
│   ├── gate.py report.py         the fine gate; the playbook's output blocks
│   ├── db.py                     the Neon reads (and today's positions) + the register upsert
│   ├── record.py ordermgr.py     the signals for order-manager (P2a / P2b); the sync call
│   ├── schema.sql                algo.playbook_alerts, for a fresh database
│   ├── iam/                      its role's policies (order-manager invoke, Neon read)
│   └── README.md
├── strategy-trend-pullback/     Lambda: the trend-day hold playbook
│   ├── handler.py                entry point, shadow vs send
│   ├── config.py                 every tunable, TELEGRAM_ENABLED
│   ├── pullback.py               the gate, levels, entry, stop
│   ├── exits.py record.py        the decided trail after entry; the signals (P2b)
│   ├── report.py ordermgr.py     the message; the sync call to order-manager
│   ├── iam/                      its role's policies, and the manager's invoke grant
│   └── README.md
├── strategy-five-ema-short/     Lambda: the 5 EMA short, every 5-min tick
│   ├── handler.py                entry point: follow the open short, or look for one
│   ├── five_ema.py               the rules: EMA, levels, setup, entry, exit
│   ├── record.py ordermgr.py     the signals + messages; the sync call to order-manager
│   ├── db.py config.py           the previous day's candles; every setting
│   ├── iam/                      its own role's policies
│   └── README.md
├── strategy-gamma-blast/        Lambda: the expiry-day gamma blast, every minute 13:59-15:19
├── trading-calendar/             reference data: exchange holidays (no Lambda)
│   ├── schema.sql                algo.trading_holiday
│   ├── seed_2026.sql             16 holidays, from NSE's circular
│   ├── seed_2027.sql             10 holidays, applied 2026-12-25
│   ├── generate_seed.py          transcription cross-check — laptop only
│   └── README.md
└── layers/
    ├── neon-db-driver/           Lambda layer: pure-Python Postgres driver
    │   ├── requirements.txt
    │   └── README.md
    ├── neon-access/              Lambda layer: shared epoch/IST, connect, SSM
    └── market-classifier/        Lambda layer: structure, regime, volatility
        ├── python/neon_access/
        └── README.md
```

## How it fits together

Two planes on different clocks, deliberately uncoupled:

- **Monthly** — `instrument-master-loader` refreshes reference data from Dhan's
  public scrip master. Runs on its own EventBridge cron, outside the trading
  session entirely.
- **Each weekday morning** — `auth-dhan-broker` decides whether the day happens.
  It reads `algo.trading_holiday`: on a holiday it **disables** the daily and
  intraday schedules and stops without minting anything; otherwise it mints a
  Dhan access token via TOTP, writes it to SSM, and **enables** those schedules.
  Its last step starts an order server: zone 1b, else 1c.
  So no session function authenticates itself, nothing is refreshed by hand, and
  nothing is invoked on a holiday at all.
- **Each weekday at 09:35** — `daily-market-sentiment` fetches daily candles for
  NIFTY and INDIA VIX, computes the daily read from them, and sends the morning
  brief to Telegram (since 2026-11-22: the gap, the open daily levels, today's
  option-chain pain points read live, the VIX move). Then it builds today's
  `intraday_width_profile` — the normal 5-min candle width at each clock slot
  over the previous 20 sessions (2026-11-12).
- **Each weekday at 15:45** (since 2026-11-23) — the same function, on a second
  schedule, sends the evening brief: the close, VIX, the levels filled, the
  option chain, the day's trend, the paper trades, tomorrow's levels (its
  ALERTS line went with the raw alerts, 2026-11-23). It writes nothing to the
  database; it also stops both order servers and the brief says so.
  Both schedules are in `auth-dhan-broker`'s holiday gate.
- **Every quarter hour, first** — `intraday-market-sentiment` starts 5 seconds
  after it on its own timer (24×/day, since 2026-12-30) and **measures** the
  market into `intraday_fno_data`: futures basis and OI, INDIA VIX, the
  option-chain read for the nearest and monthly expiries, and the SMA/RSI. It
  fetches its own candles and chains and shares no tables with the loader.
- **Then `market-classifier`** scores that measurement with the shared layer
  and writes the **judgement** — regime, structure, buildup, `day_trend` — to
  `intraday_sentiments`, about 33 seconds after the quarter hour. Its volatility
  test judges the last 30 minutes against the morning's width profile
  (2026-11-12; see its README).
- **Every quarter hour, last** — `intraday-data-loader` fills `candle_5min`,
  `candle_15min` and `candle_1hr` for NIFTY and the current-month future, about
  80 seconds after the quarter hour, plus a closing sweep after 15:35: 25 runs a
  trading day. It invokes nothing, and nothing that trades reads today's candles
  from these tables. Until 2026-12-30 it ran first and started the sentiment.
- **Every 5 minutes, on its own clock** — `intraday-fno-poller` (at a quarter
  hour it first waits for the sentiment's row, since 2026-12-30) writes the F&O
  reading and, as its last step, hands the tick to `pattern-recorder`
  (asynchronously, unset = off). v2.1 re-derives the session's pattern events
  and upserts them to `pattern_events`. Each new event at a key level (on a trend
  day also at the call / put wall, since C1 2026-11-23) that the
  `day_trend` rule allows goes — through `risk-manager` since 2026-11-23 — to
  `strategy-manager`, once. Until 2026-11-23 each also went to Telegram; that
  send is removed (2026-11-23 23:33), so what reaches the phone is the two
  briefs, the playbooks' trade messages and the failure / holiday notices.
  The manager routes on the alert's `day_trend` first: up or down goes to
  `strategy-trend-pullback`, the trend-day hold playbook (sending to Telegram
  since 2026-11-11). On `none` it routes nothing: the range playbook, the
  sweep, runs on every tick instead (the `regime|bias` registry that used to
  decide this dispatched nothing, and went with bias on 2026-11-19). **Since 2026-11-14 the
  recorder also hands every tick to the manager**, which sends it to
  `strategy-range-liquidity-sweep` whatever the regime: the sweep re-derives the
  session, hands the newest candle's entries and trade steps to `order-manager`
  (which records them in `position_master` and sends them to Telegram), and
  upserts its alert register to `playbook_alerts`. Since 2026-12-20 the same tick
  also goes to `strategy-five-ema-short`, the 5 EMA short (1 lot; entries up to
  12:00 since 2026-12-31). **Since 2026-11-23 (P2b)
  `risk-manager` sits in front of all of it:** it reads the kill switch and the
  limits (`risk_control`) and today's positions, and gives each playbook its
  mode — no new trade after 15:00, every trade out at the 15:10 close, and
  since 2026-12-26 no trend and no sweep on an expiry day (that day's own
  playbook is `strategy-gamma-blast`, on its own every-minute timer since 2026-12-29). Trend
  follows its own trades on the ticks while it holds one. **Since 2026-11-28
  (live since Mon 2026-11-30) each index step that changes quantity also buys or
  sells the paper 1 ITM option** at Dhan's live price, recorded in
  `option_paper_position`; the daily-loss limit (₹20,000) watches that record.
  Exits are still decided on the index. **Since 2026-12-29 22:27 IST a new 5 EMA
  trade buys and sells that option for real instead of on paper**: `order-manager`
  → `dhan-order-sender` → the order server → Dhan
  ([how](docs/architecture.md#how-a-real-order-reaches-dhan)). The ₹20,000 limit
  counts real and paper trades together. `pattern_events`, that register,
  `position_master`, `option_paper_position` and `order_master` (all three written
  only by `order-manager`), and `strategy-gamma-blast`'s `option_1m`, are the
  tables the strategy plane writes.
- **On failure, and only on failure** — `error-notifier` picks errors out of
  every function's CloudWatch log group and pushes them to Telegram. It catches
  timeouts and import errors too, which no `try/except` inside a function can
  see.

**Nothing sequences these, with one deliberate exception.** The strategy plane
is chained rather than scheduled, because the manager's input *is* the
snapshot — see [architecture.md](docs/architecture.md). Every invoke in that
chain is asynchronous, so no function can be failed by something downstream of
it. An earlier design had a Step Functions state
machine running History → Regime → Strategy; it was never built. Each component
runs on its own EventBridge cron instead, which keeps failure domains apart — a
failed token refresh raises its own alarm rather than failing a trading session.

The loader in particular is not on any session path: reference data changes when
the exchange lists or expires contracts, roughly monthly, and putting a 25 MB
CSV fetch on the critical path of every session would pay that cost ~20× more
often than the data changes.

## Data store

Neon project **AI Trader APP**, database `Algo`, schema `algo`. Serverless
Postgres, which suits workloads that run monthly or once a day — at the cost of
a compute wake-up on the first connection of each run.

Four conventions hold everywhere, and the rest of the system depends on them:

1. **Every stored time value is epoch seconds.** No `timestamptz`, no timezone
   arithmetic in SQL.
2. **`exchange_segment` holds raw Dhan segment codes** (`NSE_EQ`, `IDX_I`,
   `NSE_FNO`), never human-readable strings.
3. **`(security_id, instrument_type)` identifies an instrument**, with
   `security_id` as `text`.
4. **Prefer pure Python.** Zip-packaged Lambda is the default shape, so stdlib
   or pure-Python packages come first; a compiled dependency needs a reason and
   a measured size rather than being ruled out outright.

Details and table shapes: [architecture.md](docs/architecture.md#data-store).

## Getting started

Deploying the loader takes two pieces — the layer, then the function:

1. Build and publish the pg8000 layer —
   [instructions](layers/neon-db-driver/README.md#building-the-layer).
2. Zip `handler.py`, deploy it with handler `handler.lambda_handler`, attach the
   layer, and set `NEON_CONNECTION_STRING` —
   [instructions](instrument-master-loader/README.md#deployment-shape).

A healthy run returns `status: success` with ~15,338 rows. `BSE_FNO` will be
zero; that is a [known gap in the rule
set](instrument-master-loader/README.md#known-gap-bse-index-futures-are-never-loaded),
not a failure.
