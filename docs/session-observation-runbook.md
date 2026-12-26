# Daily session-observation runbook

← [Back to root README](../README.md) · [CLAUDE.md](../CLAUDE.md)

**Trigger.** When Amar shares a session chart/screenshot and names a trade or pattern
(or asks to "log today's session"), follow this file end to end. This is the standing
manual workflow for the observation-only phase — validate what Amar spotted against
captured data + futures OI, then hand-log it to `algo.session_observations`.

**Phase.** Observation-only. Nothing is auto-traded.
- A pattern-detector Lambda is deployed but **log-only** (writes no table); we still
  hand-log observations here.
- Its v2, `pattern-recorder` (live since 2026-11-06), records candle
  patterns at levels to `algo.pattern_events`. That is **the machine's** read,
  useful as a cross-check in step 4.
- The sweep playbook records its own alert register to `algo.playbook_alerts` (live since
  2026-11-14 22:01): every level it watched, each touch, and whether it was entered,
  blocked, missed, invalid or ended. That is **the machine's alert → entry read** — compare
  Amar's marked candles with it (query 3).
- `session_observations` is hand-curated ground truth. No function may ever write it.
Deep lineage is in the memory note `pattern-detector-futures-oi-design`.

---

## Hard rules

- **Neon project `nameless-mountain-15353651`, database `Algo`, schema `algo`, branch
  `production` (default).** Confirm the project id before any SQL — a second Neon project
  has clashing table names. Use the Neon MCP `run_sql`.
- **Every time value is epoch seconds** (bigint). Convert with
  `to_timestamp(ts) AT TIME ZONE 'Asia/Kolkata'`. No timezone columns.
- **Don't decide alone** (CLAUDE.md §0). Surface `pattern_type` / entry model / resolution
  point / `signal_agreement` as judgment calls and get Amar's confirmation **before** INSERT.

## Instruments

- **Index:** `security_id '13'`, `instrument_type 'INDEX'` (NIFTY 50).
- **Active future:** read `intraday_fno_data.fut_security_id` from the latest snapshot —
  it **rolls at monthly expiry**, so never hardcode. (Was `68407` = NIFTY-SEP2026-FUT.)
  In `candle_5min` it is that `security_id`; Dhan segment `NSE_FNO`, instrument `FUTIDX`.

## Where the data is (post schema-split)

| Table | Grain | Holds |
|---|---|---|
| `algo.candle_5min` | 5-min | OHLCV per `(security_id, instrument_type, candle_ts)`. **No OI column.** |
| `algo.intraday_fno_data` | 15-min | `fut_price`, `fut_oi`, `fut_oi_change_pct`, `basis`, `near_pcr_oi`, `near_pe/ce_oi_change_pct`, `orb_high/low`, `day_high/low`, `near_max_oi_call/put`, `near_max_pain`, `sma*`, `rsi`, `vix`, `fut_security_id`. |
| `algo.intraday_sentiments` | 15-min | `buildup`, `regime`, `structure`, `volatility`, `swing_high/low`, `day_trend` (bias and score dropped 2026-11-19). |
| `algo.daily_market_sentiment` | daily | previous-day levels (`pd_high`/`pd_low`) when needed. Rows written from 2026-12-21 on (trade_date 2026-12-18 onward) leave out the closing auction, so they can differ from the daily chart; earlier rows hold the printed high / low. |
| `algo.playbook_alerts` | per alert | the sweep playbook's alert register — alert candle, touches, status, entry candle (query 3). |
| `algo.session_observations` | per event | **write target** (see schema below). |

`buildup` and `fut_oi` live in **different** tables — join them. The 15-min snapshot grid
runs **09:45 → 15:25** (24/day, post-retime); candles are 5-min.

`session_observations` columns: `security_id, instrument_type, event_ts,
nearest_snapshot_ts, pattern_type, price_at_event, resolved_ts, resolved_price,
forward_return_pct, outcome, signal_agreement, notes, created_at, alert_ts, entry_ts,
entry_price, marked_direction, marked_entry_ts, marked_entry_price, marked_stop_price,
marked_target_price, marked_result, marked_labels`. PK `(security_id, instrument_type, event_ts,
pattern_type)`. `outcome IN (reversal|continuation|no_signal)`. `signal_agreement IN
(confirmed|contradicted|no_data)` or NULL. `entry_ts >= alert_ts` when both are set (added
2026-11-14, `migrations/2026-11-14-session-observations-marking.sql`). The `marked_*` columns
(added 2026-12-09, `migrations/2026-12-09-session-observations-marked.sql`) hold Amar's own chart
marks - see "Amar's chart marks" below.

