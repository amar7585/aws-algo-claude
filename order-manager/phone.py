"""
The phone message of a trade step - PURE (Amar 2026-12-21: "there are too many messages and not giving proper info,
it's crowded with other messages, I need to reformat all the messages" -> "Build and test").

Every trade message is written HERE, in one format for every playbook, from the fields order-manager already has: the
signal, the stored position, the paper option's fill and the day's closed option results. It replaces the rule of
2026-11-22 that the playbook's text was sent word for word. The playbook still decides WHETHER a step has a message
(its `message` null = record only); this module decides what it says and how loud it is:

    ENTRY / RE-ENTRY   sound    what to buy, the index entry, SL / T1 / target and how far, why
    T1                 sound    lots booked and the rupees of that sale, lots still open
    exits              sound    the trade's rupees after charges, the option's prices, the day so far
    STOP MOVE          silent   the new SL against the entry, lots booked and lots open with their rupees (2026-12-24)
    REJECTED           silent   the reason, in plain words
    WATCH ENDED        not sent (the sweep's watch for a re-entry ended with none: nothing changed in a trade); so is
                       an exit of a position already out and watching (it only ends the watch)

The first line says what happened, so it is what the phone's notification shows.

    build(sig, before, after, o, trade, day, money=None) -> Message | None

`Message` is a str (the plain text, also the fallback when Telegram refuses the formatting) carrying `.html` (the same
text with bold, Telegram's HTML mode) and `.silent`. None = do not send. Anything this module cannot format RAISES; the
caller then sends the playbook's own text instead (a format problem never touches a trade).
"""

import datetime
import html
import re

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
NAMES = {"strategy-five-ema-short": "5 EMA", "strategy-trend-pullback": "TREND", "strategy-range-liquidity-sweep": "SWEEP"}
# These trade an OPTION PRICE only (the expiry-day gamma blast, 2026-12-29): no Nifty line, no LONG / SHORT, and their steps
# are named by the minute itself, not by a 5-min candle's start.
OPTION_ONLY = {"strategy-gamma-blast": "EXPIRY"}
LEVELS = {"orh": "15-min high", "orl": "15-min low", "pdh": "PDH", "pdl": "PDL",
          "15min high": "15-min high", "15min low": "15-min low"}
OPENING = ("ENTRY", "RE-ENTRY")
EXITS = {"STOP": "SL HIT", "TARGET": "TARGET HIT", "TRAIL": "TRAILING SL HIT", "EXIT": "EXIT",
         "TIME EXIT": "CLOSED AT 3:15 PM", "DAILY LOSS EXIT": "DAILY LOSS LIMIT", "KILL SWITCH EXIT": "KILL SWITCH",
         "SOLD OUTSIDE": "SOLD OUTSIDE THE SYSTEM"}
FORCED = ("DAILY LOSS EXIT", "KILL SWITCH EXIT")
CLOSE_LINE = "on a 5-min close"      # these SLs count on a 5-min CLOSE beyond the line, not on a touch
CLOSE_STOPS = ("strategy-trend-pullback", "strategy-five-ema-short")       # the 5 EMA since 2026-12-31 (Amar's rule)


class Message(str):
    """The plain text, with the HTML version and the loudness riding along (a fake sender records the plain text)."""
    html = ""
    silent = False


def _msg(lines, silent=False):
    """lines: [(text, bold)] -> Message. Every dynamic part is escaped for the HTML version."""
    m = Message("\n".join(t for t, _ in lines))
    m.html = "\n".join(f"<b>{html.escape(t, quote=False)}</b>" if b else html.escape(t, quote=False) for t, b in lines)
    m.silent = silent
    return m


def clock(ts):
    """A candle's CLOSE time, 12-hour: the 13:30 candle -> 1:35 PM."""
    return datetime.datetime.fromtimestamp(int(ts) + 300, IST).strftime("%I:%M %p").lstrip("0")


def n0(x):
    return f"{float(x):,.0f}"


def rupees(x):
    x = float(x)
    return f"{'+' if x >= 0 else '-'}₹{abs(x):,.0f}"


def lots(n):
    return f"{n} lot{'' if n == 1 else 's'}"


