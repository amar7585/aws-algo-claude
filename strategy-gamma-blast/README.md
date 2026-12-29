# strategy-gamma-blast

← [Back to root README](../README.md) · [Architecture](../docs/architecture.md) · [Components](../docs/components.md)

The expiry-day gamma blast: on the day an option expires, buy the ATM call or put when its price jumps 20% in one minute.
Option prices only. No chart, no index level, no candle.

| | |
|---|---|
| Status | **LIVE on paper since Tue 2026-12-29 22:30 IST** (Amar: "deploy now we will test after next expiry"). First expiry day: Tue 2027-01-05. Nothing has traded yet |
| Entry point | `handler.lambda_handler` |
| Runtime | Python 3.14, x86_64, zip, 8 modules; layers `neon-db-driver:1` + `neon-access:1`; 120 s, 256 MB |
| Trigger | its own three EventBridge schedules, once a minute 13:59 to 15:19 IST, Mon to Fri (below) |
| Reads | `near_expiry_ts` in `algo.intraday_fno_data`; its own trades; Dhan: the option chain once, then one quote a minute |
| Writes | `algo.option_1m` ([schema.sql](schema.sql)); the trades are written by `order-manager` |
| Environment | `MODE` = `off` (default) / `rehearse` / `paper` |
| Roles | its own pair ([iam/](iam/)): `strategy-gamma-blast-role` and `EventBridge-Scheduler-strategy-gamma-blast` |

## The rules (Amar, 2026-12-29)

1. **Day:** only the day the contract expires, from the stored expiry date and never from the weekday.
2. **Window:** prices from 14:00. First buy possible at 14:01, no buy from 15:00, out at 15:15.
3. **Entry:** the ATM option is +20% or more against one minute before. The strike is the ATM of the minute before. The call and
   the put are both watched; if both jump, the bigger jump is bought.
4. **Stop:** a one-minute check finds the price below where the jump began.
5. **Size:** 1 lot, one trade open at a time.
6. **Again:** after a sale a new jump can be bought from the 2nd check on, not on the next one (`CHECKS_AFTER_EXIT = 2`, as in
   the test that gave the 21 trades).

It holds no daily limit itself. It asks the risk manager before every buy and every minute while it holds: kill switch, daily
loss, trades a day, open trades.

## Checked 2026-12-29

- Nine expiry days (2026-11-03 to 12-29), minute by minute with the real code of this function, `risk-manager` and
  `order-manager`: the same 21 trades as the first test. 13 lost, worst day ₹-2,574, total ₹+5,026 after estimated charges and
  before the buy / sell price gap; without the best day ₹+1,893. Nine days are few: the paper days decide.
- Buying on the very next check after a sale: 23 trades, 15 lost, ₹+2,986, without the best day ₹-146.
- The whole system on 36 past days, with and without the change: the other playbooks' trades and messages are identical.
- 62 failure cases; 30 deliberate code faults, all noticed.
- Live after the deploy, nothing stored: a dry run of the named buy, the risk manager's answers, this function's own run, its
  table reads and writes in an undone transaction, its permissions, and the timer's role.

**Not seen live yet:** its minute readings between 14:00 and 15:15, how fresh Dhan's prices are then, a real jump, a trade or a
message. All of that first happens on Tue 2027-01-05; there was no rehearsal day (Amar's choice).

## Deployed 2026-12-29 (local `aws` CLI, ap-south-1)

1. Rollback versions: order-manager 8, risk-manager 11, daily-market-sentiment 10, auth-dhan-broker 3.
2. Table `algo.option_1m` ([migration](../migrations/2026-12-29-option-1m.sql)); then order-manager `oRcw9r7L…`, risk-manager
   `lgP0wUp4…`, daily-market-sentiment `7DaJ+euF…`.
3. This function `U4a4QBp4…` with its own two roles, a log group (30 days) subscribed to `error-notifier`, no async retry.
4. The three timers, then the holiday gate: the policy first, then `MANAGED_SCHEDULE_NAMES`, new names last.

**To switch it off:** `MODE=off` on this function while it holds no trade. A trade that is open must be sold first: with the
function off nobody watches its stop. The 5-minute run of the risk manager closes it only on the kill switch.

## If something fails

- No answer from the risk manager: no buy. An open trade keeps its own stop and is sold at 15:15.
- Prices missing, or read more than 15 s after the minute: no buy on that check.
- An answer that takes more than 40 s: no buy.
- A sale that failed is tried again every minute until 15:19.
- Every failure is still reported, after what could be done was done.

## Timers

| Schedule | Expression (Asia/Kolkata) |
|---|---|
| `strategy-gamma-blast-first` | `cron(59 13 ? * MON-FRI *)` |
| `strategy-gamma-blast-session` | `cron(* 14 ? * MON-FRI *)` |
| `strategy-gamma-blast-close` | `cron(0-19 15 ? * MON-FRI *)` |

No retry, no flexible window. All three belong in `MANAGED_SCHEDULE_NAMES` of `auth-dhan-broker` and in its role's
`ToggleSessionSchedules` and `PassScheduleTargetRoles`, so they stop on holidays. On a normal day each run reads the
expiry date and ends.

## Modules

`config.py` settings · `rules.py` the rules (pure) · `record.py` the signals (pure) · `db.py` · `dhan.py` the price reads ·
`params.py` the token · `calls.py` risk-manager and order-manager · `handler.py` one minute.
