"""strategy-gamma-blast settings. The rules are Amar's (2026-12-29); see README.md."""

import datetime
import os

# "off" (the default) = every run leaves at once. "rehearse" = reads and stores the prices on ANY day (the nearest expiry's
# contracts), logs what it would do, asks nobody and trades nothing. "paper" = expiry days only, paper trades.
MODE = os.environ.get("MODE", "off").strip().lower()
if MODE not in ("off", "rehearse", "paper"):
    raise ValueError(f"MODE must be off, rehearse or paper, got {MODE!r} - this build cannot place real orders")

PLAYBOOK = "strategy-gamma-blast"
INSTRUMENT = {"security_id": "13", "instrument_type": "INDEX", "exchange_segment": "IDX_I", "trading_symbol": "NIFTY"}
OPTION_SEGMENT = "NSE_FNO"      # raw Dhan code
STRIKE_STEP = 50                # NIFTY strikes

# ---- the rule ------------------------------------------------------------------------------------------------------
WINDOW_START = datetime.time(14, 0)     # Amar: "expiry moves usually happens from 2 pm to 3:15 pm so focus on that"
NO_ENTRY_FROM = datetime.time(15, 0)    # Amar: "after 3 no entry" (the risk manager holds the same limit)
TIME_EXIT = datetime.time(15, 15)       # Amar: "3:15 exit"
JUMP_PCT = 20                           # Amar: "Use 20%" - this minute's price against the minute before
LOTS = 1                                # as tested
# After a sale a jump counts again on the 2nd check, not on the next one: the test that gave the 21 trades worked so.
CHECKS_AFTER_EXIT = 2

# ---- the prices ----------------------------------------------------------------------------------------------------
BAND = 3                        # strikes on each side of the ATM read every minute. Biggest one-minute move measured: 37 points
# A price read later than this after its minute is stored and still watches the stop, but no jump is measured from it:
# "20% in one minute" must be one minute.
MAX_LATE_SECONDS = int(os.environ.get("MAX_LATE_SECONDS", "15"))
# A buy is dropped when this long has passed since the jump was read (a slow answer from the risk manager).
MAX_BUY_DELAY_SECONDS = 40

PRICE_TABLE = "algo.option_1m"
FNO_TABLE = "algo.intraday_fno_data"            # near_expiry_ts - the risk manager's own source for "is it expiry day"
POSITION_TABLE = "algo.position_master"         # read only: order-manager is its one writer
OPTION_TABLE = "algo.option_paper_position"     # read only

# ---- the other functions -------------------------------------------------------------------------------------------
RISK_MANAGER_FUNCTION = os.environ.get("RISK_MANAGER_FUNCTION", "risk-manager").strip()
ORDER_MANAGER_FUNCTION = os.environ.get("ORDER_MANAGER_FUNCTION", "order-manager").strip()
ORDER_MANAGER_CONTRACT_VERSION = 1
MINUTE_SOURCE = "minute-playbook"
ASK_VERSION = 1

# ---- Dhan data reads (no order API) --------------------------------------------------------------------------------
TOKEN_PARAMETER_NAME = os.environ.get("TOKEN_PARAMETER_NAME", "/algo/dhan/token")
OPTIONCHAIN_URL = os.environ.get("DHAN_OPTIONCHAIN_URL", "https://api.dhan.co/v2/optionchain")
MARKETFEED_OHLC_URL = os.environ.get("DHAN_MARKETFEED_OHLC_URL", "https://api.dhan.co/v2/marketfeed/ohlc")
CHAIN_PACING_SECONDS = 3.1      # Dhan: the option-chain family 1 request per 3 s, quotes 1 per second
QUOTE_PACING_SECONDS = 1.1
DHAN_RETRIES = 3
DHAN_TIMEOUT_SECONDS = 6.0
