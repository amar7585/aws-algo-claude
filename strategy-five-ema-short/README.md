# strategy-five-ema-short

← [Back to root README](../README.md) · [Architecture](../docs/architecture.md) · [Components](../docs/components.md)

The 5 EMA short: price stretches above the 5 EMA at one of four levels, then gives way.

| | |
|---|---|
| Status | **LIVE since 2026-12-20 13:22 IST**, on paper first (Amar: "yes, deploy the 5 EMA playbook for paper trading"; first session Mon 2026-12-21). **Real Dhan orders since 2026-12-29 22:27 IST** ("no shadow mode make 5 ema live"): a switch in [order-manager](../order-manager/README.md#real-dhan-orders-for-the-5-ema), nothing changed here. First possible real order Wed 2026-12-30 |
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, x86_64, zip, 6 modules; layers `neon-db-driver:1` + `neon-access:1`; 60 s, 256 MB |
| Trigger | asynchronous invoke from `strategy-manager` on every 5-min tick, as a tick playbook |
| Reads | the context; the last 75 candles of `algo.candle_5min` before today, to warm the EMA up (only when it holds nothing) |
| Writes | nothing itself; `order-manager` records every step and sends the message |
| Environment | `ORDER_MANAGER_FUNCTION=order-manager`, `TELEGRAM_ENABLED=on` (unset = the trade is recorded, the message only logged) |
| Role | its own, `strategy-five-ema-short-role` ([iam/](iam/)): its own log group, the Neon connection, `order-manager` only |

## The rules (Amar, 2026-12-17 to 12-20)

1. **Setup:** a closed 5-min candle whose low is above the 5 EMA, near the 15-min high, 15-min low, PDH or PDL (the level
   lies within the candle's range ± 0.08%).
2. **Entry:** short at the close of the first later candle that trades below that low. A newer setup replaces the old one.
   A setup that has broken is used up.
3. **SL:** the setup candle's high. No trade if the entry close is already at or above it.
4. **Target:** 1:2 ("make target 1:2 for now").
5. **Size:** 1 lot ("lot 1 only").
6. **Again:** every valid short is taken, also at a level that stopped one out earlier, up to 3 trades a day (the risk
   manager's limit, 2026-12-20).

It is its own playbook with its own one position. It holds no start time, trade count or loss limit itself: the risk manager
owns when it runs, the 15:00 and 15:15 rules, the daily limits (its own 3 trades a day among them) and the kill switch.
Since 2026-12-26 it is the only playbook that runs on an expiry day (Amar: "keep 5ema for now").

`signal_key` in `algo.position_master` holds the setup candle and the level(s), for example `1796270400|5EMA|pdh+orh|down`, so
results can be read per level.

## Why it reads the database

The 5 EMA runs on from the previous day, as on a chart. On 127 sessions, starting it fresh each morning changed the trades on
20 days, and starting it from yesterday's close changed them on 6 (2026-12-20).

## Checked 2026-12-20 (offline, `pattern-recorder/replay/out/five-ema-chain-2026-12-20/`)

- `check_rules.py`: the real handler, tick by tick, equals the measured rules on 127 of 127 sessions (263 shorts).
- `check_edges.py`: retries, missed ticks, the daily-loss exit, refusals and a missing or stale daily read.
- `run.py` and `report.py`: the whole system with and without it on 32 sessions; results in `report.md`.

## Deployed 2026-12-20 (a Sunday, local `aws` CLI, ap-south-1)

1. Rollback versions published: strategy-manager 3, risk-manager 7, daily-market-sentiment 3.
2. Role with the three inline policies in [iam/](iam/), read back equal; log group with 30-day retention.
3. Function created 13:20:09 IST, CodeSha256 `IS+TC7MHwY6VhuhRMQBaqATJ4T+lRdXuT39Vdji/Mck=` = the repo zip.
4. Tested before it was connected: an empty call is refused; 8 stored candles with no trade answered exactly as the same code
   does here (`smoke_live.py`, `smoke_detail.py`). No candle with a trade was sent, so nothing was recorded.
5. `error-notifier` subscribed to its log group.
6. Connected 13:21: `strategy-manager-role` may invoke it, and `TICK_PLAYBOOKS` on strategy-manager and risk-manager is
   `strategy-range-liquidity-sweep,strategy-five-ema-short`. One stored candle went through the live strategy-manager to it
   (`smoke_manager.py`); order-manager, the sweep and the trend were not called.

**Seen live since Mon 2026-12-21:** that day's one short hit its target and its validation passed; 7 paper trades by 2026-12-29.
**Not yet seen:** a real Dhan order.

**Measured:** 4.5 s on the first call while Neon wakes up, about 1 s after that; 101 MB of 256.

**To switch it off:** take it out of `TICK_PLAYBOOKS` on both managers while it holds no trade. An open 5 EMA position is
followed only while the risk manager lists the playbook.

## Modules

`config.py` settings · `five_ema.py` the rules (pure) · `record.py` the signals and messages (pure) · `db.py` the one read ·
`ordermgr.py` the call to order-manager · `handler.py`
