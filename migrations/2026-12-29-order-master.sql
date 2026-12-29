-- Migration: the order table for shadow mode (algo.order_master)
-- ============================================================================
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651), database
--         Algo, schema algo.  CONFIRM THE PROJECT ID BEFORE RUNNING - a second
--         Neon project carries an `algo` schema with the same table names and
--         incompatible columns.
--
-- Agreed with Amar 2026-12-29 ("Build, test, add the table, deploy outside market
-- hours; no orders sent"; plan: pattern-recorder/replay/out/p5-dhan-orders-2026-11-28/
-- shadow-plan.md, git-ignored).
--
--   * one row per Dhan order the system WOULD send: one for every paper option fill,
--     written ONLY by order-manager (ORDER_MODE=shadow). Nothing is sent, and the
--     mode check refuses anything but SHADOW: SANDBOX / LIVE need their own migration.
--   * position_id -> algo.position_master. No foreign key to algo.instrument_master:
--     it cannot name a weekly contract (measured 2026-11-28).
--
-- Additive: one new table, nothing existing is altered. Identical to order-manager/schema.sql.
--
-- APPLIED 2026-12-29 20:09:29 IST (after the session, no position open), on Amar's "Build and deploy": 30 columns,
-- empty, owner neondb_owner.
--
-- ROLLBACK:  set ORDER_MODE=off on order-manager FIRST, then  DROP TABLE algo.order_master;

BEGIN;
SET LOCAL lock_timeout = '5s';

CREATE TABLE IF NOT EXISTS algo.order_master (
    order_id            bigint   GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    mode                text     NOT NULL CHECK (mode IN ('SHADOW')),   -- SANDBOX / LIVE come with their own migration
    correlation_id      text     NOT NULL CHECK (correlation_id ~ '^[A-Za-z0-9_-]{1,30}$'),   -- Dhan's rule
    position_id         bigint   NOT NULL REFERENCES algo.position_master (position_id),
    playbook            text     NOT NULL,
    kind                text     NOT NULL,                 -- the step: ENTRY, T1, STOP, TARGET, ...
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
    limit_price         numeric  NOT NULL CHECK (limit_price > 0),
    last_price          numeric  NOT NULL CHECK (last_price > 0),    -- = the paper fill's price
    bid                 numeric,                           -- best prices at that moment; buys only (the chain read)
    ask                 numeric,
    request             jsonb    NOT NULL,                 -- the body for Dhan's POST /v2/orders, without the client id
    status              text     NOT NULL,                 -- SHADOW; later Dhan's own order status
    broker_order_id     text,                              -- from here to filled_at: NULL in shadow
    filled_qty          integer,
    avg_price           numeric,
    error               text,
    sent_at             bigint,
    filled_at           bigint,
    created_at          bigint   NOT NULL,
    updated_at          bigint   NOT NULL,
    CONSTRAINT order_master_one_per_step UNIQUE (mode, correlation_id),
    -- A shadow order was never sent, so it can carry nothing from the broker.
    CONSTRAINT order_master_shadow_not_sent CHECK (mode <> 'SHADOW' OR (status = 'SHADOW' AND broker_order_id IS NULL
        AND filled_qty IS NULL AND avg_price IS NULL AND sent_at IS NULL AND filled_at IS NULL))
);

COMMIT;
