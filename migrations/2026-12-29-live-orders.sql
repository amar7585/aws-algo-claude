-- Migration: real Dhan orders for one playbook (algo.order_master, algo.position_master)
-- ============================================================================
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651), database
--         Algo, schema algo.  CONFIRM THE PROJECT ID BEFORE RUNNING - a second
--         Neon project carries an `algo` schema with the same table names and
--         incompatible columns.
--
-- Amar 2026-12-29: "no shadow mode make 5 ema live"; "Build, test and deploy both
-- functions with live"; "do all the steps".
--
--   * algo.order_master: SHADOW is gone, the only mode is LIVE. A row is stored BEFORE
--     its order is sent, so position_id is empty until the buy is filled and stored.
--     New: the trade's own key (session_start, entry_ts, position_type), `detail` (what
--     the trade record needs if a run dies after the fill), `lease_until` (one run works
--     an order at a time), `done_at` (the order is finished).
--   * THE TABLE ITSELF REFUSES A DOUBLE ORDER: one BUY per trade, ever, and one
--     unfinished SALE per trade.
--   * algo.position_master.trade_mode also takes LIVE.
--
-- The table must be EMPTY (it was, 2026-12-29: no paper trade ran in shadow mode); the
-- guard below stops the migration otherwise. The result is identical to
-- order-manager/schema.sql, apart from the column order.
--
-- ROLLBACK (only while no LIVE row exists): deploy the older order-manager, then
--   DROP INDEX algo.order_master_one_buy, algo.order_master_one_open_sale; drop the
--   three constraints added below, the six new columns, and put back the two CHECKs of
--   migrations/2026-12-29-order-master.sql and trade_mode IN ('PAPER').

BEGIN;
SET LOCAL lock_timeout = '5s';

DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM algo.order_master) THEN
        RAISE EXCEPTION 'algo.order_master is not empty - decide what its rows become first';
    END IF;
END $$;

ALTER TABLE algo.order_master
    DROP CONSTRAINT order_master_shadow_not_sent,
    DROP CONSTRAINT order_master_mode_check,
    ALTER COLUMN position_id DROP NOT NULL,
    ADD COLUMN session_start  bigint  NOT NULL,
    ADD COLUMN entry_ts       bigint  NOT NULL,
    ADD COLUMN position_type  text    NOT NULL,
    ADD COLUMN detail         jsonb   NOT NULL,
    ADD COLUMN lease_until    bigint  NOT NULL,
    ADD COLUMN done_at        bigint,
    ADD CONSTRAINT order_master_mode_check CHECK (mode IN ('LIVE')),
    ADD CONSTRAINT order_master_position_type_check CHECK (position_type IN ('LONG', 'SHORT')),
    ADD CONSTRAINT order_master_traded_facts CHECK (status <> 'TRADED' OR (broker_order_id IS NOT NULL AND filled_qty > 0
        AND avg_price > 0 AND filled_at IS NOT NULL AND done_at IS NOT NULL));

CREATE UNIQUE INDEX order_master_one_buy
    ON algo.order_master (playbook, entry_ts, position_type) WHERE side = 'BUY';
CREATE UNIQUE INDEX order_master_one_open_sale
    ON algo.order_master (playbook, entry_ts, position_type) WHERE side = 'SELL' AND done_at IS NULL;

ALTER TABLE algo.position_master
    DROP CONSTRAINT position_master_trade_mode_check,
    ADD CONSTRAINT position_master_trade_mode_check CHECK (trade_mode IN ('PAPER', 'LIVE'));

COMMIT;
