"""
The phone layout of the two briefs (Amar 2026-12-21: "there are too many messages and not giving proper info, it's
crowded" -> "Build and test") - PURE, like brief.py and evening.py.

    morning(inputs, text) -> Message      the 09:35 brief
    evening(inputs, text) -> Message      the ~15:45 brief

The top holds the few lines traded on. Below it come three short sections, always visible, and nothing else (Amar
2026-12-24, both agreed line by line): MORNING - NEXT LEVELS, OPTIONS, DAY RANGE; EVENING - NEXT SESSION, OPTIONS today,
DAY SUMMARY. The long text of brief.build / evening.build is only the fallback.

A top line whose input is missing is left out; a section whose input is missing says so. The handler still logs
brief.build's gaps at ERROR as before. If this module raises, the handler sends the old text instead (logged at ERROR) -
a layout problem never costs the brief.

`Message` is a str (the plain text, also the fallback when Telegram refuses the HTML) carrying `.html`.
"""

import datetime
import html
import logging
import re

from brief import Missing, adr, open_levels, pd_levels, vix_rank
from pd_levels import pre_auction_levels

logger = logging.getLogger()
WEEKDAY = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
NAMES = {"strategy-range-liquidity-sweep": "Sweep", "strategy-trend-pullback": "Trend", "strategy-five-ema-short": "5 EMA"}

NORMAL_DAY_SESSIONS = 20       # a "normal day" = the mean high - low of this many completed sessions (as shown to Amar)
MIDDLE = 33                    # "Nifty now": within +-33% of the middle of today's range = CONSOLIDATING


class Message(str):
    html = ""
    silent = False


def n0(x):
    return f"{float(x):,.0f}"


def rupees(x):
    x = float(x)
    return f"{'+' if x >= 0 else '-'}₹{abs(x):,.0f}"


def day_label(d):
    return f"{WEEKDAY[d.weekday()]} {d:%d %b}"


def twelve(hm):
    """'09:35' -> '9:35 AM'."""
    return datetime.datetime.strptime(hm, "%H:%M").strftime("%I:%M %p").lstrip("0")


def _ok(v):
    return v is not None and not isinstance(v, BaseException)


def _try(f):
    """A top line from f(), or None when its input is missing (the full brief below says why)."""
    try:
        return f()
    except Exception:  # noqa: BLE001 - the same gap is reported by the full brief and its ERROR log
        return None


def _ladder(rows, now_label, now):
    """rows: [(label, value)] with None values dropped; sorted high to low, `now` placed among them with a marker."""
    got = [(lab, float(v)) for lab, v in rows if v is not None]
    if now is not None:
        got.append((now_label, float(now)))
    got.sort(key=lambda r: -r[1])
    w = max(len(lab) for lab, _ in got)
    return [f"{lab:<{w}}  {n0(v):>6}" + ("  ◀" if lab == now_label else "") for lab, v in got]


# ---- the morning's sections below the top (Amar 2026-12-24) -----------------------------------------------------------
def _today(x):
    """(high, low, now) of today so far: the first 15-min candle, stretched by the live price; now None = no live price."""
    o15 = x.get("opening") if isinstance(x.get("opening"), dict) else None
    if not o15:
        raise Missing("no 09:15 15-min candle")
    chain = x.get("chain") if isinstance(x.get("chain"), dict) else None
    now = chain.get("spot") if chain else None
    prices = [now] if now else []
    return max([o15["high"]] + prices), min([o15["low"]] + prices), now or None


def _short_day(d, today):
    return f"{d.day} {d:%b}" + ("" if d.year == today.year else f" {d.year}")


