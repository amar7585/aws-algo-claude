-- Migration: the trend confidence score on each position (RECORD ONLY)
-- ============================================================================
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651), database
--         Algo, schema algo.  CONFIRM THE PROJECT ID BEFORE RUNNING - a second
--         Neon project carries an `algo` schema with the same table names and
--         incompatible columns.
--
-- Amar 2026-11-30 / 2026-12-01: market structure is a confirmation that gives a
-- CONFIDENCE score for the trend ("for now it is only fixed lot size"); the score
-- lives in risk-manager ("yes in risk manager"), built on structure + levels
-- ("Yes, structure base"), recorded now ("build righ away"). risk-manager hands it
-- to every playbook; a playbook carries its side on the ENTRY / REJECTED it makes
-- on that candle; order-manager stores it here and shows it in the entry message.
-- It changes no lot, mode or limit.
--
-- Additive: one new nullable column; existing rows stay NULL. Identical to
-- order-manager/schema.sql. Apply BEFORE deploying the order-manager that writes it.
--
-- ROLLBACK: ALTER TABLE algo.position_master DROP COLUMN confidence;
-- ============================================================================

BEGIN;

ALTER TABLE algo.position_master ADD COLUMN IF NOT EXISTS confidence jsonb;

COMMENT ON COLUMN algo.position_master.confidence IS
    'risk-manager confidence score at entry (2026-12-01, record only): score, structure, s_structure, levels, s_levels, at';

COMMIT;
