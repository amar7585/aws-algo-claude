"""
risk-manager configuration.

THE RUN BLOCK IS AN INTERFACE. strategy-manager (context v4) and both playbooks read the `run`
block this function adds; RUN_VERSION names its shape and every reader asserts it.
"""

import datetime
import os

# v2 (2026-12-02, Amar "Cut lots"): every playbook's block carries `max_lots` - the lots the daily-loss room covers
# (None = the rule is off). strategy-manager asserts the version; the playbooks read the key.
RUN_VERSION = 2
ORDER_MANAGER_CONTRACT_VERSION = 1

CONTROL_TABLE = "algo.risk_control"
POSITION_TABLE = "algo.position_master"
HOLIDAY_TABLE = "algo.trading_holiday"

# Where the decision goes (asynchronous), and the one writer of positions (synchronous - used only
# for the kill-switch closes this function makes itself). Both required.
STRATEGY_MANAGER_FUNCTION = os.environ.get("STRATEGY_MANAGER_FUNCTION", "strategy-manager").strip()
ORDER_MANAGER_FUNCTION = os.environ.get("ORDER_MANAGER_FUNCTION", "order-manager").strip()

# Which playbook runs on what. TICK playbooks run on every tick (the sweep: it re-derives the session
# and follows its trades itself). ALERT playbooks enter on an alert and are invoked on a tick only while
# they hold a position (trend: its exit mode). strategy-manager keeps its own allow-lists as well.
_list = lambda v: [x.strip() for x in os.environ.get(v, "").split(",") if x.strip()]  # noqa: E731
TICK_PLAYBOOKS = _list("TICK_PLAYBOOKS") or ["strategy-range-liquidity-sweep"]
ALERT_PLAYBOOKS = _list("ALERT_PLAYBOOKS") or ["strategy-trend-pullback"]

# MINUTE playbooks run on their own clock (the expiry-day gamma blast, Amar 2026-12-29: "we need to monitor every min").
# They are never in the 5-minute run block; they ASK this function directly, synchronously, before every buy and every
# minute while they hold (rules.answer). Named here too, so a 5-minute run knows who holds such a trade.
MINUTE_PLAYBOOKS = _list("MINUTE_PLAYBOOKS") or ["strategy-gamma-blast"]
MINUTE_SOURCE = "minute-playbook"
ASK_VERSION = 1
MAX_ASK_AGE_SECONDS = 90        # a question about an older minute is refused - its prices are gone

TICK_SOURCE = "pattern-recorder-tick"
ALERT_SOURCE = "pattern-recorder"

# THE HARD RULES (Amar 2026-11-20 / 11-22) - owned here, for every playbook:
#   no new trade on a candle that closes at or after 15:00 (the sweep's own window boundary);
#   the time exit on the 15:10 candle - its close is the 15:15 price; from 15:15 the closing auction
#   freezes the index (since 2026-08-03) and its 15:25 candle is the official-close jump.
NO_NEW_TRADE_FROM_CLOSE = datetime.time(15, 0)
TIME_EXIT_CANDLE = datetime.time(15, 10)
# A session's close, for the kill switch's "resets each morning": a row set after the previous
# session's close is on for the next session.
SESSION_CLOSE = datetime.time(15, 30)

# ONE PLAYBOOK'S OWN TRADES PER DAY (Amar 2026-12-20: "add 3 trades a day limit for 5ema and deploy"), on top of
# risk_control's limits for all playbooks together. Counts that playbook's positions of the session, REFUSED ones left out.
# A playbook not named here has no limit of its own.
MAX_TRADES_PER_PLAYBOOK = {"strategy-five-ema-short": 3}

# ONE PLAYBOOK'S LAST ENTRY (Amar 2026-12-31: his 5 EMA rule trades "9 to 12"). A candle that closes AT this time may still be
# entered, a later one not. Without a trade the playbook then gets no run for the rest of the day, so it sends no message for
# what it would have skipped; one holding a trade follows it to its exit. A playbook not named here has only the 15:00 rule.
LAST_ENTRY_CLOSE = {"strategy-five-ema-short": datetime.time(12, 0)}

# OFF ON AN EXPIRY DAY (Amar 2026-12-26: "we will disable sweep and trend playbook on expiry keep 5ema for now" -> "Yes,
# deploy it"). On the day the nearest NIFTY option contract expires (weekly or monthly) these playbooks get no run: they are
# not invoked, so they take no trade and send no message. One already holding a trade still follows it to its exit.
OFF_ON_EXPIRY_DAY = ("strategy-trend-pullback", "strategy-range-liquidity-sweep")

INVOCATION_TYPE = os.environ.get("INVOCATION_TYPE", "Event")
MAX_PAYLOAD_BYTES = 256 * 1024

# THE DAILY-LOSS LIMIT IN OPTION RUPEES (Amar 2026-11-28: "Option rupees", "₹20,000"; build plan approved). The day's
# loss is read from the paper option record order-manager writes - cash so far (received - paid - estimated charges)
# + every open option marked at its LIVE price (one batched Dhan quote, only while an option is open) - and compared
# with risk_control.daily_loss_limit_rupees. It REPLACES the point-lot check.
OPTION_TABLE = "algo.option_paper_position"
TOKEN_PARAMETER_NAME = os.environ.get("TOKEN_PARAMETER_NAME", "/algo/dhan/token")
MARKETFEED_OHLC_URL = os.environ.get("DHAN_MARKETFEED_OHLC_URL", "https://api.dhan.co/v2/marketfeed/ohlc")
CHAIN_PACING_SECONDS = 3.1      # unused here (no option-chain call) - dhan.py is shared in shape with order-manager's
QUOTE_PACING_SECONDS = float(os.environ.get("DHAN_QUOTE_PACING_SECONDS", "1.1"))
DHAN_RETRIES = int(os.environ.get("DHAN_RETRIES", "3"))
DHAN_TIMEOUT_SECONDS = float(os.environ.get("DHAN_TIMEOUT_SECONDS", "6"))

# OUR TABLE AGAINST DHAN (reconcile.py, Amar 2026-12-30: "it should recociliate open position with table"). Only on a day with a real
# order. The run has 30 s and the SL of an open trade needs it, so every wait here is short: at worst 2 reads x 2 tries x 3 s, and
# order-manager is asked only inside the budget (it usually answers in under 2 s, about 6 s cold).
ORDER_TABLE = "algo.order_master"
DHAN_ORDERS_URL = os.environ.get("DHAN_ORDERS_URL", "https://api.dhan.co/v2/orders")
DHAN_POSITIONS_URL = os.environ.get("DHAN_POSITIONS_URL", "https://api.dhan.co/v2/positions")
ACCOUNT_READ_TRIES = 2
ACCOUNT_READ_TIMEOUT_SECONDS = 3
CHECK_BUDGET_SECONDS = 10
SOLD_OUTSIDE_TIMEOUT_SECONDS = 10
ORDER_SETTLE_SECONDS = 15       # an order that finished this short a time ago may not show in Dhan's position, or in our table, yet
