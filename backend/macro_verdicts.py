"""One-line verdicts from the Macro Regime Dashboard's market tabs, logged daily.

Each market tab (Conditions, Quadrants, Risk Consensus, Macro Pulse, Orca, VIX,
Breadth, Liquidity, Fear & Greed) ends in a verdict: "Reflation", "risk-off", "Broad"... This
module reduces each tab's report to that verdict and keeps one row per tab per
NYSE session in ``macro_verdict_log``, so the dashboard can show every verdict
at a glance, how long each has held, and when one changed.

A row written while the session is still open is provisional (``final=0``) and
is overwritten by later readings that day; the first reading after the close
makes it final. The extractors are pure functions of the report dicts the tab
endpoints already return.

Describes conditions only; it does not recommend positions.
"""
from __future__ import annotations

# Display order of the summary strip; ``label`` is the tab's own name.
TABS = [
    ("conditions", "Conditions"),
    ("quadrants", "Quadrant"),
    ("consensus", "Risk Consensus"),
    ("pulse", "Macro Pulse"),
    ("overlay", "Trend Overlay"),
    ("orca", "Orca"),
    ("vix", "VIX"),
    ("breadth", "Breadth"),
    ("liquidity", "Liquidity"),
    ("fear-greed", "Fear & Greed"),
]
TAB_LABELS = dict(TABS)

ORCA_QUADS = ["Goldilocks", "Inflationary boom", "Stagflation", "Disinflationary bust"]

# Tones the strip colors by: pos / neg / warn, or None for a plain label.
_CONSENSUS = {"on": ("Risk-on", "pos"), "off": ("Risk-off", "neg"), "neutral": ("Neutral", "warn")}
_BREADTH = {"Broad": "pos", "Mixed": "warn", "Narrow": "neg"}
_VIX_LEVEL = {"low": "pos", "normal": None, "elevated": "warn", "high": "neg", "extreme": "neg"}


def _v(verdict, tone=None, detail=None, since=None):
    if not verdict:
        return None
    return {"verdict": str(verdict), "tone": tone, "detail": detail or None, "since": since or None}


def extract(tab: str, d: dict | None):
    """The tab's verdict from its report, or None when the report has none."""
    if not isinstance(d, dict) or d.get("error"):
        return None
    try:
        if tab == "conditions":
            return _v(d.get("current_regime"), None, d.get("regime_description"))
        if tab == "quadrants":
            name = d.get("current_quadrant_name")
            conf = d.get("confidence_pct")
            detail = d.get("current_quadrant_description")
            if conf is not None:
                detail = f"{detail} · {conf:.0f}% confidence" if detail else f"{conf:.0f}% confidence"
            return _v(name, None, detail)
        if tab == "consensus":
            c = d.get("consensus") or {}
            label, tone = _CONSENSUS.get(c.get("label"), (c.get("label"), None))
            return _v(label, tone, c.get("headline"), c.get("since"))
        if tab == "pulse":
            r = d.get("regime") or {}
            cc = d.get("cross_check") or {}
            detail = r.get("text")
            if cc.get("name") and cc.get("name") != r.get("name"):
                detail = f"{detail} · weekly market read: {cc['name']}" if detail else f"weekly market read: {cc['name']}"
            return _v(r.get("name"), None, detail)
        if tab == "overlay":
            r = d.get("regime") or {}
            c = d.get("counts") or {}
            detail = r.get("text")
            longs = (c.get("LONG_MAX") or 0) + (c.get("LONG_HALF") or 0)
            shorts = (c.get("SHORT_MAX") or 0) + (c.get("SHORT_HALF") or 0)
            if c:
                tally = f"{longs} long · {shorts} short"
                detail = f"{detail} · {tally}" if detail else tally
            return _v(r.get("name"), None, detail, r.get("since"))
        if tab == "orca":
            rule = (d.get("rules") or {}).get("fixed") or {}
            conf = rule.get("confirmed") or {}
            q = conf.get("quad")
            if not q:
                return _v("Awaiting confirmation", None, "Fixed market rule")
            return _v(f"Q{q} · {ORCA_QUADS[q - 1]}", None, "Fixed market rule, confirmed", conf.get("since"))
        if tab == "vix":
            s = d.get("summary") or {}
            level = s.get("level")
            verdict = " · ".join(x for x in (s.get("state"), level) if x)
            return _v(verdict, _VIX_LEVEL.get(level), s.get("state_text"))
        if tab == "breadth":
            h = d.get("headline") or {}
            return _v(h.get("state"), _BREADTH.get(h.get("state")), h.get("line"))
        if tab == "fear-greed" and not d.get("stale") and d.get("updated_at"):
            rating = d.get("rating")
            tone = {"Extreme Fear": "neg", "Fear": "neg", "Greed": "pos", "Extreme Greed": "pos"}
            return _v(rating, tone.get(rating), f"CNN Fear & Greed Index · {int(d['score'])}/100")
        if tab == "liquidity":
            t = d.get("tether") or {}
            state = t.get("state")
            tone = "pos" if t.get("expanding") is True else "neg" if t.get("expanding") is False else None
            detail = f"Tether supply {t['pct_60']:+.1f}% over 60 days" if t.get("pct_60") is not None else None
            return _v(state, tone, detail, t.get("since"))
    except (TypeError, ValueError, IndexError, KeyError):
        return None
    return None


