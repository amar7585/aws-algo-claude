"""
Configuration for intraday-fno-poller.

Only this function's own tunables. Epoch/IST helpers, the SSL context and the
Neon connection live in the neon-access layer - see neon_access.

This function measures the F&O side of the market every five minutes and stores
it. It does not classify, score, invoke or read the daily read: nothing here
depends on, or is depended on by, the 15-minute chain.
"""

import datetime
import os

# --------------------------------------------------------------------------
# Endpoints
#
# THE CHAIN IS NOT UNDER THE EXPIRY LIST'S BASE PATH. expirylist lives at
# /v2/optionchain/expirylist, but the chain itself is the FLAT /v2/optionchain
# - /v2/optionchain/optionchain answers "404 page not found". Measured
# 2026-09-12. Held as two whole URLs, not a shared base plus suffixes.
# --------------------------------------------------------------------------
CHARTS_BASE = os.environ.get("DHAN_CHARTS_BASE", "https://api.dhan.co/v2/charts/")
OPTIONCHAIN_URL = os.environ.get(
    "DHAN_OPTIONCHAIN_URL", "https://api.dhan.co/v2/optionchain"
)
EXPIRYLIST_URL = os.environ.get(
    "DHAN_EXPIRYLIST_URL", "https://api.dhan.co/v2/optionchain/expirylist"
)

TOKEN_PARAMETER_NAME = os.environ.get("TOKEN_PARAMETER_NAME", "/algo/dhan/token")

# --------------------------------------------------------------------------
# Instruments
#
# (security_id, instrument_type) is instrument identity - security_id ALONE IS
# NOT UNIQUE. `13` is both NIFTY (IDX_I/INDEX) and ABB (NSE_EQ/EQUITY). Both
# values are always passed together.
# --------------------------------------------------------------------------
NIFTY_SECURITY_ID = os.environ.get("NIFTY_SECURITY_ID", "13")
NIFTY_INSTRUMENT_TYPE = os.environ.get("NIFTY_INSTRUMENT_TYPE", "INDEX")

# The current-month NIFTY future. NOTHING about the contract is hardcoded: the
# month comes from Dhan's expiry list at run time, so the resolver rolls
# itself. Same rule as intraday-data-loader and intraday-market-sentiment.
FUTURES_UNDERLYING_SCRIP = int(os.environ.get("FUTURES_UNDERLYING_SCRIP", "13"))
FUTURES_UNDERLYING_SEG = os.environ.get("FUTURES_UNDERLYING_SEG", "IDX_I")
FUTURES_INSTRUMENT_TYPE = os.environ.get("FUTURES_INSTRUMENT_TYPE", "FUTIDX")

# NIFTY-OCT2026-FUT. The `NIFTY-` prefix matters: NIFTYFPI-OCT2026-FUT and
# NIFTYNXT50-OCT2026-FUT are different contracts that a looser pattern eats.
FUTURES_SYMBOL_TEMPLATE = os.environ.get(
    "FUTURES_SYMBOL_TEMPLATE", "NIFTY-{month}{year}-FUT"
)

# Explicit, because %b is locale-dependent and Lambda's locale is not ours to
# assume.
MONTH_ABBREVIATIONS = (
    "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
    "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
)

# --------------------------------------------------------------------------
# Session and schedule
# --------------------------------------------------------------------------
SESSION_START = datetime.time(9, 15)
SESSION_END = datetime.time(15, 30)

# THIS FUNCTION IS ON ITS OWN CRON, three EventBridge rules, 71 runs a day.
#
# SINCE 2026-12-30 A RUN STARTS 5 SECONDS AFTER ITS CANDLE CLOSES (Amar: "instead
# of waiting 1 min wait for 5 sec"). EventBridge promises only the minute - it
# fired about 39 s into it, every time - so the timer is set for the minute
# BEFORE the close and the run waits for the rest (handler.wait_for_close):
#
#   -open     cron(36,41,46,49,54,59 9 ? * MON-FRI *)
#   -session  cron(4/5 10-14 ? * MON-FRI *)
#   -close    cron(4,9,14,19,31 15 ? * MON-FRI *)
#
# each with the input {"scheduled_at": "<aws.scheduler.scheduled-time>"}.
# 09:36, 09:41 and 09:46 STAY A MINUTE AFTER THE CLOSE: the 09:35 daily read and
# the first 15-minute row (09:45) are written in that minute, and without them
# nothing can trade. 15:31 stays as well - it only records.
#
# Measured 2026-12-30, 10:00-10:25: 5 s after the close the closed candle of the
# index and of the future was already final, and the new one was there, 6 of 6.
START_AFTER_CLOSE_SECONDS = 5
TIMER_LEAD_SECONDS = 60         # a timer this close before a mark waits for it
NEW_BAR_READS = 3               # tries until Dhan shows the candle that has just begun

