-- strategy-gamma-blast: the option prices it reads once a minute on an expiry day (Amar 2026-12-29).
-- Project AI Trader APP (nameless-mountain-15353651), database Algo. Every time is epoch seconds.
-- About 1,100 rows per expiry day: 14 options (the ATM and 3 strikes each side, call and put) x about 76 minutes.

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
