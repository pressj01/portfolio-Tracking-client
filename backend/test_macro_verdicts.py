import sqlite3

import macro_verdicts as mvd


def test_extract_each_tab():
    assert mvd.extract("conditions", {"current_regime": "Stable Inflation + Stable Rates"})["verdict"] == "Stable Inflation + Stable Rates"
    q = mvd.extract("quadrants", {"current_quadrant_name": "Reflation", "confidence_pct": 78.4,
                                  "current_quadrant_description": "Growth UP + Inflation UP"})
    assert q["verdict"] == "Reflation" and "78% confidence" in q["detail"]
    c = mvd.extract("consensus", {"consensus": {"label": "off", "headline": "3 of 6 agree", "since": "2026-11-20"}})
    assert c == {"verdict": "Risk-off", "tone": "neg", "detail": "3 of 6 agree", "since": "2026-11-20"}
    p = mvd.extract("pulse", {"regime": {"name": "Reflation", "text": "both up"}, "cross_check": {"name": "Deflation"}})
    assert p["verdict"] == "Reflation" and "weekly market read: Deflation" in p["detail"]
    o = mvd.extract("orca", {"rules": {"fixed": {"confirmed": {"quad": 2, "since": "2026-05-19"}}}})
    assert o["verdict"] == "Q2 · Inflationary boom" and o["since"] == "2026-05-19"
    assert mvd.extract("orca", {"rules": {"fixed": {"confirmed": {"quad": None}}}})["verdict"] == "Awaiting confirmation"
    v = mvd.extract("vix", {"summary": {"state": "Flattening", "level": "elevated"}})
    assert v["verdict"] == "Flattening · elevated" and v["tone"] == "warn"
    assert mvd.extract("breadth", {"headline": {"state": "Narrow"}})["tone"] == "neg"
    li = mvd.extract("liquidity", {"tether": {"state": "Contracting", "expanding": False, "pct_60": -6.8, "since": "2026-10-20"}})
    assert li["tone"] == "neg" and li["detail"] == "Tether supply -6.8% over 60 days"


def test_extract_ignores_errors_and_missing_fields():
    assert mvd.extract("breadth", {"error": "down"}) is None
    assert mvd.extract("breadth", {}) is None
    assert mvd.extract("vix", None) is None
    assert mvd.extract("nope", {"x": 1}) is None


def _rec(conn, day, tab, verdict, final=True, tone=None):
    mvd.record(conn, tab, {"verdict": verdict, "tone": tone}, day, final, f"{day} 17:00:00")


def test_final_row_is_not_replaced_by_provisional():
    conn = sqlite3.connect(":memory:")
    _rec(conn, "2026-12-07", "breadth", "Broad", final=False)
    _rec(conn, "2026-12-07", "breadth", "Mixed", final=False)
    assert conn.execute("SELECT verdict FROM macro_verdict_log").fetchone()[0] == "Mixed"
    _rec(conn, "2026-12-07", "breadth", "Narrow", final=True)
    _rec(conn, "2026-12-07", "breadth", "Broad", final=False)
    assert conn.execute("SELECT verdict, final FROM macro_verdict_log").fetchone() == ("Narrow", 1)
    assert mvd.tabs_missing_final(conn, "2026-12-07") == [t for t, _ in mvd.TABS if t != "breadth"]


def test_summary_runs_and_changes():
    conn = sqlite3.connect(":memory:")
    for day, v in [("2026-12-01", "Broad"), ("2026-12-02", "Broad"), ("2026-12-03", "Mixed"),
                   ("2026-12-04", "Mixed"), ("2026-12-07", "Mixed")]:
        _rec(conn, day, "breadth", v)
    _rec(conn, "2026-12-07", "vix", "Contango · normal")
    tabs = {t["tab"]: t for t in mvd.summary(conn)}
    b = tabs["breadth"]
    assert b["verdict"] == "Mixed" and b["previous"] == "Broad" and b["changed_on"] == "2026-12-03"
    assert b["sessions_in_state"] == 3 and b["since"] == "2026-12-03" and len(b["timeline"]) == 2
    assert tabs["vix"]["previous"] is None and tabs["vix"]["since"] is None
    assert tabs["consensus"]["verdict"] is None
    ch = mvd.changes(conn)
    assert ch == [{"tab": "breadth", "label": "Breadth", "on": "2026-12-03", "from": "Broad", "to": "Mixed", "tone": None}]
    assert mvd.changes(conn, since="2026-12-04") == []
