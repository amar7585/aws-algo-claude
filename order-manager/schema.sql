-- order-manager : schema addition (the paper position record)
--
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651),
--         database Algo, schema algo.
--         CONFIRM THE PROJECT ID FIRST - a second project carries an `algo`
--         schema with the same table names and incompatible column types.
--
-- One NEW table, for a fresh database. The deployed database gets it from
-- migrations/2026-11-22-position-master.sql; the result must stay identical to
-- this file. Purely additive: nothing existing is altered.
--
-- ONLY order-manager writes it (Amar 2026-11-22: one common order manager, "like
-- what we have in algo_trading app just dont save order directly save the
-- position in position master"). In paper mode no order is saved: each executed
-- step updates the one position row. The shape follows trading-algo's
-- position_master / paper_trade_master.
--
-- Conventions (see CLAUDE.md):
--   * every time value is epoch seconds, bigint. No timestamptz, ever.
--     entry_ts / last_update / t1_booked_ts / reentry_ts / closed_ts are 5-min
--     candle STARTS; session_start is IST midnight of the session; created_at /
--     updated_at / message_sent_at are wall clock.
--   * exchange_segment columns hold raw Dhan segment codes (IDX_I, NSE_FNO, ...).
--   * (security_id, instrument_type) is instrument identity; security_id is text.
--   * numeric for prices.
--   * QUANTITIES ARE UNITS (Amar 2026-11-22, "Units now"): lots x lot_size, as
--     Dhan's position API reports them. The paper position is on the NIFTY index
--     price, whose own lot_units is 1, so lot_size is the near-month NIFTY
--     future's lot_units at entry (65 on 2026-11-22), stored per position.
--     realized_profit / unrealized_profit are index points x units.
--
-- ROLLBACK:  DROP TABLE algo.position_master;

BEGIN;

CREATE TABLE IF NOT EXISTS algo.position_master (
    position_id                 bigint   GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    broker_id                   text     NOT NULL DEFAULT 'paper',
    trade_mode                  text     NOT NULL CHECK (trade_mode IN ('PAPER', 'LIVE')),   -- LIVE = a real Dhan trade (2026-12-29)
    playbook                    text     NOT NULL,   -- the deciding function, e.g. strategy-range-liquidity-sweep
    signal_key                  text     NOT NULL,   -- the playbook's own idea id (the first one, when duplicates merge)
    session_start               bigint   NOT NULL,   -- IST midnight of the session
    security_id                 text     NOT NULL,   -- the traded instrument (paper: the NIFTY index, '13')
    instrument_type             text     NOT NULL,   -- 'INDEX' in paper mode
    exchange_segment            text     NOT NULL,   -- raw Dhan code ('IDX_I' in paper mode)
    trading_symbol              text     NOT NULL,
    underlying_security_id      text     NOT NULL,   -- = the traded instrument in paper mode
    underlying_instrument_type  text     NOT NULL,
    underlying_exchange_segment text     NOT NULL,
    position_type               text     NOT NULL CHECK (position_type IN ('LONG', 'SHORT')),
    product_type                text     NOT NULL DEFAULT 'INTRADAY',
    entry_ts                    bigint   NOT NULL,   -- the signal candle (START)
    lot_size                    integer  NOT NULL CHECK (lot_size > 0),   -- the near-month NIFTY future's lot_units at entry
    buy_qty                     integer  NOT NULL DEFAULT 0 CHECK (buy_qty >= 0),    -- units, cumulative (as legacy / Dhan)
    buy_avg                     numeric,
    sell_qty                    integer  NOT NULL DEFAULT 0 CHECK (sell_qty >= 0),   -- units, cumulative
    sell_avg                    numeric,
    open_avg                    numeric,             -- average price of the units still open (a re-entry resets it)
    stop_loss                   numeric,
    tsl_stop_loss               numeric,             -- a moved stop (trend: to entry, then the trail; the 5 EMA since 2026-12-31: each new swing high)
    t1_target                   numeric,
    target                      numeric,
    risk_pts                    numeric,             -- entry - stop, index points (for R)
    status                      text     NOT NULL CHECK (status IN ('OPEN', 'WATCHING', 'CLOSED', 'REFUSED')),
    refused_reason              text,
    realized_profit             numeric  NOT NULL DEFAULT 0,   -- index points x units
    unrealized_profit           numeric,             -- the risk manager's mark (from P2b)
    t1_booked_ts                bigint,
    reentry_ts                  bigint,
    closed_ts                   bigint,
    exit_reason                 text,
    last_update                 bigint   NOT NULL,   -- candle (START) of the last step applied
    message_sent_at             bigint,              -- wall clock of the last message sent
    confidence                  jsonb,               -- the risk manager's confidence score at entry (2026-12-01,
                                                     -- RECORD ONLY): {"score", "structure", "s_structure", "levels",
                                                     -- "s_levels", "at"}; NULL = none read on the entry candle
    created_at                  bigint   NOT NULL,
    updated_at                  bigint   NOT NULL,

    -- One position per playbook, entry candle and direction: two alerts on the same
    -- candle (10 in the 2026-11-22 limits replay) are the same trade.
    CONSTRAINT position_master_one_per_entry
        UNIQUE (security_id, instrument_type, playbook, entry_ts, position_type),
    -- The balance agrees with the status.
    CONSTRAINT position_master_balance_status
        CHECK ((status = 'OPEN' AND buy_qty <> sell_qty) OR (status <> 'OPEN' AND buy_qty = sell_qty)),
    CONSTRAINT position_master_refused_reason
        CHECK ((status = 'REFUSED') = (refused_reason IS NOT NULL)),
    FOREIGN KEY (security_id, instrument_type)
        REFERENCES algo.instrument_master (security_id, instrument_type)
);