def side(sig):
    return "LONG" if sig["direction"] == "long" else "SHORT"


def minute(ts):
    """A one-minute check's own time, 12-hour: 14:10 -> 2:10 PM."""
    return clock(int(ts) - 300)


def name(sig):
    """REAL in front when the trade is a real Dhan order (2026-12-29, live.py); a paper trade reads as before."""
    if sig["playbook"] in OPTION_ONLY:
        return OPTION_ONLY[sig["playbook"]] + (f" {contract(sig['option']['trading_symbol'])}" if sig.get("option") else "")
    return f"{'REAL ' if sig.get('real') else ''}{NAMES.get(sig['playbook'], sig['playbook'])} {side(sig)}"


def contract(symbol):
    """'NIFTY 22DEC 25650 PE' -> '25650 PE (22 DEC)'."""
    parts = str(symbol).split()
    if len(parts) == 4:
        return f"{parts[2]} {parts[3]} ({parts[1][:-3]} {parts[1][-3:]})"
    return str(symbol)


def why(sig):
    """One line on the reason, from the signal key and the score only (what order-manager receives)."""
    pb, key = sig["playbook"], str(sig["signal_key"]).split("|")
    if pb == "strategy-five-ema-short" and len(key) >= 3:
        n = re.fullmatch(r"up(\d+)-down(\d+)", key[4]) if len(key) > 4 else None      # the advance / decline count at the entry
        return (f"Why: turned {'down' if sig['direction'] == 'short' else 'up'} at the " + " + ".join(LEVELS.get(x, x) for x in key[2].split("+"))
                + (f"; {n[2]} stocks down, {n[1]} up" if n else ""))
    if pb == "strategy-range-liquidity-sweep" and key:
        return f"Why: swept the {LEVELS.get(key[0], key[0])}, closed back inside"
    if pb == "strategy-trend-pullback":
        conf = sig.get("confidence")
        return f"Why: day trend {'up' if sig['direction'] == 'long' else 'down'}" + (f", score {int(conf['score']):+d}" if conf else "")
    return None


def _dist(level, entry):
    return f"{n0(level)} ({abs(float(level) - float(entry)):.0f} pts)"


def entry_option_only(sig, o):
    c, n = sig["option"], int(sig["lots"])
    a, b = float(c["jump_from"]), float(c["jump_to"])
    return _msg([(f"{OPTION_ONLY[sig['playbook']]} · BUY {contract(o['symbol'])} @ {float(o['price']):.2f} · {lots(n)} · {minute(sig['candle_ts'])}", True),
                 (f"Jumped {(b / a - 1) * 100:.0f}% in one minute ({a:.2f} to {b:.2f})", False),
                 (f"SL: below {float(c['stop']):.2f} · out by 3:15 PM", False)])


def exit_option_only(sig, trade, day):
    """Its result in rupees and option prices. The kill switch can be the 5-minute run's step, so it carries no time."""
    kind, net = sig["kind"], float(trade["net"])
    when = "" if kind in ("TIME EXIT", "KILL SWITCH EXIT") else f" · {minute(sig['candle_ts'])}"
    lines = [(f"{'🛑' if kind in FORCED else _mark(net)} {EXITS[kind]} · {name(sig)} {contract(trade['symbol'])}{when}", True),
             (f"{rupees(net)} after charges", True), (f"₹{float(trade['bought']):.2f} → ₹{float(trade['sold']):.2f}", False)]
    if day is not None:
        lines.append((f"Day so far: {rupees(day['net'])} ({day['closed']} closed)", False))
    return _msg(lines)


