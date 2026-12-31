# risk-manager

← [Back to root README](../README.md) · [order-manager](../order-manager/README.md) · [strategy-manager](../strategy-manager/README.md)

THE ONE RISK MANAGER, in front of `strategy-manager` (Amar 2026-11-22). **P2b — LIVE since 2026-11-23 17:22:31 IST**
(pattern-recorder repointed; function created 15:34:37 IST, CodeSha256 `KsSFZbsj5RQEYIJZnvkq6Ffaxde8dfcEopPPBZgoTIo=`). Deployed 2026-11-23 after the close, Amar: "deploy now" - P2a's two-session live check skipped on his call (no sweep trade had run through P2a yet).
First live session: **Wed 2026-11-25** (11-24 is a holiday). Plan: `p2b-build-plan-2026-11-23.md` in the notes.

**P3 — the O1 limits IN FORCE since 2026-11-23 18:42:03 IST** (Amar: "Approve P3, insert O1 now"). One `risk_control`
row, `set_at` 1795439523: kill switch off, max open 4, max 8 trades per day, daily loss 500 point-lots. No code change,
no deploy. First read live: Wed 2026-11-25. Plan: `p3-limits-plan-2026-11-23.md` in the notes.

**Since 2026-11-28 18:08 IST the daily loss is ₹20,000 on the paper option record** (row `set_at` 1795869514:
4 / 8 / NULL / 20000, 'option paper deploy'; live since Mon 2026-11-30, first day ALL PASS). See the option-rupee sections below.

**Since 2026-12-01 08:53 IST it also works out the trend confidence score, RECORD ONLY** (section below): code
`xPSb//xD…`, rollback version 2 = `hcXjKr4u…`. **Since 2026-12-09 17:51 IST the score includes VWAP and sizes the
trend's lots** (section below): code `9gCgIbkB…`, rollback version 5 = `rCP+lkWq…`.

**Lots by the daily-loss room — DEPLOYED 2026-12-02 09:38:53 IST** (Amar: "Cut lots", "Cut lots, as built", "deploy now";
section below): a new entry takes only the lots the room left under the ₹20,000 limit covers; run block v2. Code
`zQs9B+QN…`, rollback version 3 = `xPSb//xD…` (all four functions back together).