-- The risk manager reads what is open; the per-session counts read by session.
CREATE INDEX IF NOT EXISTS position_master_live
    ON algo.position_master (status) WHERE status IN ('OPEN', 'WATCHING');
CREATE INDEX IF NOT EXISTS position_master_session
    ON algo.position_master (session_start, playbook);

-- PAPER TRADING ON THE OPTION (Amar 2026-11-28; migrations/2026-11-28-option-paper.sql).
-- One row per index position above that bought its option: the 1 ITM option bought
-- (CE for a long, PE for a short) at Dhan's live price when each step was applied.
-- Written ONLY by order-manager, in the same transaction as the index step; read by
-- risk-manager for the daily-loss limit in option rupees. No foreign key to
-- instrument_master: it cannot name a weekly contract. Quantities are units; values
-- are rupees (premium x units).
CREATE TABLE IF NOT EXISTS algo.option_paper_position (
    position_id             bigint   PRIMARY KEY REFERENCES algo.position_master (position_id),
    underlying_security_id  text     NOT NULL,
    option_type             text     NOT NULL CHECK (option_type IN ('CE', 'PE')),
    depth_itm               integer  NOT NULL CHECK (depth_itm >= 0),
    option_security_id      text     NOT NULL,
    exchange_segment        text     NOT NULL,
    trading_symbol          text     NOT NULL,
    strike                  numeric  NOT NULL,
    expiry_ts               bigint   NOT NULL,
    lot_size                integer  NOT NULL CHECK (lot_size > 0),
    buy_qty                 integer  NOT NULL DEFAULT 0 CHECK (buy_qty >= 0),
    buy_value               numeric  NOT NULL DEFAULT 0,
    sell_qty                integer  NOT NULL DEFAULT 0 CHECK (sell_qty >= 0),
    sell_value              numeric  NOT NULL DEFAULT 0,
    open_units              integer  NOT NULL DEFAULT 0 CHECK (open_units >= 0),
    charges_est             numeric  NOT NULL DEFAULT 0,
    realized_rupees         numeric  NOT NULL DEFAULT 0,
    fills                   jsonb    NOT NULL,
    created_at              bigint   NOT NULL,
    updated_at              bigint   NOT NULL,
    CONSTRAINT option_paper_position_units CHECK (open_units = buy_qty - sell_qty)
);

