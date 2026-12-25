-- journal : the price-behaviour journal table
--
-- Target: Neon project "AI Trader APP" (nameless-mountain-15353651),
--         database Algo, schema algo.
--
-- SEPARATE FROM THE LIVE FLOW. No Lambda reads or writes this table, and it has
-- no foreign key. Rows are written by hand, on Amar's OK.
--
-- NOT for a day's trades: those go to algo.session_observations
-- (docs/session-observation-runbook.md). How this is used: journal/README.md.
--
-- One row per topic (one behaviour), updated as the discussion grows. The dated
-- discussion itself is in journal/topics/<topic>.md.
-- Every time value is epoch seconds, bigint.

BEGIN;

CREATE TABLE IF NOT EXISTS algo.trading_journal (
    topic            text     PRIMARY KEY   -- the file name without .md, e.g. fast-move-from-15min-high
        CHECK (topic ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    title            text     NOT NULL,
    behaviour        text     NOT NULL,     -- what price does, in Amar's words
    conditions       text,                  -- when it happens: levels, time, volatility, OI, expiry
    why              text,                  -- why it may happen: who is trapped, booking, entering
    possible_trades  text,                  -- direction, entry idea, stop, target, what proves it wrong
    how_it_helps     text,                  -- new idea, better entry / exit, stay out; which playbook
    facts_checked    text,                  -- how often in our data, with dates, failures included
    key_points       text,
    contradictions   text,                  -- whose view, the numbers, resolved or open
    status           text     NOT NULL
        CHECK (status IN ('idea', 'seen_again', 'measured')),
    next_step        text,
    related          jsonb    CHECK (jsonb_typeof(related) = 'object'),   -- other topics, rows, files
    created_at       bigint   NOT NULL,
    updated_at       bigint   NOT NULL
);

COMMIT;