def next_levels(x):
    """The two nearest daily highs above / lows below that no later session has traded through, beyond PDH / PDL and
    beyond today's prices so far. -> (title, table, lines)"""
    daily = x.get("daily") if isinstance(x.get("daily"), list) else None
    if not daily:
        raise Missing("no daily candles")
    pdh, pdl = pd_levels(x)
    hi, lo, _ = _today(x)
    highs, lows = open_levels(daily)
    last = daily[-1]["ts"]                   # yesterday itself is PDH / PDL, in the top already
    above = sorted((b for b in highs if b["ts"] != last and b["high"] > max(pdh, hi)), key=lambda b: b["high"])[:2]
    below = sorted((b for b in lows if b["ts"] != last and b["low"] < min(pdl, lo)), key=lambda b: -b["low"])[:2]

    day = lambda b: _short_day(x["ist_date"](b["ts"]), x["today"])  # noqa: E731
    table = []
    for side, rows, k in (("Above", above, "high"), ("Below", below, "low")):
        if not rows:
            table.append(f"{side}  none stored")
        table += [f"{side if i == 0 else '':<5}  {n0(b[k])}  {day(b)} {k}" for i, b in enumerate(rows)]
    return "NEXT LEVELS (beyond PDH / PDL)", table, []


def _oi_word(ce, pe):
    ce, pe = round(ce, 1), round(pe, 1)
    if ce == pe:
        return ""
    if ce >= 0 and pe >= 0:
        return "calls added more" if ce > pe else "puts added more"
    if ce <= 0 and pe <= 0:
        return "calls cut more" if ce < pe else "puts cut more"
    return "calls added, puts cut" if ce > pe else "puts added, calls cut"


def options(x):
    """What changed in the weekly chain since yesterday's last snapshot. -> (title, table, lines)"""
    c, p = x.get("chain"), x.get("prev_snap")
    if not isinstance(c, dict):
        raise Missing("no option chain")
    if not isinstance(p, dict) or not p:
        raise Missing("no snapshot of yesterday")
    s, title = c["summary"], "OPTIONS since yesterday's close"
    if p.get("near_expiry_ts") is None or x["ist_date"](p["near_expiry_ts"]) != c["expiry"]:
        return title, [], ["New weekly expiry today: nothing to compare with yesterday"]
    ce = (s["ce_oi_total"] / p["near_ce_oi_total"] - 1) * 100
    pe = (s["pe_oi_total"] / p["near_pe_oi_total"] - 1) * 100
    word = _oi_word(ce, pe)
    table = [f"Call OI  {ce:>+6.1f}%", f"Put OI   {pe:>+6.1f}%" + (f"  {word}" if word else ""),
             f"PCR      {p['near_pcr_oi']:.2f} → {s['pcr_oi']:.2f}"]
    moved = [f"{lab}: {n0(a)} → {n0(b)}" for lab, a, b in
             (("Call wall", p["near_max_oi_call"], s["max_oi_call"]), ("Put wall", p["near_max_oi_put"], s["max_oi_put"]),
              ("Max pain", p["near_max_pain"], s["max_pain"])) if float(a) != float(b)]
    return title, table, moved or ["Walls and max pain: unchanged"]


def range_place(hi, lo, now, label="Nifty now"):
    """Where `now` is in today's range: -100% = the low, 0 = the middle, +100% = the high."""
    pct = round((2 * (now - lo) / (hi - lo) - 1) * 100)
    word = "TRADING NEAR THE HIGH" if pct > MIDDLE else "TRADING NEAR THE LOW" if pct < -MIDDLE else "CONSOLIDATING"
    return f"{label}: {word}, {f'{pct:+d}' if pct else '0'}% of the range"


def day_range(x):
    """How far a normal day could stretch ("Day high" / "Day low", Amar's words: where a normal-sized day would end, not
    today's actual high / low), and where price is in today's range. -> (title, table, lines)"""
    hi, lo, now = _today(x)
    daily = x.get("daily") if isinstance(x.get("daily"), list) else []
    normal, rng = adr(daily, NORMAL_DAY_SESSIONS), hi - lo
    row = lambda lab, v, tail="": f"{lab:<8}  {v}{tail}"  # noqa: E731
    table = []
    if rng < normal:
        pct = lambda v: f" ({(v / now - 1) * 100:+.2f}%)" if now else ""  # noqa: E731
        up, down = lo + normal, hi - normal
        table = [row("Day high", n0(up), pct(up)), row("Day low", n0(down), pct(down))]
    lines = [] if rng < normal else ["Already bigger than a normal day"]
    # each on its own, a blank line around it, its numbers bold (Amar 2026-12-24; Telegram drops blank lines at the very end)
    lines += ["", f"Range so far: {n0(rng)} pts (normal day: {n0(normal)})",
              "", range_place(hi, lo, now) if now and rng > 0 else "Nifty now: missing (no live price)"]
    return "DAY RANGE", table, lines


