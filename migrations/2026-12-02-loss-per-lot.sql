-- Migration: lots by the daily-loss room (the per-lot budget)
-- ============================================================================
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651), database
--         Algo, schema algo.  CONFIRM THE PROJECT ID BEFORE RUNNING - a second
--         Neon project carries an `algo` schema with the same table names and
--         incompatible columns.
--
-- Amar 2026-12-02: after 12-01 ended at ₹-23,794 against the ₹20,000 option-rupee
-- daily-loss limit (checked once per 5-min tick), "1" (block an entry the room
-- cannot cover) -> "we can adjust the lots as well right if it is going to fill"
-- -> "Cut lots" -> "yes like this only".
--
-- risk-manager: room = daily_loss_limit_rupees + the day's option result; a new
-- entry or re-entry may take room // loss_per_lot_rupees lots (each playbook at
-- most its own 3); 0 = exit only. NULL = the rule is off. 2,392 = a realistic
-- 3-lot one-trade loss (p95 of 98 losing trades 07-01..11-27, ₹7,175) / 3 -
-- pattern-recorder/replay/out/loss-room-2026-12-02/.
--
-- Additive: one new nullable column; existing rows stay NULL (rule off). Apply
-- BEFORE deploying the risk-manager that reads it (that SELECT names the column).
-- The control row that switches the rule on is a separate INSERT at deploy.
--
-- ROLLBACK: ALTER TABLE algo.risk_control DROP COLUMN loss_per_lot_rupees;
--           (after rolling risk-manager back to a version that does not read it)
-- ============================================================================

BEGIN;

ALTER TABLE algo.risk_control ADD COLUMN IF NOT EXISTS loss_per_lot_rupees numeric
    CHECK (loss_per_lot_rupees > 0);

COMMENT ON COLUMN algo.risk_control.loss_per_lot_rupees IS
    'daily-loss room each lot of a new entry / re-entry needs, option rupees (2026-12-02); lots = room // this, at most the playbook''s 3; NULL = off';

COMMIT;
