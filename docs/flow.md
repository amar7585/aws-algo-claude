# Flow charts

← [Back to root README](../README.md) · [Architecture](architecture.md) · [Components](components.md)

## A trading day, end to end

Everything below this section is one plane in detail. This is the order they
actually happen in, and what hands off to what.

```mermaid
flowchart TD
    subgraph BEFORE["Before the session"]
        AUTH["auth-dhan-broker<br/><i>cron, weekdays 07:30–08:30</i>"] --> SSM[/"SSM /algo/dhan/token<br/>24h TOTP-minted token"/]
        LOADER["instrument-master-loader<br/><i>cron, monthly</i>"] --> IM[("instrument_master")]
    end

    subgraph SESSION["09:15-15:30"]
        DAILY["daily-market-sentiment<br/><i>cron, 09:35 + 15:45</i>"] --> DTBL[("candle_daily<br/>daily_market_sentiment<br/>intraday_width_profile")]
        DAILY --> TG1{{"Telegram"}}

        CANDLES["intraday-data-loader<br/><i>its own cron, LAST at every quarter hour<br/>(~80 s after it, since 2026-12-30)<br/>09:45-15:30 + 15:35</i>"] --> CTBL[("candle_5min<br/>candle_15min<br/>candle_1hr")]

        SENT["intraday-market-sentiment<br/><i>its own cron, FIRST: 5 s after every<br/>quarter hour (since 2026-12-30)<br/>24x/day - MEASURES</i>"] --> STBL[("intraday_fno_data<br/>option_chain_snapshot")]
        CLSF["market-classifier<br/><i>invoked - JUDGES</i>"] --> SENTBL[("intraday_sentiments")]
    end

    subgraph STRAT["The strategy plane - chained, not scheduled"]
        RM["<b>risk-manager</b><br/><i>invoked - kill switch, hard rules, limits<br/>+ the confidence score (2026-12-01; VWAP + trend lots since 2026-12-09)<br/>no trend, no sweep on an expiry day (2026-12-26)<br/>live since 2026-11-23 17:22</i>"]
        MGR["<b>strategy-manager</b><br/><i>invoked - a PURE ROUTER</i>"]
        OM["<b>order-manager</b><br/><i>sync, one signal per call<br/>the only writer of position_master</i>"]
        SWEEP["<b>strategy-range-liquidity-sweep</b><br/><i>invoked on every 5-min tick<br/>since 2026-11-14</i>"]
        TREND["<b>strategy-trend-pullback</b><br/><i>invoked on day_trend up/down,<br/>and on ticks while it holds a position</i>"]
        FIVE["<b>strategy-five-ema-short</b><br/><i>invoked on every 5-min tick<br/>since 2026-12-20, 1 lot<br/>real orders since 2026-12-29</i>"]
        GAMMA["<b>strategy-gamma-blast</b><br/><i>its own timer, every minute 13:59-15:19<br/>expiry day only, paper, 1 lot (2026-12-29)</i>"]
        REC["<b>pattern-recorder</b> v2.1, rules v2.4<br/><i>invoked on each 5-min tick<br/>live since 2026-11-09 16:04<br/>no Telegram since 2026-11-23</i>"] --> PEV[("pattern_events")]
        REC -->|"Event: each alert, once"| RM
        REC -->|"Event: every tick, last step"| RM
        RC[("risk_control<br/><i>kill switch, limits</i>")] -.-> RM
        RM -->|"Event: payload + run"| MGR
        RM -.->|"kill switch on: closes"| OM
        MGR -->|"Event: every tick (TICK_PLAYBOOKS)"| SWEEP
        MGR -->|"Event: every tick (TICK_PLAYBOOKS)"| FIVE
        MGR -->|"Event: day_trend up/down,<br/>a tick while it holds a position"| TREND
        SWEEP --> PAL[("playbook_alerts<br/><i>the alert register</i>")]
        SWEEP -->|"sync: entries + trade steps"| OM
        TREND -->|"sync: the entry, then its steps"| OM
        FIVE -->|"sync: the entry, then its exit"| OM
        GAMMA -->|"sync: may I buy? must I get out?"| RM
        GAMMA -->|"sync: the buy, then the sale"| OM
        OM --> POS[("position_master<br/><i>the position record, paper or real</i>")]
        OM --> OPT[("option_paper_position<br/><i>the paper 1 ITM option, since 2026-11-28</i>")]
        OM --> ORD[("order_master<br/><i>the real Dhan orders, since 2026-12-29</i>")]
        OM -->|"sync: a real order,<br/>the 5 EMA only"| SENDER["<b>dhan-order-sender</b><br/><i>the only function that can<br/>place an order</i>"]
        SENDER --> GW["<b>the order server</b><br/><i>EC2 in 1b or 1c, an address registered at Dhan</i>"]
        GW --> DHANO{{"Dhan orders"}}
        DHANR{{"Dhan reads<br/><i>option chain, quotes;<br/>orders + positions of a real trade</i>"}} -.-> OM
        DHANR -.->|"one batched quote<br/>while an option is open"| RM
        POS -.today's positions.-> RM
        OPT -.today's option rows.-> RM
        OM -->|"the trade message, once"| TG5{{"Telegram"}}
        SWEEP --> LOG{{"CloudWatch log"}}
        TREND --> LOG
        FIVE --> LOG
        GAMMA --> LOG
    end

    POLL["intraday-fno-poller<br/><i>its own cron, every 5 min<br/>5 s after the close, 71x/day<br/>at a quarter hour: SECOND, it waits<br/>for the sentiment's row</i>"] --> PTBL[("fno_5m_snapshot<br/>fno_5m_leg")]
    POLL -.->|"Event: last step, unset = off"| REC

    SENT -->|"Event: the fno row + today's bars"| CLSF
    SENTBL -.->|"a quarter hour's row:<br/>saved ~33 s after it"| POLL

    AUTH -.->|"starts it, after the token"| GW
    DAILY -.->|"15:45: stops it"| GW
    SSM -.token.-> SENDER
    SSM -.token.-> DAILY
    SSM -.token.-> CANDLES
    SSM -.token.-> SENT
    CTBL -.daily series for ATR.-> SWEEP
    STBL -.today's 15-min rows.-> SWEEP
    SENTBL -.today's 15-min rows.-> SWEEP
    DTBL -.daily read.-> SENT
    IM -.identity.-> CANDLES
    IM -.identity.-> SENT

    CLS[["market-classifier layer<br/><i>one rule set, both frames</i>"]]
    CLS -.decorate.-> SENT
    CLS -.classify.-> DAILY
    CLS -.classify.-> CLSF
    style CLS fill:#4c1d95,color:#fff

    ERR["error-notifier<br/><i>log subscription</i>"] --> TG2{{"Telegram"}}
    LOG -.errors only.-> ERR

    style STBL fill:#14532d,color:#fff
    style SENTBL fill:#14532d,color:#fff
    style CTBL fill:#14532d,color:#fff
    style DTBL fill:#14532d,color:#fff
    style IM fill:#14532d,color:#fff
    style PAL fill:#14532d,color:#fff
    style POS fill:#14532d,color:#fff
    style RC fill:#14532d,color:#fff
    style ORD fill:#14532d,color:#fff
    style SENDER fill:#1e3a8a,color:#fff
    style RM fill:#1e3a8a,color:#fff
    style OM fill:#1e3a8a,color:#fff
    style CLSF fill:#1e3a8a,color:#fff
    style MGR fill:#1e3a8a,color:#fff
    style SWEEP fill:#1e3a8a,color:#fff
    style TREND fill:#1e3a8a,color:#fff
```