BOLD_NUMBERS = ("Range so far", "Nifty now", "Range today", "Nifty ended", "Nifty so far")


def _bold_numbers(t):
    return re.sub(r"[+-]?\d[\d,]*%?", lambda m: f"<b>{m.group()}</b>", t)


def _message(which, top, ladder, after, sections, x):
    """The top exactly as before, then the three sections. A section that cannot be built is one "missing" line: an
    absent input is already reported (the long brief's gaps), anything else is a bug and is logged at ERROR here."""
    esc = lambda t: html.escape(t, quote=False)  # noqa: E731
    parts = [([t for t, _ in top], "\n".join(f"<b>{esc(t)}</b>" if b else esc(t) for t, b in top))]
    # Not <pre>: Telegram puts a COPY CODE button under it (Amar 2026-12-24). A quote box of monospaced lines instead.
    pre = lambda rows: "<blockquote>" + "\n".join(f"<code>{esc(r)}</code>" for r in rows) + "</blockquote>"  # noqa: E731
    if ladder:
        parts.append((ladder, pre(ladder)))
    if after:
        parts.append(([t for t, _ in after], "\n".join(f"<b>{esc(t)}</b>" if b else esc(t) for t, b in after)))
    for name, section in sections:
        try:
            title, table, lines = section(x)
        except Exception as exc:  # noqa: BLE001 - one section never costs the others
            if not isinstance(exc, Missing):
                logger.error("%s brief: the %s section FAILED: %s", which, name, exc, exc_info=True)
            title, table, lines = name, [], [f"missing - {exc}" if isinstance(exc, Missing) else "missing"]
        parts.append((["", title] + table + lines,
                      "\n".join([f"\n<b>{esc(title)}</b>"] + ([pre(table)] if table else []) +
                                [_bold_numbers(esc(t)) if t.startswith(BOLD_NUMBERS) else esc(t) for t in lines])))
    m = Message("\n".join("\n".join(rows) for rows, _ in parts))
    m.html = "\n".join(h for _, h in parts)
    return m


def with_line(message, line):
    """`message` with one more line at its end: a Message keeps its HTML, a plain str stays plain; no line = unchanged."""
    if not line:
        return message
    m = Message(f"{message}\n\n{line}")
    if getattr(message, "html", ""):
        m.html = f"{message.html}\n\n<b>{html.escape(line, quote=False)}</b>"
    return m


