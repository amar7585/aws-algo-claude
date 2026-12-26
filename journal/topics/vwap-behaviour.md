# VWAP: near it, towards it, moving away from it

**Status:** measured
**Next step:** look at the live trades that got the extra point, as more sessions come in and before any real money.

## Behaviour (Amar's words)

"VWAP is just an extra confirmation layer to boost the confidence score. The behaviour I have observed: when the price
range is near VWAP or moving towards VWAP, we cannot make money in option buying. Option selling is a different thing,
we need to check. But when the price is moving away from VWAP, there is a high possibility of making money in option
buying."

"It is not a trading indicator, it is just an extra confirmation to increase the confidence score."

## When it happens

Amar named no time of day, level or volatility. The three states as measured (Claude's definition, 5-min index candles):

- **Near:** the close is within 1 average candle of VWAP.
- **Moving away:** the close is further than that, and further in that direction than 3 candles earlier.
- **Towards:** the close is further than that, but coming back.

## Why it may happen

Amar has not said yet.

## Possible trades

No separate trade. VWAP only adds confidence to a trend trade the system already takes.

- Direction: the trend trade's own.
- Entry idea: unchanged.
- Stop: unchanged. Never moved for VWAP.
- Target: unchanged.
- Wrong if: over more sessions, the trades that got the extra point lose more than they add (Claude's wording).

## How it can help

A trend trade with price moving away from VWAP gets +1 in its confidence score. A trade that would have scored +2 then
takes 3 lots instead of 2. Live on paper since 2026-12-26 17:34 IST (risk-manager, commit a4d1f9e).

## Facts checked (how often, dates, times it failed)

Data: 37 full sessions, 2026-11-02 to 2026-12-24. Rupees are after estimated charges.

**1. Buying a 1 ITM option on this alone** (one at a time, per lot, 29 non-expiry days):

| Held | State | Worst trade | Average | Won |
|---|---|---|---|---|
| 60 min | near | -4,283 | -481 | 36% |
| 60 min | towards | -4,771 | -371 | 45% |
| 60 min | moving away | -8,086 | -157 | 48% |
| 120 min | near | -6,372 | -565 | 42% |
| 120 min | towards | -7,108 | -701 | 36% |
| 120 min | moving away | -5,630 | +317 | 52% |

At 120 min, moving away turns negative without its best 3 days.

**2. The system's own 67 trend trades:**

| At entry | Trades | Did not win |
|---|---|---|
| near | 23 | 14 (61%) |
| towards | 7 | 3 (43%) |
| moving away | 37 | 16 (43%) |

The average stop was 35 points near VWAP and 68 points when moving away.

**3. Expansion and contraction, same 67 trades** (last 3 candles against the 12 before):

- Expanding: 7 of 20 did not win. Average stop 72 points.
- Contracting: 26 of 47 did not win. Average stop 46 points.
- Near VWAP and contracting: 12 of 16 did not win, including all 10 since 30 November. In November, 4 of 6 won.

**4. Selling the ATM straddle:** held 30 minutes it lost in all three states. Held 60 minutes near VWAP it won 69% and
made +72 a lot on average, but its worst trade was -2,389, its worst open loss was -4,823, and it is about zero without
its best 3 days.

**5. The +1, on the full system** (37 sessions, all playbooks, paper option rupees):

| | Worst day | Biggest drop | Losing days | Total |
|---|---|---|---|---|
| Before | -11,463 | -25,207 | 16 | +64,954 |
| With +1 | -11,463 | -25,631 | 16 | +77,829 |

17 trades went from 2 to 3 lots: 10 made more, 7 lost more. Without the best 3 the change is -1,286. 35 sessions were
replayed; 22 and 23 December are from the live record.

**Could not be checked:** buying on the 8 expiry days with the contract the system trades, because the next weekly's
prices are not stored.

## Key points

- Buying near or towards VWAP lost more on average than buying when moving away, at both holding times. In the system's
  own trades, near was the weakest. This supports Amar's view.
- Moving away is better than near, but it is not enough to buy on by itself.
- The +1 adds a little profit. It does not protect: losing days and the worst day are the same.
- The stop is about twice as wide when moving away, so a full-size loss there is bigger.
- Near VWAP and contracting is the weakest group. The sample is small and nothing was built on it.

## Contradictions (whose view, the numbers, resolved or open)

- **Amar: moving away gives a high possibility of making money.** Bought on that alone, it won 48% at 60 minutes and
  lost on average. *Resolved:* he means a confirmation, not a signal.
- **Amar: we cannot make money near VWAP.** 61% of the system's near trades did not win, but as a group they still made
  money because of a few November winners. Since 30 November they lost on average. *Open.*
- **Claude: the +1 makes the biggest drop smaller.** That was a simple estimate. The full replay shows it about 400
  rupees bigger. *Resolved.*
- **Is the gain really from VWAP?** In the simple estimate, 17 trades picked at random from those that scored +2 did as
  well about 27% of the time. *Open:* it needs more trades.
- **Amar's 17 December decision to keep the score as it is.** He changed it himself for this one point. *Resolved.*

## Related

- Playbook: strategy-trend-pullback. Code: `risk-manager/confidence.py`, `moving_away`.
- `risk-manager/README.md`, section "+1 when price is moving away from VWAP".
- Replay: `pattern-recorder/replay/out/vwap-plus1-2026-12-26/` (not in git).

## Discussion

### 2026-12-25

Amar described the behaviour. Claude measured it as a buying signal by itself, and also checked selling.

### 2026-12-26

- Amar: VWAP is not a trading indicator, only a confirmation that raises the confidence score. Claude measured it again
  on the system's own trades, with size, expansion and contraction as he asked.
- Amar did not want 3 lots on every moving-away trade or any change to the stop: "don't change rules, just add +1
  confidence score in the existing trade, that's it."
- Tested on the full system, then built and deployed on his word.