def entry(sig, o):
    kind, n, px = sig["kind"], int(sig["lots"]), float(sig["price"])
    head = f"{'🟢' if sig['direction'] == 'long' else '🔴'} " + ("RE-ENTRY · " if kind == "RE-ENTRY" else "") + f"{name(sig)} · {clock(sig['candle_ts'])}"
    lines = [(head, True)]
    if o is not None:
        lines += [(f"{'BOUGHT' if sig.get('real') else 'BUY'} {contract(o['symbol'])} @ ₹{float(o['price']):.2f} · {lots(n)}", True), (f"Nifty {n0(px)}", False)]
    else:
        lines.append((f"Nifty {n0(px)} · {lots(n)}", True))
    if sig.get("stop_loss") is not None:
        lines.append((f"SL {_dist(sig['stop_loss'], px)}" + (f" {CLOSE_LINE}" if sig["playbook"] in CLOSE_STOPS else ""), False))
    if sig.get("t1_target") is not None and n > 1:
        lines.append((f"T1 {_dist(sig['t1_target'], px)}: book {n - 1} of {n}", False))
    if sig.get("target") is not None:
        lines.append((f"Target {_dist(sig['target'], px)}", False))
    w = why(sig)
    if w:
        lines.append((w, False))
    return _msg(lines)


# The risk manager's reasons (risk-manager/rules.py), joined by "; " when several hold - each said in plain words.
PLAIN_REASONS = (("max trades per day for this playbook", lambda r: f"this playbook's {r.rsplit('/', 1)[-1]} trades for today are done"),
                 ("max trades per day", lambda r: f"the day's {r.rsplit('/', 1)[-1]} trades are done"),
                 ("max open positions", lambda r: f"{r.rsplit('/', 1)[-1]} trades already open"),
                 ("no new trade after 15:00", lambda r: "no new trade after 3:00 PM"),
                 ("daily loss limit", lambda r: "the day's loss limit is hit"),
                 ("daily loss room", lambda r: "not enough loss room left today for one lot"))


def plain_reason(reason):
    out = []
    for part in str(reason or "").split("; "):
        part = part.strip()
        if part:
            say = next((f for start, f in PLAIN_REASONS if part.startswith(start)), None)
            out.append(say(part) if say else part)
    return "; ".join(out) or "refused by the risk manager"


def at(dhan_time):
    """Dhan's '2026-12-30 10:42:07' (IST) -> ' at 10:42 AM'; '' when it is not in that form."""
    try:
        return " at " + datetime.datetime.strptime(str(dhan_time)[:19], "%Y-%m-%d %H:%M:%S").strftime("%I:%M %p").lstrip("0")
    except ValueError:
        return ""


def alert(title, *lines):
    """A real order needs a look (live.py): loud, and nothing else in it."""
    return _msg([(f"🚨 {title}", True)] + [(x, False) for x in lines if x])


def rejected(sig):
    if sig.get("real") and not str(sig.get("refused_reason") or "").startswith(tuple(p for p, _ in PLAIN_REASONS)):
        return _msg([(f"⛔ NOT BOUGHT · {name(sig)} · {clock(sig['candle_ts'])}", True), (str(sig["refused_reason"]), False)])
    when = minute if sig["playbook"] in OPTION_ONLY else clock
    return _msg([(f"⛔ SKIPPED · {name(sig)} · {when(sig['candle_ts'])}", True), (plain_reason(sig.get("refused_reason")), False)],
                silent=True)


def stop_move(sig, row, money):
    """Amar 2026-12-24: "for SL moved there is no mention of partial booked" -> lots booked and open, each with its rupees
    in brackets (before charges, as the T1 message). A rupee figure that could not be read is left out.
    The lots come from the index row: entered - open = booked (only the trend and the 5 EMA move a stop, and neither re-enters)."""
    e, sl, lot = float(row["open_avg"]), float(sig["stop_loss"]), int(row["lot_size"])
    better = round((sl - e) * (1 if sig["direction"] == "long" else -1))
    where = f"at entry {n0(e)}" if better == 0 else f"{abs(better)} pts {'better' if better > 0 else 'worse'} than entry {n0(e)}"
    bought, sold = int(row["buy_qty"]), int(row["sell_qty"])
    left = abs(bought - sold) // lot
    booked = max(bought, sold) // lot - left
    cash = lambda k: f" ({rupees(money[k])})" if money and money.get(k) is not None else ""  # noqa: E731
    return _msg([(f"🔒 SL MOVED · {name(sig)} · {clock(sig['candle_ts'])}", True), (f"SL now {n0(sl)} ({where})", False),
                 ((f"Booked {lots(booked)} at T1{cash('booked')}" if booked else "Nothing booked yet")
                  + f" · {lots(left)} open{cash('open')}", False)], silent=True)