# ---- 09:35 ----------------------------------------------------------------------------------------------------------
def morning(x, text):
    today = x["today"]
    top = [(f"☀️ NIFTY · {day_label(today)} · {twelve(x['clock'])}", True)]
    o15 = x.get("opening") if isinstance(x.get("opening"), dict) else None
    daily = x.get("daily") if isinstance(x.get("daily"), list) and x.get("daily") else None
    chain = x.get("chain") if isinstance(x.get("chain"), dict) else None
    spot = chain.get("spot") if chain else None
    pdc = daily[-1]["close"] if daily else None
    if o15:
        gap = f" (gap {o15['open'] - pdc:+,.0f})" if pdc is not None else ""
        top.append((f"Open {n0(o15['open'])}{gap}" + (f", now {n0(spot)}" if spot else ""), False))
        body = o15["close"] - o15["open"]
        colour = "green" if body > 0 else "red" if body < 0 else "doji"
        top.append((f"First 15 min: {colour}, {body:+,.0f} pts", False))
    if chain and chain["expiry"] == today:
        top.append(("Expiry today", True))
    pd = _try(lambda: pd_levels(x))
    s = chain["summary"] if chain else {}
    rows = [("Call wall", s.get("max_oi_call")), ("PDH", pd[0] if pd else None),
            ("15-min high", o15["high"] if o15 else None), ("Prev close", pdc), ("Max pain", s.get("max_pain")),
            ("Put wall", s.get("max_oi_put")), ("15-min low", o15["low"] if o15 else None), ("PDL", pd[1] if pd else None)]
    ladder = _ladder(rows, "Now", spot) if any(v is not None for _, v in rows) else []
    after = []
    if chain and s.get("straddle") and spot:
        after.append((f"Expected range {n0(spot - s['straddle'])} to {n0(spot + s['straddle'])}", False))
    v = x.get("vix_now")
    if _ok(v):
        rank = _try(lambda: vix_rank(x["vix_daily"], x["today_start"], v["value"], x["vix_rank_sessions"]))
        after.append((f"VIX {v['value']:.2f}" + (f" ({rank[1]:+.1f}%)" if rank else ""), False))
    return _message("morning", top, ladder, after,
                    (("NEXT LEVELS", next_levels), ("OPTIONS", options), ("DAY RANGE", day_range)), x)


# ---- ~15:45 ---------------------------------------------------------------------------------------------------------
def _day_bars(x):
    """(high, low, last price, final) of today's stored 5-min candles; final = the 15:25 candle is in."""
    bars = x.get("bars") if isinstance(x.get("bars"), list) else None
    if not bars:
        raise Missing("no 5-min candle stored today")
    return (max(b["high"] for b in bars), min(b["low"] for b in bars), bars[-1]["close"],
            any(x["ist_hm"](b["ts"]) == "15:25" for b in bars))


def _snaps(x):
    snaps = x.get("snapshots") if isinstance(x.get("snapshots"), list) else None
    if not snaps:
        raise Missing("no option snapshot stored today")
    return snaps


def next_expiry(x):
    """The first weekly expiry after today: from the evening chain read, else the last snapshot's own expiry; None when
    neither has one (expiry day and the chain read failed)."""
    c = x.get("chain")
    if isinstance(c, dict) and c.get("expiries"):
        dates = c["expiries"]
    else:
        try:
            dates = [x["ist_date"](_snaps(x)[-1]["near_expiry_ts"])]
        except (Missing, KeyError, TypeError):
            dates = []
    return min((d for d in dates if d > x["today"]), default=None)


