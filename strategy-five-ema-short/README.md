# strategy-five-ema-short

← [Back to root README](../README.md) · [Architecture](../docs/architecture.md) · [Components](../docs/components.md)

The 5 EMA short, Amar's own rule: a candle stands above the 5 EMA at one of four levels, and the next candle closes below its low.

| | |
|---|---|
| Status | **Amar's own rule + the advance / decline count, 9 to 12: LIVE since 2026-12-31 16:50 IST** (CodeSha256 `lIUkAcSZ…`, rollback version 1 = `IS+TC7MH…`, the rule before it). First session Fri 2027-01-01. On paper from 2026-12-20, **real Dhan orders since 2026-12-29 22:27 IST**: a switch in [order-manager](../order-manager/README.md#real-dhan-orders-for-the-5-ema) that only Amar turns |
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, x86_64, zip, 8 modules; layers `neon-db-driver:1` + `neon-access:1`; 60 s, 256 MB |
| Trigger | asynchronous invoke from `strategy-manager` on every 5-min tick, as a tick playbook |
| Reads | the context; when it holds nothing, the last 75 candles of `algo.candle_5min` before today, to warm the EMA up; at an entry also `algo.index_constituents` (the 50 stocks) and one live Dhan quote of them |
| Writes | nothing itself; `order-manager` records every step and sends the message |
| Environment | `ORDER_MANAGER_FUNCTION=order-manager`, `TELEGRAM_ENABLED=on` (unset = the trade is recorded, the message only logged) |
| Role | its own, `strategy-five-ema-short-role` ([iam/](iam/)): its own log group, the Neon connection, the Dhan token (since 2026-12-31 16:50 IST), `order-manager` only |

## The rules (Amar, 2026-12-30 and 12-31)

