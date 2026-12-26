# strategy-manager

← [Back to root README](../README.md) · [Architecture](../docs/architecture.md) · [Flow charts](../docs/flow.md) · [Components](../docs/components.md)

Decides which playbooks are valid for the market as it stands, and invokes
them. It evaluates no playbook itself and emits no signal.

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip package, 3 modules |
| Layers | `neon-db-driver` + `neon-access` — only `neon-access` is used, for the IST/epoch helpers; it opens no connection |
| Schedule | **none** — invoked by `risk-manager` (since P2b, 2026-11-23), on each of pattern-recorder's alerts and ticks |
| Reads | **nothing** |
| Writes | **nothing** |
| Secrets | none |

## It is a pure router

No database connection, no API call, no indicator, no row written. Everything
it decides on arrives in the payload. That is a deliberate narrowing — the
previous version classified the 15-minute frame itself, read three candle
tables and called Dhan for a live price. Two things moved out:

**The classification moved *up*.** The rules live in the
[`market-classifier` layer](../layers/market-classifier/README.md); the
`market-classifier` **function** runs them and **stores** the result on
`algo.intraday_sentiments`. Before, the rules lived in two places — a daily port
here-ish and an intraday port there — and the regime a strategy acted on was
never persisted at all; it existed only in a log line.

**The data fetch moved *down*.** Each playbook reads the bars it needs. This
function was fetching a fixed window on their behalf and guessing at the size.

Its one Dhan call went with them. The only thing it used Dhan for was a live
price, and the only playbook built never read it — a sweep is confirmed by a
**closed** bar reclaiming a level, so an unconfirmed live tick is exactly what
that setup must not act on.

## The chain

```
EventBridge (every 15 min)
  → intraday-data-loader        commits candles
  → intraday-market-sentiment   measures → intraday_fno_data, reads the daily row
  → market-classifier           judges → intraday_sentiments (regime|structure|buildup|day_trend)
  → pattern-detector            confirmed turn? — on a turn only, invokes ↓
  → strategy-manager            routes on day_trend
  → the playbooks               fetch their own bars, gate again, report
```

