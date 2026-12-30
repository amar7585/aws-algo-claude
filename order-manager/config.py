"""
order-manager configuration.

THE CONTRACT VERSION IS AN INTERFACE. Every caller (the playbooks from P2a, the
risk manager from P2b) sends `contract_version`; this function raises on any
other value, so a change to the signal shape is loud on both sides - the same
rule as strategy-manager's context_version.
"""

import datetime
import os

CONTRACT_VERSION = 1

# The one table this function writes. ONLY order-manager writes it.
POSITION_TABLE = "algo.position_master"
INSTRUMENT_TABLE = "algo.instrument_master"
UNIQUE_CONSTRAINT = "position_master_one_per_entry"

# A paper position is stored as PAPER / paper, a real one as LIVE / dhan (live.py, since 2026-12-29).
TRADE_MODE = "PAPER"
BROKER_ID = "paper"
PRODUCT_TYPE = "INTRADAY"

# UNITS (Amar 2026-11-22, "Units now"): quantities are lots x lot size. The paper
# position is on the NIFTY index price, whose own lot_units is 1, so the lot size
# is the near-month NIFTY future's lot_units, found by its symbol
# <underlying>-<MON><YEAR>-FUT (the session's month, else the next month).
LOT_SIZE_INSTRUMENT_TYPE = "FUTIDX"
LOT_SIZE_EXCHANGE_SEGMENT = "NSE_FNO"

# Telegram: on by default. "off" logs WOULD SEND instead - nothing calls this
# function until P2a, and in P2a the callers pass no message (record only).
TELEGRAM_ENABLED = os.environ.get("TELEGRAM_ENABLED", "on").strip().lower() not in ("0", "off", "false", "no")
TELEGRAM_PARAMETER_NAME = os.environ.get("TELEGRAM_PARAMETER_NAME", "/algo/telegram/brief")
HTTP_TIMEOUT_SECONDS = float(os.environ.get("HTTP_TIMEOUT_SECONDS", "8"))

# ---- PAPER TRADING ON THE OPTION (Amar 2026-11-28: "Paper on the option"; build plan approved) ----------------
# OPTION_PAPER "off" (the default) = exactly the behaviour before: no Dhan read, no option row, no extra line - the
# rollback. "on" = every step that changes quantity also buys / sells the option 1 strike in the money (a CE one
# strike below ATM for a long, a PE one strike above for a short) at Dhan's LIVE price when the step is applied,
# in the same transaction, and the trade message gets one extra option line.
OPTION_PAPER = os.environ.get("OPTION_PAPER", "off").strip().lower() in ("1", "on", "true", "yes")
# Positions entered BEFORE this epoch (the cut-over) carry no option row and are left alone; from it on, a
# position with no option row RAISES (its option entry was lost). Set at deploy to the next session's midnight.
OPTION_PAPER_FROM = int(os.environ.get("OPTION_PAPER_FROM", "0"))
OPTION_TABLE = "algo.option_paper_position"
OPTION_DEPTH_ITM = 1            # Amar 2026-11-28: "1 ITM"
STRIKE_STEP = 50                # NIFTY strikes
OPTION_SEGMENT = "NSE_FNO"      # raw Dhan code
# These playbooks NAME the contract to buy in their opening signal (`option`): the ATM option that expires today
# (the expiry-day gamma blast, Amar 2026-12-29). They must name it, and nobody else may.
NAMED_CONTRACT_PLAYBOOKS = ("strategy-gamma-blast",)

# Dhan DATA reads only (no order API, no static IP). The token is auth-dhan-broker's, read from SSM.
TOKEN_PARAMETER_NAME = os.environ.get("TOKEN_PARAMETER_NAME", "/algo/dhan/token")
EXPIRYLIST_URL = os.environ.get("DHAN_EXPIRYLIST_URL", "https://api.dhan.co/v2/optionchain/expirylist")
OPTIONCHAIN_URL = os.environ.get("DHAN_OPTIONCHAIN_URL", "https://api.dhan.co/v2/optionchain")
MARKETFEED_OHLC_URL = os.environ.get("DHAN_MARKETFEED_OHLC_URL", "https://api.dhan.co/v2/marketfeed/ohlc")
MARKETFEED_QUOTE_URL = os.environ.get("DHAN_MARKETFEED_QUOTE_URL", "https://api.dhan.co/v2/marketfeed/quote")
# Dhan's limits: the option-chain family 1 request per 3 s, quotes 1 per second. Paced per family inside one call;
# a DH-904 / 429 (another function used the allowance) is retried with backoff.
CHAIN_PACING_SECONDS = float(os.environ.get("DHAN_CHAIN_PACING_SECONDS", "3.1"))
QUOTE_PACING_SECONDS = float(os.environ.get("DHAN_QUOTE_PACING_SECONDS", "1.1"))
DHAN_RETRIES = int(os.environ.get("DHAN_RETRIES", "3"))
DHAN_TIMEOUT_SECONDS = float(os.environ.get("DHAN_TIMEOUT_SECONDS", "6"))

