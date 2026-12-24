"""
The phone layout of the two briefs (Amar 2026-12-21: "there are too many messages and not giving proper info, it's
crowded" -> "Build and test") - PURE, like brief.py and evening.py.

    morning(inputs, text) -> Message      the 09:35 brief
    evening(inputs, text) -> Message      the ~15:45 brief

The top holds the few lines traded on. MORNING (Amar 2026-12-24, agreed line by line): below the top come three short
sections, always visible - NEXT LEVELS, OPTIONS, DAY RANGE - and nothing else; brief.build's long text is only the
fallback. EVENING: the whole brief as evening.build wrote it follows inside Telegram's tap-to-open block (<blockquote
expandable>, which shows its first lines until tapped).

A top line whose input is missing is left out; a morning section whose input is missing says so. The handler still logs
brief.build's gaps at ERROR as before. If this module raises, the handler sends the old text instead (logged at ERROR) -
a layout problem never costs the brief.

`Message` is a str (the plain text, also the fallback when Telegram refuses the HTML) carrying `.html`. Telegram caps a
message at 4,096 characters; the full brief is cut to stay under it.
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
ROOM = 3900                    # Telegram's limit is 4,096 characters of text (tags and escapes not counted)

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


def _compose(top, ladder, after, more, text):
    """top / after: [(line, bold)] above / below the ladder; ladder: [line], shown monospaced (or []); more: the first
    line of the tap-to-open block; text: the full brief (its own title line dropped - the top already has it)."""
    body = text.split("\n", 1)[1].lstrip("\n") if "\n" in text else text
    esc = lambda t: html.escape(t, quote=False)  # noqa: E731
    head = "\n".join([t for t, _ in top] + ladder + [t for t, _ in after])
    room = ROOM - len(head) - len(more) - 4
    if len(body) > room:
        body = body[:max(room - 40, 0)].rsplit("\n", 1)[0] + "\n... (cut: Telegram's message limit)"
    lines = lambda rows: "\n".join(f"<b>{esc(t)}</b>" if b else esc(t) for t, b in rows)  # noqa: E731
    h = lines(top)
    if ladder:
        h += "\n<pre>" + esc("\n".join(ladder)) + "</pre>"
    if after:
        h += "\n" + lines(after)
    h += "\n<blockquote expandable>" + esc(more) + "\n" + esc(body) + "</blockquote>"
    m = Message(head + "\n\n" + more + "\n" + body)
    m.html = h
    return m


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

    def day(b):
        d = x["ist_date"](b["ts"])
        return f"{d.day} {d:%b}" + ("" if d.year == x["today"].year else f" {d.year}")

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


def range_place(hi, lo, now):
    """Where `now` is in today's range: -100% = the low, 0 = the middle, +100% = the high."""
    pct = round((2 * (now - lo) / (hi - lo) - 1) * 100)
    word = "TRADING NEAR THE HIGH" if pct > MIDDLE else "TRADING NEAR THE LOW" if pct < -MIDDLE else "CONSOLIDATING"
    return f"Nifty now: {word}, {f'{pct:+d}' if pct else '0'}% of the range"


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


def _bold_numbers(t):
    return re.sub(r"[+-]?\d[\d,]*%?", lambda m: f"<b>{m.group()}</b>", t)


def _morning_message(top, ladder, after, x):
    """The top exactly as before, then the three sections. A section that cannot be built is one "missing" line: an
    absent input is already reported (brief.build's gaps), anything else is a bug and is logged at ERROR here."""
    esc = lambda t: html.escape(t, quote=False)  # noqa: E731
    parts = [([t for t, _ in top], "\n".join(f"<b>{esc(t)}</b>" if b else esc(t) for t, b in top))]
    # Not <pre>: Telegram puts a COPY CODE button under it (Amar 2026-12-24). A quote box of monospaced lines instead.
    pre = lambda rows: "<blockquote>" + "\n".join(f"<code>{esc(r)}</code>" for r in rows) + "</blockquote>"  # noqa: E731
    if ladder:
        parts.append((ladder, pre(ladder)))
    if after:
        parts.append(([t for t, _ in after], "\n".join(f"<b>{esc(t)}</b>" if b else esc(t) for t, b in after)))
    for name, section in (("NEXT LEVELS", next_levels), ("OPTIONS", options), ("DAY RANGE", day_range)):
        try:
            title, table, lines = section(x)
        except Exception as exc:  # noqa: BLE001 - one section never costs the others
            if not isinstance(exc, Missing):
                logger.error("morning brief: the %s section FAILED: %s", name, exc, exc_info=True)
            title, table, lines = name, [], [f"missing - {exc}" if isinstance(exc, Missing) else "missing"]
        parts.append((["", title] + table + lines,
                      "\n".join([f"\n<b>{esc(title)}</b>"] + ([pre(table)] if table else []) +
                                [_bold_numbers(esc(t)) if t.startswith(("Range so far", "Nifty now")) else esc(t) for t in lines])))
    m = Message("\n".join("\n".join(rows) for rows, _ in parts))
    m.html = "\n".join(h for _, h in parts)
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
    return _morning_message(top, ladder, after, x)


# ---- ~15:45 ---------------------------------------------------------------------------------------------------------
def _next_weekday(d):
    d += datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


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
                hm = twelve(x["ist_hm"](int(r["entry_ts"]) + 300))[:-3]      # the entry candle's close, 1:35 (no AM / PM)
                who = f"{hm} {NAMES.get(r['playbook'], r['playbook'])} {r['position_type'].lower()}"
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
        top.append(("Trades: missing - see below", False))
    if bars:
        pdh, pdl, problem = pre_auction_levels(bars)
        if problem:
            pdh, pdl = max(b["high"] for b in bars), min(b["low"] for b in bars)
        c, snaps = x.get("chain"), x.get("snapshots")
        if isinstance(c, dict) and c.get("expiries"):
            nxt = [d for d in c["expiries"] if d > today]
        elif isinstance(snaps, list) and snaps and snaps[-1].get("near_expiry_ts"):     # the chain read failed: the
            nxt = [d for d in [x["ist_date"](snaps[-1]["near_expiry_ts"])] if d > today]  # last snapshot's weekly
        else:
            nxt = []
        tomorrow = "Tomorrow" + (" (expiry day)" if nxt and nxt[0] == _next_weekday(today) else "")
        top += [(tomorrow, True), (f"PDH {n0(pdh)} · PDL {n0(pdl)}", False)]
    return _compose(top, [], [], "More: option chain, VIX, levels filled, day trend, system check", text)