Read in clock order, a weekday looks like this:

| Time (IST) | What runs | Trigger | Writes |
|---|---|---|---|
| monthly | `instrument-master-loader` | cron | `instrument_master` |
| 07:30 Mon, 15 min later each day to 08:30 Fri | `auth-dhan-broker` | cron | `/algo/dhan/token`; then starts an order server: zone 1b, else 1c |
| 09:35 | `daily-market-sentiment` | cron | `candle_daily`, `daily_market_sentiment`, Telegram (the morning brief, since 2026-11-22), `intraday_width_profile` (today's normal 5-min width per slot, since 2026-11-12) |
| every quarter hour 09:45–15:15, 5 s after it, and 15:30 (since 2026-12-30) | `intraday-market-sentiment` | **cron** (its own trio) | `intraday_fno_data`, `option_chain_snapshot` |
| immediately after | `market-classifier` | **invoke** | `intraday_sentiments`, about 33 s after the quarter hour |
| every 5 min, 09:36–15:31 (71 runs), 5 s after the close from 09:50; at a quarter hour from 10:00 it waits for the sentiment's row (since 2026-12-30) | `intraday-fno-poller` | **cron** (its own trio) | `fno_5m_snapshot`, `fno_5m_leg` |
| as the poller's last step, every tick (v2.1, live since 2026-11-09 16:04) | `pattern-recorder` | **invoke** | `pattern_events`; then hands each alert and (since 2026-11-14) the tick on — to `risk-manager` since 2026-11-23. Its alerts went to Telegram too until 2026-11-23 23:33 |
| on each v2.1 alert and every tick (since 2026-11-23 17:22) | `risk-manager` | **invoke** | nothing (reads `risk_control`, today's `position_master` and, since 2026-11-28, `option_paper_position` + one batched Dhan quote while an option is open; kill-switch closes through `order-manager`; since 2026-12-01 the confidence score in `run`, record only; since 2026-12-02 `max_lots`, the lots the daily-loss room covers; since 2026-12-26 no run for the trend and the sweep on an expiry day; since 2026-12-30, on a day with a real order, also `order_master` and Dhan's own positions, and its order book when a trade is gone there: a trade sold in the Dhan app is closed through `order-manager`) |
| on each v2.1 alert, once — and on every tick (since 2026-11-14); from `risk-manager` since 2026-11-23 | `strategy-manager` | **invoke** | nothing |
| then, on a `day_trend` up/down alert — and on every tick while it holds a position (since 2026-11-23); not on an expiry day (since 2026-12-26) | `strategy-trend-pullback` | **invoke** | nothing itself: its entry and steps go to `order-manager` |
| on every tick, via `TICK_PLAYBOOKS` (since 2026-11-14); not on an expiry day (since 2026-12-26) | `strategy-range-liquidity-sweep` | **invoke** | `playbook_alerts` (the alert register, since 22:01); its entries + trade steps go to `order-manager` (recorded since 2026-11-22, messaged since 2026-11-23) |
| on every tick, via `TICK_PLAYBOOKS` (since 2026-12-20) | `strategy-five-ema-short` | **invoke** | nothing itself: its entry and its exit go to `order-manager` (1 lot; real Dhan orders since 2026-12-29 22:27 IST) |
| every minute 13:59 to 15:19, Mon to Fri (since 2026-12-29); trades only on an expiry day | `strategy-gamma-blast` | EventBridge, its own three schedules | `option_1m`; its buy and its sale go to `order-manager` (paper, 1 lot) |
| on each playbook step, and each kill-switch close | `order-manager` | **synchronous invoke** | `position_master` (since 2026-12-01 with the entry's confidence score), `option_paper_position` (since 2026-11-28, from Mon 11-30: on each applied step that changes quantity, priced by a Dhan option-chain / quote read), Telegram (the playbook's message + the confidence line on an entry + one option line, once); for a real trade `order_master` (since 2026-12-29) |
| on each real order `order-manager` places, changes or cancels (since 2026-12-29) | `dhan-order-sender` | **synchronous invoke** | nothing: it sends the order through the order server and answers what Dhan said |
| last at every quarter hour, about 80 s after it, 09:45–15:30, + the sweep after 15:35 (since 2026-12-30) | `intraday-data-loader` | **cron** (its own trio) | the three candle tables |
| 15:45 (since 2026-11-23) | `daily-market-sentiment` — the evening brief | cron (its second schedule, input `{"brief": "evening"}`) | Telegram only — it writes nothing; it also stops both order servers |
| on failure only | `error-notifier` | log subscription | Telegram |

**The order at every quarter hour, since 2026-12-30** (Amar: "if there is run for
15min sentiment it should happen before playbook run"): **1.** the sentiment and
the day trend, **2.** the 5-minute run with the playbooks, **3.** the candle loader.
The first starts 5 seconds after the quarter hour and its row is saved 32 to 40
seconds after it. The second waits for that row, 60 seconds at most, and the
playbooks run 65 to 78 seconds after it. The third starts at about 83 seconds and
calls nothing. (Measured on the first three, 12:45 to 13:15.)

**The schedules.** `instrument-master-loader` monthly, `auth-dhan-broker` once per
weekday (five schedules, 07:30 Monday to 08:30 Friday), `daily-market-sentiment` at
09:35 and again at 15:45 (the evening brief, since 2026-11-23), three each for the
sentiment, the 5-minute reading and the candle loader, and the expiry-day playbook's
three. Everything else in the session is chained: the sentiment measures and
invokes the classifier, which writes the judgement; the 5-minute reading invokes
`pattern-recorder`, which goes on through the risk manager (see
[its README](../intraday-fno-poller/README.md)). The manager is invoked
once per v2.1 alert, and routes on the alert's `day_trend`
(no-trend alerts route nowhere since 2026-11-19). Since 2026-11-14 the recorder also hands it every
tick, which goes to `TICK_PLAYBOOKS` (the sweep, and the 5 EMA short since 2026-12-20)
whatever the regime. On an expiry day the risk manager leaves the trend and the sweep out (since 2026-12-26),
so only the 5 EMA short is invoked. The expiry day's own playbook, `strategy-gamma-blast`, is not part of this chain: it has its
own every-minute timer (since 2026-12-29) and calls the risk manager and the order manager itself.

**Why chained, and why one wait.** Each step's input *is* the previous step's
output, so inside a chain the completion of a write is the trigger. The sentiment and
the 5-minute reading are two chains with their own timers, because the second also
runs at the other five-minute closes; at a quarter hour it looks in the table until
the first one's row is there instead of guessing how long it takes.

**Nothing in the chain can fail its caller.** Every invoke is `Event`, so a
function finishing is never a claim that the next stage succeeded —
`intraday-market-sentiment` finishing does not mean the classifier ran, and the
recorder finishing does not mean any playbook did. Each function has its own log
group and `error-notifier` reports from all of them.

**The strategy plane keeps two records that never steer it.** `pattern-recorder`
writes `pattern_events`; since 2026-11-14 the sweep writes its alert register to
`playbook_alerts`, a record nothing reads back. The regime lives on
`intraday_sentiments`; from there it travels in the invocation payload and the
playbook records it in its own log beside whatever it found, so the decision is
recoverable from the consumer rather than duplicated into a table by the
producer. The trades are different: `order-manager`'s `position_master`,
`option_paper_position` and `order_master` are read back on every tick or step.

## Instrument master refresh — monthly

Runs on an EventBridge Scheduler cron, independent of any trading session.

```mermaid
flowchart TD
    START(["EventBridge Scheduler<br/>monthly cron"]) --> DL

    DL["Download scrip master CSV<br/><i>~25 MB, 201,666 rows, no auth</i>"]
    DL --> COLCHECK{"Expected<br/>columns<br/>present?"}
    COLCHECK -->|no| FAIL["raise → Lambda error<br/><i>schema drift, alarm fires</i>"]
    COLCHECK -->|yes| GATE

    GATE["Exchange gate<br/><i>NSE*, or BSE SENSEX*</i>"]
    GATE -->|"drops 74,624 rows"| RULES
    RULES["Match against 9 INSTRUMENT_RULES<br/><i>first rule wins</i>"]
    RULES -->|"no rule matches"| DROP(["discarded"])
    RULES -->|"matched"| DEDUPE

    DEDUPE["Drop repeat<br/>(security_id, instrument_type)"]
    DEDUPE --> BATCH["Batch 5,500 rows<br/><i>3 statements</i>"]
    BATCH --> UPSERT[("INSERT … ON CONFLICT DO UPDATE<br/>algo.instrument_master")]
    UPSERT --> COMMIT["single COMMIT"]
    COMMIT --> DONE(["15,338 rows<br/>status: success"])

    UPSERT -->|"any batch fails"| RB["ROLLBACK → raise"]

    style FAIL fill:#7f1d1d,color:#fff
    style RB fill:#7f1d1d,color:#fff
    style DONE fill:#14532d,color:#fff
```

**Why the whole load commits once.** A partially written instrument master is
worse than a stale one: downstream lookups would silently miss contracts rather
than fail loudly, and the monthly cadence check would see fresh `updated_at`
values and decline to retry.

**Why failures raise instead of returning a status code.** Returning
`{"statusCode": 500}` makes Lambda record the invocation as a success — no
error metric, no alarm, no retry. On a job that runs twelve times a year, a
swallowed failure is one you discover from a bad trade.

### Numbers from the last run

Measured 2026-09-09, against the live scrip master and the live database.

| Stage | Value |
|---|---|
| CSV downloaded | 25.4 MB, 201,666 rows, 16 columns |
| Survive exchange gate | 127,042 |
| Match a rule | 15,338 |
| Written | 15,338 — 120 `IDX_I`, 2,675 `NSE_EQ`, 12,543 `NSE_FNO` |
| Upsert statements | 3 |

## Broker token refresh — each weekday morning

Runs on its own EventBridge Scheduler crons, one per weekday in
`Asia/Kolkata`: `auth-dhan-broker-mon` 07:30, `-tue` 07:45, `-wed` 08:00,
`-thu` 08:15, `-fri` 08:30 (from 2026-11-09; until then one
`cron(0 8 ? * MON-FRI *)`). Independent of the trading session.

```mermaid
flowchart TD
    START(["EventBridge Scheduler<br/>07:30 Mon … 08:30 Fri IST"]) --> TOTP

    TOTP["Generate TOTP<br/><i>RFC 6238, stdlib</i>"]
    TOTP --> GEN["POST /app/generateAccessToken<br/><i>clientId + PIN + TOTP</i>"]

    GEN -->|"non-200"| FAIL["raise → Lambda error<br/><i>alarm fires, no token</i>"]
    GEN -->|"200, Invalid TOTP"| RETRY{"retries<br/>left?<br/><i>2, 5 min apart</i>"}
    RETRY -->|"yes: wait 300 s"| TOTP
    RETRY -->|no| FAIL2["raise, quoting Dhan's body<br/><i>one alarm for the morning</i>"]
    GEN -->|"200, other refusal"| FAIL2
    GEN -->|200| EXP

    EXP{"JWT <b>exp</b><br/>claim<br/>readable?"}
    EXP -->|no| FAILEXP["raise<br/><i>refuse to store a guessed expiry</i>"]
    EXP -->|yes| WRITE

    WRITE[("Write token + expires_at<br/>/algo/dhan/token")]
    WRITE --> DONE(["metadata returned, no token<br/>status: success"])

    style FAIL fill:#7f1d1d,color:#fff
    style FAIL2 fill:#7f1d1d,color:#fff
    style FAILEXP fill:#7f1d1d,color:#fff
    style DONE fill:#14532d,color:#fff
```

**Why there is no renew step.** `/v2/RenewToken` would have let one TOTP login
carry a whole week, but it refuses tokens minted this way — `HTTP 500 DH-905
INVALID_REQUEST "Renewal of token not allowed for this token type"`, measured
2026-09-10. Renewal is offered only for tokens generated by hand from Dhan Web,
and seeding from the portal does not help: the chain breaks every weekend and
Monday's TOTP token is itself unrenewable. The branch was built, tested against
the live API, and deleted.

**Why one run a day is enough.** A token lives exactly 24 hours, so any slot
from 07:30 to 08:30 covers the 09:15–15:30 session several times over. An
earlier design ran every 12 hours purely to give the renew a margin it turned
out not to need.

**Why the slot moves and "Invalid TOTP" is retried.** Dhan answers "Invalid
TOTP" to correct codes, in spells lasting minutes: 15 of 37 trading days to
2026-11-04 needed a retry, and twice every automatic attempt failed. So that
refusal alone is retried in-run, five minutes apart (slot, +5, +10). The slot
moves fifteen minutes a day, five minutes past the previous day's last retry,
because a token dies exactly 24 hours after its mint, which puts a fixed slot
on yesterday's token's expiry. The logs only partly
support that cause. The measurements are in
[auth-dhan-broker](../auth-dhan-broker/README.md#schedule--once-each-weekday-morning-fifteen-minutes-later-each-day).

**Why an unreadable expiry raises.** `expires_at` is what consumers key their
freshness check off. A guessed value would keep a dead token in circulation
with nothing reporting it — the same class of silent wrongness as a 0-row load.

**Why the response carries no token.** It would only have served an on-demand
invoke that cannot fire in practice, and it put a live credential on the
console Test screen.

## Daily read — each weekday at 09:35

```mermaid
flowchart TD
    START(["EventBridge Scheduler<br/>cron(35 9 ? * MON-FRI *) IST"]) --> WKND{"Saturday<br/>or Sunday?"}
    WKND -->|yes| SKIP(["skip"])
    WKND -->|no| TOK["read /algo/dhan/token<br/>raise if expired"]

    TOK --> RESOLVE["resolve NIFTY and INDIA VIX<br/><b>on (security_id, instrument_type)</b>"]
    RESOLVE --> DAILY["fetch daily candles<br/>incremental from MAX(candle_ts),<br/>else 300-day cold start"]
    DAILY --> CD[("candle_daily")]

    DAILY --> INTRA["fetch today's 15-min candles<br/><b>fromDate 00:00, not 09:15</b>"]
    INTRA --> GUARD{"first candle<br/>stamped 09:15?"}
    GUARD -->|no| RAISE(["raise"])
    GUARD -->|yes| READ

    READ["compute the daily read<br/>on the newest COMPLETED candle"]
    READ --> SMA{"sma200<br/>available?"}
    SMA -->|no| RAISE
    SMA -->|yes| WRITE[("daily_market_sentiment")]
    WRITE --> TG(["Telegram"])
    TG --> WFETCH["fetch 45 days of 5-min bars<br/><i>one call, LAST so it never costs the read</i>"]
    WFETCH --> WBUILD{"20 weekday sessions before today,<br/>every slot in &ge; 15 of them?"}
    WBUILD -->|no| RAISE
    WBUILD -->|yes| WP[("intraday_width_profile<br/><i>75 rows: median width per slot</i>")]

    IM[("instrument_master<br/><i>monthly, separate</i>")] -.read.-> RESOLVE
    CD -.read.-> READ

    style SKIP fill:#78350f,color:#fff
    style RAISE fill:#7f1d1d,color:#fff
    style TG fill:#14532d,color:#fff
    style WP fill:#14532d,color:#fff
```

**The width profile is built here, last (2026-11-12).** The median 5-min candle
width, (high − low) / close × 100, at each clock slot over the previous 20
weekday sessions — the yardstick `intraday-market-sentiment` judges its last 30
minutes against from 09:45. Last in the run so a failure never costs the daily
read or the brief; it still raises, so error-notifier reports it ten minutes
before it is needed.

Three things in that diagram are load-bearing and each was learned the hard way:

**Resolve on the pair.** `security_id` alone is not unique — 19 of them carry
more than one `instrument_type`, and `13` is both NIFTY and ABB. The lookup
raises unless exactly one row matches.

**`fromDate 00:00`, not `09:15`.** Dhan keeps only data stamped strictly after
`fromDate`. Starting at the session open drops the 09:15 candle on a past day,
and on the current day shortens it by its first minute — either way the opening
range is wrong. The explicit stamp check catches the dropped bar but not the
shortened one; the 00:00 start is what prevents both.

**The read describes yesterday.** Dhan's daily endpoint lags a session, so at
09:35 the newest stored daily candle is the previous session's. Today's open
comes from the intraday call instead.

**This function does not run at all on a holiday.** Its schedule is switched
off that morning (07:30–08:30) by `auth-dhan-broker`, which reads
`algo.trading_holiday` and disables the session schedules before the day starts
— see [trading-calendar](../trading-calendar/README.md).

There is no holiday gate *inside* this handler, and one should not be added.
The old claim that a holiday wrote nothing was only ever true of the candle
write — the Telegram brief went out regardless, with a null price and a null
expected-move band. The schedule gate is what stops that, and the expired token
is what makes a failure of that gate loud rather than silent. See
[auth-dhan-broker](../auth-dhan-broker/README.md#there-is-deliberately-no-calendar-check-inside-the-session-functions).

## Intraday candles — every 15 minutes, 09:45–15:35

```mermaid
flowchart TD
    START(["EventBridge Scheduler<br/>every 15 min 09:45–15:30<br/>+ 15:35 sweep, IST"]) --> WKND{"Saturday<br/>or Sunday?"}
    WKND -->|yes| SKIP(["skip"])
    WKND -->|no| DUE["intervals due =<br/><b>(now − 09:15) mod I == 0</b><br/>15:35 ⇒ all three"]

    DUE --> TOK["read /algo/dhan/token<br/>raise if expired"]
    TOK --> NIFTY["resolve NIFTY<br/><b>on (security_id, instrument_type)</b>"]

    NIFTY --> WIN["window = 00:00 IST of MAX(candle_ts)'s day<br/><b>re-writes the whole day so far</b><br/>else cold start:<br/>index 90 days, future 3 days"]
    WIN --> FETCH["fetch interval candles"]
    FETCH --> FILTER["drop out-of-session bars<br/>09:15 ≤ t &lt; 15:30"]
    FILTER --> ALIGN{"every bar on a<br/>bucket boundary<br/>from 09:15?"}
    ALIGN -->|no| RAISE(["raise"])
    ALIGN -->|yes| UPSERT[("candle_5min<br/>candle_15min<br/>candle_1hr")]

    UPSERT --> EXP["expiry list → nearest expiry's month<br/><b>NIFTY-&lt;MON&gt;&lt;YYYY&gt;-FUT</b>"]
    EXP --> FUT{"contract in<br/>instrument_master?"}
    FUT -->|no| RAISE
    FUT -->|yes| WIN

    IM[("instrument_master<br/><i>monthly, separate</i>")] -.read.-> NIFTY
    IM -.read.-> FUT

    style SKIP fill:#78350f,color:#fff
    style RAISE fill:#7f1d1d,color:#fff
    style UPSERT fill:#14532d,color:#fff
```

Four things in that diagram are load-bearing:

**One rule picks the intervals.** Dhan's intraday buckets are session-aligned
from 09:15, not clock-aligned — measured, by shortening `toDate` until the
candle count changed. So a run fetches interval *I* exactly when `(now − 09:15)`
is a whole multiple of *I* minutes, and the hourly trigger times fall out of
that rather than being written down separately. `assert_alignment()` raises if
the data ever stops matching.

**The window starts at midnight of the newest stored day.** Dhan keeps only
data stamped strictly after `fromDate`, and on the current day a `fromDate` on a
bucket boundary returns that bucket missing its first minute — which the old
window, one interval behind the newest bar, wrote over a correct bar on every
run (measured 2026-10-19; see
[intraday-data-loader](../intraday-data-loader/README.md#the-window-start-bug)).
Nothing is stamped 00:00, so every run re-writes the day so far whole, the
partial newest bar included, and the 09:45 run re-writes the previous session
once.

**The 15:35 sweep is not optional.** At 15:30 the 15:25 five-minute, 15:15
fifteen-minute and 15:15 hourly bars have only just closed. Without a later run
they would stay partial in the database permanently.

**From 15:15 to 15:30 no trade is decided.** From 2026-08-03 to 2026-12-04 NSE's closing auction froze the
index there: the 15:15 and 15:20 candles were flat and the 15:25 candle jumped to the official close. Since Mon
2026-12-07 the auction runs after 15:30 and these candles trade normally. The loader stores them as they come.
Every trade is out at the 15:10 candle's close. PDH / PDL stop before 15:15 for sessions to 2026-12-04 and before
15:30 from 2026-12-07. See
[architecture.md](architecture.md#the-closing-auction-the-index-stops-at-1515).

**The index is stored before the future is resolved.** Resolving the future
costs an extra API call. If it fails, the exception still propagates — but the
index candles are already committed rather than lost alongside it.

**This function does not run at all on a holiday**, and neither does the chain
it drives. Its schedule is switched off that morning by `auth-dhan-broker` — so the
snapshot, the manager and the playbooks are never invoked either, since every
one of them is reached from here rather than from a cron of its own.

There is still no holiday gate *inside* this handler, and adding one would be a
regression. No token is minted on a holiday and the previous one expired that
morning, 24 hours after it was minted, so a wrongly-enabled schedule fails loudly here and
`error-notifier` reports it. A calendar check in the handler would turn that
alarm into a polite skip and hide the broken toggle — see
[auth-dhan-broker](../auth-dhan-broker/README.md#there-is-deliberately-no-calendar-check-inside-the-session-functions).
The weekend check stays, as a second line of defence for a manual invoke.

## Snapshot, classification and the playbooks

Two chains since 2026-12-30. The first starts 5 seconds after every quarter hour:
`intraday-market-sentiment` MEASURES and invokes `market-classifier`, which JUDGES.
The second is the 5-minute reading; at a quarter hour it waits for the first one's row.
Since 2026-11-09 16:04 `strategy-manager` is invoked by `pattern-recorder` on
each v2.1 alert, on the poller's 5-minute clock, and routes. Since 2026-11-14 it is
also handed every tick, which it sends to the sweep. **Since 2026-11-23 17:22 both pass
through `risk-manager` first**, and every trade step goes through `order-manager`.

```mermaid
flowchart TD
    START(["its own timer<br/><b>5 s after every quarter hour</b>"]) --> FETCH

    FETCH["fetch 5-min bars, HISTORY_DAYS back<br/><i>one call: sma200 needs 200 bars,<br/>a session gives 75</i>"]
    FETCH --> NEWEST["<b>snapshot_ts = newest bar returned</b><br/><i>the FORMING one included</i>"]
    NEWEST --> CHAIN["expiries, future, VIX, both option chains"]
    CHAIN --> DREAD["read daily_market_sentiment<br/><b>newest row stamped BEFORE today</b>"]
    DREAD --> WREAD["read today's intraday_width_profile<br/><i>built 09:35; width of the last 6 CLOSED<br/>candles &divide; normal for their slots</i>"]
    WREAD --> MEAS["decorate: sma9/50/100/200, RSI<br/><i>MEASUREMENT only now</i>"]
    MEAS -->|"< 200 bars, or an SMA absent"| RAISE(["raise"])
    MEAS --> WRITE[("intraday_fno_data<br/>+ option_chain_snapshot")]

    WRITE --> CLSF["<b>market-classifier</b> - Event invoke<br/><i>row + today's bars + VIX baseline + run clock</i>"]
    WRITE -->|"no width ratio: written + dispatched, THEN"| RAISE
    CLSF --> SCORE["<b>market-classifier layer</b>, 5-min frame<br/>structure read + volatility veto, buildup;<br/>volatility = VIX move<br/>or the last 30 min &ge; 2.0&times; normal"]
    SCORE --> WRITE2[("intraday_sentiments<br/><i>regime, structure, buildup, day_trend</i>")]

    WRITE2 -.->|"at a quarter hour the poller<br/>waits for this row, 60 s at most"| POLL
    POLL(["intraday-fno-poller tick<br/><b>Event invoke</b>, every 5 min"]) --> REC["<b>pattern-recorder</b> v2.1, rules v2.4<br/><i>re-derive the session, upsert</i>"]
    REC --> PEV[("pattern_events")]
    REC --> ALERT{"new event at a key level<br/>that day_trend allows?"}
    ALERT -->|"yes, once"| RM["<b>risk-manager</b> (since 2026-11-23)<br/><i>reads risk_control + today's positions</i>"]
    REC -->|"every tick, last step<br/>TICK_HANDOFF_ENABLED"| RM
    RM --> KS{"kill switch on<br/>for this session?"}
    KS -->|"on"| KCL(["close every open position<br/>through order-manager,<br/>strategy-manager NOT invoked"])
    KS -->|"off"| MODE["each playbook's mode, as run:<br/>entry_exit / exit_only (after 15:00, a limit)<br/>/ force_exit (15:15 time exit, daily loss);<br/>on an expiry day no run for trend and sweep"]
    MODE --> MGR["<b>strategy-manager</b> - a pure router<br/><i>no database, no API, no indicator,<br/>no run = raise</i>"]

    MGR --> SRC{"a tick payload?"}
    SRC -->|"tick"| TICKINV["<b>Event invoke</b> TICK_PLAYBOOKS<br/><i>whatever the regime: context v4 + run<br/>+ today's closed candles + tick</i>"]
    SRC -->|"tick, trend holds a position"| TEX["strategy-trend-pullback, exit mode<br/><i>the decided trail over today's candles (+ the early protect, 2026-12-05)<br/>-> only the steps the record lacks</i>"]
    TEX --> OMX{{"order-manager<br/><i>records + sends each step once</i>"}}
    SRC -->|"an alert"| DT{"detection.day_trend?"}
    DT -->|"up / down"| TINV["<b>Event invoke</b> TREND_PLAYBOOKS<br/><i>context v4 + run + detection + index_bars</i>"]
    TINV --> TPB["strategy-trend-pullback<br/><i>reads nothing</i>"]
    TPB --> TGATE{"C2 or R1 hold, with the trend,<br/>at PDH/PDL/ORH/ORL or a call/put wall,<br/>closes 09:45-14:30?"}
    TGATE -->|"any fails"| TDOWN(["stand down,<br/>naming every reason"])
    TGATE -->|"all pass"| TOUT{{"ENTRY through order-manager<br/><i>3 lots, stop on the trend-off line, T1 = entry + 2R,<br/>REJECTED outside entry_exit</i>"}}
    DT -->|"none"| NOSW(["nothing routed: the range playbook,<br/>the sweep, runs on every tick"])

    TICKINV --> FIVE["strategy-five-ema-short (since 2026-12-20)<br/><i>the previous day's candles warm the 5 EMA up</i>"]
    FIVE --> FHOLD{"holds its short?"}
    FHOLD -->|"yes: a close above the SL, the forced exit,<br/>or a lower SL (each new swing high)"| OMX
    FHOLD -->|"no: the newest candle closed below the low of the candle before it,<br/>which stood above the 5 EMA near 15-min high/low, PDH or PDL"| FCNT{"more Nifty 50 stocks<br/>down than up now?"}
    FCNT -->|"yes"| FENT{{"ENTRY through order-manager<br/><i>1 lot, SL = that candle's high on a 5-min close, no target;<br/>a real Dhan order since 2026-12-29</i>"}}
    FCNT -->|"no, or not readable"| FREJ{{"REJECTED through order-manager<br/><i>a silent SKIPPED message;<br/>also outside entry_exit</i>"}}
    FHOLD -->|"no setup"| FDOWN(["stand down, naming the reason"])

    TICKINV --> SWEEP["strategy-range-liquidity-sweep<br/><b>asserts context_version</b>"]
    SWEEP --> OWN["today's CLOSED candles from the payload<br/>+ candle_daily for ATR + today's 15-min rows<br/><i>each candle judged by the row in force then</i>"]
    OWN --> DER["re-derive the session candle by candle"]
    DER --> FINE{"per candle: price within the levels,<br/>regime not volatile-expansion, VIX within &plusmn;5%,<br/>adr &lt; 0.78 &times; ATR14, OR &ge; 0.15%, 09:45-15:00?"}
    FINE -->|"any fails"| DOWN(["no new entry on that candle<br/><i>an open trade is still followed</i>"])
    FINE -->|all pass| SCAN["entries at the pools; then each new-rules<br/>trade's exit / watch / re-entry"]
    SCAN --> OUT{{"what the record lacks -> order-manager<br/><i>it records each step and sends its message once,<br/>REJECTED / time exit by the mode</i>"}}
    OUT --> REGW[("playbook_alerts<br/><i>the whole register, after the messages</i>")]

    style RAISE fill:#7f1d1d,color:#fff
    style NONE fill:#78350f,color:#fff
    style DOWN fill:#78350f,color:#fff
    style TDOWN fill:#78350f,color:#fff
    style WRITE fill:#14532d,color:#fff
    style WRITE2 fill:#14532d,color:#fff
    style OUT fill:#14532d,color:#fff
    style TOUT fill:#14532d,color:#fff
    style REGW fill:#14532d,color:#fff
    style NOSW fill:#78350f,color:#fff
    style KCL fill:#7f1d1d,color:#fff
    style OMX fill:#14532d,color:#fff
```

Ten things in that diagram are load-bearing:

**`snapshot_ts` is the newest bar returned, forming one included.** At a 10:00
run the bucket stamped 10:00 has just opened, so the row is stamped 10:00 and
`spot` is the live price — and it joins directly to the `candle_5min` row the
loader completes after 10:15. At 15:30 there is no 15:30 bucket, so the day's last
snapshot is stamped 15:25 with no special case. What is genuinely partial —
that bar's own high, low and volume — is not read by anything.

**One classification, two frames.** `daily-market-sentiment` and
`market-classifier` call the same `market-classifier` layer, so a daily row and
an intraday row are on one scale. They were not before: the daily path ported
`detect_market_regime` (±7 score, TREND/RANGE/TRANSITION) and the intraday path
a different legacy builder (±3, TREND/RANGE), and `regime` meant two different
things depending on which table you read it from. (Until 2026-11-19 a `max_score`
column was stored as well, because the score's 5-minute frame carried a VWAP term
the daily frame could not; it went with bias.) The intraday classification now lives on
`intraday_sentiments`, written by `market-classifier`; `intraday-market-sentiment`
only measures (`intraday_fno_data`), and the two join on `snapshot_ts`.

**Volatility is the last 30 minutes, not the day so far (2026-11-12).** The
5-minute frame's range test is `recent_range_vs_normal` — the last six closed
candles' width over the normal for their clock slots — at ≥ 2.0. It replaced
the day's range against the VIX move × √(time elapsed), which the opening range
alone tripped on 82% of 09:45 runs. Measured on 936 snapshots: 8% of runs
volatile-expansion instead of 40%, flat through the day. The daily frame keeps
the day-range test. A row without the ratio is still written (its option chain
cannot be fetched again) and the run then raises; `market-classifier` will not
classify it. The ratio is written since 2026-11-12 21:28 IST and judged by the
classifier since 2026-11-13 12:31 IST. See the
[market-classifier README](../market-classifier/README.md#volatility).

**The daily lookup is "newest row before today", not "today's row".** A daily
row is stamped with the session it *describes*, which is yesterday, because
Dhan's daily endpoint lags. A row stamped today never exists. The previous
version of the manager looked it up with today's midnight and therefore always
got `None` — every playbook gating on the daily read was gating on nothing.
`stale` now says whether this morning's 09:35 run actually landed.

**The manager reads, computes and writes nothing.** The classification is
computed by `market-classifier` and stored on `intraday_sentiments`; the data
fetch moved *down* into the playbooks. What is left is the routing decision.

**The risk manager decides before anything routes** (since 2026-11-23 17:22, P2b). Every alert
and tick goes first to `risk-manager`. It reads the `risk_control` row in force and today's
`position_master`. With the kill switch on for this session it closes every open position through
`order-manager` and invokes nothing. Otherwise it gives each playbook its mode as `run` — no new
trade on a candle closing at or after 15:00, `force_exit` from the 15:10 candle so every trade is
out at that close, and the limits (O1 since P3, 2026-11-23: max open 4, 8 trades a day; a binding
limit means exit-only, and a refused entry is still sent, headed REJECTED). The daily loss was 500
point-lots on the index until 2026-11-28; since then it is **₹20,000 on the paper option record**
(cash so far + every open option at its live price, one batched Dhan quote; a quote failure raises,
so that tick runs no playbook). The playbooks keep their own stops and targets
and apply them first. Every entry and step then goes to `order-manager`, which records it and
sends one phone message for it (its own layout since 2026-12-23 10:53 IST, the playbook's text
before that): a retried or late tick catches up what the record lacks and
never sends a message twice. Since 2026-11-28 (live since Mon 2026-11-30) an applied step that
changes quantity also buys or sells the paper 1 ITM option in the same transaction (CE one strike
below ATM for a long, PE one strike above for a short; nearest weekly, the next on its expiry day)
and adds one option line to the message. Exits are still decided on the index.

**Our table is compared with Dhan first** (since 2026-12-30 16:31 IST). On a tick of a day with a real order, before the daily loss is
judged, the units our table has open are compared with the units Dhan holds. Sold in the Dhan app: `order-manager` closes the record at that
sale's price and the daily loss counts it in the same run. Any other difference, or Dhan cannot be read: a phone alert, no new real trade,
and an open trade's SL and target go on. No order comes from it ([the rules](../risk-manager/README.md#our-table-against-dhan-reconcilepy--deployed-2026-12-30-1631-ist)).

**Since 2026-12-01 08:53 IST `run` also carries the trend confidence score — record only.** On every alert and tick
the risk manager works out, for each side, structure (the agreed clear swings on today's 5-min candles) + levels
(ORH / PDH / call wall broken; the mirror for a short), −2..+2. A playbook that enters on that same candle carries
its side's score on the ENTRY; `order-manager` stores it in `position_master.confidence` and adds one line to the
entry message. Until 2026-12-09 it changed no mode, lot, limit or exit.

**Since 2026-12-02 09:38 IST `run` (v2) also carries `max_lots` — lots by the daily-loss room.** room = the ₹20,000
limit + the day's option result; `max_lots` = room // ₹2,392 (`risk_control.loss_per_lot_rupees`, NULL = off). A
playbook's ENTRY / RE-ENTRY takes min(3, `max_lots`) lots and T1 then sells all but the last; 0 = every playbook
exit-only. The DAILY LOSS EXIT at the limit is unchanged.

**2026-12-05 15:09 to 2026-12-12 19:39 IST: one trade at a time.** While any position is OPEN - or a sweep is WATCHING
for its one re-entry - the risk manager puts only the holding playbook in `run`, on ticks only (an alert then invokes no
playbook), with `holding: true`. No new trade opens anywhere until the book is flat; the sweep never opens or rejects
an idea on a later tick than its own entry candle.

**Since 2026-12-12 19:39 IST: one open trade per playbook** (it replaced the rule above). A playbook holding a
position - or a sweep WATCHING for its one re-entry - manages that trade and opens no other (`holding: true` in its own
block; the trend is not invoked on an alert while it holds). The other playbook still runs - the sweep on every tick,
the trend on its alerts - with `holding: false`, and may open its own trade, so a trend trade and a sweep trade can be
open together; the limits (₹20,000, lots by room, 15:00, the 15:15 time exit, the kill switch) cover both. The sweep
still never opens or rejects an idea late.

**Since 2026-12-05 15:35 IST, the trend's early protect.** Before +1R, once a trend trade has moved 1.5 x the day's average
5-min candle its way, its stop moves to entry, then to any newer clear swing nearer to price (stop moves through
order-manager; the first sends a `TREND STOP TO ENTRY` message, swing moves none). From +1R the trail as before.

**Since 2026-12-09 17:51 IST, VWAP and the trend's lots by the score.** pattern-recorder hands every index candle with
`vwap` (the index's session VWAP), `fut_close` and `fut_vwap` (the near-month future's). The score adds VWAP (+1 when the
close is beyond VWAP on both the index and the future on the side, −1 against on both): structure + levels + VWAP,
−3..+3, and each side carries lots (+3 → 3, 0..+2 → 2, below 0 → 1). The trend stands down unless its trigger candle
closes beyond VWAP on both, and opens the score's lots, cut by `max_lots`; the sweep keeps 3. Modes, limits and exits
unchanged.

**Since 2026-12-26 17:34 IST, +1 when price is moving away from VWAP.** The close more than one average 5-min candle beyond
the index's session VWAP on the side, and further that way than three candles earlier: +1, never a minus. The score runs
−3..+4; the lots rule is unchanged.

**Since 2026-12-26 18:10 IST, trend and sweep are off on expiry days.** On the day the nearest option contract expires (the
15-min snapshot's `near_expiry_ts` is today, so Monday and monthly expiries count) the risk manager leaves both out of
`run`: they are not invoked, take no trade and send no message, and the sweep writes no `playbook_alerts` rows. The 5 EMA
short runs as usual. One of the two that already holds a trade would still follow it, exit only. A missing expiry date raises,
and no playbook runs on that tick.

**Since 2026-12-31 16:49 IST, the 5 EMA short takes no new trade after 12:00** (Amar's "9 to 12"). On a candle closing after 12:00 it gets
no `run`, so it is not invoked, unless it holds a trade: then it follows it to its exit, exit only.

**Since 2026-12-31 16:49 IST, a real 5 EMA trade's SL moves too.** It is a change in the record and a silent message only: no order waits at
Dhan, and the trade is sold when a 5-min candle closes above the SL.

**Since 2026-12-29 22:27 IST, a new 5 EMA trade is a real Dhan order, not a paper one** (`LIVE_PLAYBOOK` on `order-manager`,
switched on by Amar). The rules and limits are the same. `order-manager` stores the order, then sends it through
`dhan-order-sender` and the order server:
- **The buy:** a limit order at the best seller's price (the ask). Not filled in 10 seconds: cancelled, no trade, and the message says so.
  One try only: a buy that cannot be sent is given up, not tried again later at another price.
- **The sale:** a limit order at the best buyer's price (the bid), read again every 3 seconds and followed down until it is sold,
  never more than Dhan says is held.
- **The record** holds Dhan's average price. The trend, the sweep and the gamma blast stay on paper.

The first real trade was Wed 2026-12-30: bought 09:52 at ₹133.15, sold 09:57 at ₹138.50 (the SL). Details:
[order-manager](../order-manager/README.md#real-dhan-orders-for-the-5-ema),
[the path](architecture.md#how-a-real-order-reaches-dhan).

**The manager runs only on a v2.1 alert** (since 2026-11-09 16:04). On each
5-minute poller tick, `pattern-recorder` re-derives the session's pattern events.
An event that is new on this tick, sits at a key level (PDH, PDL, or the opening
range high or low — on a trend day also the call or put wall, since C1 2026-11-23),
and points the way the classifier's `day_trend` allows, goes
on to the manager, once (through `risk-manager` since 2026-11-23); a quiet tick never reaches routing
at all. Until 2026-11-23 each such event also went to Telegram. That send is removed (live
2026-11-23 23:33), so the phone gets the playbooks' trade messages, not the raw alerts.
The manager is handed the latest 15-min snapshot, so it routes on that
snapshot's `day_trend`. Before 2026-11-09 the gate was `pattern-detector`'s
confirmed turn (that function was deleted on 2026-12-30); see
[pattern-recorder](../pattern-recorder/README.md).

**Trend days route on `day_trend`, not on the registry** (since 2026-11-09 22:37).
The alert arrives as `detection`, carrying the `day_trend` that `pattern-recorder`
judged it against. Up or down goes to `TREND_PLAYBOOKS` — `strategy-trend-pullback`;
`none` (or no `detection`) routes nothing — the range playbook, the sweep, runs
on every tick. The `regime|bias` registry that used to route those alerts dispatched
nothing (its one filled cell was the sweep) and was removed with bias on 2026-11-19;
the payload contract went to v3. The playbook reads
nothing — the payload carries today's closed index candles and the daily read — and
it has sent its candidates to Telegram since 2026-11-11 16:56 (`TELEGRAM_ENABLED=on`;
unset = shadow, logged `WOULD SEND`). See
[strategy-trend-pullback](../strategy-trend-pullback/README.md).


**The sweep takes today's closed candles from the tick, never a live price.** The
only thing the manager ever called Dhan for was a live price, and this playbook never
read it — a sweep is confirmed by a *closed* bar reclaiming a level. Since 2026-11-14
the every-tick payload carries the session's closed index candles (pattern-recorder
fetched them for that tick), and the 15-min rows are read bounded on `created_at`, so
a re-run sees exactly what an earlier run could have seen and reaches the same answer
rather than merely repeating. The same re-derivation is what lets it rewrite its
whole alert register on every run instead of keeping state.

## How a failure reaches you

Every row in the table below ends in a raised exception, which is the point:
raising is what makes Lambda record an error and write a traceback to the log.
A function returning a `{"statusCode": 500}` shape would count as a **success**
— no error metric, no log line worth matching, nothing to alert on. The "fail
loudly" rule is what makes the alerting below possible at all.

```mermaid
flowchart LR
    F1["auth-dhan-broker"] --> LG1[/"log group"/]
    F2["daily-market-sentiment"] --> LG2[/"log group"/]
    F3["instrument-master-loader"] --> LG3[/"log group"/]
    F4["intraday-data-loader"] --> LG4[/"log group"/]
    F5["intraday-market-sentiment"] --> LG5[/"log group"/]
    F6["market-classifier"] --> LG6[/"log group"/]
    F8["strategy-manager"] --> LG8[/"log group"/]
    F9["strategy-range-liquidity-sweep"] --> LG9[/"log group"/]
    F10["pattern-recorder"] --> LG10[/"log group"/]
    F11["strategy-trend-pullback"] --> LG11[/"log group"/]
    F12["order-manager"] --> LG12[/"log group"/]
    F13["risk-manager"] --> LG13[/"log group"/]
    F14["strategy-five-ema-short"] --> LG14[/"log group"/]
    F15["intraday-fno-poller"] --> LG15[/"log group"/]
    F16["strategy-gamma-blast"] --> LG16[/"log group"/]
    F17["dhan-order-sender"] --> LG17[/"log group"/]

    LG1 & LG2 & LG3 & LG4 & LG5 & LG6 & LG8 & LG9 & LG10 & LG11 & LG12 & LG13 & LG14 & LG15 & LG16 & LG17 -->|"subscription filter<br/>?ERROR ?Traceback<br/>?Task timed out<br/>?Unable to import"| EN["error-notifier"]
    EN --> TG(["Telegram"])
    EN -.->|"never subscribe<br/>its own log group"| EN

    style TG fill:#14532d,color:#fff
```

A log subscription rather than a `try/except` inside each function, because a
**timeout** kills the process before any `except` runs and an **import error**
fires before the handler module loads — the two failures least likely to be
noticed, and the two a catch block can never see. Both still reach the log.

`error-notifier`'s own log group is deliberately not subscribed: it would log,
trigger itself, and loop. The handler refuses payloads from its own log group so
the mistake is inert rather than expensive.

**Subscribing every log group is not optional for the chained plane.** Every
downstream function — `market-classifier`, `pattern-recorder`, the managers and
the playbooks — is invoked asynchronously, so nothing upstream fails when they
do: `intraday-market-sentiment` returning success says only that its row was
written and the invoke was accepted. Their own log groups are the only place
their failures appear. An unsubscribed `market-classifier` would stop the whole
chain below it and no alarm would fire anywhere. (All 16 groups in the diagram are
subscribed, checked 2026-12-30. `strategy-trend-pullback`'s has been since it
was created, 2026-11-09 22:33; `order-manager`'s since 2026-11-22 and `risk-manager`'s
since 2026-11-23, each from its creation; `strategy-five-ema-short`'s since 2026-12-20, right after its first test;
`strategy-gamma-blast`'s and `dhan-order-sender`'s since 2026-12-29.) A failed `order-manager` call raises in
its caller too: the calls are synchronous, so the playbook's run fails, Lambda
retries it, and the retry catches up the record without a second message. Since 2026-11-28 a
Dhan failure in the option paper (an HTTP error, a missing strike or price, an expired token) raises
the same way: the whole step rolls back, index step included, and the retry runs it again.

This compounds with the execution-role trap. A borrowed role allows
`logs:PutLogEvents` on one log group ARN only, so a function using it produces
**no logs at all** — and for `strategy-range-liquidity-sweep`, whose log is the
only record of most of what it decides (every refusal and stand-down), that means
it goes dark while appearing to succeed.

**Two gaps remain.** Nothing watches the notifier itself, and nothing detects
*silence* — a schedule that stops firing raises no error because nothing runs.
The chained plane widens that second gap: a manager that is never invoked, or
a playbook never dispatched, is silent in
exactly the same way as a quiet market.

## Failure handling

| Failure | Detected by | Result |
|---|---|---|
| Dhan renames a CSV column | column presence check | raise — no silent 0-row load |
| CSV unreachable / slow | 120 s download timeout | raise |
| Duplicate PK inside a batch | dedupe before batching | prevented |
| Any batch rejected | `ROLLBACK`, then raise | nothing committed |
| Neon compute suspended | — | first `connect()` absorbs the wake-up |
| TOTP generation fails | non-200 from `/app/generateAccessToken` | raise — no token exists |
| Dhan refuses with a 200 envelope | no `accessToken` in body | raise, quoting the body |
| `intraday-data-loader` has stalled | the sentiment function fetches its own bars and never reads the loader's tables | cannot happen there; in the playbook a stale bar costs one scan the next run corrects |
| Fewer than 200 closed 5-min bars | `MIN_BARS_TO_CLASSIFY`, before the layer is called | raise — not a score capped at ±2 |
| An SMA absent on the newest bar | explicit `None` check in the layer | raise — never defaulted to `0.0` |
| A trend-day alert with `TREND_PLAYBOOKS` unset | the manager's routing | logged as a deliberate stand-down — routed nowhere |
| The trend playbook cannot place its levels or entry | trigger candle not in `index_bars`, opening range incomplete, daily read missing or stale | raise — `error-notifier` reports it; no candidate is guessed |
| The dispatched context exceeds 256 KB | checked before `invoke` | raise, naming the two rows (a real one measures ~840 bytes) |
| A strategy invoke is refused | `StatusCode` / `FunctionError` | every invoke attempted, then one raise naming all failures |
| The manager's payload shape changes | `context_version` assertion in each strategy (now v3, since 2026-11-19) | raise — never a gate passing on a vanished input |
| A strategy fails after dispatch | its own log group → `error-notifier` | reported from there; the manager cannot see it and does not claim to |
| The daily read is missing or stale | `stale` flag from `created_at`, set where the row is read | logged by both the reader and the router; the sweep playbook stands down on its own gate, the trend playbook raises (no PDH/PDL to place) |
| No order server starts (1b, then 1c, for 5 minutes) | `auth-dhan-broker` waits until EC2 says one is running | raise, after the token and the schedules are in place — the phone gets it before the session |
| A real buy is not filled in 10 s | Dhan's order status | cancelled and confirmed, no trade, message `NOT BOUGHT` with the reason |
| Dhan's answer to a real order is lost | no usable answer | Dhan's order book is asked for the order's own id; the order is never sent a second time |
| A real sale is not done | Dhan's order status and positions | phone alert `REAL POSITION NOT SOLD`; retried twice within 3 minutes, then on every 5-min tick |
| Token JWT has no `exp` claim | claim check before write | raise — nothing stored |
| Dhan token expired | `expires_at` check before any call | raise — never call with a dead token |
| `security_id` matches 0 or 2+ rows | exactly-one check in `resolve_instrument` | raise — no silent wrong instrument |
| Opening candle missing | first 15-min candle stamped ≠ 09:15 | raise — opening range would be wrong |
| Fewer than 200 daily candles | `sma200 is None` before classifying | raise, and `NOT NULL` in the schema |
| Chart arrays disagree in length | per-field length check in `to_candles` | raise |
| Dhan rate limit `DH-904` | retry with exponential backoff, then raise | — |
| Stray post-close candles | 09:15–15:30 session filter | dropped |
| Dhan changes interval alignment | every bar checked against the 09:15 origin | raise — the schedule no longer matches the data |
| Expiry list empty, or every date past | check before deriving the month | raise — cannot resolve the future |
| Futures contract absent from the master | exactly-one check in `resolve_by_symbol` | raise, naming the stale instrument master |
| No Dhan client id available | checked before the expiry call | raise |
| Candle table name not one of the three | whitelist check before any query | raise |
| Newest bar left partial at the close | the 15:35 closing sweep | prevented |
| Resume window exceeds Dhan's 90-day cap | clamped before the call | prevented |