def next_session(x):
    """The next trading day: its levels high to low around the last price, the straddle's range, the weekly expiry and
    the holidays before it. A holiday is a row of algo.trading_holiday; no row on a weekday = a session, as the auth
    gate and the risk manager read it. -> (title, table, lines)"""
    today, bars = x["today"], x["bars"] if isinstance(x.get("bars"), list) else None
    hi, lo, last, _ = _day_bars(x)
    daily = x.get("daily") if isinstance(x.get("daily"), list) else None
    if not daily:
        raise Missing("no daily candles")
    closed = x.get("holidays") if isinstance(x.get("holidays"), dict) else None
    is_open = lambda d: d.weekday() < 5 and d not in (closed or {})  # noqa: E731
    one = datetime.timedelta(days=1)
    nxt = today + one
    while not is_open(nxt):
        nxt += one
    expiry = next_expiry(x)

    pdh, pdl, problem = pre_auction_levels(bars)      # as tomorrow's daily read will store them
    if problem:
        pdh, pdl = hi, lo
    highs, lows = open_levels(daily)                  # untaken before today; today's own extremes are PDH / PDL
    named = lambda b, k: (b[k], f"{_short_day(x['ist_date'](b['ts']), today)} {k}")  # noqa: E731
    rows = [named(b, "high") for b in sorted((b for b in highs if b["high"] > hi), key=lambda b: b["high"])[:2]]
    rows += [(pdh, "PDH"), (last, "Last price  ◀"), (pdl, "PDL")]
    rows += [named(b, "low") for b in sorted((b for b in lows if b["low"] < lo), key=lambda b: -b["low"])[:2]]
    rows.sort(key=lambda r: -r[0])
    table = [f"{n0(v):>6}  {lab}" for v, lab in rows]

    lines = []
    try:
        snap = _snaps(x)[-1]
        if x["ist_date"](snap["near_expiry_ts"]) == today:
            lines.append("Expected range: new weekly expiry, see the morning brief")
        else:
            s = snap["near_straddle"]
            lines.append(f"Expected range till expiry: {n0(last - s)} to {n0(last + s)}")
    except (Missing, KeyError, TypeError):
        lines.append("Expected range till expiry: missing")
    end = expiry or nxt
    span = [today + one * i for i in range(1, (end - today).days + 1)]
    if expiry:
        left = sum(1 for d in span if is_open(d))
        lines.append(f"Weekly expiry: {day_label(expiry)}, {left} session{'' if left == 1 else 's'} left")
    else:
        lines.append("Weekly expiry: missing")
    if closed is None:
        lines.append("Holidays: missing")
    else:
        shut = [d for d in span if d.weekday() < 5 and d in closed]
        if shut:
            lines.append("Market closed: " + ", ".join(day_label(d) + (f" ({closed[d]})" if closed[d] else "") for d in shut))
        unknown = sorted({d.year for d in span} - {d.year for d in closed})
        lines += [f"{y} holidays not loaded" for y in unknown]
    return f"NEXT SESSION: {day_label(nxt)}" + (" (expiry day)" if expiry == nxt else ""), table, lines


def options_today(x):
    """The weekly chain from the day's first stored snapshot to its last. -> (title, table, lines)"""
    snaps = _snaps(x)
    if len(snaps) < 2:
        raise Missing("only one option snapshot stored today")
    a, b = snaps[0], snaps[-1]
    at = lambda s: twelve(x["ist_hm"](s["snapshot_ts"]))  # noqa: E731
    ce = (b["near_ce_oi_total"] / a["near_ce_oi_total"] - 1) * 100
    pe = (b["near_pe_oi_total"] / a["near_pe_oi_total"] - 1) * 100
    word = _oi_word(ce, pe)
    table = [f"{'Call OI':<9}  {ce:+.1f}%" + (f"  {word}" if word else ""), f"{'Put OI':<9}  {pe:+.1f}%",
             f"{'PCR':<9}  {a['near_pcr_oi']:.2f} → {b['near_pcr_oi']:.2f}"]
    same = []
    for lab, k in (("Call wall", "near_max_oi_call"), ("Put wall", "near_max_oi_put"), ("Max pain", "near_max_pain")):
        if float(a[k]) == float(b[k]):
            same.append(lab)
        else:
            table.append(f"{lab:<9}  {n0(a[k])} → {n0(b[k])}")
    said = "Walls and max pain" if len(same) == 3 else " and ".join(same).capitalize()
    expired = x["ist_date"](b["near_expiry_ts"]) == x["today"]
    return (f"OPTIONS today ({at(a)} → {at(b)})" + (", expired today" if expired else ""), table,
            [f"{said}: unchanged"] if same else [])


def day_summary(x):
    """VIX, the day trend, today's range against a normal day and where the price ended in it. Each line stands on its
    own: a missing input costs only its line. -> (title, table, lines)"""
    v, vd = x.get("vix_now"), x.get("vix_daily")
    vix = (f"{v['value']:.2f} ({(v['value'] / vd[-1]['close'] - 1) * 100:+.1f}%)"
           if isinstance(v, dict) and isinstance(vd, list) and vd else "missing")
    rows = x.get("sentiments") if isinstance(x.get("sentiments"), list) else None
    if rows:
        seen = [r.get("day_trend") or "none" for r in rows]
        n = sum(1 for p, q in zip(seen, seen[1:]) if p != q)
        trend = f"{seen[-1]} at close, " + ("never changed" if n == 0 else f"changed {n} time{'' if n == 1 else 's'}")
    else:
        trend = "missing"
    lines = []
    try:
        hi, lo, last, final = _day_bars(x)
        try:
            normal = n0(adr(x["daily"] if isinstance(x.get("daily"), list) else [], NORMAL_DAY_SESSIONS))
        except Missing:
            normal = "missing"
        lines = ["", f"Range today: {n0(hi - lo)} pts (normal day: {normal})"]
        if hi > lo:
            lines += ["", range_place(hi, lo, last, "Nifty ended" if final else "Nifty so far")]
    except Missing as exc:
        lines = [f"Range today: missing - {exc}"]
    return "DAY SUMMARY", [f"{'VIX':<9}  {vix}", f"{'Day trend':<9}  {trend}"], lines


