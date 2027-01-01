# Architecture

← [Back to root README](../README.md) · [Flow charts](flow.md) · [Components](components.md)

## System context

This repo is the **data layer** of an Indian-index algo trading system, rebuilt
on AWS Lambda. Its first job is to keep a correct, replayable picture of the
market in Postgres so that the decision layers above it have something
deterministic to read. Those layers live here too: the playbooks, the risk
manager and the order manager. Since 2026-12-29 the 5 EMA short trades with real
Dhan orders ([how one gets there](#how-a-real-order-reaches-dhan)); every other
playbook trades on paper.

```mermaid
flowchart LR
    DHAN["Dhan<br/>scrip master CSV<br/><i>public, no auth</i>"]
    BROKER["Dhan Market Feed API<br/><i>authenticated</i>"]

    subgraph AWS["AWS"]
        LOADER["instrument-master-loader<br/><i>Lambda, monthly</i>"]
        AUTH["auth-dhan-broker<br/><i>Lambda, daily, weekdays</i>"]
        SSM[/"SSM SecureString<br/>/algo/dhan/token"/]
        SM["Session state machine<br/><i>Step Functions, daily</i>"]
    end

    NEON[("Neon Postgres<br/><b>AI Trader APP</b> / Algo<br/>schema: algo")]

    DHAN --> LOADER --> NEON
    AUTH --> SSM
    SSM -.token.-> SM
    BROKER -.auth.-> AUTH
    BROKER -.planned.-> SM -.planned.-> NEON
    NEON --> SM
```

Two planes run on different clocks and are deliberately **not** coupled:

| Plane | Cadence | Trigger | Status |
|---|---|---|---|
| Instrument master refresh | monthly | EventBridge Scheduler cron | **built** |
| Broker token refresh | daily, weekdays 07:30 Mon → 08:30 Fri | EventBridge Scheduler cron, one per weekday | **built** (its last step starts an order server, since 2026-12-28; 1b, else 1c, since 2027-01-01) |
| Daily candles + daily read | daily, weekdays 09:35 | EventBridge Scheduler cron | **built** |
| Intraday candles | after every quarter hour, 09:45–15:35, **last**: about 80 s after it, behind the sentiment and the playbooks (since 2026-12-30) | EventBridge Scheduler cron (its own trio); it invokes nothing | **built** |
| Intraday market measurement | 5 s after every quarter hour, 24×/day, **first** (since 2026-12-30) | EventBridge Scheduler cron (its own trio; until 2026-12-30 an invoke from `intraday-data-loader`) | **built** |
| Intraday classification | on each snapshot, 24×/day | invoke from `intraday-market-sentiment` | **built** |
| F&O reading, 5-min | every 5 min, 71×/day, 5 s after the close (the first three runs and 15:31: a minute later; at a quarter hour it first waits for the sentiment's row, since 2026-12-30) | EventBridge Scheduler cron (its own trio) | **built** |
| Pattern recording + alerts (v2.1; rules v2.2 since 2026-11-19, v2.3 since 2026-12-20, v2.4 since 2026-12-25) | on each 5-min tick, as the poller's last step | invoke from `intraday-fno-poller` (unset = off) | **built** (v2.1 live since 2026-11-09 16:04 — its alerts to Telegram too until 2026-11-23 23:33, since then only on to the strategy plane; v2.0 recorded from 2026-11-06 on the detector's hand-off) |
| Risk decision (P2b) | on each v2.1 alert and every 5-min tick, before any routing | invoke from `pattern-recorder` (since 2026-11-23 17:22) | **built, live** — the kill switch (resets each morning), the hard rules (no new trade after 15:00, the 15:15 time exit at the 15:10 close), the limits (O1 since P3, 2026-11-23 18:42: max open 4 / 8 trades a day; the daily loss was 500 point-lots on the index until 2026-11-28 18:08, since then **₹20,000 on the paper option record**, live since Mon 2026-11-30, marked with one batched Dhan quote while an option is open); hands strategy-manager the payload + `run`. Since 2026-12-01 08:53 IST `run` also carries the **trend confidence score** (per side; record only until 2026-12-09; **since 2026-12-09 17:51 IST** structure + levels + VWAP, −3..+3, with each side's lots - +3 → 3, 0..+2 → 2, below 0 → 1 - which size the trend's entries; no mode or limit). **Since 2026-12-02 09:38 IST, lots by the daily-loss room**: a new entry or re-entry takes room // ₹2,392 lots (room = ₹20,000 + the day's option result; at most the playbook's 3; 0 = exit only), and T1 sells all but the last lot - `risk_control.loss_per_lot_rupees`, NULL = off; `run` v2 carries `max_lots`. **Since 2026-12-12 19:39 IST, one open trade per playbook** (Amar 2026-12-12, "we are going to implement that"; it replaced 2026-12-05's one trade at a time): a playbook holding a position (or a sweep WATCHING for its one re-entry) manages it and opens no other, while the other playbook still runs and may open its own - the trend and the sweep can each hold one trade at the same time, never two of one playbook; the limits cover both together; the sweep never opens an idea late. **Since 2026-12-26 17:34 IST** price moving away from the index's VWAP adds +1 to the score (−3..+4; same lots rule). **Since 2026-12-26 18:10 IST, trend and sweep off on expiry days** (Amar: "we will disable sweep and trend playbook on expiry keep 5ema for now"): on the day the nearest option contract expires - the stored `near_expiry_ts`, never the weekday - those two get no run; the 5 EMA short runs as usual. **Since 2026-12-31 16:49 IST** the 5 EMA short gets no run on candles closing after 12:00 unless it holds a trade |
| Strategy routing | on each v2.1 alert, once — and on every 5-min tick (since 2026-11-14) | invoke from `risk-manager` since 2026-11-23 (from `pattern-recorder` directly 2026-11-09 → 11-23; unset = off) | **built** (from `pattern-detector` on a confirmed turn until 2026-11-09). An alert routes on its `day_trend`: up/down → the trend playbook, `none` → nothing (the `regime\|bias` registry it went to from 2026-11-09 22:37 was removed with bias, 2026-11-19). Every tick → `TICK_PLAYBOOKS` (the sweep, and the 5 EMA short since 2026-12-20) |
| Trend pullback playbook | on an alert whose `day_trend` is up or down | invoke from `strategy-manager` (`TREND_PLAYBOOKS`) | **built** (sending since 2026-11-11 16:56; shadow from 2026-11-09 22:33). Since P2b (2026-11-23) also on every tick while it holds a position: its exit mode, the decided trail. Not run on an expiry day since 2026-12-26 |
| Order manager (the position record, paper and real) | one signal per synchronous call, from a playbook or the risk manager | invoke | **built, running**: deployed 2026-11-22 21:16 IST; called by the sweep since P2a (22:16 that day), by trend and risk-manager since P2b (2026-11-23). The only writer of `position_master` and the only sender of trade messages; on paper no order is placed. Since 2026-11-28 18:08 (`OPTION_PAPER=on`, from Mon 2026-11-30) also the paper 1 ITM option on every applied step that changes quantity → `option_paper_position`, priced by Dhan option-chain / quote reads (data only; a Dhan failure raises and the whole step rolls back). Since 2026-12-01 08:52 IST it also stores the risk manager's confidence score on each opening row (`position_master.confidence`) and adds one line to the entry message — record only. **Since 2026-12-29 the 5 EMA's trades are real Dhan orders** (`LIVE_PLAYBOOK`, switched on by Amar 22:27 IST) → `order_master` |
| Real orders | one action per synchronous call from `order-manager`, for a real trade only (since 2026-12-29) | invoke | **built, running** as `dhan-order-sender`: the only function that can place, change or cancel a Dhan order. No real order has gone out yet (2026-12-29) |
| Order server | on a trading day, from the morning token to the evening brief | started by `auth-dhan-broker`, stopped by `daily-market-sentiment` | **built, running** since 2026-12-28 21:18; first day Tue 2026-12-29; two since 2027-01-01 10:27, in zones 1b and 1c, one of them on. An EC2 `t4g.nano` that only holds an address registered at Dhan |
| Range sweep playbook | on every 5-min tick since 2026-11-14 (before that on a no-trend `sideways\|range-bound` alert); entries when price is within the levels (PDH/PDL, 15-min high/low) and the regime is not `volatile-expansion` — no bias, no trend test (since 2026-11-15 09:33); after entry, 3 lots: 2 booked at T1, the 15-min range midpoint, the last to T2 on a stop that never moves, plus the exit / one re-entry and the 15:15 close (since 2026-11-22); since P2b (2026-11-23) its messages go through `order-manager`, and after 15:00 / at 15:15 it acts on the risk manager's mode; not run on an expiry day since 2026-12-26, so `playbook_alerts` gets no rows that day | invoke from `strategy-manager` (`TICK_PLAYBOOKS`) | **built, running** |
| 5 EMA short playbook | on every 5-min tick since 2026-12-20 (first session Mon 2026-12-21): **since 2026-12-31 16:50 IST Amar's own rule**: a candle wholly above the 5 EMA at the 15-min high / low, PDH or PDL, then a short when the next candle closes below its low, only while more of the Nifty 50 stocks are down than up; the SL counts on a 5-min close and moves down to each new swing high, no target; 1 lot, its own one position; no entry after 12:00, and at 15:15 and on every limit it acts on the risk manager's mode; since 2026-12-26 the only 5-minute playbook that runs on an expiry day | invoke from `strategy-manager` (`TICK_PLAYBOOKS`) | **built, live**: on paper from 2026-12-20, real Dhan orders since 2026-12-29 22:27 IST |
| Expiry-day gamma blast playbook | every minute 13:59 to 15:19, trades only on the day the option expires (first Tue 2027-01-05): the ATM call or put up 20% in one minute is bought, 1 lot; sold below the jump's start or at 15:15; no buy from 15:00. Option prices only. The risk manager answers before every buy and every minute while it holds | its own three EventBridge schedules, not the 5-min chain | **built, live on paper since 2026-12-29** |

**No Step Functions state machine was built.** An earlier design had one
sequencing History → Regime → Strategy; what exists instead is a set of
independently scheduled Lambdas, each on its own clock. That keeps failure
domains separate — a bad token refresh raises its own alarm rather than failing
a session — and it removed the plane where secrets would have travelled as step
output.

**The strategy plane is chained rather than scheduled, and it is the one
exception.** `strategy-manager`'s input *is* the recorder's alert or tick, so
`pattern-recorder` hands each one on once it is written — through `risk-manager` since 2026-11-23 — and the manager invokes
the strategies valid for the alert's `day_trend` (the regime|bias registry was removed with bias, 2026-11-19). A cron there would have to
guess how long the snapshot takes, read the row back out of Postgres, and decide
what to do when it is not there yet.

Failure domains still stay apart, because **every invoke in the chain is
`Event`**. An asynchronous invoke cannot fail its caller: the snapshot function
finishing is not a claim that any strategy succeeded, and each function has its
own log group with `error-notifier` reporting from it. What the chain buys over
a state machine is that no step's output — and so no token — ever sits in an
execution history.

## Why secrets live in SSM

`auth-dhan-broker` writes the token to an SSM `SecureString` rather than
handing it to consumers directly. The original reason was Step Functions: it
records the input and output of every state in its execution history, readable
through `GetExecutionHistory` and retained for around 90 days with no
field-level redaction — a token passed that way would sit in plaintext where a
token in SSM sits behind `ssm:GetParameter` plus `kms:Decrypt`.

The state machine was never built, but the pattern earned its place anyway and
now covers three parameters:

| Parameter | Written by | Read by |
|---|---|---|
| `/algo/dhan/token` | `auth-dhan-broker` | `daily-market-sentiment`, `intraday-data-loader`, `intraday-market-sentiment`, `intraday-fno-poller`, `pattern-recorder`, `order-manager`, `strategy-five-ema-short` (the 50 stocks at an entry, since 2026-12-31) and `risk-manager` (the option paper's data reads, since 2026-11-28; for a real trade `order-manager`, and since 2026-12-30 `risk-manager` too, also reads Dhan's orders and positions), `strategy-gamma-blast` (its option prices) and `dhan-order-sender` (the orders), both since 2026-12-29 |
| `/algo/telegram/brief` | by hand | `daily-market-sentiment`, `error-notifier`, `auth-dhan-broker`, `order-manager` (the trade messages, since P2b). `pattern-recorder` lost its grant on 2026-11-24 with its Telegram code |
| `/algo/neon/connection` | by hand | every function that touches Neon |

The last one replaced a `NEON_CONNECTION_STRING` environment variable
duplicated across functions. Environment variables are encrypted at rest but
readable by anyone holding `lambda:GetFunctionConfiguration`, and rotating the
database password meant editing every function that carried it. One parameter,
one edit.

Each function keeps an environment-variable override for local testing, and
logs which source it used — so a stale variable cannot quietly shadow a rotated
parameter.

## Why the loader sits outside the state machine

The instrument master is reference data, not session data. It changes when the
exchange lists or expires contracts — roughly monthly — while the state machine
runs per trading day. Coupling them would mean either re-fetching a 25 MB CSV
every morning or letting a slow, rarely-needed step sit on the critical path of
every session.

The monthly cadence is inherited from `should_load_instrument_master()` in the
legacy `trading-algo/data/database_service.py`, which reloads whenever no row
carries `updated_at >=` the first of the current month.

## How a real order reaches Dhan

Since 2026-12-29, for the 5 EMA short only. Dhan accepts an order only from an address registered with it (two at
most), and a Lambda's address changes. So a small server holds the address, and all code and trading logic stay on Lambda.
Since 2027-01-01 there are two such servers, in zones 1b and 1c, each with its own registered address: AWS had no free
machine in 1b that morning. One of them is on at a time.

```mermaid
flowchart LR
    FIVE["strategy-five-ema-short"] -->|"entry / exit"| OM["order-manager<br/><i>stores the order, then sends it</i>"]
    OM --> ORD[("order_master")]
    OM -->|"place / modify / cancel"| SENDER["dhan-order-sender<br/><i>private subnet, no other way out</i>"]
    SENDER --> GW["order server<br/><i>EC2 t4g.nano in 1b or 1c,<br/>a registered address</i>"]
    GW --> DHAN{{"Dhan orders"}}
    OM -.->|"reads: prices, orders, positions<br/>(no fixed address needed)"| DHANR{{"Dhan reads"}}
    AUTH["auth-dhan-broker"] -.->|"starts 1b, else 1c, after the token"| GW
    DAILY["daily-market-sentiment"] -.->|"stops both with the evening brief"| GW
```

- **`order-manager` stays outside that network**, so paper trades, records, messages and Dhan's reads go on when the
  server is down. A buy that cannot be sent is not taken; a sale that cannot be sent raises an alert and is retried.
- **`dhan-order-sender` is the only function whose traffic uses the server.** Only `order-manager`'s role may invoke it.
- **The server runs from the morning token** (07:30 Monday, 15 minutes later each day to 08:30 Friday) **to the evening
  brief** (15:45), so not on holidays or weekends. With two disks that is about $2 a month (estimate, 2027-01-01).
  If neither starts, the morning run raises and the phone gets it. The start also points the order traffic (the one
  route out of `dhan-order-sender`'s subnet) at the server that is on.
- **The switch is `LIVE_PLAYBOOK` on `order-manager`.** Empty = every new trade on paper; an open real trade is still sold
  for real. The commands, the checks and the known limits are in the
  [order-manager README](../order-manager/README.md#real-dhan-orders-for-the-5-ema).

**Proven Wed 2026-12-30:** a real buy and its sale. **Not proven yet (2026-12-31):** a real trade whose SL moves, and its trailing exit.

## Data store

**Neon project `AI Trader APP`** (`nameless-mountain-15353651`), database
`Algo`, schema `algo`. Neon is serverless Postgres — the compute autosuspends
when idle, which is a good fit for workloads that run monthly or once a day, at
the cost of a wake-up on the first connection of each run.

Rows are as of **2026-12-21, after the close**, unless a date is given.

| Table | Shape | Rows | Written by |
|---|---|---|---|
| `instrument_master` | `security_id, trading_symbol, exchange_segment, instrument_type, lot_units, updated_at` | 29,253 — 16,656 from the 2026-12-01 load, the rest from earlier loads (nothing is deleted) | instrument-master-loader |
| `candle_daily` | `security_id, instrument_type, candle_ts, open, high, low, close, volume` | 542 | daily-market-sentiment |
| `daily_market_sentiment` | 31 columns — regime, structure, previous-day levels (`pd_high` / `pd_low` without the closing auction in rows written from 2026-12-21), the SMA/RSI inputs, VIX-implied expected move (bias and score dropped 2026-11-19) | 65 | daily-market-sentiment |
| `intraday_width_profile` | `… slot_ts, trade_date, normal_width_pct, samples` — the day's normal 5-min candle width per slot (median of the previous 20 sessions). [schema](../daily-market-sentiment/schema.sql) | 1,950 (75 a session since 2026-11-13) | daily-market-sentiment |
| `candle_5min` | same shape as `candle_daily` | 19,078 | intraday-data-loader |
| `candle_15min` | same | 6,360 | intraday-data-loader |
| `candle_1hr` | same | 1,782 | intraday-data-loader |
| `intraday_fno_data` | measurement — basis, futures OI, VIX, straddle/PCR/OI/max-pain/IV for two expiries as `near_*`/`mth_*` pairs, the SMA/RSI scalars, and NIFTY 50 / NIFTY 500 advance-decline breadth | 1,560 | intraday-market-sentiment |
| `intraday_sentiments` | judgement — regime, structure, buildup, day_trend, and the swing/volatility reads; joins `intraday_fno_data` on `snapshot_ts` | 1,560 | market-classifier |
| `option_chain_snapshot` | `… snapshot_ts, expiry_ts, strike, option_type` + the raw leg (ltp, OI, volume, IV, greeks, bid/ask) | 15,600 | intraday-market-sentiment |
| `fno_5m_snapshot` | the F&O reading every 5 minutes: future, basis, VIX, straddle / PCR / OI / walls for two expiries. [schema](../intraday-fno-poller/schema.sql) | 3,052 (71 a session since 2026-10-19, one run missed) | intraday-fno-poller |
| `fno_5m_leg` | the ten raw option legs behind each of those rows | 30,520 | intraday-fno-poller |
| `index_constituents` | `index_name, security_id, instrument_type, exchange_segment, symbol, updated_at` — the NIFTY 50 / NIFTY 500 rosters for breadth, maintained by hand | 548 (NIFTY50 50, NIFTY500 498) | seeded by hand |
| `pattern_events` | v2 pattern events: one per (`rules_version`, trigger bar, family, subtype, direction) — level, candles, volume flags. **No OI, no outcome** (both joined at read time). [schema](../pattern-recorder/schema.sql) | 983 (created 2026-11-06): 56 v2.0, 266 v2.1, 616 v2.2, 45 v2.3 | pattern-recorder |
| `playbook_alerts` | the **alert register**: one row per alert — a level a playbook watched, touched on one side, under one rule set (`current` / `new`) — with its retests (`touch_log`: per touch, why it did or did not give an entry), its `status` (watching / entered / blocked / missed / invalid / ended / covered) and, when entered or blocked by the gate, the trade and its steps. Candle times are 5-min candle starts. Rebuilt and upserted on every run; **nothing reads it back**. `derived_through_ts` (the newest candle of the run that wrote a row) stops a late, older tick from overwriting a newer register (since 2026-11-14 23:08). [schema](../strategy-range-liquidity-sweep/schema.sql) | 68 (created 2026-11-14) | strategy-range-liquidity-sweep, when `REGISTER_ENABLED=on` (on since 2026-11-14 22:01) |
| `position_master` | the **position record**, paper and real (`trade_mode` `PAPER` / `LIVE`, `LIVE` since 2026-12-29), one row per position a playbook signalled (or `REFUSED`). The shape follows trading-algo's `position_master`: buy / sell quantity and average, balance = remaining quantity, `realized_profit`, stops and targets, status `OPEN` / `WATCHING` / `CLOSED` / `REFUSED`. **Quantities are units** (lots × the near-month NIFTY future's lot size, 65 at 2026-11-22). One position per playbook, entry candle and direction. On paper no order is placed; a real trade's orders are in `order_master`. Since 2026-12-01, `confidence` (jsonb): the risk manager's trend confidence score at entry, record only (NULL on earlier rows and when none was read on the entry candle). [schema](../order-manager/schema.sql) · [migration](../migrations/2026-12-01-position-confidence.sql) | 53, all closed: 46 trend, 6 sweep, 1 5 EMA (created 2026-11-22, first trade 2026-11-25; `confidence` is NULL on the 13 from before 2026-12-01) | order-manager only |
| `risk_control` | the **kill switch and the limits**, append-only: the row in force is the newest with `set_at` ≤ now. `kill_switch` is on for the session it is set in, or for the next one if set outside session hours (it resets each morning, with no reset row); `max_open`, `max_trades_per_day`, `daily_loss_limit` (index points × lots, NULL from 2026-11-28 on) and, since 2026-11-28, `daily_loss_limit_rupees` (the paper option record, the one read) and, since 2026-12-02, `loss_per_lot_rupees` (the daily-loss room each lot of a new entry needs; [migration](../migrations/2026-12-02-loss-per-lot.sql)) — NULL = off. The newest row is the whole state, so a kill row must carry the limits in force. [schema](../risk-manager/schema.sql) | created 2026-11-23 15:32 IST; 3 rows at 2026-11-28: the seed (off, no limits), P3's O1 (off, 4 / 8 / 500, 2026-11-23 18:42) and, in force 2026-11-28 18:08 → 2026-12-02 09:39, 'option paper deploy' (off, 4 / 8 / NULL / ₹20,000); 4 rows since 2026-12-02 09:39:24 IST: 'lots by room deploy' (off, 4 / 8 / NULL / ₹20,000 / ₹2,392 a lot) | Amar's own INSERTs (in the [risk-manager README](../risk-manager/README.md)); read only by risk-manager |
| `option_paper_position` | the **paper option record** (since 2026-11-28), one row per index position entered from `OPTION_PAPER_FROM` (Mon 2026-11-30 00:00 IST) on: the contract (1 ITM, nearest weekly — the next on its expiry day; security id from the option-chain read, so **no foreign key to `instrument_master`**, which cannot name a weekly contract), buy / sell quantity and value, open units, realised rupees (gross), estimated charges (rates unverified), every fill in `fills`. Primary key and foreign key = `position_id`. [schema](../order-manager/schema.sql) · [migration](../migrations/2026-11-28-option-paper.sql) | 42 (created 2026-11-28, first trade 2026-11-30) | order-manager only, in the same transaction as the index step; read by risk-manager |
| `order_master` | the **real Dhan orders** (since 2026-12-29), one row per order: the correlation id (fixed per trade and step), side, units, price, Dhan's order id, status, the average price it traded at. Stored and committed **before** the order is sent. The table itself refuses a second buy for a trade and a second unfinished sale. A real trade's fills are also in `option_paper_position`, at Dhan's price. [schema](../order-manager/schema.sql) · migrations [table](../migrations/2026-12-29-order-master.sql), [real orders](../migrations/2026-12-29-live-orders.sql) | 0 (created 2026-12-29) | order-manager only |
| `option_1m` | the **expiry playbook's one-minute option prices** (since 2026-12-29): the ATM and 3 strikes each side, call and put, with Nifty and the time Dhan answered; about 1,100 rows per expiry day, none on other days. Primary key `(option_security_id, ts)`. [schema](../strategy-gamma-blast/schema.sql) | 0 (created 2026-12-29) | `strategy-gamma-blast` |
| `session_observations` | hand-logged ground truth: one row per pattern Amar flags — event candle, `pattern_type`, outcome, signal agreement, notes — and, since 2026-11-14, `alert_ts` / `entry_ts` (5-min candle starts, the same convention as `playbook_alerts`) and `entry_price` — Amar's own marks on 2026-11-16 → 11-19, the machine's values (the playbook's alert and entry) from 2026-11-20; since 2026-12-09 Amar's own chart marks in `marked_*` columns (his trade box: direction, entry candle and price, stop, target, `marked_result` success / failed; every other chart label in `marked_labels`), winners and failed trades alike. [schema](../observations/schema.sql) · [runbook](session-observation-runbook.md) | 19 | by hand, on Amar's sign-off — never a function |
| `trading_journal` | the price-behaviour journal: one row per topic — the behaviour, when and why it happens, possible trades, how it helps, facts checked, contradictions, status. Not a day's trades (those are `session_observations`). Outside the live flow, no foreign keys. [README](../journal/README.md) · [schema](../journal/schema.sql) | 0 (created 2026-12-25) | by hand, on Amar's OK — never a function |
| `trading_holiday` | `trade_date, description, source, updated_at` — weekday exchange holidays; no row means a trading day. [README](../trading-calendar/README.md) | 26: 16 of 2026, 10 of 2027 (added 2026-12-25) | by hand, from NSE's circular |

**Since 2026-11-22 a third table exists, `position_master`, the position record, and since 2026-11-23 a fourth, `risk_control`.** `position_master` is written only by `order-manager`: the sweep hands it every step since P2a (2026-11-22), trend and the risk manager's kill-switch closes since P2b (2026-11-23). `risk-manager` reads it on every alert and tick, and passes trend its own rows in `run`, so trend still reads no table. `daily-market-sentiment`'s evening brief (15:45, since 2026-11-23) reads the day's rows for its TRADES line, read-only. Unlike the alert register, it **is** read back. That is the point of it, and why every write goes through one function with a duplicate-proof state machine ([order-manager README](../order-manager/README.md)). **Since 2026-11-28 a fifth, `option_paper_position`:** `order-manager` writes it beside each applied index step (same transaction), and `risk-manager` reads it for the daily-loss limit in option rupees. **Since 2026-12-29 a sixth, `order_master`:** the real Dhan orders, written only by `order-manager`; `risk-manager` reads them on every tick since 2026-12-30, to compare our table with Dhan's own position.

**The strategy plane has four writers.** `pattern-recorder` records what the v2
rules recognise to `pattern_events`; since 2026-11-14 `strategy-range-liquidity-sweep`
records its alert register to `playbook_alerts`; since 2026-11-22 `order-manager` writes
`position_master` (since 2026-11-28 also `option_paper_position`, since 2026-12-29 also `order_master`), and nothing else
does; since 2026-12-29 `strategy-gamma-blast` stores its option prices in `option_1m`. None of them ever writes the hand-logged
`session_observations`. Since v2.1 (live 2026-11-09 16:04) `pattern-recorder` also hands
the alerts on: each event that passes the alert rule goes (through risk-manager since
2026-11-23) to strategy-manager, once, and the `manager_sent_at` mark on its row records it.
Until 2026-11-23 each also went to Telegram, marked in `telegram_sent_at`. Amar retired the
raw alerts on 2026-11-23: the send was removed (live 23:33 IST) and the column dropped
(2026-11-24 ~02:04 IST, after a backup; [migration](../migrations/2026-11-23-drop-telegram-sent-at.sql)).

**Otherwise the strategy plane added no tables.** `strategy-manager` is a pure router: it
opens no connection at all. `strategy-range-liquidity-sweep` runs on every 5-min
tick since 2026-11-14: it takes today's closed index candles from the tick payload
and reads `candle_daily` for ATR and today's 15-min rows (`intraday_fno_data` +
`intraday_sentiments`, each as in force at the candle it judges).
`strategy-trend-pullback` reads nothing: the payload `pattern-recorder` builds and
the manager passes through carries the alert, today's closed index candles and the
daily read. `strategy-five-ema-short` (since 2026-12-20) takes the same payload and reads the last 75 candles of
`candle_5min` before today, to warm its EMA up; at an entry it also reads the 50 stocks of `index_constituents` and one live
Dhan quote of them (since 2026-12-31). The manager, `risk-manager`, the trend playbook and the 5 EMA
short write no table themselves (their
steps and the kill-switch closes go through `order-manager`); `risk-manager` reads
`risk_control`, `trading_holiday`, today's `position_master` and (since 2026-11-28) today's
`option_paper_position`. The sweep writes
only its alert register itself, a record rebuilt whole on every run that nothing reads
back. The
regime the manager classifies travels in the invocation payload and each
strategy records it in its own log alongside what it found, so the decision is
recoverable from the consumer rather than duplicated by the producer. Nothing a
strategy decides on can therefore go stale in a table.

Two things they need are deliberately **not** stored and are recomputed instead
— daily `atr_14`, and the pivot levels, which `daily_market_sentiment`'s schema
comment calls "a pure function of pd_high/pd_low/pd_close". No schema change
was needed to build the strategy plane.

What those counts are made of, measured 2026-12-21:

- **`candle_daily`:** 271 NIFTY and 271 INDIA VIX candles, 2025-11-17 to 2026-12-18.
- **The intraday candle tables:** NIFTY since 2026-06-15 (131 sessions) and the near-month future since 2026-07-01,
  one contract after another (SEP, OCT, NOV, DEC 2026). Every session of every contract has exactly 75 five-minute,
  25 fifteen-minute and 7 hourly bars, all aligned from 09:15. The one exception is the Muhurat session on Sunday
  2026-11-08: 14, 5 and 2 bars on its own hours.
- **`intraday_fno_data` / `intraday_sentiments`:** 66 sessions since 2026-09-15, 24 rows each once the 09:45 run was
  added. The first four have 23, and 2026-09-30 (15) and 2026-10-08 (13) are short. `option_chain_snapshot` has ten
  legs for every row.

The intraday **candle** tables hold **one partial bar each while the session is
open** — Dhan returns the in-progress bucket and the loader stores it,
correcting it by primary key on a later pass. A reader tells a closed bar from a
forming one with `candle_ts + interval_seconds <= now`; everything older than
the newest bar is final, so replay is unaffected.

The two **sentiment** tables work differently: a snapshot row is not corrected
later. `intraday-market-sentiment` stamps it with the newest bar, the forming one
included, and takes the live price from that bar's close; its own high, low and
volume are near-empty and never used on their own
([details](../intraday-market-sentiment/README.md#the-snapshot-uses-the-candle-that-is-still-forming)).
`snapshot_ts` is that bar rather than the run clock, so a repeated invocation
within the same five minutes overwrites its own row.

**`security_id` alone is not an identity.** 19 security_ids carry more than one
`instrument_type` — `13` is both NIFTY (`IDX_I`/`INDEX`) and ABB
(`NSE_EQ`/`EQUITY`). A lookup missing the `instrument_type` silently resolved to
ABB on 2026-09-11 and wrote 204 ABB candles labelled NIFTY. Always query on the
pair.

## The closing auction: the index stops at 15:15

> **Changed by NSE on Mon 2026-12-07:** the auction now runs after 15:30, and the index trades normally from 15:15 to
> 15:30 (all 14 sessions to 12-24, stored candles equal to a fresh Dhan read). The measurements below describe
> 2026-08-03 to 2026-12-04. The 15:25 candle's close is now the 15:30 price, not the official close. The trading rules
> are unchanged: no new trade after 15:00, out at 15:15. The PDH / PDL cut is 15:30 for
> sessions from 2026-12-07 (live since 2026-12-25 10:29).

Since **2026-08-03** NSE ends the cash session with a closing auction. The NIFTY stocks stop continuous
trading at 15:15, so the index has nothing to move on until the official close lands. In the 5-min index candles
(measured 2026-11-20, on the 76–77 sessions since 08-03):

- **15:15 and 15:20 are flat** (high = low) on 153 of 154 candles; before 08-03, on 0 of 68.
- **15:25 jumps to the official close**: a median 24.9 points, at most 201. The future does not follow it (on
  08-03 the index rose 201 while the future moved −1), so it is a price nobody traded.

Candles are stamped at their start, so **the 15:10 candle's close is the 15:15 price** and the last one that was
traded. The candles are stored as Dhan sends them, the auction included. Leaving it out is each reader's job:

| Reader | What it does |
|---|---|
| `risk-manager` | no new trade on a candle that closes at or after 15:00; every open trade out at the 15:10 candle's close (`TIME EXIT`), for every playbook |
| `daily-market-sentiment`, `pattern-recorder` | PDH / PDL are the previous day's high / low **before the auction** (since 2026-12-20): before 15:15 for sessions to 2026-12-04, before 15:30 from 2026-12-07 (since 2026-12-25). `pd_close` stays the official close |
| `pattern-recorder` | from 15:15 the future keeps trading while the index stands still, so it keeps the 15:10 basis |
| `session_observations` | a row still open at the end of the day is scored at the 15:10 candle's close (since 2026-11-23) |
| the 15-min rows at 15:15 and 15:25 | unchanged: they still read the frozen candles, and nothing acts on them after 15:00 |

**Not stored:** F&O trades to 15:40, but every component stops at 15:30, so the futures' 15:30 and 15:35
candles are missing. Whether to store them is not decided. The full measurement and the replay behind the 15:15 exit are in
[future-implementation.md](future-implementation.md#1-the-closing-auction-rule-for-every-playbook).

## Invariants

These hold across the whole system and are the reason it is built this way.

1. **Every time value is epoch seconds.** `updated_at`, `candle_ts`, and every
   timestamp added later. No `timestamptz` columns, no timezone arithmetic in
   SQL. Display conversion to IST happens at the edge, never in storage.
2. **`exchange_segment` is the raw Dhan segment code** — `NSE_EQ`, `IDX_I`,
   `NSE_FNO`, `BSE_FNO` — never a human-readable string. Downstream code passes
   it straight back to the broker API.
3. **`(security_id, instrument_type)` identifies an instrument.** It is the
   primary key of `instrument_master` and the join key used by the candle
   tables. `security_id` is `text`, not an integer, deliberately.
4. **The trading system is fully deterministic and replayable.** Given the same
   stored data it reaches the same decisions. Any LLM in the loop reads from
   this store and never writes a decision into it.

## Deployment shape

Everything is a **zip-packaged Lambda with a pure-Python layer** — no container
images, no Docker build. The one exception, since 2026-12-28, is the order servers,
two EC2 machines that each hold an address registered at Dhan and no trading code
([why](#how-a-real-order-reaches-dhan)).

An earlier iteration moved to containerised ECS Fargate tasks on the grounds
that pandas, psycopg2 and the `dhanhq` SDK do not fit Lambda's packaging
limits. That was abandoned: the packages turned out to be avoidable rather than
mandatory. The scrip master is a public CSV parseable with stdlib `csv`, and
[pg8000](../layers/neon-db-driver/README.md) is a pure-Python Postgres driver.
Dropping those three dependencies removed the reason to leave Lambda.

The rule that keeps it that way: **prefer pure Python**. A C extension is not
forbidden, but it has to earn its place — what it buys, why no pure-Python
equivalent does the job, and the packaged size measured against Lambda's limits
before it goes in.
