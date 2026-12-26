# Expiry day: how price behaves, and which playbooks run

**Status:** measured
**Next step:** check the first live expiry day, Tuesday 29 December: only the 5 EMA short should run.

## Behaviour (Amar's words)

"So sweep and trend playbook not worked on expiry day."

"We will do one thing: we will disable sweep and trend playbook on expiry, keep 5 EMA for now, and we will introduce new
playbook for expiry trades only."

## When it happens

The day the nearest Nifty option contract expires. Normally Tuesday, but Monday when Tuesday is a holiday, so the system
reads the date from the option data and never from the weekday.

## Why it may happen

Amar has not said yet.

## Possible trades

None saved here. The playbook for expiry days only is its own topic, and its rules are Amar's to give.

## How it can help

A reason to stay out. Since 2026-12-26 18:10 IST the trend and the sweep do not run on expiry days (risk-manager, commit
c5921c7). The 5 EMA short runs as usual.

## Facts checked (how often, dates, times it failed)

Data: 37 full sessions, 2026-11-02 to 2026-12-24: 8 expiry days and 29 others. October (4 expiry days) is reference only.
Rupees are paper option rupees after estimated charges.

**1. The live record, 30 November to 24 December:**

| | Days | Trades | Did not win | Total |
|---|---|---|---|---|
| Expiry days | 4 | 15 | 12 (80%) | -39,281 |
| Other days | 14 | 42 | 25 (60%) | -19,807 |

On expiry days the trend lost 10 of 12 (-37,782), the 5 EMA lost 2 of 3 (-1,500), and the sweep took no trade.

**2. Today's rules replayed on the 8 expiry days:**

| Playbook | Trades | Did not win | Worst day | Total |
|---|---|---|---|---|
| Trend | 17 | 10 | -10,781 | +7,590 |
| 5 EMA | 14 | 7 | -1,869 | +6,078 |
| Sweep | 0 | - | - | - |

The trend's total comes from three days: 17 November (+10,140), 23 November (+12,496) and 22 December (+10,250). Without
its best two days the 5 EMA is at -1,506.

**3. The switch-off, on all 37 sessions:**

| | Worst day | Biggest drop | Losing days | Total |
|---|---|---|---|---|
| Before | -11,463 | -25,631 | 16 | +77,829 |
| Trend and sweep off on expiry | -9,828 | -17,461 | 16 | +70,239 |

**4. How the index moved:** the usual range was the same (254 points on expiry days, 250 on others). 2 of 8 expiry days were
one-sided, against 13 of 29 others.

**5. The option that expires that day, held 60 minutes, 1 ITM:**

| Index in that hour | Expiry day | 2 or more days before expiry |
|---|---|---|
| Quiet, within 15 points | -11% | -2% |
| 40 to 60 points, wrong way | -51% | -16% |
| 40 to 60 points, right way | +49% | +13% |

The system does not buy this contract. On an expiry day it buys the next weekly.

**6. Max pain:** at 13:00 it was closer to the 15:15 price than the current price was on 4 of 8 days. No help.

**7. Selling the ATM straddle at 10:00 and closing at 15:10:** it lost on 1 of 8 expiry days (worst day -3,182) and made
+2,734 a lot on average, but its worst open loss was -7,090. The system does not sell options.

## Key points

- The switch-off is a loss cut: smaller worst day and smaller drop, the same number of losing days, and 7,590 less profit.
- It is not proof that the trend fails on expiry days. Over October to December a gap this big comes by luck about 1 time
  in 4.
- The expiring option moves three to four times as much, in percent, as an earlier one, both ways, and loses much faster when
  price is quiet.
- 8 days is a small sample.

## Contradictions (whose view, the numbers, resolved or open)

- **Amar: the trend did not work on expiry days.** True live (-37,782). Replayed with today's rules over November and
  December it made +7,590, from three days. *Open.* He chose the smaller loss.
- **Amar: the sweep did not work on expiry days.** It took no trade on 12 expiry days since October, so it neither won nor
  lost. *Resolved:* off anyway.
- **Claude: on expiry days the high and low are both made by midday.** True on 7 of these 8 days, but on 17 of 20 older
  expiry days one of them came late. *Resolved:* chance.
- **Claude: the trend works on expiry days that are one-sided.** 3 of 4 October expiry days were one-sided and the trend
  still lost there. *Resolved:* withdrawn.

## Related

- Code: `risk-manager/config.py` (`OFF_ON_EXPIRY_DAY`), `risk-manager/rules.py` (`is_expiry_day`).
- `risk-manager/README.md`, the section on expiry days.
- Topic: `vwap-behaviour`.

## Discussion

### 2026-12-26

- Amar opened the topic and asked how many expiry-day trades the system took, won and lost, then asked for October,
  November and December and for the 5 EMA as well.
- He decided to switch off the trend and the sweep on expiry days, keep the 5 EMA, and make a new playbook for expiry days
  only. The switch-off was planned, approved and deployed the same day.
- Claude corrected two of its own numbers: the total before the switch-off is +77,829, not +71,552, and the luck figure is
  about 25%, not 18%.
- Amar closed the topic. The new playbook goes to its own chat.
