-- Migration: the expiry playbook's one-minute option prices (algo.option_1m)
-- ============================================================================
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651), database
--         Algo, schema algo.  CONFIRM THE PROJECT ID BEFORE RUNNING - a second
--         Neon project carries an `algo` schema with the same table names and
--         incompatible columns.
--
-- Agreed with Amar 2026-12-29 ("Build and test", then "deploy now we will test after
-- next expiry"). Applied 2026-12-29. A new table only: nothing existing changes.
-- ROLLBACK: DROP TABLE algo.option_1m (after the playbook's timers are off).

BEGIN;

CREATE TABLE IF NOT EXISTS algo.option_1m (
    ts                          bigint   NOT NULL,   -- the full minute the price belongs to
    read_at                     bigint   NOT NULL,   -- when Dhan answered; a jump needs both readings on time
    underlying_security_id      text     NOT NULL,
    underlying_instrument_type  text     NOT NULL,
    nifty                       numeric  NOT NULL CHECK (nifty > 0),    -- the index at the same moment: it names the ATM
    option_security_id          text     NOT NULL,
    exchange_segment            text     NOT NULL,   -- raw Dhan code, 'NSE_FNO'
    expiry_ts                   bigint   NOT NULL,   -- 00:00 IST of the expiry date
    strike                      numeric  NOT NULL,
    option_type                 text     NOT NULL CHECK (option_type IN ('CE', 'PE')),
    price                       numeric  NOT NULL CHECK (price > 0),
    created_at                  bigint   NOT NULL,
    PRIMARY KEY (option_security_id, ts),
    CONSTRAINT option_1m_full_minute CHECK (ts % 60 = 0 AND read_at >= ts)
);

CREATE INDEX IF NOT EXISTS option_1m_minute ON algo.option_1m (ts);

COMMIT;