## Pull queries (replace `DATE`, e.g. `2026-09-22`; `<FUT_ID>` from query 1)

**1) Joined 15-min snapshots — levels + OI + buildup + regime:**

    SELECT to_char(to_timestamp(f.snapshot_ts) AT TIME ZONE 'Asia/Kolkata','HH24:MI') t,
      f.snapshot_ts, f.fut_security_id, f.fut_price, f.fut_oi, f.fut_oi_change_pct,
      f.basis, s.buildup, f.near_pcr_oi, f.near_pe_oi_change_pct, f.near_ce_oi_change_pct,
      f.spot, s.regime, s.day_trend, f.orb_high, f.orb_low, f.day_high, f.day_low,
      f.near_max_oi_call, f.near_max_oi_put, f.near_max_pain, s.swing_high, s.swing_low
    FROM algo.intraday_fno_data f
    LEFT JOIN algo.intraday_sentiments s USING (security_id, instrument_type, snapshot_ts)
    WHERE to_timestamp(f.snapshot_ts) AT TIME ZONE 'Asia/Kolkata' >= 'DATE'::date
      AND to_timestamp(f.snapshot_ts) AT TIME ZONE 'Asia/Kolkata' <  'DATE'::date + 1
    ORDER BY f.snapshot_ts;

**2) 5-min candles (index + future) for the event window:**

    SELECT security_id, to_char(to_timestamp(candle_ts) AT TIME ZONE 'Asia/Kolkata','HH24:MI') t,
      open, high, low, close, volume
    FROM algo.candle_5min
    WHERE security_id IN ('13','<FUT_ID>')
      AND to_timestamp(candle_ts) AT TIME ZONE 'Asia/Kolkata' BETWEEN 'DATE HH:MM' AND 'DATE HH:MM'
    ORDER BY candle_ts, security_id;

**3) The sweep playbook's alert register for the day** (`logic` is `new` only since 2026-11-19; candle times are STARTS):

    SELECT logic, level_name, side, level_price,
      to_char(to_timestamp(alert_ts) AT TIME ZONE 'Asia/Kolkata','HH24:MI') alert_candle, touches,
      status, to_char(to_timestamp(status_ts) AT TIME ZONE 'Asia/Kolkata','HH24:MI') status_candle,
      direction, to_char(to_timestamp(entry_ts) AT TIME ZONE 'Asia/Kolkata','HH24:MI') entry_candle,
      entry_price, t1_price, outcome, steps, reason, touch_log
    FROM algo.playbook_alerts
    WHERE security_id = '13' AND instrument_type = 'INDEX'
      AND session_start = extract(epoch FROM ('DATE'::date::timestamp AT TIME ZONE 'Asia/Kolkata'))::bigint
    ORDER BY alert_ts, logic;

Since 2026-11-22 a sweep trade is 3 lots, and 2 of them are booked at `t1_price`, the 15-min range
midpoint. `steps` shows that as a `T1 REACHED` step. `outcome` is then the last lot's end: `TARGET REACHED`
means the last lot reached T2.

`touch_log` says, per touch, why the playbook did or did not enter. Read it next to Amar's chart;
there is no fixed matching window — say in `notes` which register row (if any) is the same alert,
and where the two disagree.

## Analysis method — the "two-clock" read

For each pattern Amar flags, characterize **both clocks**:

- **Same-tick clock — future 5-min price + VOLUME.** A climax / collapse / divergence in the
  **future's traded volume** marks the turn on the same candle price turns, usually cleaner
  than the index. This is the reliable same-tick tell.