**Why invoked and not scheduled.** Its input *is* the snapshot, and it is
invoked by `pattern-detector` only when a turn is confirmed — so the manager
runs on a turn, not on every snapshot. A cron here would have to guess timing,
read the rows back out of Postgres, and decide what to do when they are not
there yet — problems that disappear when the completion of the write (and the
detector's turn) is itself the trigger.

**Every invoke is `Event`.** This function returning is not a claim that any
playbook succeeded. Each has its own log group and `error-notifier` reports
from all of them.

## Behind the risk manager — context v4 (P2b, 2026-11-23)

**Deployed 2026-11-23 15:36:11 IST**, CodeSha256 `jqV8KvNogrCWTxEXCCDXk7buZzBvJJk75P5IwClRAy0=` (rollback: version 1 = `r5D73Twk…`, v3). Called by `risk-manager` since 17:22:31 IST; first live session Wed 2026-11-25.

```
pattern-recorder --(Event: each alert once, then the tick)--> risk-manager
risk-manager     --(Event: the same payload + `run`)-------> strategy-manager
strategy-manager --(Event: context v4, one dispatch per playbook)--> the playbooks
```

[`risk-manager`](../risk-manager/README.md) reads the kill switch, the limits and today's positions, and adds
**`run`** — its decision for each playbook it allows to run:

```json
"run": {"version": 1, "kill_switch": false, "assessment": {...},
        "playbooks": {"strategy-range-liquidity-sweep": {"mode": "entry_exit", "force": null, "why": "", "positions": [...]},
                      "strategy-trend-pullback":        {"mode": "exit_only",  "force": null, "why": "exit mode", "positions": [...]}}}
```

- **No `run`, no playbook.** A payload without `run` v1 raises (**v2 from the lots-by-room deploy, 2026-12-02**: each playbook's block adds
  `max_lots`, passed through unchanged; `RUN_VERSION` = 2 here and in risk-manager, deployed together 2026-12-02 09:38:54 IST - code `8EFZ9y+5…`, rollback version 2 = `jqV8KvNo…`) — nothing may run without the risk manager's
  decision. With the kill switch on, risk-manager does not invoke this function at all.
- **A playbook the risk manager left out is not invoked**, whatever the routing says.
- **On a tick, an alert playbook is invoked when `run` lists it** — the trend playbook, while it holds an open
  position (its exit mode). Routing is otherwise as before.
- **Each playbook gets its own entry** as `run` in the context (v4) — one dispatch per playbook, every invoke
  attempted before any failure raises.

## Every-tick playbooks (2026-11-14)

pattern-recorder hands over every 5-min tick as well as its alerts. A tick payload carries `source`
`pattern-recorder-tick`, a `tick` object and today's closed index candles.

- **Ticks go to `TICK_PLAYBOOKS` whatever the regime.** Today that is `strategy-range-liquidity-sweep`
  and, since 2026-12-20 13:21 IST, `strategy-five-ema-short` (a setting only; the code did not change; rollback = the
  setting without it, or version 3). A
  playbook that follows a trade after entry must keep running after the day's regime or trend changes, so it
  applies its own entry cell.
- **Alert routing leaves the `TICK_PLAYBOOKS` out.** A tick with an alert does not run them twice.
- **On an expiry day only the 5 EMA short is invoked** (since 2026-12-26 18:10 IST): the
  [risk manager](../risk-manager/README.md) leaves the trend and the sweep out of `run`. No code change here.
- **Unset `TICK_PLAYBOOKS` restores the old routing** at once.

## Trend days route on `day_trend`, not on the registry (2026-11-09)

Since 2026-11-09 the caller is `pattern-recorder` (v2), once per alert, and its
payload carries the alert as `detection` (with the classifier's `day_trend`) and
today's closed index candles as `index_bars`.

| `detection.day_trend` | Routed to |
|---|---|
| `up` / `down` | **`TREND_PLAYBOOKS`** (`strategy-trend-pullback`) |
| `none`, or no `detection` | **nothing** — the range playbook (the sweep) runs on every tick. Until 2026-11-19 the `regime\|bias` registry below routed these; it dispatched nothing and was removed with bias |

Why not a registry cell: a trend day's hold is a breakout trade, and the only
filled cell (`sideways|range-bound`) is a range playbook that would fade it. And
`regime|bias` lags the trend read — on 2026-11-06 bias read range-bound 10:45–11:30,
exactly during the PDH hold Amar traded. `TREND_PLAYBOOKS` unset = trend-day
alerts route to nothing, logged as a deliberate stand-down.

Deployed 2026-11-09 22:36 IST (CodeSha256 `bwCjwZCp…`, previous `yfd92VM/…`); `TREND_PLAYBOOKS=strategy-trend-pullback` set 22:37.

`detection`, `index_bars` and `source` are passed through to the playbooks. The
change is **additive**: `context_version` stays 2 and the sweep playbook reads the
new context unchanged (verified offline 2026-11-09).

## Routing was on a combination — REMOVED 2026-11-19

**The registry below no longer exists.** Amar removed bias system-wide on 2026-11-19, and
the `regime|bias` registry went with it: its only filled cell (`sideways|range-bound` → the
sweep) was always left out because the sweep runs on every tick, so it dispatched nothing.
No-trend alerts now route nowhere; the payload contract went to v3. The section is kept as
the record of why it was built.

`regime` alone is not enough. "sideways" says the swing read found no
progression; it does not say whether the market is leaning up, leaning down, or
genuinely balanced — and a playbook that is right on a balanced day can be
wrong on a sideways day with a bearish lean. The key is `"<regime>|<bias>"`.

| | `bullish` | `bearish` | `range-bound` |
|---|---|---|---|
| **`trending`** | — | — | — |
| **`sideways`** | — | — | `strategy-range-liquidity-sweep` |
| **`volatile-expansion`** | — | — | — |

**Eight of the nine cells are deliberately empty, and the ninth is a
placeholder.** Which combinations should run which playbook is a decision to
take against observed sessions, and there are none yet — see the layer README,
"Revisit once sessions have accumulated".

**A present key mapping to `[]` and a missing key are different things.** The
first is "no playbook is valid on this kind of day". The second means the
classifier and this registry have drifted apart — a new regime or bias value
appeared and nobody told the router — and it **raises**, because routing
nothing would otherwise look exactly like a correct stand-down.

**Both gates are load-bearing.** This registry answers "is this playbook valid
for this kind of day at all". The playbook's own gate answers what only it can
know — VIX behaviour, how much of the day's range is spent, opening-range
width, time of day. A strategy that trusted an upstream gate it cannot see
would fire on a bad day the moment that gate moved.

## The payload contract — v4 (P2b, 2026-11-23; v3 from 2026-11-19)

**v4 (2026-11-23):** adds `run` — this playbook's entry of the risk manager's decision (`mode`, `force`, `why`,
`positions`). Both playbooks assert v4 and refuse a context without a valid `run`.

**v3 (2026-11-19):** `bias`, `score`, `max_score` and `confidence` are gone from the snapshot
and the daily read. Both playbooks assert v3. Everything below is otherwise unchanged.

`CONTEXT_VERSION` is an interface. Every playbook asserts the version it was
written against and raises on anything else, so a change is loud on both sides.

```json
{
  "context_version": 4,
  "dispatched_at": 1789104600,
  "instrument": { "security_id": "13", "instrument_type": "INDEX", ... },
  "snapshot":   { "snapshot_ts": ..., "regime": ..., "structure": ..., "sma9": ... },
  "daily":      { "trade_date": ..., "regime": ..., "stale": false, ... },
  "run":        { "mode": "entry_exit", "force": null, "why": "", "positions": [ ... ] }
}
```

**What changed from v1:**

- `classification` is gone as a separate block — it is **on** the snapshot now
  (`structure`, `regime`, `volatility`, `sma9/50/100/200`, `rsi`, `swing_*`;
  `bias`, `score`, `max_score`, `confidence` until v3).
- `candles`, `live` and `daily_atr14` are gone. Playbooks fetch their own.
- `sma20` no longer exists anywhere; the frame carries `sma9`.
- `daily` may be `None`, and carries `stale` when this morning's 09:35 run did
  not land.

**Measured size: 842 bytes** for a real snapshot plus a real daily row —
against v1's ~8 KB, which was dominated by 200 bars of OHLCV. The 256 KB
asynchronous cap is still checked before every invoke, because exceeding it
raises a boto3 error that names bytes and not the reason.

## `daily` can be absent, and that is not this function's problem

`daily-market-sentiment` runs at 09:35 and can fail. A playbook that needs the
previous day's levels should say so on its own gate rather than have the router
refuse to route. What this function does is make the state visible: a missing
daily row and a **stale** one are both logged here as well as by the reader.

**The stale check exists because of a real bug.** This function used to look
the daily row up itself with `trade_date = ist_midnight_epoch(today)`. A daily
row is stamped with the session it *describes* — yesterday, because Dhan's
daily endpoint lags — so a row stamped today never exists and that lookup
**always returned `None`**. Every playbook gating on the daily read was gating
on nothing. The lookup now lives in `intraday-market-sentiment`, keyed as
"newest row stamped before today", with `created_at` deciding staleness.

## IAM

Its execution role needs `lambda:InvokeFunction` on **each playbook's ARN**,
not a wildcard — and its own log group, not a borrowed one. Both
console-generated roles in this account are scoped to a single ARN and fail
**silently** when borrowed: a borrowed execution role produces no logs at all,
and a borrowed scheduler role creates a schedule that shows `ENABLED` and never
fires. See CLAUDE.md.

## Configuration

| Variable | Default | Why |
|---|---|---|
| `TICK_PLAYBOOKS` | *(unset)* | comma-separated; the playbooks every tick goes to, whatever the regime, and which alert routing then leaves out. Unset = no tick routing. Each name needs its ARN in `invoke-playbooks`. Live: `strategy-range-liquidity-sweep,strategy-five-ema-short` |
| `TREND_PLAYBOOKS` | *(unset)* | comma-separated; where a trend-day (`day_trend` up/down) alert goes. Unset = nowhere. Each name needs its ARN in `invoke-playbooks` |
| `INVOCATION_TYPE` | `Event` | a slow playbook must not sit inside this timeout |
| `MAX_PAYLOAD_BYTES` | 262144 | Lambda's asynchronous cap |
