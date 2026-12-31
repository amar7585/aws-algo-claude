"""strategy-five-ema-short settings. The rules are Amar's own setup (2026-12-30 and 12-31); see README.md."""

import os

EXPECTED_CONTEXT_VERSION = int(os.environ.get("EXPECTED_CONTEXT_VERSION", "4"))

# ---- the setup ---------------------------------------------------------------------------------
EMA_PERIOD = 5
# An alert candle is "near" a level when the level lies inside the candle's range widened by this share of the level. A level
# at most this far above the candle's high carries the SL.
NEAR_PCT = float(os.environ.get("NEAR_PCT", "0.08"))
# Closed 5-min candles before today that warm the EMA up, so it equals the chart's (one full session; what is left of
# the seed after 75 candles is (2/3)^75). Without them the setup differs on 20 of 127 sessions (2026-12-20).
WARMUP_BARS = 75
CANDLE_INTERVAL_SECONDS = 300

# ---- the trade ---------------------------------------------------------------------------------
LOTS = 1        # Amar 2026-12-20: "lot 1 only"

# The risk manager's time-exit candle: its close is the 15:15 price. No SL is read on a later candle.
LAST_LIVE_MINUTE = 15 * 60 + 10

# ---- the advance / decline count (Amar 2026-12-31: "trade time advance decline ration not entire day") ---------------------
# One live quote of the Nifty 50 stocks at the entry: short only when more of them are down than up on the day. Roster = the
# rows of algo.index_constituents, the same as intraday-market-sentiment's.
ROSTER_INDEX = "NIFTY50"
ROSTER_SIZE = 50                # fewer rows = the table is broken, and nothing is judged on it
MARKETFEED_OHLC_URL = os.environ.get("DHAN_MARKETFEED_OHLC_URL", "https://api.dhan.co/v2/marketfeed/ohlc")
TOKEN_PARAMETER_NAME = os.environ.get("TOKEN_PARAMETER_NAME", "/algo/dhan/token")
# Dhan allows one quote a second for the whole account. The tries are few and short: a real buy is given up 80 s after the close.
QUOTE_TRIES = 4
QUOTE_TIMEOUT_SECONDS = 4
QUOTE_WAIT_SECONDS = 1.1

# ---- delivery ----------------------------------------------------------------------------------
# UNSET = SHADOW: order-manager records, the text is only logged ("WOULD SEND").
TELEGRAM_ENABLED = os.environ.get("TELEGRAM_ENABLED", "").strip().lower() in ("1", "on", "true", "yes")
ORDER_MANAGER_FUNCTION = os.environ.get("ORDER_MANAGER_FUNCTION", "").strip()
ORDER_MANAGER_CONTRACT_VERSION = 1
POSITION_PLAYBOOK = "strategy-five-ema-short"
TICK_SOURCE = "pattern-recorder-tick"