-- REAL DHAN ORDERS (Amar 2026-12-29: "no shadow mode make 5 ema live"; migrations/2026-12-29-order-master.sql, then
-- 2026-12-29-live-orders.sql). One row per order, written ONLY by order-manager and stored BEFORE the order is sent;
-- position_id is empty until the buy is filled and stored. The two unique indexes are what makes a double order
-- impossible: one BUY per trade, ever, and one unfinished SALE. Times are epoch seconds; quantities are units.
CREATE TABLE IF NOT EXISTS algo.order_master (
    order_id            bigint   GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mode                text     NOT NULL CHECK (mode IN ('LIVE')),
    correlation_id      text     NOT NULL CHECK (correlation_id ~ '^[A-Za-z0-9_-]{1,30}$'),   -- Dhan's rule
    position_id         bigint   REFERENCES algo.position_master (position_id),
    playbook            text     NOT NULL,                 -- playbook + entry_ts + position_type = the trade
    session_start       bigint   NOT NULL,
    entry_ts            bigint   NOT NULL,                 -- the trade's entry candle START
    position_type       text     NOT NULL CHECK (position_type IN ('LONG', 'SHORT')),
    kind                text     NOT NULL,                 -- the step: ENTRY, STOP, TARGET, ...
    candle_ts           bigint   NOT NULL,                 -- the step's 5-min candle START
    attempt             integer  NOT NULL DEFAULT 1 CHECK (attempt > 0),
    side                text     NOT NULL CHECK (side IN ('BUY', 'SELL')),
    option_security_id  text     NOT NULL,
    exchange_segment    text     NOT NULL,                 -- raw Dhan code, 'NSE_FNO'
    trading_symbol      text     NOT NULL,                 -- for reading only
    product_type        text     NOT NULL,                 -- INTRADAY
    order_type          text     NOT NULL,                 -- LIMIT
    validity            text     NOT NULL,                 -- DAY
    quantity            integer  NOT NULL CHECK (quantity > 0),      -- units
    limit_price         numeric  NOT NULL CHECK (limit_price > 0),   -- a waiting sale's price is lowered
    last_price          numeric  NOT NULL CHECK (last_price > 0),    -- the option's last price when the order was made
    bid                 numeric,                           -- best prices at that moment: a buy's price is the ask, a sale's the bid
    ask                 numeric,
    request             jsonb    NOT NULL,                 -- the body of Dhan's POST /v2/orders, without the client id
    detail              jsonb    NOT NULL,                 -- contract, option type, lot size: enough to store the fill later
    status              text     NOT NULL,                 -- SENDING / UNKNOWN / REFUSED / NOT_SENT, else Dhan's own word
    broker_order_id     text,
    filled_qty          integer,
    avg_price           numeric,                           -- Dhan's average traded price
    error               text,
    sent_at             bigint,
    filled_at           bigint,
    lease_until         bigint   NOT NULL,                 -- one run works the order until then
    done_at             bigint,                            -- finished: filled, refused, rejected, cancelled or never sent
    created_at          bigint   NOT NULL,
    updated_at          bigint   NOT NULL,
    CONSTRAINT order_master_one_per_step UNIQUE (mode, correlation_id),
    CONSTRAINT order_master_traded_facts CHECK (status <> 'TRADED' OR (broker_order_id IS NOT NULL AND filled_qty > 0
        AND avg_price > 0 AND filled_at IS NOT NULL AND done_at IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS order_master_one_buy
    ON algo.order_master (playbook, entry_ts, position_type) WHERE side = 'BUY';
CREATE UNIQUE INDEX IF NOT EXISTS order_master_one_open_sale
    ON algo.order_master (playbook, entry_ts, position_type) WHERE side = 'SELL' AND done_at IS NULL;

COMMIT;
