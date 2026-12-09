-- Migration: Amar's own chart marks on algo.session_observations
-- ============================================================================
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651), database
--         Algo, schema algo.  CONFIRM THE PROJECT ID BEFORE RUNNING - a second
--         Neon project carries an `algo` schema with the same table names and
--         incompatible columns.
--
-- Agreed with Amar 2026-12-09 (option B, "yes with option b"). Since 2026-11-20
-- alert_ts / entry_ts / entry_price hold the MACHINE's values, and Amar's own
-- marks lived only in `notes`, where they cannot be queried. These columns hold
-- what he draws on each day's screenshot, so his labelled trades - the winners
-- AND the ones he marks as failed - can be measured directly: which OI / volume
-- checks pick his trades out, how near his entry, and which stay off his
-- failed ones (docs/session-observation-runbook.md).
--
--   marked_direction     'long' | 'short' - his trade box
--   marked_entry_ts      the 5-min candle his entry sits in (where his box
--                        starts) - its START epoch, the candle_5min convention
--   marked_entry_price   his entry price (chart axis label)
--   marked_stop_price    his stop (top / bottom of the box)
--   marked_target_price  his target (the other edge of the box)
--   marked_result        'success' | 'failed' - his label; for rows logged
--                        before 2026-12-09 it is read from his box against the
--                        candles (which edge traded first) and the row's notes
--                        say so
--   marked_labels        every other mark on his chart, a JSON array of
--                        objects: {"label": text as drawn, "kind": "candle" |
--                        "zone" | "line" | "exit" | "indicator" | "note",
--                        "ts" | "from_ts" + "to_ts" (5-min START epochs),
--                        "price" | "low" + "high"}
--
-- outcome (what price did) and the machine's alert_ts / entry_ts / entry_price
-- are unchanged. Rows 2026-11-16 .. 11-19 keep his marks in entry_ts /
-- entry_price as before (nothing moved); the new columns repeat them.
--
-- Additive: seven nullable columns and four checks. No Lambda writes this
-- table; its one reader in code (pattern-recorder/replay/fetch.py) selects *
-- into JSON and is unaffected. A fresh database gets the same from
-- observations/schema.sql.
--
-- APPLIED: see the bottom of this file.
--
-- ROLLBACK:
--   ALTER TABLE algo.session_observations
--       DROP CONSTRAINT IF EXISTS session_observations_marked_direction,
--       DROP CONSTRAINT IF EXISTS session_observations_marked_result,
--       DROP CONSTRAINT IF EXISTS session_observations_marked_sides,
--       DROP CONSTRAINT IF EXISTS session_observations_marked_labels_array,
--       DROP COLUMN IF EXISTS marked_direction,
--       DROP COLUMN IF EXISTS marked_entry_ts,
--       DROP COLUMN IF EXISTS marked_entry_price,
--       DROP COLUMN IF EXISTS marked_stop_price,
--       DROP COLUMN IF EXISTS marked_target_price,
--       DROP COLUMN IF EXISTS marked_result,
--       DROP COLUMN IF EXISTS marked_labels;
-- ============================================================================

BEGIN;

SET LOCAL lock_timeout = '5s';

ALTER TABLE algo.session_observations
    ADD COLUMN IF NOT EXISTS marked_direction     text,      -- 'long' | 'short'
    ADD COLUMN IF NOT EXISTS marked_entry_ts      bigint,    -- his entry candle (5-min START epoch)
    ADD COLUMN IF NOT EXISTS marked_entry_price   numeric,
    ADD COLUMN IF NOT EXISTS marked_stop_price    numeric,
    ADD COLUMN IF NOT EXISTS marked_target_price  numeric,
    ADD COLUMN IF NOT EXISTS marked_result        text,      -- 'success' | 'failed'
    ADD COLUMN IF NOT EXISTS marked_labels        jsonb;     -- his other chart marks (array)

ALTER TABLE algo.session_observations
    ADD CONSTRAINT session_observations_marked_direction
        CHECK (marked_direction IS NULL OR marked_direction IN ('long', 'short')),
    ADD CONSTRAINT session_observations_marked_result
        CHECK (marked_result IS NULL OR marked_result IN ('success', 'failed')),
    -- A short's stop is above its entry and its target below; a long the other way round.
    ADD CONSTRAINT session_observations_marked_sides
        CHECK (marked_direction IS NULL OR marked_entry_price IS NULL OR (
            (marked_stop_price IS NULL OR CASE marked_direction
                WHEN 'short' THEN marked_stop_price > marked_entry_price
                ELSE marked_stop_price < marked_entry_price END)
            AND (marked_target_price IS NULL OR CASE marked_direction
                WHEN 'short' THEN marked_target_price < marked_entry_price
                ELSE marked_target_price > marked_entry_price END))),
    ADD CONSTRAINT session_observations_marked_labels_array
        CHECK (marked_labels IS NULL OR jsonb_typeof(marked_labels) = 'array');

COMMIT;

-- APPLIED 2026-12-09 22:57:47 IST to project nameless-mountain-15353651 / database Algo (one
-- transaction, lock_timeout 5s; target checked: database Algo, instrument_master.security_id text):
-- session_observations 16 -> 23 columns, 16 rows untouched (the seven new columns NULL on all),
-- the four checks in place. Backfilled the same evening from Amar's screenshots and the rows' notes
-- (each row's notes end with a "MARKED COLUMNS" line naming its source).