# ---- REAL DHAN ORDERS (Amar 2026-12-29: "no shadow mode make 5 ema live"; "Build, test and deploy both functions with live") -----
# LIVE_PLAYBOOK empty = every trade is on paper. "strategy-five-ema-short" = each NEW 5 EMA trade is a real Dhan order, with no
# paper trade beside it; the trend and the sweep stay on paper. Any other value stops the function at once. A position already
# stored as LIVE is sold for real whatever this says. AMAR turns it on and off.
LIVE_ALLOWED = ("strategy-five-ema-short",)
LIVE_PLAYBOOK = os.environ.get("LIVE_PLAYBOOK", "").strip()
if LIVE_PLAYBOOK and LIVE_PLAYBOOK not in LIVE_ALLOWED:
    raise ValueError(f"LIVE_PLAYBOOK must be empty or one of {list(LIVE_ALLOWED)}, got {LIVE_PLAYBOOK!r}")
if LIVE_PLAYBOOK and not OPTION_PAPER:
    raise ValueError("LIVE_PLAYBOOK needs OPTION_PAPER=on: a real trade is stored on the same option record")
LIVE_MAX_LOTS = 1
ORDER_TABLE = "algo.order_master"
ORDER_TYPE = "LIMIT"
ORDER_VALIDITY = "DAY"          # its price: the ask on a buy, the bid on a sale (Amar 2026-12-29: "i dont want +2", "Use ask and bid")
ORDER_TICK = "0.05"             # NSE option price step

# The only function that can place, change or cancel an order (its traffic leaves from the registered address).
ORDER_SENDER_FUNCTION = os.environ.get("ORDER_SENDER_FUNCTION", "dhan-order-sender").strip()
SENDER_TIMEOUT_SECONDS = 24     # its usual answer takes under a second; past this the order is looked up, not sent again
# Reads need no registered address and go straight to Dhan.
DHAN_ORDERS_URL = os.environ.get("DHAN_ORDERS_URL", "https://api.dhan.co/v2/orders")
DHAN_POSITIONS_URL = os.environ.get("DHAN_POSITIONS_URL", "https://api.dhan.co/v2/positions")
ORDER_READ_TIMEOUT_SECONDS = 4

POLL_SECONDS = 0.5
BUY_WAIT_SECONDS = 10           # then the buy is cancelled and there is no trade
# A real buy gets ONE try (Amar 2026-12-30). A run later than this after the entry candle's close is a second try and buys
# nothing. IT FOLLOWS THE POLLER'S TIMER (intraday-fno-poller/config.py): a run that starts 5 s after the close gets here
# 30-45 s after it, Lambda's first retry 60 s after a failure. The day's first three runs still start a minute later:
# 125-140 s after the close (60 paper trades).
# At a quarter hour the playbooks wait for the sentiment (intraday-fno-poller/config.py): 65-75 s after the close, up to
# about 100 s when the sentiment does not come; a retry is 125 s or later.
BUY_MAX_AGE_SECONDS = 80
BUY_MAX_AGE_QUARTER_HOUR_SECONDS = 120
BUY_MAX_AGE_FIRST_RUNS_SECONDS = 165
FIRST_RUNS_LAST_CLOSE = datetime.time(9, 45)
SALE_WAIT_SECONDS = 3           # then the bid is read again and the sale's price follows it down
CANCEL_WAIT_SECONDS = 3         # per try, two tries
SALE_RESERVE_SECONDS = 12       # of the run, kept for cancelling a sale that did not go through, and for its alert
RUN_MARGIN_SECONDS = 3          # a real step stops waiting this long before Lambda ends the run
# One run works an order for this long; a run that died is taken over after it. Longer than this function's timeout (45 s)
# and shorter than Lambda's first retry (60 s after a failure).
LEASE_SECONDS = 50

# Estimated charges for a BOUGHT option, per order. FROM MEMORY (2024-25 rates) - NOT VERIFIED against Dhan's
# charge sheet; the ₹20,000 daily-loss check counts them (as replayed, ~₹100 a trade).
OPTION_CHARGES = {"brokerage": "20", "stt_sell": "0.001", "exchange": "0.0003503", "sebi": "0.000001",
                  "stamp_buy": "0.00003", "gst": "0.18"}