def evening(x, text):
    today = x["today"]
    top = [(f"🌙 NIFTY · {day_label(today)}", True)]
    bars = x.get("bars") if isinstance(x.get("bars"), list) and x.get("bars") else None
    daily = x.get("daily") if isinstance(x.get("daily"), list) and x.get("daily") else None
    if bars:
        hm = x["ist_hm"]
        final = any(hm(b["ts"]) == "15:25" for b in bars)
        dh, dl, close = max(b["high"] for b in bars), min(b["low"] for b in bars), bars[-1]["close"]
        where = ""
        if dh > dl:
            p = (close - dl) / (dh - dl)
            where = ", near the day's high" if p >= 0.9 else ", near the day's low" if p <= 0.1 else ""
        # Not "close": since 2026-12-07 the auction that sets the official close runs after 15:30 (evening.py).
        last = f"Last price {twelve(hm(int(bars[-1]['ts']) + 300))}: {n0(close)}"
        if daily:
            pdc = daily[-1]["close"]
            top.append((f"{last} ({close - pdc:+,.0f}, {(close - pdc) / pdc * 100:+.2f}%){where}"
                        + ("" if final else " - not final"), False))
        else:
            top.append((f"{last}{where}", False))
        top.append((f"Day range {n0(dl)} to {n0(dh)}", False))
    res = x.get("trade_results")
    if _ok(res):
        trades = [r for r in res if r["status"] != "REFUSED"]
        if not trades:
            top.append(("No trades today", True))
        else:
            nets = []
            rows = []
            for r in sorted(trades, key=lambda r: int(r["entry_ts"])):
                gamma = r["playbook"] == "strategy-gamma-blast"          # its entry is a minute, and it buys a call or a put
                hm = twelve(x["ist_hm"](int(r["entry_ts"]) + (0 if gamma else 300)))[:-3]   # the entry candle's close, 1:35 (no AM / PM)
                who = (f"{hm} Expiry {'call' if r['position_type'] == 'LONG' else 'put'}" if gamma else
                       f"{hm} {NAMES.get(r['playbook'], r['playbook'])} {r['position_type'].lower()}")
                if r.get("realized_rupees") is not None and int(r.get("open_units") or 0) == 0:
                    net = float(r["realized_rupees"]) - float(r["charges_est"])
                    nets.append(net)
                    rows.append((f"{'✅' if net > 0 else '❌' if net < 0 else '⚪'} {who} {rupees(net)}", False))
                elif r.get("realized_rupees") is not None:
                    rows.append((f"⏳ {who} still open", False))
                else:
                    lp = float(r["realized_profit"]) / int(r["lot_size"])
                    rows.append((f"{'✅' if lp > 0 else '❌' if lp < 0 else '⚪'} {who} {lp:+.1f} lot-pts (no option)", False))
            won = sum(1 for n in nets if n > 0)
            top.append((f"Trades {rupees(sum(nets))} · {len(trades)} trade{'' if len(trades) == 1 else 's'}, {won} won", True))
            top += rows
    else:
        top.append(("Trades: missing", False))
    return _message("evening", top, [], [],
                    (("NEXT SESSION", next_session), ("OPTIONS", options_today), ("DAY SUMMARY", day_summary)), x)