- **Lagging clock — futures `buildup` / OI on the 15-min grid.**
  - **Reversals:** futures `buildup` typically confirms **one 15-min tick late** (SHORT_BUILDUP
    at a low → LONG_BUILDUP next tick; SHORT_COVERING at a top → LONG_UNWINDING next tick).
    Bottoms are sometimes confirmed only by **option OI** (PCR collapse / PE unwind), not
    futures buildup — weigh futures buildup + option PCR + futures volume together.
  - **Continuations (breakouts):** OI usually agrees **same-tick** (no lag); note whether the
    move is short-covering (falling OI, rising PCR) vs fresh long-buildup — covering-driven
    moves tend to fade.

**Level proximity.** A pattern matters near a real level: `orb_high/low`, `day_high/low`,
`pd_high/pd_low`, `near_max_oi_call/put`, `near_max_pain`, `swing_high/low`. "Near" has **no
fixed threshold** (deliberately unset — same posture as `BUILDUP_EPSILON_PCT` / the RSI-weight
deferral): **annotate the nearest level + distance** in the note, don't hard-drop.

## Filling the row

- `event_ts` — the machine's entry candle when a playbook entered (as row 17); otherwise the 5-min
  candle where the pattern triggered (epoch).
- `nearest_snapshot_ts` — the 15-min snapshot that best reflects the event state.
- `price_at_event` — index **close** of the event candle (the machine's entry price when it entered).
- `resolved_ts` / `resolved_price` — **data-driven, not a fixed window**: the leg resolves at the
  next reversal / leg-end on the same session, or the **15:10 candle's close** if none. Intraday
  only. That close is the 15:15 price, when every trade is out. (From 2026-08-03 to 2026-12-04 the
  index was also frozen after it by NSE's closing auction; since 2026-12-07 it trades on.) A leg never
  resolves on the 15:15, 15:20 or 15:25 candle. Rows 13, 16 and 17 were re-scored to this rule on
  2026-11-23 (Amar); their old 15:25 values are in their `notes`.
- `forward_return_pct` = `(resolved_price - price_at_event) / price_at_event * 100`.
- `outcome` — what price **did** (`reversal|continuation|no_signal`).
- `signal_agreement` — did the stored `buildup`/PCR/OI **at `nearest_snapshot_ts`** agree with the
  outcome (`confirmed|contradicted|no_data`)? Use the state **at the nearest snapshot** for the
  label (keeps rows comparable); put any +1-tick flip in `notes`. `no_data` before 09:45.
- `alert_ts` / `entry_ts` / `entry_price` — **the machine's values, not Amar's marks** (Amar,
  2026-11-20: his chart is a high-level setup, not exact marks). Candles as their **START** epoch
  (the same convention as `candle_5min.candle_ts` and `algo.playbook_alerts`):
  - `alert_ts` — the candle of the machine's first record of the setup: the sweep register's
    `alert_ts` for a sweep, otherwise the `pattern_events` row that first recorded it (the break,
    the touch), sent or not.
  - `entry_ts` / `entry_price` — the playbook's entry: the sweep register's `entry_ts` /
    `entry_price`, or the trend playbook candidate's trigger candle and its index close. The
    one-day validation report (sections D–F) lists both.
  - NULL when the machine recorded / entered nothing — say so in `notes`; the miss is the finding.
    On an **expiry day since 2026-12-26** the sweep and trend playbooks do not run (risk-manager), so the sweep
    register is empty by design: note "playbook off, expiry day", not a miss.
  - Amar's own chart marks (his box: entry, stop, target, and every label) go in the `marked_*`
    columns - see "Amar's chart marks" below - not in these three.
  - Rows 12–16 (2026-11-16 → 11-19) hold Amar's own marks, from before this change; row 17
    (2026-11-20) on holds the machine's.
- `notes` — the full two-clock read, levels + distances, raw numbers, any live
  pattern-detector cross-check, where the machine's alert / entry came from and how it compares
  with Amar's chart, and the sweep register (query 3).

## Amar's chart marks (since 2026-12-09)

Amar, 2026-12-09: the system is to be aligned with **his labelled trades**. The checks that pick
a trade out (OI and volume first) are found from his marks - the winners and the trades he marks
as failed - and the machine should then enter near his entry, not exactly on it. So every mark on
the day's screenshot is logged, not only the pattern.

- **Read every mark on the screenshot** before writing the row:
  - each trade box: long / short, entry, stop, target, from the axis labels (say "approximate"
    in `notes` where a label is missing or hidden in a stack of labels);
  - arrows and text on candles (alert candle, entry, exit, fail, ...), zones (alert zone), lines
    (15-min high / low, PDH / PDL, liquidity, support, psychological level), free-text notes;
  - the indicator legend (VWAP, MAs, EMA) only when it belongs to that day: the legend shows
    the newest bar, so an older day scrolled into view shows the newer day's values.
- **One row per trade box - winners AND failed trades.** A failed trade is a negative case: the
  checks must stay off it. Amar marks failed trades himself.
- **The columns:**
  - `marked_direction` - `long` | `short`;
  - `marked_entry_ts` - the 5-min candle his entry price trades in, where his box starts
    (START epoch);
  - `marked_entry_price` / `marked_stop_price` / `marked_target_price` - his box; the table
    refuses a stop or a target on the wrong side of the entry;
  - `marked_result` - `success` | `failed`, his label. When he has written none, read his box
    against the index candles (which edge traded first, up to the 15:10 candle) and say so in
    `notes`;
  - `marked_labels` - every other mark, a JSON array of `{label, kind, ts | from_ts + to_ts,
    price | low + high}`; `kind` is `candle | zone | line | exit | indicator | note`; candles as
    START epochs; `"approx": true` where the price is read off the axis between labels.
  - End `notes` with a `MARKED COLUMNS` line naming the source (the screenshot, or the notes).
- A chart with lines but no trade box still gets its row; the box columns stay NULL.
- **Identification check, every session.** Once the identification checks exist (being measured
  from the logged rows since 2026-12-09), report for the day:
  - did they pick out each of Amar's winning trades, and how near his entry (points, candles);
  - did they stay off his failed trades;
  - what else they fired on, and what those trades did (losses first).

  Until then, write in `notes` the OI and volume state at his entry candle and the 2-3 candles
  before it: the future's 5-min volume against the same clock candle's normal, the 5-min futures
  OI change (`algo.fno_5m_snapshot.fut_bar_oi_change`), the 15-min OI label and PCR, VWAP, and the
  distance to the nearest level.
- Report to Amar in short, simple lists.

## Pattern vocabulary logged so far

- **Reversals:** `evening_star`, `double_top`, `double_bottom`, `breakout_fade_reclaim` (incl.
  downside failed-breakdown reclaim), `orb_breakout_fade_reclaim`, `orb_liquidity_sweep`
  (side-agnostic; side in notes).
- **Continuation:** `orb_breakout_retest`, `pd_breakout_retest`, `orb_breakout` (side-agnostic; side in notes).
  Amar's split (2026-11-25), once price breaks the level:
  - it keeps moving away → wait for the retracement, entry on the retest = `orb_breakout_retest`;
  - it spends some time near the level, then breaks out → entry after the breakout candle = `orb_breakout`
    (first logged 2026-11-25, row 19).
  `orb_breakout` is a logged name only, not a trading rule: entering on the breakout close was measured on 100
  sessions on 2026-11-25 (no consistent edge; losing in Jun–Aug on every reading) and Amar kept the current trend
  rule, which enters on the hold after a break (`pattern-recorder/replay/out/orb-breakout-2026-11-25/`).

Introduce a new `pattern_type` only with Amar's sign-off.

**These are hand-logged names, not v2's families.**
- `pattern_events` (pattern-recorder) uses R1 rejection / R2 sweep / C1 break / C2 retest,
  with subtypes and double/triple labels.
- `pattern-recorder/v2-pattern-definitions.md` (section 10) maps each logged row onto them.
- Keep logging in the vocabulary above. Don't rename rows to v2 families.

## Optional — Dhan REST cross-check (raw 5-min OI, not stored in the DB)

Only when Amar asks or the OI read is ambiguous. The token **expires** — ask Amar for a fresh
access token. Direct REST (not the Dhan MCP, per Amar's preference):

    POST https://api.dhan.co/v2/charts/intraday
    header: access-token: <token>
    body (future): {"securityId":"<FUT_ID>","exchangeSegment":"NSE_FNO","instrument":"FUTIDX",
                    "interval":"5","oi":true,"fromDate":"DATE","toDate":"DATE+1"}
    body (index):  {"securityId":"13","exchangeSegment":"IDX_I","instrument":"INDEX",
                    "interval":"5","oi":false,"fromDate":"DATE","toDate":"DATE+1"}

Response arrays: `open/high/low/close/volume/timestamp/open_interest`; timestamps epoch, IST =
`+19800s`. Use per-candle `dOI` to distinguish shorts-pressing-the-low from short-covering thrusts.

## Workflow for a session

1. Amar attaches the chart and says which trade(s)/pattern(s) he saw - winners and failed ones.
   Read every mark on it ("Amar's chart marks").
2. Confirm the Neon project id; run queries 1 & 2 for today; confirm the active `fut_security_id`.
3. Two-clock read + level proximity for each pattern.
4. Cross-check the live pattern-detector's decision if useful, and, once pattern-recorder is
   live, what v2 recorded around the event: `algo.pattern_events` for that day,
   `trigger_ts` within ~15 min of `event_ts`. Run query 3, and take the machine's alert / entry
   from the sweep register or the trend playbook's candidate.
5. Identification check ("Amar's chart marks"): did the checks pick out his trades, near his
   entry, and stay off his failed ones.
6. **Check every number** in the draft against the data (candles, OI, register) **before**
   asking - not after the INSERT.
7. **Propose** the `session_observations` row(s), values filled (the `marked_*` columns too), and
   **surface the judgment calls** (pattern_type name, entry/event candle, resolution point,
   signal_agreement, `marked_result` when Amar wrote none, and which machine record the alert /
   entry values came from).
8. On Amar's OK, INSERT; then update the memory note `pattern-detector-futures-oi-design` with
   the session's result and the new row count.

## State so far

`session_observations` has **19 rows**, all NIFTY INDEX, counted 2026-12-12:
- 1× 2026-11-04, 2× 2026-11-13, 2× 2026-11-16, 1× 2026-11-17, 1× 2026-11-18, 1× 2026-11-19,
  1× 2026-11-20, 1× 2026-11-23, 1× 2026-11-25, 2× 2026-11-26, 1× 2026-11-27, 2× 2026-12-09,
  1× 2026-12-10, 2× 2026-12-11;
- the 8 rows before 2026-11-01 (4× 09-17, 2× 09-18, 1× 09-21, 1× 10-30) were **deleted 2026-12-09** on Amar's
  word under the clean-data rule (validate only on sessions from 2026-11-01). They were judged on 15-min data
  only (except 10-30), with no stored day trend and no machine values. Row numbers below and in older notes
  counted them: old row N = row N-8 now;
- verified against Dhan REST where noted;
- the first 3 carry no `alert_ts` / `entry_ts` / `entry_price` (the columns were added
  2026-11-14; nothing was backfilled); rows 4–8 carry Amar's own marks; rows 9–19 carry the
  machine's values (rows 10, 13, 15 and 16 have a NULL entry: the machine missed them; row 18's NULL
  entry is a failed trade the machine stayed out of);
- the `marked_*` columns were backfilled on all 16 rows on 2026-12-09 from Amar's screenshots and the
  rows' notes: 15 trade boxes (11-04 has lines only), `marked_result` 13 success / 2 failed (row 2, the
  11-13 09:55 sweep short, stop first; row 12, the 11-26 11:35 retest long, stop first), read from
  his boxes against the candles; each row's notes end with a `MARKED COLUMNS` line naming its source;
- row 17 (2026-12-10 `orb_breakout` short) is the first logged with its `marked_*` columns filled at
  insert; the trend playbook entered it one candle after Amar;
- rows 18–19 (2026-12-11): row 18 is a short on a failed retest back under the 15-min high that hit
  its stop first; no playbook shorts a fade back inside the range on a no-trend tick, so the machine
  stayed out. Row 19 is an `orb_breakout` long that reached its 1:2 target; the trend playbook was
  already long from 6 candles (30 min) earlier. Across rows 2–19 `marked_result` is now 15 success /
  3 failed (rows 2, 12 and 18).

Standing plan: keep hand-logging each session until the rules are clear enough to automate.
- The detector is deployed log-only.
- Its v2 recorder is live and is checked against these rows: 7 of the first 9 matched in the
  replay (`pattern-recorder/v2-phase-a-replay.md`; most of those 9 were among the rows deleted 2026-12-09).
