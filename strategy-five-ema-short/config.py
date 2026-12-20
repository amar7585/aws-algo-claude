"""strategy-five-ema-short settings. The rules are Amar's (2026-12-17 .. 12-20); see README.md."""

import os

EXPECTED_CONTEXT_VERSION = int(os.environ.get("EXPECTED_CONTEXT_VERSION", "4"))

# ---- the setup ---------------------------------------------------------------------------------
EMA_PERIOD = 5
# A setup candle is "near" a level when the level lies inside the candle's range widened by this share of the level.
NEAR_PCT = float(os.environ.get("NEAR_PCT", "0.08"))
# Closed 5-min candles before today that warm the EMA up, so it equals the chart's (one full session; what is left of
# the seed after 75 candles is (2/3)^75). Without them the setup differs on 20 of 127 sessions (2026-12-20).
WARMUP_BARS = 75
CANDLE_INTERVAL_SECONDS = 300

# ---- the trade ---------------------------------------------------------------------------------
TARGET_R = float(os.environ.get("TARGET_R", "2"))      # Amar 2026-12-20: "make target 1:2 for now"
LOTS = 1                                               # Amar 2026-12-20: "lot 1 only"

# The risk manager's time-exit candle: its close is the 15:15 price. No stop or target is read on a later candle.
LAST_LIVE_MINUTE = 15 * 60 + 10

# ---- delivery ----------------------------------------------------------------------------------
# UNSET = SHADOW: order-manager records, the text is only logged ("WOULD SEND").
TELEGRAM_ENABLED = os.environ.get("TELEGRAM_ENABLED", "").strip().lower() in ("1", "on", "true", "yes")
ORDER_MANAGER_FUNCTION = os.environ.get("ORDER_MANAGER_FUNCTION", "").strip()
ORDER_MANAGER_CONTRACT_VERSION = 1
POSITION_PLAYBOOK = "strategy-five-ema-short"
TICK_SOURCE = "pattern-recorder-tick"