1. **Alert candle:** a closed 5-min candle whose low is above the 5 EMA, near the 15-min high, 15-min low, PDH or PDL (the level
   lies within the candle's range ± 0.08%). The 15-min high and low count from the 09:30 candle on.
2. **Entry:** the **next** candle closes below the alert candle's low: short at that close. If it does not, that alert is over.
3. **Advance / decline:** at that moment more Nifty 50 stocks must be down than up on the day. If not, no trade, and the alert is
   used up. If the stocks cannot be read, no trade.
4. **SL:** the alert candle's high, or one of the four levels lying just above it (within 0.08%). It counts on a 5-min **close**
   above it, not on a touch: out at that close.
5. **No target:** the SL moves down to each new swing high after the entry, never up. A swing high is a candle whose high is above
   the highs of the candles on both sides; the new SL counts from the next candle.
6. **Hours:** entries on candles closing up to 12:00. The first possible one is the 09:40 candle, because the 5-minute chain hands its
   first candle over then; entries on the 09:20 to 09:35 candles are not built (Amar 2026-12-31: "Build from 9:40").
7. **Size:** 1 lot, one trade at a time, up to 3 a day.

It holds no start time, trade count or loss limit itself: the risk manager owns when it runs, the 12:00, 15:00 and 15:15 rules, the
daily limits (its own 3 trades a day among them) and the kill switch. On an expiry day it runs as on any other day.

**On the phone:** the entry (with sound), each SL move (silent), the exit (with sound). An entry the count turns down is a silent
SKIPPED message with the numbers, about one every other day.

`signal_key` in `algo.position_master` holds the alert candle, the level(s) and the count, for example
`1796270400|5EMA|pdh+orh|down|up19-down31`, so results can be read per level and per count.

## The stocks' count ([breadth.py](breadth.py))

- One Dhan quote of the 50 stocks at the entry: up = above yesterday's close, down = below it, as `intraday-market-sentiment` counts.
  It is read only when an entry is there and the risk manager allows it. About 0.1 to 0.3 s.
- A stock without a price counts against the trade.
- Up to 4 tries, then no trade: an ERROR in the log (so `error-notifier` tells the phone) and a SKIPPED message. It is not tried a
  minute later, because a buy that late is refused anyway.

## What was measured before it went live (2026-12-31, Nifty points, before charges)

Entries 09:40 to 12:00, the rule above, one trade = 1 unit of the index:

| | Trades | Points | Won | Worst drawdown |
|---|---|---|---|---|
| 2025 | 62 | +352 | 38.7% | -234 |
| 2026 | 57 | +157 | 40.4% | -424 |
| Both | 119 | +509 | 39.5% (34.3% needed) | -424 |
| The rule before it, both years | 856 | +1,079 | 35.5% | -750 |

- On the 1 ITM put after charges, 16 June to December 2026: 36 trades, ₹+8,886, worst drawdown ₹-13,763.
- **The weak side:** without its best 3 trades the two years are -329 points, and there were 6 losses in a row. Few trades: about one a week.
- Amar chose it for the lower drawdown and set aside February to May 2026 as an unusually volatile time.

## Why it reads the database

The 5 EMA runs on from the previous day, as on a chart. On 127 sessions, starting it fresh each morning changed the trades on
20 days, and starting it from yesterday's close changed them on 6 (2026-12-20).

## Checked 2026-12-31 (offline, `pattern-recorder/replay/out/five-ema-live-2026-12-31/`)

- `check_rules.py`: the real risk rules, this handler and order-manager's state machine, tick by tick over 2025 and 2026, every tick
  run twice: **119 of 119 tested trades identical** (entry, exit, points, reason, SL distance). With 8% of the ticks lost, none goes wrong.
- `check_edges.py`: 68 checks (retries, a missing candle, a corrected candle, the count unreadable, the 12:00 limit, the forced exits);
  `faults.py`: 25 of 25 planted faults caught.
- `test_live_1231.py`: a real trade's SL moves and trailing exit against a pretend Dhan, killed at every point: never two buys, never more
  sold than bought; 63 of 63 planted faults caught.
- `run.py`: the whole system on 36 sessions, the code before against this one. The trend and the sweep trade the same on 35. On 12-17 the
  trend takes one trade more (-₹1,476) that the 8-trades-a-day limit refused before, because this playbook now takes fewer.
- `check_paper_same.py`: the paper steps of the trend, the sweep and the expiry-day playbook are identical.

**Not yet seen live:** a trade of this rule, a real trade's SL move, a real trailing exit.

## Deployed Thu 2026-12-31 (local `aws` CLI, ap-south-1)

1. The role may read `/algo/dhan/token` (`algo-ssm-read`), read back equal to the file.
2. Rollback versions: order-manager 14, risk-manager 13, this function 1. To go back: **all three together**, this one first.
3. order-manager 2026-12-31 16:49 IST, risk-manager 2026-12-31 16:49 IST, this function 2026-12-31 16:50 IST; each package read back equal to the repo's zip.
4. Tested after it: a dry-run entry at order-manager (rolled back, nothing sent), one question to risk-manager, two of today's candles without an entry at this function, and
   the 50 stocks read twice on Lambda with this function's own role (a throwaway copy, deleted). No error, no new row, no message. `LIVE_PLAYBOOK` was not touched.

**To switch it off:** take it out of `TICK_PLAYBOOKS` on both managers while it holds no trade. An open 5 EMA position is
followed only while the risk manager lists the playbook. Real orders off, trades on paper: the switch in
[order-manager](../order-manager/README.md#real-dhan-orders-for-the-5-ema).

## Before 2026-12-31

Live from 2026-12-20 13:22 IST: a short at the close of the first **later** candle that only **traded** below the setup candle's low, SL at
that candle's high on a touch, target 1:2, all day, no stocks' count. Amar, 2026-12-30, on its trade of that day: "this is not 5ema setup".
Code `IS+TC7MHwY6VhuhRMQBaqATJ4T+lRdXuT39Vdji/Mck=` = rollback version 1. The function, its role, its log group and its place in
`TICK_PLAYBOOKS` are from that deploy; its checks are in `pattern-recorder/replay/out/five-ema-chain-2026-12-20/`.

## Modules

`config.py` settings · `five_ema.py` the rules (pure) · `breadth.py` the stocks' count · `record.py` the signals and messages (pure) ·
`db.py` the reads · `params.py` the Dhan token · `ordermgr.py` the call to order-manager · `handler.py`