**One open trade per playbook — DEPLOYED 2026-12-12 19:39:18 IST** (Amar: "we are going to implement that", "ok then
go ahead"; section below): it replaced one trade at a time. Code `kLkaNbe5…`, rollback version 6 = `9gCgIbkB…`.

**The 5 EMA short joined the tick playbooks on 2026-12-20 13:21:58 IST** (Amar: "yes, deploy the 5 EMA playbook for paper
trading"): the setting `TICK_PLAYBOOKS=strategy-range-liquidity-sweep,strategy-five-ema-short` (it was unset; the code's default is
the sweep alone). The code did not change; rollback = the setting removed, or version 7. It shares the day's limits with the
other playbooks: 4 open, 8 trades a day, the ₹20,000 daily loss.

**The 5 EMA short takes at most 3 trades a day — DEPLOYED 2026-12-20 13:38:42 IST** (Amar: "add 3 trades a day limit for
5ema and deploy"): `config.MAX_TRADES_PER_PLAYBOOK`, code `Orn2Tmst…`, rollback version 8 = `kLkaNbe5…` (only `config.py` and
`rules.py` changed). After its 3rd trade that playbook gets `exit_only`: the open one is still followed, a later short is
sent as REJECTED (`max trades per day for this playbook 3/3`) and stored REFUSED. The sweep and the trend are not touched;
the 8 a day for all still applies on top. To change the number: the config line, then a deploy.

- Checked offline: 10 cases (`test_five_limit.py`), and the whole chain with this package on 32 sessions (`prove_limit.py`):
  trades equal the measured 3-a-day run on 32 of 32, decisions identical up to the 3rd short, 6 shorts refused.
- Measured, the 5 EMA alone, 1 lot on the 1 ITM put after charges: 127 sessions 06-16..12-17, 3 a day ₹+5,738 (drawdown
  ₹-19,795), 4 a day ₹-1,371 (₹-22,884), no limit ₹+919 (₹-21,798; never more than 5). From September (73 sessions):
  ₹+18,691 / +14,703 / +14,615. All in `pattern-recorder/replay/out/five-ema-chain-2026-12-20/` (git-ignored).

**No new 5 EMA trade after 12:00 — DEPLOYED 2026-12-31 16:49 IST** (Amar's own rule is "9 to 12"): `config.LAST_ENTRY_CLOSE`, code
`eWhzFc7b…`, rollback version 13 = `lU7r8M1M…` (only `config.py` and `rules.py` changed). On a candle that closes after 12:00 that
playbook gets no run, so it sends no SKIPPED messages all afternoon; one closing at 12:00 may still be entered. If it holds a trade it
follows it to its exit, `exit_only`. The other playbooks are not touched. Goes back together with order-manager and
[the playbook](../strategy-five-ema-short/README.md).

- Checked offline: 3,000 random books give the same decisions as before with the 12:00 rule taken out; the whole chain on 36 sessions.

```
pattern-recorder --(Event: each alert once, then the tick)--> risk-manager --(Event, + run)--> strategy-manager --> playbooks
```

| | |
|---|---|
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, zip, 8 modules since 2026-12-01 (`handler`, `rules`, `db`, `ordermgr`, `config`, `dhan`, `params`, + `confidence`; 7 since 2026-11-28, 5 before); layers `neon-db-driver` + `neon-access`. Code `xPSb//xDCPqY+vOOz9kVWhQ67DADkoWzn9eTFuSTmsQ=` since 2026-12-01 08:53:39 IST (rollback version 2 = `hcXjKr4u…`, the 2026-11-28 code; version 1 = `KsSFZbsj…`); `lgP0wUp4…` 2026-12-29 21:31:21 IST (rollback version 11 = `j0QI9Mk6…`); **live now: `lU7r8M1M…` since 2026-12-30 16:31:26 IST**, 9 modules (+ `reconcile`), rollback version 12 = `lgP0wUp4…` |
| Reads | `algo.risk_control` (row in force), `algo.position_master` (today, all playbooks), `algo.trading_holiday`, and since 2026-11-28 `algo.option_paper_position` (today) — read-only; one batched Dhan quote while an option is open (a data read). Since 2026-12-30 also `algo.order_master` (today) and, on a day with a real order, Dhan's own positions and order book (reads) |
| Writes | nothing. Kill-switch closes, and since 2026-12-30 the close of a real trade that was sold in the Dhan app, go through `order-manager` |
| Invokes | `strategy-manager` (Event), `order-manager` (sync: kill-switch closes, `SOLD OUTSIDE`) |
| Secrets | `/algo/neon/connection`, `/algo/dhan/token` (since 2026-11-28) |

**+1 in the confidence score when price is moving away from VWAP — DEPLOYED 2026-12-26 17:34 IST** (Amar: "dont change
rules just add +1 confidance score in existing trade thats it", then "Build and deploy"; section below). Code
`UkeBz+kS…`, rollback version 9 = `Orn2TmstB…`. First live session: Mon 2026-12-28.

**Trend and sweep OFF on expiry days — DEPLOYED 2026-12-26 18:10 IST** (Amar: "we will disable sweep and trend playbook on
expiry keep 5ema for now", then "Yes, deploy it"; section below). Code `j0QI9Mk6…`, rollback version 10 = `UkeBz+kS…`.
First live session: Mon 2026-12-28 (a normal day); first expiry day: Tue 2026-12-29.

**It answers the expiry playbook's questions — DEPLOYED 2026-12-29 21:31 IST** (Amar: "deploy now"; section below). Code
`lgP0wUp4…`, rollback version 11 = `j0QI9Mk6…`. First use: the next expiry day, Tue 2027-01-05.

**Our table is compared with Dhan on every 5-minute run — DEPLOYED 2026-12-30 16:31 IST** (Amar: "it should recociliate open
position with table", then "Deploy now"; section below). Code `lU7r8M1M…`, rollback version 12 = `lgP0wUp4…`. First run that reads Dhan's
account: the first 5-minute run after the next real order.

## The rules ([rules.py](rules.py), pure)

- **Kill switch** (DB row, append-only): on for the session it is set in, else the next (set after the previous
  session's 15:30 close). On: every OPEN / WATCHING position closed (`KILL SWITCH EXIT`, one message each, at the
  newest close) and **strategy-manager is not invoked**. Resets each morning with no row.
- **15:00:** no new trade on a candle closing at or after 15:00 → `exit_only`.
- **Time exit:** from the 15:10 candle (the 15:16 tick) every holder gets `force_exit("TIME EXIT")` and closes at
  that candle's close after its own steps.
- **Limits** (NULL = off; **in force since P3: O1 = max open 4 / 8 trades per day / daily loss 500**, Amar 2026-11-22):
  - **max open** counts OPEN positions only: not WATCHING (the sweep after its EXIT, balance 0), REFUSED or CLOSED;
  - **max trades per day** counts every non-REFUSED position of the session; a sweep re-entry reuses its row, so it is
    the same trade;
  - **daily loss** is in point-lots: realised + marked at the newest index close, each position divided by its own
    `lot_size` (500 point-lots = 32,500 point-units at the lot of 65). **Replaced by the option-rupee limit (₹20,000) on
    2026-11-28 18:08 IST (below); the point-lot check is removed from the code.**
  - **One playbook's own trades per day** (2026-12-20, `config.MAX_TRADES_PER_PLAYBOOK`: the 5 EMA short 3): counts that
    playbook's non-REFUSED positions of the session; at its limit only that playbook gets `exit_only`.
  - **One playbook's last entry** (2026-12-31, `config.LAST_ENTRY_CLOSE`: the 5 EMA short 12:00): on a later candle it gets no run,
    unless it holds a trade (`exit_only`).
  - **A `risk_control` limit that binds** puts every playbook in `exit_only` (`why: max open positions 4/4` / `max trades per day
    8/8`): a would-be entry is still sent, headed REJECTED, and stored REFUSED; a sweep re-entry ends the watch.
  - **A loss breach** = `force_exit("DAILY LOSS EXIT")`, and the day stays off (while realised <= -limit, or once any
    position carries that exit reason). From the 15:10 candle the time exit wins.
  - **Lots by the daily-loss room** (2026-12-02, section below): `max_lots` = (limit + the day's option result) //
    `loss_per_lot_rupees`; 0 = `exit_only` (`why: daily loss room ₹270 < one lot ₹2,392`).
- **Expiry day** (2026-12-26, `config.OFF_ON_EXPIRY_DAY`: the trend and the sweep): on the day the nearest option contract
  expires they get no run, so they are not invoked. One that holds a trade still follows it, `exit_only` (section below).
- **Run block:** tick playbooks (the sweep, and the 5 EMA short since 2026-12-20) get a mode on every tick; alert playbooks (trend) on their alert, and on a
  tick only while they hold a position **entered on or before the tick's newest candle**, never `entry_exit`.
  Since 2026-12-01 every playbook's block also carries `confidence` (below); that key is optional. **Run v2
  (2026-12-02):** every block also carries `max_lots` (None = the rule is off), which the playbooks require - so
  `RUN_VERSION` is 2 here and in strategy-manager, and the four deploy together. Since 2026-12-12 each block's
  `holding` is that playbook's own (one open trade per playbook, below).

## One open trade per playbook — DEPLOYED 2026-12-12 19:39 IST

**Deployed Sat 2026-12-12 19:39:18 IST** (Amar "ok then go ahead", market closed): code
`kLkaNbe5/U15pZz6YMMgQEu3zq06bIvbyBWYyCLI9rE=` (8 modules; `rules.py` + `handler.py` changed). **Rollback: version 6**
= `9gCgIbkB…` (this function alone). No env change, no migration, no control row; the run block stays v2, so
strategy-manager and both playbooks are unchanged. First live run Mon 2026-12-14.

**Why (Amar 2026-12-12):** "some time both entries are valid and because of open trade we cannot enter in another
playbook and it hit sl for open position and we left out with loss" -> "yes measure one open trade per playbook" ->
"we are going to implement that ... think like trader not statistical facts" -> "ok then go ahead". The switch (close
the open trade when the other playbook fires) was offered and not chosen.

**The rule** ([rules.py](rules.py) `build_run`; `holders` unchanged):
- Each playbook has its own slot. A playbook with a position OPEN - or a sweep WATCHING for its one re-entry - manages
  it and opens no other: its block says `holding: true`, and the trend is not invoked on an alert while it holds.
- The other playbook still runs - the sweep on every tick, the trend on its alerts - with `holding: false`, and may
  open its own trade. So a trend trade and a sweep trade can be open together (in practice on opposite sides of the
  same level: one says the break holds, the other that it failed); never two of one playbook (12-03's stacked trend
  shorts stay blocked).
- Neither playbook closes the other's trade.
- The limits cover all of today's trades together:
  - the daily loss sums both options at their live marks;
  - lots by room see both marks, but not the first trade's distance to its stop - the ₹20,000 DAILY LOSS EXIT
    closes both;
  - max open 4 cannot bind with two playbooks;
  - 15:00, the 15:15 time exit and the kill switch apply to both.
- The log line now says `, holding strategy-trend-pullback - one open trade per playbook`.
- A flat book gives the same run block as before; while the trend holds, a tick's block is the old one plus the sweep.

**Measured, losses first** (`pattern-recorder/replay/out/one-per-playbook-2026-12-12/`, git-ignored; whole chain, real
code):

| | worst day | drawdown | losing days | worst trade | total |
|---|---|---|---|---|---|
| 18 clean sessions (option ₹), one trade at a time | −6,545 | −10,106 | 7 | −6,545 | +53,573 |
| the same, one open trade per playbook | −3,766 | −3,766 | 6 | −6,545 | +66,106 |
| 10 live days 11-30..12-11 (index ₹), both rules | −8,983 | −16,120 | 4 | −7,228 | +1,321 |

- Only 11-25 changes: the sweep's 09:40 short was out and watching after 10:20, which blocked the trend's 10:25 long
  under the old rule; now it is taken (+₹12,532, T1 11:05, trailed out 11:30).
- No replayed session had a trend and a sweep trade OPEN together, so that case was tested directly (below).

**Tested 2026-12-12:**
- `prove.py`: the real edited code through the whole chain on the 28 sessions == the replayed rule - every position
  field, message and option row, 28 of 28.
- `test_both_open.py` 20/20: a trend LONG (CE) and a sweep SHORT (PE) open together - routing; both options in the
  daily loss (a breach by the two together though neither alone reaches it); lots by room; a missing mark raises;
  TIME EXIT, DAILY LOSS EXIT and the kill switch on both; max open still binds when set low; a flat book == the old
  rule over 144 states.
- Runner section H (`holder_check.py`; `test_holder_check.py` all ok) judges a code set carrying this rule per
  playbook: H1 no playbook entered while its own trade was open, H2 no holder got a second entry and the sweep kept
  running, H3 as before; trend and sweep open together is listed as info.

## Our table against Dhan ([reconcile.py](reconcile.py)) — DEPLOYED 2026-12-30 16:31 IST

Amar, 2026-12-30: "if there is position in loss but not closed in table it will be gap so it should recociliate open position
with table", then "Build the plan as written and test it; no deploy until you say so", and after the close that day "Deploy now".

On every 5-minute tick of a day with a real order (`algo.order_master`), before the daily loss is judged and before any playbook runs,
the units our table has open are compared with the units Dhan holds. Only the contracts this system bought that day are compared;
his own trades in other contracts are not looked at. On a paper day Dhan's account is not read.

| Our table | Dhan | What happens |
|---|---|---|
| open | the same units | nothing |
| open | none, and the sale is in the order book | `SOLD OUTSIDE` to `order-manager`: the record is closed at that sale's own price, the daily loss counts it in the same run, he gets the message |
| open | none, and no such sale | alert; the SL and the target go on (Dhan's answer may be wrong) |
| closed | units still held | alert: a real position without an SL. It is not sold, it may be his own trade |
| any | short (minus units) | alert |
| any | another number, or it cannot be read | alert; the SL and the target go on |

- **No order comes from this.** It reads, logs, and asks for `SOLD OUTSIDE`, a step that has no way to an order.
- **While the two do not agree, that playbook opens no new trade** (`exit_only`, the reason in `why`). Also when Dhan cannot be read.
- After a clean close the playbook is left out of that one run and can trade again from the next. The trade counts as one of its 3.
- **An order being worked is left alone:** no comparison while a buy is being worked, a sale has no known end, or an order finished less
  than 15 s ago. A buy still without a known end after that is an alert.
- **It never stops the run:** any failure at Dhan or in `order-manager` becomes an alert, because an open trade's SL needs the run. The
  waits are short: 2 tries of 3 s per read, 10 s for `order-manager`, which is asked only if Dhan answered within 10 s.
- **An alert is one ERROR line,** which `error-notifier` sends to the phone; the same one again after about 30 minutes.
- With the kill switch on, the closes go first (`order-manager` looks at Dhan before each sale). The comparison runs once nothing is
  left to close.
- Not covered: up to 5 minutes between two looks; a sale and a new buy of the same contract inside 5 minutes look unchanged.
- **Seen on the real account 2026-12-30 14:27 IST** (`validate_real.py`, two reads, nothing sent or written): Dhan keeps a sold position in its
  list with `netQty` 0 (`positionType` CLOSED), and its order times have the form the code compares. Table and Dhan agreed. With today's sold trade
  set to open in memory only, the check found the real sale (65 units at ₹138.50, 09:57:13) and would have closed the record at that price.
- **Not yet seen on the real account:** a position while it is open, because none was open at that moment.

Checked offline 2026-12-30 (`pattern-recorder/replay/out/reconcile-2026-12-30/`, git-ignored): the real code of both functions against a
pretend Dhan, every row of the table, crashes at every point of the closing step, **38 of 38 deliberate faults caught**; 3,000 random books
without a real order decide exactly as the live code; the whole chain on 36 past sessions gives identical trades and messages, and 12-01
also with trend and sweep on and with a lower loss limit, so that the daily-loss exit fires.

**Deployed Wed 2026-12-30, after the close:** `order-manager` first at 16:31:02 IST (`vGW9hSyL…`; it must know `SOLD OUTSIDE`), then this
function at 16:31:26 IST (`lU7r8M1McngLfQANB7k/iwwoC71+J0Ff2z/WNySP3l4=`, 9 modules). No table, permission, setting or timer changed. After it:
a dry-run entry at `order-manager` (rolled back, nothing sent) and one minute question here (read only) both answered without an error.

**Rollback: this function first, to version 12** = `lgP0wUp4t01LYqZ8w099E4qTZ6fhU/SpkjcihgpfSyU=`, then `order-manager` to version 13 = `X6ccjU+C…`.

## The expiry playbook's questions — DEPLOYED 2026-12-29 21:31 IST

[strategy-gamma-blast](../strategy-gamma-blast/README.md) runs every minute on its own timer, so it is not in the `run` block. It asks this function instead, synchronously:

```json
{"source": "minute-playbook", "ask_version": 1, "ask": "entry", "playbook": "strategy-gamma-blast", "instrument": {"...": "NIFTY"},
 "session_start": "<IST midnight>", "minute_ts": "<the full minute>", "index_price": 25250.0}
```

- `ask` = `entry` (may I buy?) or `holding` (must I get out?). The answer: `allow`, `force` (null, `TIME EXIT`, `DAILY LOSS EXIT`
  or `KILL SWITCH EXIT`) and `why`.
- **The same limits as for everyone, counted together:** kill switch, ₹20,000 daily loss, 4 open, 8 trades a day, no buy from
  15:00, out at 15:15. So a paper loss of this playbook also counts against the 5 EMA.
- A question more than 90 s off the clock, from an unknown playbook or for another day is refused with an error.
- It reads and answers only: nothing is stored and strategy-manager is not called.
- `config.MINUTE_PLAYBOOKS` also makes its open trade known to the 5-minute run, which would otherwise stop with an error.
- Checked: 40,000 random days decide exactly as before when this playbook holds nothing; 36 past days replayed are identical.

## Trend and sweep off on expiry days — DEPLOYED 2026-12-26 18:10 IST

**Amar 2026-12-26:** "we will do one thing we will disable sweep and trend playbook on expiry keep 5ema for now and we will
introduce new playbook for expiry trades only", then "Yes, deploy it" (journal topic `expiry-day-behaviour`). The new expiry
playbook is a separate piece: [strategy-gamma-blast](../strategy-gamma-blast/README.md), live since 2026-12-29.

- **The rule:** on an expiry day the playbooks in `config.OFF_ON_EXPIRY_DAY` are left out of the run block, so strategy-manager
  does not invoke them: no trade, no REJECTED message, no REFUSED row. The 5 EMA short runs as on any other day.
- **Expiry day** ([rules.py](rules.py) `is_expiry_day`) = the 15-min snapshot's `near_expiry_ts` (from Dhan's expiry list) is
  the session's midnight. Never the weekday: Monday expiries (a Tuesday holiday) and monthly expiries count. It is in the
  payload already, so there is no new read. **Missing = raise:** no playbook runs on that tick. The kill switch is checked
  before it and works without it.
- **A trade already open** (possible only if this is deployed during a session) is followed to its exit, with no new entry or
  re-entry. The 15:15 time exit and the DAILY LOSS EXIT reach it as before.
- **The log line** says `, EXPIRY DAY: strategy-trend-pullback, strategy-range-liquidity-sweep off`.
- **The sweep's register** (`algo.playbook_alerts`) gets no rows on an expiry day, because the sweep itself writes it. Only the
  sweep reads it.
- **Not changed:** every limit, 15:00 and 15:15, the kill switch, the score and lots, the run block's version, every other
  function, data capture, alerts and briefs. No setting, migration or control row.

**Measured, losses first** (whole-chain replay of the real functions, option rupees after charges, all playbooks, today's
rules). 37 sessions 11-02..12-24, 8 of them expiry days; 12-22 and 12-23 are the live record, with 12-22's third lot worked
out from its real fills.

| | worst day | max drawdown | losing days | total |
|---|---|---|---|---|
| before | −11,463 | −25,631 | 16 | +77,829 |
| this change | −9,828 | −17,461 | 16 | +70,239 |

- **It cuts losses and costs some profit** (−7,590). It gives up 11-23 (+12,496), 12-22 (+10,250) and 11-17 (+10,140); it
  avoids 12-01 (−10,781) and 12-15 (−9,593).
- **The sweep part changes nothing in the record:** it took no trade on any of the 12 expiry days since 2026-10-01.
- **Not proof that the trend fails on expiry:** its gap to the other days, October to December, would come by luck about 25% of the time.
- October (reference only, 20 sessions): drawdown −12,194 → −10,040, total +51,629 → +54,265.

**Checked:** 27 cases on the real handler, with the real strategy-manager behind it, and 20,000 random books: a normal day
equals the code before it exactly. The deployed zip through the whole chain on 56 sessions: 11 expiry days hold only the
5 EMA's trades, the same ones as before; normal days are identical. The live package downloaded back and byte-identical.
Scripts are in the notes folder `expiry-day-behaviour/`.

**Deploy facts:** code `j0QI9Mk67JhDhbbuYWE5D+bWjoZ3tpK0agJBmV66W5I=` (8 modules; `config.py`, `rules.py`, `handler.py`
changed), LastModified 2026-12-26 18:10:28 IST. **Rollback: version 10** = `UkeBz+kSzedx2wI8qbVUvqMejb3awOiSrBpne+3Z96c=`,
this function alone. No smoke: a real invoke would run the chain.

## +1 when price is moving away from VWAP — DEPLOYED 2026-12-26 17:34 IST

**Amar 2026-12-26:** VWAP is "not a trading indicator it is just a extra confirmation to increase the confidance score";
"dont change rules just add +1 confidance score in existing trade thats it". His observation: option buying does not pay
near or towards VWAP, and has a better chance when price is moving away from it (journal topic `vwap-behaviour`).

- **The score** ([confidence.py](confidence.py), `moving_away`) = structure + levels + VWAP + away, −3..+4. Away is +1 or
  0; it never takes a point off.
- **Moving away** = the newest index close is more than 1 average candle (the session's mean high − low so far) beyond the
  index's session VWAP on the side, **and** further the side's way than the close 3 candles earlier. The "1 average candle"
  and "3 candles" are the measured definition, not numbers Amar chose (`AWAY_CANDLES`, `AWAY_LOOKBACK`).
- **Lots rule unchanged:** +3 or more → 3 lots, 0..+2 → 2, below 0 → 1, then the daily-loss room. In the replay only
  trades that scored +2 before got a different size (2 → 3 lots).
- **Not changed:** entries, the VWAP entry check, SL, T1, exits, limits, the sweep's 3 lots, the 5 EMA's 1 lot, and the log
  line's format.

**Measured, losses first** (whole-chain replay of the real functions, option rupees after charges, all playbooks;
`pattern-recorder/replay/out/vwap-plus1-2026-12-26/`, git-ignored). 37 sessions 11-02..12-24: 35 replayed; 12-22 and
12-23 are the live record, with 12-22's third lot worked out from its real fills.

| | worst day | max drawdown | losing days | total |
|---|---|---|---|---|
| before | −11,463 | −25,207 | 16 | +64,954 |
| this change | −11,463 | −25,631 | 16 | +77,829 |

- 17 trend trades went from 2 lots to 3: 10 made more, 7 lost more. No trade was added or removed.
- **It is a small profit gain, not protection.** The worst of the 17 goes from −5,916 to −8,851.
- **A few trades carry it:** without the best 3 the change is −1,286. From 11-30 all of the gain is one trade (12-22 11:25).
- 12-01 (the losing day) is identical: none of its trend trades was moving away.
- Amar deployed it on paper with these numbers in front of him; look again before real money.

**Checked:** only `confidence.py` differs from the package before it; the score against an independent recompute on 5,106
candle-sides, 0 wrong; the deployed zip run through the whole chain on 36 sessions, identical to the measured run, no errors;
the live package downloaded back and byte-identical.

**Deploy facts:** code `UkeBz+kSzedx2wI8qbVUvqMejb3awOiSrBpne+3Z96c=` (8 modules), LastModified 2026-12-26 17:34:06 IST.
**Rollback: version 9** = `Orn2TmstBfxcRxA+j3NM4x0UhLcojFP7tEUEw3PKKgY=`, this function alone. No other function, setting,
migration or control row. No smoke: a real invoke would run the chain.

## VWAP in the score, and the trend's lots by the score — DEPLOYED 2026-12-09 17:51 IST

**Deployed 2026-12-09 17:51:18 IST** (Amar "Yes, deploy", after the close), after pattern-recorder (17:51:12) and before the trend (17:51:26) and order-manager (17:51:32). Code `9gCgIbkB+rYw2eXIZeLMwpJyrnz6B9Pr2stEz0NVVxY=`. **Rollback: version 5** = `rCP+lkWq…` (all four together, in reverse order: order-manager v4, trend v8, this v5, pattern-recorder v4). No env change, no migration, no control row. First live run Thu 2026-12-10.

Amar 2026-12-09: VWAP "in both index as well as future ... allocate it in confidance score as well"; lots "low agains
the odd trade is 1 lot netral will have 2 full confidance will have 3 lots" ("Option 2"); "Yes, prepare it".
- **The score** ([confidence.py](confidence.py)) gains a third part, VWAP:
  - +1 when the newest close is beyond session VWAP on both the index and the future, on the side (above for a
    long);
  - −1 when it is against on both;
  - 0 otherwise.

  Score = structure + levels + VWAP, −3..+3 (since 2026-12-26 also + away, −3..+4: section above). pattern-recorder
  computes the VWAPs.
- **Lots by score, per side** (`lots_for`): +3 → 3 lots, 0..+2 → 2, below 0 → 1.
  - The trend playbook opens that many, still cut by `max_lots` (the daily-loss room).
  - The sweep keeps 3.
- The score is no longer record only: it sizes the trend's entries. It still changes no mode, limit or exit.
- **Fail loudly:** `score()` raises when the newest candle has no `vwap` / `fut_close` / `fut_vwap`, as from a
  pattern-recorder older than this code. That stops the tick, so pattern-recorder deploys first.
- The log line adds each side's lots and the four VWAP numbers:
  `confidence long +1 (2 lots) short -2 (1 lots) (structure up, levels 2/3 / 0/3, index 26023.15 vwap 26031.23, future 26201.1 vwap 26180.62)`.

**Measured, losses first** (Amar 12-09: "we need to focus on lossess not on profit how much wrong we can go profit is
secondary"):
- Method: a whole-chain replay of the real functions, tick by tick (`pattern-recorder/replay/out/vwap-2026-12-09/`
  and `losses-2026-12-09/`, git-ignored).
- Data: clean only, from 2026-11-01. The clean sessions are in option rupees; the live days are in index rupees,
  because option prices exist for only two of them.

| | max drawdown | worst day | losing days (sum) | worst trade | total |
|---|---|---|---|---|---|
| 18 clean sessions 11-02..11-27, deployed code | −11,816 | −7,255 | 7 (−23,413) | −8,851 | +70,507 |
| the same, this change | −10,106 | −6,545 | 7 (−20,014) | −6,545 | +53,573 |
| 7 live days 11-30..12-08, deployed code | −25,574 | −14,800 | 3 (−32,809) | −15,298 | −24,911 |
| the same, this change | −7,468 | −6,266 | 3 (−12,292) | −6,116 | −7,137 |

- Losses are smaller on both sets.
- On the clean sessions the total is ₹16,933 less. Most of that is the score +2 trades (12 of them, +₹2,310 a trade)
  cut from 3 lots to 2.
- The VWAP check alone removed one clean-day trade (a winner). On the live days it removed the 12-08 13:40 long
  (−₹15,298 on the index).
- The samples are small (18 + 7 days): a worst day here is what happened, not a bound on what can happen.

**Deploy facts:**
- Code `9gCgIbkB+rYw2eXIZeLMwpJyrnz6B9Pr2stEz0NVVxY=` (8 modules; `handler`, `rules` and `confidence` changed).
- It deployed after pattern-recorder and before strategy-trend-pullback.
- The daily validation judges it in two places in `pattern-recorder/replay/out/validation-2026-11-30/` (git-ignored):
  - section V (`vwap_check.py`): the live VWAPs against the stored candles, every trend entry and every VWAP
    stand-down;
  - section L (`lots_check.py`): the trend's lots by score.

  `test_vwap_check.py` there checks the new code over 25 days, and 8 of 8 deliberate faults are caught.
- The record-only section below is history since this deploy: the score's lots now size the trend.

## One trade at a time: only the holding playbook runs — DEPLOYED 2026-12-05 15:09 IST, REPLACED 2026-12-12

Replaced on 2026-12-12 19:39 IST by one open trade per playbook (above); kept as history.

**Deployed Sat 2026-12-05 15:09:26 IST** (Amar "Deploy now", market closed), with the sweep at 15:09:28: code `rCP+lkWq7aUJIsMBa79yMORm9p+Z+euu2vZAbe4DE1c=`.
**Rollback: risk-manager version 4 + sweep version 16 together** (the cut-lots code, `zQs9B+QN…` / `LEjjCOfb…`). No migration, no control row; first live run Mon 2026-12-07.

**Why (Amar 2026-12-03):** on 12-03 the 12:25 trend short went in while the 12:00 short (same level, same stop line)
was still open; both bled to the DAILY LOSS EXIT. Under O1 ("trend repeats allowed", max open 4) that was allowed.
His words: "it should be one open trade at a time" -> "not per side man at a time only one trade" -> "i was under the
impression that if we entered into the trade it will run only exit function of the the same playbook which given
signal other playbooks are not run" -> **"it should run only playbook which has entered into trade"** -> "Yes, build it".

**The rule** ([rules.py](rules.py) `holders`, `build_run`):
- **holders** = the playbooks with a position OPEN, or a sweep WATCHING for its one re-entry - read from ALL of today's
  live rows (a late older tick must not see a flat book). A holder that is neither a tick nor an alert playbook RAISES.
- **While there is a holder, only the holder runs:** on a tick it alone is in the run block (the sweep with the base
  mode, trend `exit_only` with its rows, as before); on an alert NOTHING is invoked (strategy-manager already skips a
  playbook with no run, unchanged). Every block carries **`holding`** (True while the book holds a trade): the sweep
  skips an idea of its own with no position - no row, no message - and keeps managing its own trade, its re-entry
  included (`entry_exit`) or refused by a limit (`exit_only`).
- New trades open only when the book is flat. The limits (8 a day, ₹20,000, lots by room, 15:00) still apply on top;
  max open 4 stays in the control row but can no longer bind. A signal skipped while a trade is held sends **no**
  message (its playbook is not run); REJECTED messages stay for the limits.
- The log line adds `, holding strategy-trend-pullback - only the holder runs`. The run block's version stays 2 (the
  new key is read only by the sweep, which requires it), so strategy-manager and trend are unchanged.
- Known limit: the alert and the tick reach this function asynchronously, so a trend alert and a sweep tick on the
  SAME candle can both see a flat book. Measured 0 times in 87 sessions with the live gate (P0, 2026-11-22); the runner's
  section H names such a pair.

**Measured** (git-ignored `pattern-recorder/replay/out/per-trade-cap-2026-12-03/one_open_report.md`, rule A0W):
91 sessions 07-01..11-27, 1 ITM option, today's other rules: **-₹109,994 vs the old rules** [95% -214k, -15k], 54 entries
skipped (26 winners), worst day -₹18,395 -> -₹10,944, max drawdown -₹31,194 -> -₹25,779. Amar approved it with that cost.

**Tested 2026-12-03** (`pattern-recorder/replay/out/holder-only-2026-12-03/`):
- `test_holder.py` 31/31: the routing (A1-A17: flat book == HEAD + `holding` False over 144 states; the holder's own
  block == HEAD's over 36), the sweep (B1-B13, 4/4 mutations caught), the sweep handler (C1).
- `sim_real.py`: the 91-session simulation with THIS `build_run` as the entry gate = **-₹109,994, 146 trades, 54
  blocked - exactly the measured rule**.
- `replay_holder.py` + `compare_holder.py` (`replay_report.md`): whole chain old vs new on the 7 live paper days
  11-25..12-03: identical on 11-26 / 11-30 / 12-02; changed only where a trade was held - 11-25 trend 10:25 (the sweep
  was watching), 11-27 4 of 6 shorts, 12-01 the 13:45 short, 12-03 the 12:25 short. Invariants I1-I4 pass every day.
  (The replay marks rupees from the LIVE option rows, so its rupee figures after a skipped trade are not meaningful.)
- Zip `rCP+lkWq7aUJIsMBa79yMORm9p+Z+euu2vZAbe4DE1c=` (8 modules; handler.py + rules.py changed). Deploys together with
  the sweep `e4aCxyFT…`.

## Lots by the daily-loss room — DEPLOYED 2026-12-02 09:38 IST

**Why (Amar 2026-12-02):** on 12-01 the day ended at ₹-23,794 against the ₹20,000 limit: the limit is checked once per
5-min tick, and the 14:15 short was taken with ₹7,148 of room left, doubling the open units just before the option fell.
Asked for a way to stop that: "1" (block an entry the room cannot cover) -> "we can adjust the lots as well right if it
is going to fill" -> **"Cut lots"** -> "yes like this only" -> "Cut lots, as built" (over a reserve-for-open-lots
variant, measured -₹11,034).

**The rule** ([rules.py](rules.py) `assess`):
- room = `daily_loss_limit_rupees` + the day's option result (the figure the daily-loss check already computes);
- `max_lots` = room // `risk_control.loss_per_lot_rupees` (new column; **NULL = off**); each playbook takes at most its
  own 3, and T1 then sells all but the last lot (3 -> 2 as before, 2 -> 1, 1 lot -> no T1 sale);
- 0 lots -> every playbook `exit_only` (a would-be entry goes REJECTED, a sweep re-entry ends the watch);
- the DAILY LOSS EXIT at the limit is unchanged; the room budgets only the NEW trade, not further loss on open ones.
- The log line adds `, room +7,148 rupees max 2 lots` (only while the rule is on).

**The figure:** ₹2,392 a lot = ₹7,175 / 3, where ₹7,175 is the p95 one-trade loss of the 98 losing trades in 91
simulated sessions (07-01..11-27, 1 ITM option). So 3 lots need ₹7,176 of room, 2 lots ₹4,784, 1 lot ₹2,392. It lives in
the control table, so it changes with an INSERT, no deploy.

**Measured** (`pattern-recorder/replay/out/loss-room-2026-12-02/`, git-ignored; `all_trades_3way_report.md`): 93 days
(91 simulated + live 11-30 / 12-01): 3 trades cut, all losers, **+₹4,263**; days past -₹20,000 2 -> 1; worst day 12-01
-₹23,794 -> -₹22,070 (the 13:45 short already open kept losing - not covered by design). Rejected first: the trade's
nominal risk as its budget (wrong measure - the trend's stop line can be 270 pts away, -₹47k); refuse-only (+₹4,392).

**Tested 2026-12-02:** `test_lots.py` 51/51 (room edges 7,176 / 7,175 / 4,784 / 2,392 / 2,391, T1 at 3/2/1 lots, texts,
run v2, order-manager with 2- and 1-lot positions); whole-chain replay old vs new on 11-25/26/27 (option-priced),
11-30 and 12-01 (`replay_report.md`): identical on 4 days; on 12-01 only the 14:15 short changes, 3 -> 2 lots.

**Deployed 2026-12-02 09:38:53-09:38:57 IST, during the session** (Amar "deploy now"; no position open, the risk
manager not yet called that day), with the migration and the control row (`set_at` 1796184564, 09:39:24 IST:
4 / 8 / NULL / 20000 / **2392**, 'lots by room deploy').
- Code `zQs9B+QN93AjgM1fra+o+j18nO7vftb/SbmdSHqU3E4=`; with it strategy-manager `8EFZ9y+5…`, the sweep `LEjjCOfb…`, trend
  `TNPmQWKJ…` (run v2 - the four go back together). order-manager unchanged.
- **Rollback:** a row with `loss_per_lot_rupees` NULL switches the rule off with no code change; code = versions
  risk-manager 3, strategy-manager 2, trend 6, sweep 15 (published 2026-12-02 09:38, the code live before).
- Migration [2026-12-02-loss-per-lot.sql](../migrations/2026-12-02-loss-per-lot.sql) applied 09:38.

## The trend confidence score — RECORD ONLY from 2026-12-01 until 2026-12-09 ([confidence.py](confidence.py), pure)

**Why (Amar 2026-11-30):**
- Market structure is a confirmation, never the decider ("structure can break anytime").
- It gives a confidence score for the trend: "for now it is only fixed lot size", and later the lot size may follow
  the score.
- It lives here, for every playbook: "yes in risk manager".

**Measured before deciding** (the trend playbook's trades, on the index and the 1 ITM option; read-only,
`pattern-recorder/replay/out/confidence-score-2026-11-30/`, git-ignored):
- **Structure** was the one input that went with better trades. With the trade: ₹+2,138 a trade, PF 2.45 (77 trades
  from 21 Sep). Mixed / none: ₹−313, PF 0.86. The same held on the 199 trades from July.
- **Levels:** only one broken was the weakest band.
- **Breadth (advance / decline), the last 15 minutes of futures volume and the candle patterns** did not help. Two of
  them read the wrong way, so an equal-weight score of all five did worst on its high band.
- **Decided ("Yes, structure base"):** the score = structure + levels. The other three are parked and re-measured with
  more sessions, after 2026-12-11.
- **Built record-only ("build righ away")** and deployed 2026-12-01.

**The score.** Computed on every alert and tick, for both sides, at the newest closed candle:

| part | how | value |
|---|---|---|
| structure | the agreed 28 Nov clear-swing walk on today's index 5-min candles: a swing counts only once price breaks the extreme it came from, and its pullback is at least the session's average candle range so far. The newest confirmation decides: a new high after a clear pullback whose low is above the previous swing low = `up`; the mirror = `down`; a new extreme out of a lower low / higher high = `mixed`; none yet = `none` | +1 agrees with the side, −1 against, 0 mixed / none |
| levels | ORH, PDH (the daily read) and the call wall (the snapshot) broken on the newest close. A short uses ORL, PDL and the put wall. The wall is left out before the first 15-min row | +1 all broken, 0 two of three, −1 fewer |
| score | structure + levels | −2 .. +2 |

- There is **no score before the opening range is complete** (09:15–09:25 candles).
- It is logged on every run (`confidence long +1 short -1 (structure up, levels 2/3 / 0/3)`) and handed to every
  playbook in `run`.
- **A playbook carries its side's score on an ENTRY / REJECTED made on that same candle.** order-manager stores it in
  `position_master.confidence` and adds one line to the opening message.
- **It changes no mode, lot, limit or exit.**
- **Fail loudly:** it reads only the payload and raises on nothing but a bug. Checked offline on 8,625 ticks over
  115 sessions with no raise. A raise would stop that tick's playbooks.

**Checked before deploy (offline):**
- the score == the measurement's structure and levels on all 330 scored trades;
- the whole chain (risk-manager → strategy-manager → both playbooks → the real order-manager) on 2026-11-27 and
  2026-11-30: every order-manager signal, message and stored position is identical to the deployed code's, apart
  from the score and its message line;
- the live daily read == the previous session's candles on 50 of 51 sessions (11-09, after the Muhurat Sunday,
  differs).

**Deployed 2026-12-01 08:53:39 IST** (Amar "Logged in, deploy"; before the session's first run at 09:36), with the
migration and order-manager / both playbooks just before it.
- Code `xPSb//xDCPqY+vOOz9kVWhQ67DADkoWzn9eTFuSTmsQ=` (8 modules).
- **Rollback: version 2 = `hcXjKr4u…`**; the playbooks and order-manager then simply see no score.
- No smoke here: a real invoke would run the chain.
- Committed + pushed: 03e25ae.

## Kill switch / limits — Amar's INSERTs

Neon project `nameless-mountain-15353651` (AI Trader APP), database `Algo`: **confirm the project id first.**

**The newest row with `set_at` <= now is the WHOLE state**: the kill switch and all three limits together.
- **A kill row written with NULL limits switches the limits off.** They stay off the next morning too, after the kill
  switch has reset, and nothing raises.
- **A limits row written with `kill_switch` false turns off a kill switch set earlier in the same session.**

So the kill statements copy the limits from the row in force. `kill_switch` is always written as a literal, never
copied: a copied old `true`, written now, would arm the switch again for this session. Two rows in the same second
collide on the primary key and fail.

```sql
-- the row in force (read it first)
SELECT set_at, kill_switch, max_open, max_trades_per_day, daily_loss_limit, daily_loss_limit_rupees, loss_per_lot_rupees, set_by, reason
FROM algo.risk_control WHERE set_at <= extract(epoch FROM now())::bigint ORDER BY set_at DESC LIMIT 1;

-- kill switch ON (this session; the next one if set outside session hours) - keeps the limits in force
INSERT INTO algo.risk_control (set_at, kill_switch, max_open, max_trades_per_day, daily_loss_limit, daily_loss_limit_rupees, loss_per_lot_rupees, set_by, reason)
SELECT extract(epoch FROM now())::bigint, true, max_open, max_trades_per_day, daily_loss_limit, daily_loss_limit_rupees, loss_per_lot_rupees, 'amar', 'kill switch'
FROM algo.risk_control WHERE set_at <= extract(epoch FROM now())::bigint ORDER BY set_at DESC LIMIT 1;

-- kill switch OFF again the same day - keeps the limits in force
INSERT INTO algo.risk_control (set_at, kill_switch, max_open, max_trades_per_day, daily_loss_limit, daily_loss_limit_rupees, loss_per_lot_rupees, set_by, reason)
SELECT extract(epoch FROM now())::bigint, false, max_open, max_trades_per_day, daily_loss_limit, daily_loss_limit_rupees, loss_per_lot_rupees, 'amar', 'kill switch off'
FROM algo.risk_control WHERE set_at <= extract(epoch FROM now())::bigint ORDER BY set_at DESC LIMIT 1;

-- change the limits: write them all (NULL = that limit off). Kill switch false - true instead if it is on this session.
-- daily_loss_limit (point-lots) stays NULL from the option-paper build on: the rupee column is the one read.
INSERT INTO algo.risk_control (set_at, kill_switch, max_open, max_trades_per_day, daily_loss_limit, daily_loss_limit_rupees, loss_per_lot_rupees, set_by, reason)
VALUES (extract(epoch FROM now())::bigint, false, 4, 8, NULL, 20000, 2392, 'amar', '<why>');
```

**Since the option-paper deploy (2026-11-28 18:08 IST), the copies must carry `daily_loss_limit_rupees` too** — a
kill row that left it out would write NULL there and switch the ₹20,000 limit off without a sound, exactly the trap
above. The statements here copy it. **From the lots-by-room deploy (migration 2026-12-02-loss-per-lot.sql) they
copy `loss_per_lot_rupees` too, for the same reason** - and before that migration runs, these statements fail
(the column does not exist yet): use the earlier form without it.

- **The kill switch needs no "off" row the next day:** it resets each morning by itself.
- **Rolling back P3 (limits off):** the last statement with `NULL, NULL, NULL`, `set_by` 'P3 rollback'. It applies
  from the next run.
- Nothing is ever updated or deleted.

## Verified offline 2026-11-23

Whole chain on 87 sessions: limits off = P0 exactly (161 positions, 5,248.11 lot-pts); O1 = 4,901.89 with 4
REFUSED + 4 REJECTED messages; kill on 11-20 11:02 closes the open position, nothing runs after, other days
unchanged; dropped / duplicated / late ticks and injected failures end in the same record, no message twice. Unit
tests + 29/29 mutations caught (`prelim/p0/p2b_*.py` in the notes).

## Deployed 2026-11-23 (local `aws` CLI, ap-south-1)

| step | IST | what |
|---|---|---|
| migration | 15:32:05 | `algo.risk_control` created + seed (kill switch off, limits NULL, `set_by` 'P2b deploy') |
| order-manager | 15:32:50 | `EUUQoC7Y…`, 256 MB; rollback version 1 = `TdBvzcXF…` |
| risk-manager | 15:34:37 | created: role `risk-manager-role` (trust + `lambda-logs`, `algo-ssm-read`, `invoke-strategy-manager-order-manager`; simulated: own log group, `/algo/neon/connection` and the two functions allowed, the rest denied), 30 s, 256 MB, `neon-db-driver:1` + `neon-access:1`, no environment; log group subscribed to error-notifier (`logs-risk-manager`) |
| strategy-trend-pullback | 15:35:52 | `dlZK1gOx…`, + `ORDER_MANAGER_FUNCTION=order-manager` (`TELEGRAM_ENABLED=on` kept), + `invoke-order-manager`; rollback version 1 = `DVj+KKye…` |
| strategy-manager | 15:36:11 | `jqV8KvNo…`; rollback version 1 = `r5D73Twk…` |
| strategy-range-liquidity-sweep | ~15:36 | `dgeSzzph…`; rollback version 12 = `6+z2tBAr…` (P2a) |
| pattern-recorder | 17:22:31 | `STRATEGY_MANAGER_FUNCTION_NAME=risk-manager`; `invoke-risk-manager` added, `invoke-strategy-manager` removed (simulated: risk-manager allowed, strategy-manager denied); rollback version 1 = `pUdG7CGU…` + the old variable |
| **P3: O1** | 18:42:03 | **`risk_control` row `set_at` 1795439523**: kill switch off, 4 / 8 / 500, `set_by` 'P3 deploy'. Before it: the seed in force, 0 open positions, after the close. After it: read back as the row in force (2 rows); the live row through `db.read_control` + `rules.assess` offline 14/14 (`prelim/p0/p3_o1_check.py`); the O1 chain re-run on the deployed code 4,901.89 / 4 REFUSED. Rollback: the limits INSERT above with NULLs |

**Smoke (15:39, today's final tick, the 15:25 candle, built from the stored rows; the sweep's `TELEGRAM_ENABLED=off` for the smoke, restored 15:39:55):** risk-manager 2.46 s -> `force_exit (TIME EXIT)` for the sweep only, no positions; strategy-manager v4 routed it (0.90 s); the sweep re-derived the day: 0 entered trades, 0 stored, **0 signals sent**, the same 3 register rows (only `updated_at` moved); trend not invoked; no error. Between 15:36 and 17:22 nothing but the smoke invoked the chain.

**Rollback:** pattern-recorder back to `STRATEGY_MANAGER_FUNCTION_NAME=strategy-manager` with `invoke-strategy-manager` restored (document in `pattern-recorder/iam/`), and the published versions above for strategy-manager, the sweep and trend. risk-manager and `risk_control` can stay (nothing calls them then).

## The daily-loss limit in option rupees — DEPLOYED 2026-11-28 18:08 IST (Amar: "deploy now"), first live tick Mon 2026-11-30

**The deploy:**
- the migration first (18:07:18 IST);
- `algo-ssm-read` updated (+ `/algo/dhan/token`, read back);
- **version 1 = `KsSFZbsj…` (P2b) published as the rollback**;
- code **`hcXjKr4uoQ+eKDPHKLkqT3CWMdIJga77dyr6b/vT0DM=`** == the tested zip (7 modules), at 18:08:17.

**Then the `risk_control` row in force**, `set_at` **1795869514** (18:08:34): kill switch off, max open 4, max 8 a
day, `daily_loss_limit` NULL, **`daily_loss_limit_rupees` 20000**, `set_by` 'option paper deploy'.

- **No smoke of this function.** A direct invoke would run strategy-manager and the playbooks. Its SQL was tested on
  Neon temp tables; its first run is Monday's first tick.
- **First live session Mon 2026-11-30: ALL PASS** (the one-day runner, R + F5): 76 decisions == the replay
  (75 exact, 1 alert / tick order); the option figure within tolerance of the replay's on 75 (the 15:05 one had
  no stored price to compare). One Dhan quote was rate-limited at 14:52:02 and the retry worked. Lowest figure
  of the day ₹−470, so the DAILY LOSS EXIT was not exercised; nor was the kill switch.
- **Rollback:**
  - `aws lambda update-function-code` back to version 1's code (or repoint);
  - plus a `risk_control` row with `daily_loss_limit` 500 and the rupee column NULL;
  - the column can stay.

## The daily-loss limit in option rupees — what was built (2026-11-28)

Amar 2026-11-28: "Paper on the option", then "Option rupees" and "₹20,000". Build plan approved ("Approve as
recommended"): `pattern-recorder/replay/out/p5-dhan-orders-2026-11-28/paper-options-build-plan.md` (git-ignored).

- **What changes:** the daily-loss check reads the session's paper option rows (`algo.option_paper_position`,
  written by [order-manager](../order-manager/README.md) when its `OPTION_PAPER` is on). The day's result is cash so
  far (received − paid − estimated charges) plus every open option marked at its **live** price, from **one batched
  Dhan quote** (`/v2/marketfeed/ohlc`, a data read: no order, no static IP). There is no Dhan call while no option is
  open. The check compares this with `risk_control.daily_loss_limit_rupees` (₹20,000). **The point-lot check is
  removed from the code.** Max open and trades per day are unchanged.
- **A quote failure raises:** that tick invokes no playbook, and the next tick catches up. While an option is open,
  every tick depends on that quote.
- **NULL in `daily_loss_limit_rupees` = no daily-loss limit.** Between this deploy and the new `risk_control` row,
  the limit is therefore off. The row is written straight after (deploy step 4 in the plan).
- **New modules:** `dhan.py` (the quote only, a copy of order-manager's) and `params.py` (the token from
  `/algo/dhan/token`, the client id from its JWT claim). The role's `algo-ssm-read` adds `/algo/dhan/token`
  ([iam/](iam/)).
- **Verified offline 2026-11-28** (in the plan's folder):
  - `test_option_paper.py`: the rupee sum, a breach at −₹20,000, NULL = off, a missing mark raises, no quote with
    nothing open, one batched quote; mutations caught.
  - `check_l1_rm.py`: L1's replay with **this** `rules.assess` taking every loss decision gives **identical tables**.
    ₹20,000 stops only 2026-10-28 at 14:40.

## Deploy order (as planned) — own role pair, never borrowed

Migration `migrations/2026-11-23-risk-control.sql` (+ seed) → order-manager (256 MB) → this function (role from
[iam/](iam/), log subscription to error-notifier) → trend + sweep v4 → strategy-manager v4 → pattern-recorder
`STRATEGY_MANAGER_FUNCTION_NAME=risk-manager` + its invoke policy → smoke. Each with a rollback version.