# ── storage ─────────────────────────────────────────────────────────────────

def ensure_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS macro_verdict_log (
            observed_on TEXT NOT NULL,
            tab TEXT NOT NULL,
            verdict TEXT NOT NULL,
            tone TEXT,
            detail TEXT,
            source_since TEXT,
            final INTEGER NOT NULL DEFAULT 0,
            recorded_at TEXT NOT NULL,
            PRIMARY KEY (observed_on, tab)
        )
    """)


def record(conn, tab: str, verdict: dict, observed_on: str, final: bool, recorded_at: str):
    """Upsert one tab's verdict for a session. A final row is never replaced by a
    provisional one."""
    ensure_table(conn)
    conn.execute(
        "INSERT INTO macro_verdict_log (observed_on, tab, verdict, tone, detail, source_since, final, recorded_at) "
        "VALUES (?,?,?,?,?,?,?,?) "
        "ON CONFLICT(observed_on, tab) DO UPDATE SET verdict=excluded.verdict, tone=excluded.tone, "
        "detail=excluded.detail, source_since=excluded.source_since, final=excluded.final, "
        "recorded_at=excluded.recorded_at WHERE macro_verdict_log.final=0 OR excluded.final=1",
        (observed_on, tab, verdict["verdict"], verdict.get("tone"), verdict.get("detail"),
         verdict.get("since"), 1 if final else 0, recorded_at),
    )


def tabs_missing_final(conn, observed_on: str):
    ensure_table(conn)
    have = {r[0] for r in conn.execute(
        "SELECT tab FROM macro_verdict_log WHERE observed_on=? AND final=1", (observed_on,))}
    return [t for t, _ in TABS if t not in have]


def _rows(conn, tab=None):
    ensure_table(conn)
    sql = "SELECT observed_on, tab, verdict, tone, detail, source_since, final, recorded_at FROM macro_verdict_log"
    args = ()
    if tab:
        sql += " WHERE tab=?"
        args = (tab,)
    sql += " ORDER BY tab, observed_on"
    keys = ("observed_on", "tab", "verdict", "tone", "detail", "source_since", "final", "recorded_at")
    return [dict(zip(keys, r)) for r in conn.execute(sql, args).fetchall()]


def runs(rows):
    """Collapse one tab's dated rows (oldest first) into runs of the same verdict."""
    out = []
    for r in rows:
        if out and out[-1]["verdict"] == r["verdict"]:
            out[-1]["to"] = r["observed_on"]
            out[-1]["days"] += 1
        else:
            out.append({"verdict": r["verdict"], "tone": r["tone"], "from": r["observed_on"],
                        "to": r["observed_on"], "days": 1})
    return out


def summary(conn):
    """Latest verdict per tab with how long it has held and what it replaced."""
    by_tab = {}
    for r in _rows(conn):
        by_tab.setdefault(r["tab"], []).append(r)
    out = []
    for tab, label in TABS:
        rows = by_tab.get(tab) or []
        if not rows:
            out.append({"tab": tab, "label": label, "verdict": None})
            continue
        last = rows[-1]
        rr = runs(rows)
        cur = rr[-1]
        prev = rr[-2] if len(rr) > 1 else None
        out.append({
            "tab": tab, "label": label, "verdict": last["verdict"], "tone": last["tone"], "detail": last["detail"],
            "as_of": last["observed_on"], "final": bool(last["final"]),
            # The tab's own "since" (e.g. the consensus's weekly model) is better than
            # the log's when the log is younger than the reading.
            "since": last["source_since"] or (cur["from"] if prev else None),
            "logged_since": rows[0]["observed_on"],
            "sessions_in_state": cur["days"],
            "changed_on": cur["from"] if prev else None,
            "previous": prev["verdict"] if prev else None,
            "previous_tone": prev["tone"] if prev else None,
            "timeline": rr[-12:],
        })
    return out


def changes(conn, since: str | None = None):
    """Every verdict change (newest first) on or after ``since``."""
    by_tab = {}
    for r in _rows(conn):
        by_tab.setdefault(r["tab"], []).append(r)
    out = []
    for tab, rows in by_tab.items():
        rr = runs(rows)
        for prev, cur in zip(rr, rr[1:]):
            if since and cur["from"] < since:
                continue
            out.append({"tab": tab, "label": TAB_LABELS.get(tab, tab), "on": cur["from"],
                        "from": prev["verdict"], "to": cur["verdict"], "tone": cur["tone"]})
    out.sort(key=lambda c: (c["on"], c["tab"]), reverse=True)
    return out