# AT A QUARTER HOUR THE PLAYBOOKS COME AFTER THE SENTIMENT (Amar 2026-12-30). The
# run waits until market-classifier has saved this quarter hour's row (about 35 s
# after the close) and only then takes its own reading. If the row is not there
# SENTIMENT_WAIT_SECONDS after the close it goes on with the last saved one and
# logs an ERROR: an open trade must not miss its exit.
SENTIMENT_EVERY_SECONDS = 900
SENTIMENT_WAIT_SECONDS = 60
SENTIMENT_LOOK_SECONDS = 1

# THERE IS NO 15:26 RUN. Every run after 15:25 sees 15:25 as its newest bar
# (there is no 15:30 bar), so 15:26 and 15:31 would both stamp snapshot_ts
# 15:25 and the later one would overwrite the earlier. 15:31 is the one kept:
# its 15:25 bar is closed and final, and it is the same moment the 15-minute
# row's 15:25 snapshot is taken (the 15:30 run). Measured 2026-10-29.
#
# FIRST_RUN and LAST_RUN are a second line of defence against a manual
# invocation, not the mechanism. The window is deliberately a little wider than
# the cron: 09:35 .. 15:35.
FIRST_RUN = datetime.time(9, 35)
LAST_RUN = datetime.time(15, 35)

# The interval whose bars the snapshot reads.
#
# SNAPSHOT_TS IS THE NEWEST BAR DHAN RETURNS, INCLUDING THE ONE STILL FORMING -
# the same grain intraday_fno_data uses, so a fast row and a slow row at a
# 15-minute mark carry the same snapshot_ts and join directly. The LAST CLOSED
# bar is stored separately (idx_bar_*, fut_bar_*): the forming bar's own volume
# and OI are near-empty and are never what a reader should compare.
CANDLE_INTERVAL_MINUTES = 5

# --------------------------------------------------------------------------
# Option chain windows - the same two widths as intraday-market-sentiment, so a
# fast row and a slow row are directly comparable:
#   * aggregates (PCR, OI totals, max pain) over ATM +-20 strikes;
#   * raw legs stored for 5 strikes only - ATM, +-1, +-2 - x CE and PE.
# THE STRIKE STEP IS NEVER HARDCODED; it is derived from the payload.
# --------------------------------------------------------------------------
AGGREGATE_STRIKES_PER_SIDE = int(os.environ.get("AGGREGATE_STRIKES_PER_SIDE", "20"))
RAW_STRIKES_PER_SIDE = int(os.environ.get("RAW_STRIKES_PER_SIDE", "2"))

# Rate limits are tighter than Dhan's documented 5/s: six unpaced calls earned
# DH-904 and stayed throttled. 4s spacing runs clean. Pacing is per function
# instance; Dhan's limit is per account, so overlap with another function's run
# can still draw DH-904 - the client retries with backoff.
API_PACING_SECONDS = float(os.environ.get("API_PACING_SECONDS", "4.0"))
HTTP_TIMEOUT_SECONDS = int(os.environ.get("HTTP_TIMEOUT_SECONDS", "60"))

# 24 bind parameters per fno_5m_leg row against Postgres's 65,535 cap is a
# ceiling of 2,730 rows per statement. A tick writes 10.
UPSERT_BATCH_SIZE = int(os.environ.get("UPSERT_BATCH_SIZE", "500"))

# The hand-off to pattern-recorder (v2.1, plan v3 step 4) - see recorder.py.
# Invoked asynchronously as the LAST step of every run. UNSET MEANS OFF: this env
# var is the kill switch. Setting it needs lambda:InvokeFunction on the
# recorder's ARN in this function's role.
PATTERN_RECORDER_FUNCTION_NAME = os.environ.get("PATTERN_RECORDER_FUNCTION_NAME", "")
