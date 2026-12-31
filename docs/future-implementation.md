# Future implementation

← [Back to root README](../README.md) · [Components](components.md)

This file records work Amar has agreed to but that is not built yet. For each piece it gives the decision (in Amar's words where they matter), what exists today, and what is still open. Discussed 2026-11-20. Numbers are measured and dated, and must be re-measured, not edited, when behaviour changes.

Section 1 is built for every playbook: since P2b (2026-11-23) the risk manager owns both rules. Sections 2 and 3 were planned in detail on 2026-11-22; P1, P2a, P2b and P3 (the O1 limits) of that plan are live (2026-11-23), and paper trading on the 1 ITM option is live (deployed 2026-11-28; the first session, Mon 2026-11-30, validated ALL PASS). Real Dhan orders (P5) were parked on 2026-11-28 and are live for the 5 EMA since 2026-12-29; Dhan's own kill switch (P6) is not built. See section 5.

---

## 1. The closing-auction rule, for every playbook

### What the market does (measured 2026-11-20, read-only)

> **NSE moved the auction to after 15:30 on Mon 2026-12-07.** The index trades normally from 15:15 again. The figures below are for the sessions before that. The rule itself (no new trade after 15:00, out at 15:15) stands.

Since **2026-08-03** NSE has run a closing auction. The NIFTY stocks stop continuous trading at 15:15. The index is calculated from their prices, so it stops moving until the official close lands. The measurements below use **price only, not volume**.

| NIFTY index, 5-min candles | Before 08-03 (34 sessions) | Since 08-03 (76–77 sessions) |
|---|---|---|
| 15:15 / 15:20 candles flat (high = low) | 0 of 68 | 153 of 154 (11-03 moved 0.1 pt) |
| 15:15 candle range, median / max | 14.9 / 35.7 | 0.00 / 0.10 |
| 15:15 close vs 15:10 close, median / max | 5.8 / 33.0 | 0.3 / 4.8 |
| 15:25 close vs 15:20 close (the jump to the official close), median / max | 7.3 / 39.1 | 24.9 / 201.0 |

The future does not follow that jump. Over 15:10 → 15:25, the future moved a median 9.1 pts against the index's 24.2. The gap between the two moves was a median 22.6 pts (90th percentile 64), and their correlation was 0.57, against 0.75 before 08-03.

For example, on 08-03 the index rose 201 pts while the future moved −1. So the index's 15:25 candle is a price nobody traded, and an option holder did not see it.

The auction close is also the day's high or low on 17 of 76 sessions. On those days the next day's index PDH or PDL is an auction print.

### The rule (Amar, 2026-11-20)

**No new trade after 15:00. Any live trade out at 15:15, whichever playbook.**

"Out at 15:15" means the close of the **15:10 candle**. Candles are stamped at their start, so that close is the 15:15 price.

### Where it stands

| | No new trade after 15:00 | Out at 15:15 |
|---|---|---|
| strategy-range-liquidity-sweep | already true (no entries or re-entries after 15:00) | **deployed 2026-11-20 22:48 IST** as an **interim** (CodeSha256 `VGiH4SNG…`, version 8 = the code before). A trade still in after the 15:10 candle gets `CLOSED AT 15:15`, sent at the 15:16 tick. See its [README](../strategy-range-liquidity-sweep/README.md) |
| strategy-trend-pullback | already true: signals stop at **14:30**, which Amar kept | **since P2b (2026-11-23)**: it follows its trades, and the risk manager's time exit closes what is still open at the 15:10 close (`TREND CLOSED AT 15:15`, sent on the 15:16 tick) |
| pattern-recorder alerts | not trades. They went to Telegram after 15:00 too (Amar: keep them) until the raw alerts were removed altogether on 2026-11-23; they still reach the risk manager, which gives the playbooks `exit_only` from 15:00 | n/a |
| any new playbook | the risk manager's `exit_only` from the 15:00 candle close (since P2b) | the risk manager's `force_exit("TIME EXIT")` from the 15:10 candle (since P2b); the playbook closes at that close after its own stop / target |

### Sweep replay behind the interim

The replay was read-only. It ran the production modules over 110 sessions (06-15 .. 11-20), with the output in `pattern-recorder/replay/out/auction-close-2026-11-20/`, which is git-ignored. With the gate off it reproduces the README's 24 entries and +11.53R.

Only 2 of the 24 trades were still in at 15:10, and the jump never hit a stop or T2.

| End rule | 08-13 long | 11-13 long (live) | 17 trades since 08-03 |
|---|---|---|---|
| as it was: follow the index to the 15:25 print | +0.38R | +0.75R | +9.91R |
| **out at 15:15 (chosen)** | −0.59R | +0.67R | +8.87R |
| out at 15:20 (after the 15:15 candle) | −0.58R | +0.66R | +8.87R |
| follow the future to 15:30, minus the 15:10 basis | −0.65R | +0.68R | +8.82R |

Amar chose out at 15:15. Out at 15:20 gives the same result, but its message comes five minutes later. Following the future gives the same result too, but the sweep would need the future's candles, which it is not given today.

---

## 2. Risk manager: one place for every open trade, every new-trade limit and the kill switch

> **Built differently, 2026-11-22 / 11-23.** The design below (2026-11-20) was replaced by section 5: a `risk-manager` Lambda in front of strategy-manager on every run, live since P2b (2026-11-23). Kept as the record of what was asked.

### What Amar asked for (2026-11-20)

> "one place but it is risk manager which will handle open trade and restrict taking new trade also manage kill switch"

His answers when the design was worked through, verbatim:

| Question | Amar |
|---|---|
| Where it runs | "risk manager will run only if there is open trade not every run" |
| Who decides exits | "play book will have entry and exit stratergy before run it will check open position based on that it will run" |
| Kill switch | "it will stop running playbooks and if there is open position it will exit from that but data capture will run as it is" |
| Limits from day one | max open trades at once, daily loss limit, max trades per day. Numbers to be set after a replay. He did not choose "no opposite trade while one is open" |
| What an open position is | "when we implement trade management then we will check from there" (see section 3) |
| Where the check before a playbook runs lives | **strategy-manager** |
| How the kill switch is controlled | "it will be manage y database and dhan kill switch": a database flag plus Dhan's own account kill switch |

### The design as agreed

On every 5-minute tick:

1. **Data capture always runs**: loader, sentiment, classifier, F&O poller, pattern-recorder. The kill switch never touches it.
2. **strategy-manager checks before invoking any playbook**: the kill switch, open positions, trades today and loss today.
3. **If the kill switch is on**, no playbook runs, and every open position is exited.
4. **A playbook holding a position runs its exit strategy.** The **risk manager runs only while a trade is open**. It applies the 15:15 exit, the daily-loss exit and the kill-switch exit.
5. **A flat playbook runs its entry strategy only if every limit allows it**: before 15:00, fewer open trades than the maximum, fewer trades today than the maximum, and the daily loss limit not hit.

Every playbook has both an **entry strategy and an exit strategy**:
- sweep: 3 lots; book 2 at T1, the 15-min range midpoint, and run the last to T2 on a stop that never moves; exit on a close back beyond the level, then watch and allow one re-entry (T1 built in the sweep itself, live since 2026-11-22 15:44, to be revisited after trade-journal validation);
- trend: S3, a close back inside the 15-min range, then break-even after T1.

The common rules (15:00, 15:15, the limits, the kill switch) live in **one place**, so a new playbook gets them without copying them.

The AIML component register this repo follows splits these jobs into three components:
- **R2 RiskEngine**: the gate on new trades and the kill switch;
- **X3 PositionManager**: open trades;
- **C1 SessionStateMachine**: square-off time and the daily limits.

Amar wants them as one component.

### What this replaces

- The plan for `strategy-trend-pullback` to follow its own trades (agreed earlier the same day). Its exit strategy now arrives as part of this design.
- The sweep's own 15:15 exit, deployed as an interim. The risk manager takes it over.

### Open before building

- **The limit numbers**, set by a replay over the stored sessions with both playbooks' signals.
- **Dhan's kill switch**: its API and conditions are not yet checked against Dhan's documentation. It acts on Amar's **live trading account**, so calling it from code needs his explicit OK.
- **The kill-switch flag and the limits in the database**: which table and which columns. This is a data-model change.
- **How strategy-manager tells a playbook to run in exit mode, entry mode, or not at all.** That is a payload change, so `context_version` goes up for every playbook.
- **The trend playbook's exit strategy** as code: S3, T1 → break-even, the 15:15 exit, and its messages.
- **What "exit" means** while nothing places orders: a message only, or an order once section 3 exists.

---

## 3. Trade management (execution): what the risk manager reads positions from

Amar: open positions will come from trade management, "when we implement trade management then we will check from there".

**This was a scope change** (written 2026-11-20). This repo placed no orders then: a playbook sent a Telegram signal and Amar traded it himself. Trade management means placing and tracking orders through Dhan, recording positions, and reconciling them with the broker. It needs its own plan, covering what a position is, the tables, error and retry handling, and the Dhan calls.

Since 2026-11-22 (see "Order" below), it starts as a **paper-mode position record**, planned together with the risk manager. Dhan orders come last. **Since 2026-12-29 they are live for the 5 EMA** (P5 in section 5); every other playbook stays on paper.

---

## 4. Smaller items from the same discussion

| Item | State |
|---|---|
| **Runbook scoring at the auction close.** [session-observation-runbook.md](session-observation-runbook.md) resolved a row at "the 15:25 close if none", which is the auction print. Scoring at the 15:10 close re-scores 3 of 17 rows: 11-16 from +0.38% to +0.10%, 11-19 from +0.99% to +0.94%, 11-20 from +1.07% to +1.01% | **done 2026-11-23** (Amar: "Yes, re-score"). The runbook now resolves at the 15:10 candle's close, and the 3 rows are re-scored with their old values in `notes`. Outcome and agreement are unchanged; row 13 stays `reversal` at +0.10% |
| **Index PDH/PDL can be auction prints** (17 of 76 sessions) | **done, live since 2026-12-20 19:27** (Amar: "Deploy tonight"). PDH/PDL are the previous day's high/low before 15:15 in `daily-market-sentiment` and `pattern-recorder` (rules v2.3). Kept as printed until then. Why: the future rarely traded at the auction price. **A 15:30 cut for sessions from 2026-12-07 is live since 2026-12-25 10:29 (Amar: "Deploy now"; rules v2.4).** See [the README](../daily-market-sentiment/README.md#pdh--pdl-without-the-closing-auction-2026-12-20) |
| **F&O trades to 15:40**, but every component stops at 15:30, so the futures' 15:30 / 15:35 bars are never stored | separate decision, not taken |
| Classifier and sentiment rows at 15:15 / 15:25, the poller's basis at 15:20 / 15:25 | cosmetic: nothing acts on them after 15:00. No change |
| [architecture.md](architecture.md#the-closing-auction-the-index-stops-at-1515) / [flow.md](flow.md) describing the freeze | **done 2026-12-21** |

## Order (decided by Amar 2026-11-22: "B: paper first")

Three orders were put to Amar:

- **A:** trade management with Dhan orders first, then the risk manager. This was the earlier proposal.
- **B:** one plan for both, with a paper-mode position record first.
- **C:** the risk manager first, on an interim position source that trade management would later replace.

He chose B:

1. **One plan covers both** trade management and the risk manager. It includes the replay that sets the limit numbers.
2. **First build: trade management's position record, in paper mode.**
   - A playbook's sent signal opens a position.
   - The playbook's exit strategy, or the risk manager, closes it.
   - Every exit is a Telegram message. No order is placed.
3. **The risk manager runs on that record.** It applies no new trade after 15:00, out at 15:15, the limits, and the database kill-switch flag.
4. **Last, each behind its own approval:** Dhan order placement, and Dhan's account kill switch. Both act on Amar's live account.

This section records the order only. The plan was written the same day, and section 5 holds the decisions taken under it: where the risk manager runs, the data model, the lots, the limits, and the trend playbook's exit rule (backlog item 5). What an exit does with a real Dhan order was settled with P5 (2026-12-29): the option is sold with a limit order that follows the price down until it is sold ([order-manager README](../order-manager/README.md#real-dhan-orders-for-the-5-ema)).

---

## 5. Paper positions + the risk manager: decided 2026-11-22, P1 + P2a + P2b + P3 live (2026-11-23), paper on the option deployed (2026-11-28)

**Amar's decisions, 2026-11-22.** The full plan with the options and their trade-offs is outside the repo, in the side-session notes: `paper-positions-risk-manager-plan-2026-11-22.md`, `p0-limits-findings-2026-11-22.md` and `p1-build-plan-2026-11-22.md`.

### What runs where

- **A new `risk-manager` Lambda, in front of strategy-manager:** pattern-recorder → risk-manager → strategy-manager → playbooks.
- It runs on **every** tick and alert:
  - it checks the kill switch and the open positions;
  - it stops duplicate entries;
  - it decides which function each playbook runs (entry or exit).
- **Kill switch on:** strategy-manager is not invoked, and the risk manager closes the open positions itself.
- **strategy-manager stays a pure router.** This replaces the 11-20 answers "runs only when a trade is open" and "the check is in strategy-manager".

### Who owns which rule

- **Hard rules are the risk manager's only:** no new trade after 15:00, and every trade out at 15:15. The sweep keeps its own 15:00 window and 15:15 step in its derivation as the alert register's record (Amar 2026-11-23), but the trade decision is the risk manager's: exit-only after 15:00, and the 15:15 close sent only on its time-exit instruction.
- **Strategy rules are the playbooks':** SL, target and exit conditions. The playbook closes the position.
- **15:15 is a "time exit" instruction.** The playbook applies its own SL / target on the 15:10 candle first, then closes the rest at the 15:10 close.

### One common order manager, its own Lambda

- **`order-manager`**, "like what we have in algo_trading app just dont save order directly save the position in position master". Its contract:
  - the playbooks decide, and hand each step over as one signal per synchronous call;
  - in paper mode no order is saved: the step updates `position_master`;
  - Dhan orders go through it later.
- **The playbook writes the message text**, and the order manager sends it only when the step is applied.
- **No extra limit check when an entry is written.** The risk manager's decision is the only limit check. Same-candle duplicates are stopped by the table's unique key.

### Data model, sizing and pricing

- **Data model:** `position_master`, after trading-algo's. One row per position, balance = remaining quantity. The sweep writes its order when it sends.
- **Lots:** **3 for both playbooks, 2 sold at T1, 1 at T2.** Each playbook's own rules say *when*:
  - sweep: T1 = the range midpoint;
  - trend: T1 = entry + 2R; the last lot takes stop-to-entry at 1R, the previous-candle trail and the time exit.
- **Quantities in units:** lots × the near-month NIFTY future's lot size, 65 at 2026-11-22, stored per position.
- **Paper fill at the signal:** the sweep's confirming-candle close; trend's trigger close.
- **Loss unit:** index points × lots — until 2026-11-28; since then option rupees (see "Paper on the option" below).

### Messages and the kill switch

- **A refused signal is still sent, marked REJECTED with the reason,** and is stored as `REFUSED`.
- **The DB kill switch resets each morning**, like Dhan's own switch.

### The limits

- **O1: max open 4, max 8 trades per day, daily loss 500 point-lots. Trend repeats allowed.**
- They come from the read-only replay over 87 sessions with the decided rules:
  - no limits: +5,248 point-lots, worst day −408, max drawdown −514;
  - every binding limit cost points, and none lowered the drawdown;
  - a daily-loss exit at 150–250 did harm;
  - O1 costs −7%.
- **In force since P3, 2026-11-23 18:42 IST:** one `risk_control` row (`set_at` 1795439523, kill switch off, 4 / 8 / 500). Plan: `p3-limits-plan-2026-11-23.md` in the side-session notes.
  - **What they count:**
    - max open counts OPEN positions only, not WATCHING, REFUSED or CLOSED;
    - max trades counts every non-REFUSED position of the session; a sweep re-entry is the same trade;
    - the daily loss is realised + marked at the newest index close.
  - **A binding limit means exit-only for every playbook.** A refused entry is still sent, headed REJECTED, and stored as REFUSED. A sweep re-entry ends the watch, even at 8/8, as P0 measured it.
  - **The newest row is the whole state.** A kill-switch row must carry the limits in force; the statements that do it are in the [risk-manager README](../risk-manager/README.md).
- **Since 2026-11-28 18:08 IST the daily loss is ₹20,000 on the paper option record**, replacing the 500 point-lots (row `set_at` 1795869514: 4 / 8 / NULL / 20000). Max open and max trades are unchanged.

### Paper on the option (decided + deployed 2026-11-28)

The P5 plan (Dhan orders) started on 2026-11-28 and stopped at the static-IP question: Amar, "no we are doing paper trading why do you want to place live order", then "Paper on the option". Live orders were parked until Amar resumed them on 2026-12-25; the earlier decisions below are kept.

**Decided, Amar 2026-11-28:**
- **The instrument:** "we need to take position in option not in future". **Buy only for now** ("selling we will do later"): a long buys the CE, a short buys the PE. Option selling is deferred, not dropped; it gets its own test.
- **The strike: "1 ITM"** — the CE one strike below ATM for a long, the PE one strike above for a short. Expiry: the nearest weekly; on its own expiry day, the next one.
- **The exits stay as they are, decided on the index.** Trend: 3 lots, 2 booked at T1, the last lot trails (Amar 2026-11-28: "2 lots on t1 and one trail"); the "1 lot at T1" variant measured below is not taken. The sweep keeps its own exits (it was not in the exits test: 6 trades).
- **The record:** a new table `algo.option_paper_position`, keyed to `position_id`, no foreign key to `instrument_master` (it cannot name a weekly contract).
- **The fill:** "live from dhan option price at that time" — the live price when order-manager applies the step.
- **The message:** one extra option line on each trade message that buys or sells the option.
- **A Dhan failure:** raises and retries the whole step.
- **The daily-loss limit: "Option rupees", "₹20,000"** — realised + open options at live prices, replacing the index 500 point-lots.

**Measured 2026-11-28, read-only, before deciding** (194 trades over 91 sessions 07-01..11-27 with O1, 188 trend + 6 sweep; the exits test varied the trend exits only; reports git-ignored in `pattern-recorder/replay/out/p5-dhan-orders-2026-11-28/`; charges at unverified rates):
- Futures instead of the index: −₹124k [95% −206k..−46k] — the basis swings ~36 points a day. Dropped.
- The bought ATM option, net of estimated charges (rates unverified): +₹170k, PF 1.65, max drawdown −₹31k (the index at the close +₹564k on the same trades). Options priced from Dhan's 1-minute rolling-option data; the stored option prices fall inside Dhan's 1-minute bar on 95.8% of 3,034 snapshots.
- Trend exits re-run on option prices: strike depth was the only robust gain: 1 ITM +₹36k over ATM [+14k..+62k], 2 ITM +₹67k [+21k..+120k], about the same drawdown. Exit variants on option prices: the live exits are near the best; stop to entry at 0.5R / 0.75R clearly worse; all 3 lots at T1 worse; 1 lot at T1 +₹21k [−0.5k..+51k], not taken.
- The rupee limit (1 ITM, net +₹206,497 with no limit): every limit under ₹20,000 costs money (₹5k −138k, ₹10k −86k, ₹15k −19k); ₹20,000 stops only 2026-10-28, at its own final result; the worst day with no limit −₹20,607.

**Built and deployed 2026-11-28 18:07–18:09 IST** (a Saturday; Amar "deploy now"): the migration, [order-manager](../order-manager/README.md) `0b6JDpBs…` with `OPTION_PAPER=on` from Mon 2026-11-30 00:00 IST, [risk-manager](../risk-manager/README.md) `hcXjKr4u…`, the new `risk_control` row. Both roles read `/algo/dhan/token`. Data reads only: no order API, so no static IP.

**First live session Mon 2026-11-30: ALL PASS** (the one-day runner, its F5 section; `report_1130.md` in the git-ignored `validation-2026-11-30/`). The first real Dhan reads and the risk manager's live path ran all day, with no error:
- **2 positions, 2 option rows, 4 fills.** Sweep SHORT 10:40: NIFTY 01DEC 25850 PE bought 119.90, sold 117.95 (EXIT 10:50), **₹−470.37** net of estimated charges. Trend LONG 12:50: NIFTY 01DEC 25850 CE bought 150.00, sold 196.50 (TIME EXIT 15:10), **₹+8,953.10**. Day **₹+8,482.73** (the index: +113.40 point-lots).
- **The fill vs the poller's stored price 13–16 s earlier:** ₹1.20–2.25 per unit.
- **The time per order-manager step** (all on a new connection): option buy 6.99 / 6.89 s, option sell 3.96 / 3.82 s, a step with no option (WATCH ENDED) 3.47 s. Messages still reached the phone 132–135 s after the candle closed.
- **risk-manager:** 76 decisions == the replay (75 exact, 1 alert / tick order). One Dhan quote was rate-limited (14:52:02) and the retry worked. The day's lowest option figure was ₹−470, far from ₹20,000.
- **The option fill is Dhan's price when order-manager runs**, about 2 minutes after the candle close (about 45 s since 2026-12-30 11:10) the index record uses, so the option result does not follow the index point for point: the sweep lost 11.2 index points (−₹2,184 on the index) but ₹−470 on the PE.

**Not yet exercised:** T1 (either playbook), the kill switch.

**The DAILY LOSS EXIT, first live Tue 2026-12-01 (weekly expiry), validated ALL PASS:** five trend shorts below the 15-min low; the 14:20 tick read ₹−19,730, the 14:25 tick (run 14:32) ₹−24,098 → both open shorts closed at 25921.60 and no entry for the rest of the day. **The day ended ₹−23,794**: the limit is checked once per 5-min tick, and the 14:15 short had been taken with ₹7,148 of room left. On expiry day the paper bought the NEXT expiry, which the poller does not store — the 10 fills and 32 rupee figures were checked against Dhan's 1-min candles instead (all consistent). 12-01 is kept as the negative-scenario day for validating changes (`validation-2026-11-30/neg_1201/`).

### The trend confidence score (record only, deployed 2026-12-01)

**Where it came from.** On 2026-11-30 the trend playbook entered at 12:50 (the PDH hold). Amar's read was that
12:00 was the trade: the 15-min structure was broken, the range broke out, and the swings made higher highs and
higher lows.
- **The market-structure entry, measured** (git-ignored `pattern-recorder/replay/out/market-structure-2026-11-30/`):
  - the rule: clear-swing HH + HL, a close beyond the swing high, a range-low stop, the live trend exits;
  - index: +4,119 point-lots over 115 sessions with the later-close version;
  - on the 1 ITM option: ₹+76,910, PF 1.24, a 90% range that crosses zero.
- **Amar then set what structure is for:** "its just a extra confirmation not the desider because structure can
  break anytime", and "it will give us confidence score for the trend so for now it is only fixed lot size but we can
  change that based on confidence score". The entry playbook was not built.

**Measured** (`pattern-recorder/replay/out/confidence-score-2026-11-30/`, git-ignored; the trend playbook's trades,
inputs at entry only):

| input | result on the 1 ITM option |
|---|---|
| structure agrees with the trade | ₹+2,138 a trade, PF 2.45 (77 trades from 21 Sep) vs ₹−313, PF 0.86 when mixed / none; the same on 199 trades from July — the one input that works |
| levels | only one broken was the weakest band; not clear |
| advance / decline (NIFTY 50 / 500, the last 15-min row) | no help; the NIFTY 500 read the wrong way (36 sessions only) |
| futures volume, the last 15 min to entry | no help |
| the pattern recorder's signals / candle shapes in the leg | no help; the any-candle shapes read the wrong way |

**Decided (Amar 2026-11-30 / 12-01):**
- the score lives in **risk-manager**, for every playbook ("yes in risk manager");
- it is built on **structure + levels** ("Yes, structure base");
- breadth, volume and patterns are **parked**, re-measured with more sessions after 2026-12-11 together with the
  options re-measure;
- **lots stay fixed at 3**;
- **build it record-only now** ("build righ away").

**Built and deployed 2026-12-01 08:52–08:54 IST**, before the session's first run (code 03e25ae):
- risk-manager works out the score per side on every run (−2..+2) and hands it to every playbook in `run`;
- trend and the sweep carry it on an entry made on that candle;
- order-manager stores it in `position_master.confidence` (migration
  [2026-12-01](../migrations/2026-12-01-position-confidence.sql)) and adds one line to the entry message;
- nothing else changes;
- checked offline: the whole chain on 11-27 / 11-30 identical apart from the score; == the measurement on 330 trades;
  no raise on 8,625 ticks;
- deploy log and rollbacks are in the [risk-manager](../risk-manager/README.md) and
  [order-manager](../order-manager/README.md) READMEs.

**Open:**
- how the score sets the lot size: a later decision, on the re-measured numbers;
- whether a falling score should cut or exit an open trade: not decided;
- the first live day's check: the one-day runner on 03e25ae.

### Lots by the daily-loss room (deployed 2026-12-02)

**Why:** 12-01 above. Amar 2026-12-02: "1" (block an entry the room cannot cover) → "we can adjust the lots as well right if it is going to fill" → **"Cut lots"** → "Cut lots, as built" → "deploy now".

**The rule** ([risk-manager README](../risk-manager/README.md)): room = ₹20,000 + the day's option result; a new entry or re-entry takes room // ₹2,392 lots, at most the playbook's 3; 0 = exit only; T1 then sells all but the last lot. ₹2,392 = ₹7,175 / 3, the p95 one-trade loss of 98 losing trades (91 simulated sessions, the 1 ITM option). It lives in `risk_control.loss_per_lot_rupees` (NULL = off). The DAILY LOSS EXIT at the limit is unchanged.

**Measured** (`pattern-recorder/replay/out/loss-room-2026-12-02/`, git-ignored; 93 days = 91 simulated + live 11-30 / 12-01), all in option rupees with the ₹20,000 limit:

| rule | total | trades changed | worst day | days past −₹20,000 |
|---|---|---|---|---|
| as before | +191,185 | – | −23,794 | 2 |
| **cut lots (deployed)** | **+195,448 (+4,263)** | 3, all losers | −22,070 | 1 |
| cut lots + reserve for open lots | +180,152 (−11,034) | 19 | −19,811 | 0 |
| refuse the entry (one-trade loss p95) | +4,392 on 91 sessions | 4 | | 0 of 91 |

Rejected on the way: the trade's nominal risk as its budget (the trend's stop line can be 270 points away — no trade has lost near that; −₹5.5k to −₹47k). The reserve variant stops every overshoot but cuts days that start down and recover (11-18 −₹13,930). **Not covered by design:** further loss on trades already open (12-01 still ends ≈ ₹−22,070).

**Deployed 2026-12-02 09:38:53–09:38:57 IST, during the session** (no position open; the risk manager not yet called that day): risk-manager `zQs9B+QN…`, strategy-manager `8EFZ9y+5…`, sweep `LEjjCOfb…`, trend `TNPmQWKJ…` (run v2; rollback versions 3 / 2 / 15 / 6 together), the migration, and the control row at 09:39:24 (4 / 8 / NULL / 20000 / 2392). order-manager unchanged. The runner gained section L (entry lots == the risk manager's max lots).

### One trade at a time (deployed 2026-12-05)

**Why:** on 12-03 the 12:25 trend short went in while the 12:00 short was still open; both bled to the DAILY LOSS EXIT. O1 (max open 4, "trend repeats allowed", 2026-11-22) allowed it, while the 11-20 design (point 4 above) had only the holding playbook run. Amar 2026-12-03: "it should run only playbook which has entered into trade" (not max open 1, not per side), "Yes, build it"; 2026-12-05 "Deploy now".

**The rule:** while any position is OPEN, or a sweep is WATCHING for its one re-entry, the risk manager routes only the holding playbook, on ticks, to manage that trade; an alert invokes no playbook; no new trade opens until the book is flat. The sweep never opens or rejects an idea late (only on its own entry candle's tick). The limits still apply on top.

**Measured** (91 sessions, the 1 ITM option, vs the cut-lots rule): **-₹109,994** [-214k, -15k], 54 entries skipped (26 won, 23 lost); worst day -18.4k -> -10.9k; max drawdown -31.2k -> -25.8k. Amar accepted the cost. Live days replayed 11-25..12-03: changed 11-25, 11-27 (4 of 6), 12-01 (13:45), 12-03 (12:25).

**Deployed Sat 2026-12-05 15:09 IST:** risk-manager `rCP+lkWq…` + sweep `e4aCxyFT…` (rollback versions 4 / 16 together); no migration, no control row. Runner section H. First live run Mon 2026-12-07. **Replaced 2026-12-12 by one open trade per playbook (below).**

### One open trade per playbook (deployed 2026-12-12)

**Why:** Amar 2026-12-12: "some time both entries are valid and because of open trade we cannot enter in another playbook and it hit sl for open position and we left out with loss" -> "yes measure one open trade per playbook" (not the switch - closing the open trade when the other playbook fires) -> "we are going to implement that" -> "ok then go ahead".

**The rule:** each playbook has its own slot. A playbook with a position OPEN (or a sweep WATCHING for its one re-entry) manages it and opens no other - the trend never stacks trend trades, so the 12-03 case stays blocked. The other playbook still runs and may open its own, so a trend trade and a sweep trade can be open together (in practice on opposite sides of the same level). Neither closes the other's trade. The limits cover both together; the second trade's lots do not set aside the first trade's distance to its stop - the ₹20,000 DAILY LOSS EXIT closes both.

**Measured** (whole chain, 18 clean sessions + 10 live days): only 11-25 changes - the trend's 10:25 long, blocked under the old rule only because the sweep was watching, +₹12,532 on the option; the live days identical (the sweep found no setup while the trend held). Clean: worst day -6,545 -> -3,766, drawdown -10,106 -> -3,766, losing days 7 -> 6. No replayed session had both open at once; that case was tested directly (risk-manager README).

**Deployed Sat 2026-12-12 19:39 IST:** risk-manager `kLkaNbe5…` only (rollback version 6 = `9gCgIbkB…`); no migration, no control row, the run block still v2. Runner section H judges it per playbook. First live run Mon 2026-12-14.

### The trend's early protect (deployed 2026-12-05)

**Why:** on 12-03 the 12:00 trend short (R = 199 pts: entered 185 pts beyond the stop line) went 57 pts its way, the move failed at 13:00-13:05 and it bled to the loss limit; the stop to entry waited for +1R. Amar: "if market move one way then the nearest swing or entry point" (not a swing-break exit, which measured about flat).

**The rule:** once price has moved 1.5 x the session's average 5-min candle its way, the stop moves to entry; until +1R it then moves to each newer clear swing nearer to price (the 11-28 definition); a touch exits. From +1R the live trail. `EARLY_PROTECT_K` in the trend's config (off = before).

**Measured** on top of one trade at a time (91 sessions, the 1 ITM option): +₹22,970 [95% +2,933, +54,349], 5 days better / 1 worse; live 11-30 -₹5,968 (a long cut at a swing), 12-03 +₹9,035 (out at entry at 13:00); ≈ +₹26,037 over 95 days. k 1.0 -₹25,490, 1.25 identical, 1.75 +₹4,578; entry-only (no swing part) ≈ +₹23,369. Two days carry most of it (10-15, 12-03).

**Deployed Sat 2026-12-05 15:35 IST:** strategy-trend-pullback `wfjjQNt1…` (rollback version 7). Tested: off == the old code and 1.5 == the measured rule on 217 trades; the chain replay 11-25..12-04 changes trades only on 11-30 and 12-03. Runner section X. First live run Mon 2026-12-07.

### VWAP entry check + lots by the confidence score (deployed 2026-12-09)

**Why:** the 12-08 13:40 trend long was taken below VWAP on a day of lower lows (−₹15,298 on the index). Amar: "add vwap check to trend entry ... in both index as well as future use vwamp and allocate it in confidance score as well"; lots "low agains the odd trade is 1 lot netral will have 2 full confidance will have 3 lots" ("Option 2").

**The rule:** pattern-recorder hands every candle with the index's and the near-month future's session VWAP. The trend stands down unless its trigger candle closes beyond VWAP on both (above for a long). The score = structure + levels + VWAP (−3..+3); its lots (+3 → 3, 0..+2 → 2, below 0 → 1) size the trend's entry, still cut by the daily-loss room. The sweep keeps 3 lots.

**Measured, losses first, clean data only** (from 2026-11-01; Amar: "we need to focus on lossess not on profit how much wrong we can go profit is secondary"): 18 sessions 11-02..11-27 (option ₹) max drawdown −10,106 vs −11,816, worst day −6,545 vs −7,255, worst trade −6,545 vs −8,851, total +53,573 vs +70,507; 7 live days 11-30..12-08 (index ₹) drawdown −7,468 vs −25,574, worst day −6,266 vs −14,800, total −7,137 vs −24,911. Small samples.

**Deployed 2026-12-09 17:51 IST** (Amar "Yes, deploy", after the close): pattern-recorder `K+UvjoKq…`, risk-manager `9gCgIbkB…`, strategy-trend-pullback `r5wmb68y…`, order-manager `/NbCNtDU…`, in that order; rollback versions 4 / 5 / 8 / 4, in reverse order. Runner sections V and L. First live run Thu 2026-12-10.

### Trend and sweep off on expiry days (deployed 2026-12-26)

**Why:** Amar 2026-12-26, after the expiry-day numbers in the price-behaviour journal: "we will do one thing we will disable sweep and trend playbook on expiry keep 5ema for now and we will introduce new playbook for expiry trades only" -> "Yes, deploy it".

**The rule** ([risk-manager README](../risk-manager/README.md)): on the day the nearest option contract expires (the stored `near_expiry_ts`, never the weekday) the risk manager gives the trend and the sweep no run. The 5 EMA short and every limit stay as they are.

**Measured, losses first** (whole-chain replay, 37 sessions 11-02..12-24, 8 of them expiry days, today's rules, option ₹): worst day −11,463 -> −9,828, drawdown −25,631 -> −17,461, losing days 16 -> 16, total +77,829 -> +70,239. It is a loss cut that costs some profit, not proof that the trend fails on expiry: its gap to other days, October to December, would come by luck about 25% of the time. The sweep took no trade on any of the 12 expiry days since 2026-10-01.

**Deployed Sat 2026-12-26 18:10 IST:** risk-manager `j0QI9Mk6…` only (rollback version 10 = `UkeBz+kS…`); no setting, migration or control row. Runner sections H2 and H4. First expiry day live Tue 2026-12-29.

**The playbook for expiry days only is built since:** [strategy-gamma-blast](../strategy-gamma-blast/README.md), Amar's rules of 2026-12-29, on paper since that evening; first expiry day Tue 2027-01-05. `order-manager` takes the contract that expires that day from it by name.

### Real Dhan orders for the 5 EMA (deployed 2026-12-29)

**Decided, Amar:** resumed 2026-12-25; one small EC2 server used only as the fixed address, code and trading logic stay on Lambda
(2026-12-28); "so 5 ema signal will trigger the real order no paper trading order", "no shadow mode make 5 ema live" (2026-12-29).

**Built:** the order server (2026-12-28 21:18), `order_master`, the real-order path in `order-manager` (21:24) and
`dhan-order-sender` (21:20). Amar switched it on at 22:27 IST. Since 23:15 a buy is priced at the ask and a sale at the bid (Amar: "Use ask and bid"). The rules and limits are the paper ones, 1 lot. The path is in
[architecture.md](architecture.md#how-a-real-order-reaches-dhan), the switch, the checks and the known limits in the
[order-manager README](../order-manager/README.md#real-dhan-orders-for-the-5-ema).

**Proven Wed 2026-12-30:** the first real buy (09:52) and sale (09:57), both filled in seconds at the limit price or better.

**Since 2026-12-31 16:50 IST the 5 EMA trades Amar's own rule** ([strategy-five-ema-short](../strategy-five-ema-short/README.md)): entries 09:40 to 12:00, the SL trails, no target. A real trade's SL
moves in our record only; an SL order waiting at Dhan is not built.

**Possible later:** entries on the 09:20 to 09:35 candles. The 5-minute chain hands its first candle over at 09:40, so that needs its own plan
(Amar 2026-12-31: "Build from 9:40").

### Build order

| Phase | What | State |
|---|---|---|
| P0 | the limits replay | **done** 2026-11-22 |
| **P1** | `algo.position_master` ([migration](../migrations/2026-11-22-position-master.sql)) + [`order-manager`](../order-manager/README.md), paper mode | **deployed 2026-11-22 21:16 IST**, called by nothing until P2a (22:16 that day). Offline tests, the Neon temp-table test and a dry-run smoke all passed |
| P2a | the sweep records every entered trade through `order-manager` (trend moved into P2b), its own messages unchanged | **deployed 2026-11-22 22:16 IST** (sweep `6+z2tBAr…`). Its two-session live check was skipped: no sweep trade ran through it before P2b, on Amar's call |
| P2b | `risk-manager` (with `risk_control`), the context v4 `run` decision, trend exit mode with the decided rule, time / forced exits, REJECTED signals, every trade message through `order-manager` (the sweep's own 15:00 / 15:15 kept as the register's record) | **live 2026-11-23 17:22 IST**, deployed after the close; first session Wed 2026-11-25. Offline: whole-chain replay on 87 sessions = P0 (161 positions, 5,248.11 point-lots; O1 4,901.89), 29/29 mutations caught; the smoke on 11-23's final tick sent nothing. Deploy log + rollbacks in the [risk-manager README](../risk-manager/README.md) |
| P3 | the O1 limits into `risk_control` | **in force 2026-11-23 18:42 IST** (Amar: "Approve P3, insert O1 now"): one row, no code change, no deploy; first session Wed 2026-11-25. Before it: the O1 chain re-run on the deployed code = 4,901.89 point-lots, 4 REFUSED (all trend: 10-27 max trades, 11-02 max open). After it: the live row through risk-manager's own rules offline, 14/14 |
| Option paper | the paper 1 ITM option in `option_paper_position` (order-manager), the ₹20,000 option-rupee daily loss (risk-manager) | **deployed 2026-11-28 18:08 IST; live since Mon 2026-11-30** (first day ALL PASS: 2 option rows, ₹+8,482.73; buy step ~7 s). Offline tests ALL PASS (10/10 mutations); the 11 live positions of 11-25..11-27 = the measured 1 ITM, 11/11; the Neon temp-table test passed; switch-off == the previous code on 14 steps |
| **P5** | Dhan order placement, for the 5 EMA only | **deployed 2026-12-29 21:24 IST, on since 22:27 IST** (parked 2026-11-28 to 12-25). Dhan takes orders from one registered address, so one small EC2 server holds it (no NAT gateway). **It acts on the live account.** The trend, the sweep and the gamma blast stay on paper |
| P6 | Dhan's kill switch | not built. Its own plan + approval; **it acts on the live account** |

### Measured at the P1 deploy, open to decide

- **A warm `order-manager` call takes ~1.5 s** (a fresh Neon TLS connection each call), so each step's message will arrive about 1.5 s later than today. Reusing the connection would cut that.
- **Memory is 100 of 128 MB.**

### Measured at the P2b deploy (2026-11-23), open to decide

- **Keeping the connection cut a warm `order-manager` call only to 1.33 s** (from 1.55 s). The handshake was not most of it: the rest is per-statement round trips to Neon in Singapore. 256 MB since P2b; 100 MB used.
- **`risk-manager` adds ~2.5 s per tick** before strategy-manager (a new connection each call; none kept there).
- **So a sweep message now reaches the phone about 4 s later than under P2a** (risk-manager ~2.5 s + order-manager ~1.3 s). Open: whether that is worth chasing (a kept connection in risk-manager too, fewer statements per call).