def t1(sig, after, o):
    lot = int(after["lot_size"])
    left = abs(float(after["buy_qty"]) - float(after["sell_qty"])) / lot
    lines = [(f"✅ T1 HIT · {name(sig)} · {clock(sig['candle_ts'])}", True)]
    booked = f"Booked {lots(int(sig['lots']))}"
    if o is not None and o.get("sale_rupees") is not None:
        lines.append((f"{booked}: {rupees(o['sale_rupees'])} (before charges)", True))
    else:
        lines.append((f"{booked} at Nifty {n0(sig['price'])}", True))
    lines.append((f"{lots(int(round(left)))} still open", False))
    return _msg(lines)


def _mark(x):
    return "✅" if x > 0 else "❌" if x < 0 else "⚪"


def exit_(sig, before, after, trade, day):
    kind = sig["kind"]
    e, px = float(before["open_avg"]), float(sig["price"])
    word = EXITS[kind]
    if kind == "TRAIL" and abs(px - e) < 0.01:
        word = "SL AT ENTRY HIT"
    when = "" if kind == "TIME EXIT" else f" · {clock(sig['candle_ts'])}"     # "CLOSED AT 3:15 PM" has the time
    lines = []
    if trade is not None:
        net = float(trade["net"])
        lines.append(((f"🛑 {word}" if kind in FORCED else f"{_mark(net)} {word}") + f" · {name(sig)}{when}", True))
        lines.append((f"{rupees(net)} after charges" + (f" ({trade['entries']} entries)" if trade.get("entries", 1) > 1 else ""), True))
        lines.append((f"{contract(trade['symbol'])} ₹{float(trade['bought']):.2f} → ₹{float(trade['sold']):.2f}", False))
    else:                               # no paper option on this position: the index result, in lot-points
        pts = float(after["realized_profit"]) / int(after["lot_size"])
        lines.append(((f"🛑 {word}" if kind in FORCED else f"{_mark(pts)} {word}") + f" · {name(sig)}{when}", True))
        lines.append((f"Index {pts:+.1f} lot-points (no paper option on this trade)", True))
    lines.append((f"Nifty {n0(e)} → {n0(px)}", False))
    if sig.get("sale_note"):            # a real position that was already sold outside the system
        lines.append((sig["sale_note"], False))
    if sig.get("watch"):
        lines.append(("Watching to re-enter until 3:00 PM", False))
    if day is not None:
        lines.append((f"Day so far: {rupees(day['net'])} ({day['closed']} closed)", False))
    return _msg(lines)


def build(sig, before, after, o, trade, day, money=None):
    """The step's Message, or None (not sent).
    before  the stored position before this step (None for an opening)   after  the position after it (pos.after)
    o       this step's option fill {symbol, price, sale_rupees} or None
    trade   the position's closed paper option {net, bought, sold, symbol, entries} when this step left none open, else
            None (net = the whole position, every entry, after charges; bought / sold = its last buy and sell)
    money   STOP MOVE only: {booked, open} rupees of the paper option before charges, each None when not known, or None
    day     {net, closed} of the session's closed paper options after this step, or None (no paper option)"""
    kind = sig["kind"]
    if kind in EXITS and before is not None and before.get("status") == "WATCHING":
        return None                     # out already: the step only ends the watch (as WATCH ENDED, not sent)
    if sig["playbook"] in OPTION_ONLY and kind == "ENTRY":
        return entry_option_only(sig, o)
    if sig["playbook"] in OPTION_ONLY and kind in EXITS:
        return exit_option_only(sig, trade, day)
    if kind in OPENING:
        return entry(sig, o)
    if kind == "REJECTED":
        return rejected(sig)
    if kind == "WATCH ENDED":
        return None
    if kind == "STOP MOVE":
        return stop_move(sig, before, money)
    if kind == "T1":
        return t1(sig, after, o)
    if kind in EXITS:
        return exit_(sig, before, after, trade, day)
    raise RuntimeError(f"no phone format for a {kind} step")
