-- algo.trading_holiday - NSE trading holidays 2027
--
-- NSE's list for 2027: circular NSE/CMTR/78111 of 2026-12-22 (F&O: NSE/FAOP/78112).
-- The circular PDF itself could not be opened when this was written (2026-12-25), so
-- the rows were taken from:
--   * the first nine: NSE's own holidays page, year 2027, Equities - Trading Holidays;
--   * 2027-10-29: NOT in that page's table. It is in three news reports of the circular
--     (INDmoney, Devdiscourse / ANI, Asianet / ANI), which all count 10 weekday closures
--     with Muhurat trading that day; the ANI text quotes "Muhurat Trading will be conducted on Friday, October 29, 2027".
-- The three reports agree with the page on the other nine. Amar confirmed all 10 on
-- 2026-12-25. Every weekday was verified against the date; none falls at a weekend.
-- Not yet cross-checked against generate_seed.py (exchange_calendars trails the circular).
--
-- Re-runnable: the upsert refreshes description, source and updated_at.

INSERT INTO algo.trading_holiday (trade_date, description, source, updated_at)
VALUES
    (DATE '2027-01-26', 'Republic Day',                     'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Tue
    (DATE '2027-03-10', 'Id-Ul-Fitr (Ramadan Eid)',         'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Wed
    (DATE '2027-03-22', 'Holi',                             'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Mon
    (DATE '2027-03-26', 'Good Friday',                      'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Fri
    (DATE '2027-04-14', 'Dr. Baba Saheb Ambedkar Jayanti',  'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Wed
    (DATE '2027-04-15', 'Shri Ram Navami',                  'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Thu
    (DATE '2027-04-19', 'Shri Mahavir Jayanti',             'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Mon
    (DATE '2027-05-17', 'Bakri Id',                         'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Mon
    (DATE '2027-06-16', 'Muharram',                         'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint),  -- Wed
    (DATE '2027-10-29', 'Diwali Laxmi Pujan',               'NSE trading holiday list 2027', EXTRACT(EPOCH FROM now())::bigint)   -- Fri
ON CONFLICT (trade_date) DO UPDATE SET
    description = EXCLUDED.description,
    source      = EXCLUDED.source,
    updated_at  = EXCLUDED.updated_at;
