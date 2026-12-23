import io
from datetime import date

import openpyxl

import commodity_history as ch


def _workbook(months, columns):
    """A small Pink Sheet look-alike: title rows, names, units, then one row per month."""
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Monthly Prices"
    sheet.append(["World Bank Commodity Price Data (The Pink Sheet)"])
    sheet.append(["monthly prices in nominal US dollars, 1960 to present"])
    sheet.append([None])
    sheet.append(["Updated on December 02, 2026"])
    names = list(columns)
    sheet.append([None, *names])
    sheet.append([None, *["($/x)" for _ in names]])
    for i, month in enumerate(months):
        sheet.append([month, *[columns[n][i] for n in names]])
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


def test_every_section_and_commodity_is_unique_and_energy_comes_first():
    ids = [c["id"] for _, _, items in ch.SECTIONS for c in items]
    assert len(ids) == len(set(ids)) == 32
    assert ch.SECTION_IDS[0] == ch.DEFAULT_SECTION == "energy"
    assert "GC=F" in ch.LIVE_SYMBOLS and "ZC=F" in ch.LIVE_SYMBOLS


def test_parse_pink_sheet_reads_names_months_and_skips_blanks():
    content = _workbook(
        ["1960M01", "1960M02", "2026M11"],
        {"Crude oil, Brent": [1.6, 1.7, 95.3], "Beef **": ["…", 0.5, 7.0], "Sugar, world": [0.1, None, 0.39]},
    )
    wb = ch.parse_pink_sheet(content)
    assert wb["updated"] == "December 02, 2026"
    assert wb["series"]["Crude oil, Brent"][-1] == (date(2026, 11, 1), 95.3)
    # "Beef **" is looked up as "Beef"; the "…" placeholder is skipped.
    assert wb["series"]["Beef"] == [(date(1960, 2, 1), 0.5), (date(2026, 11, 1), 7.0)]
    assert len(wb["series"]["Sugar, world"]) == 2


def test_find_workbook_url():
    page = '<a href="https://thedocs.worldbank.org/en/doc/abc-0050012026/related/CMO-Historical-Data-Monthly.xlsx">x</a>'
    assert ch.find_workbook_url(page).endswith("CMO-Historical-Data-Monthly.xlsx")
    assert ch.find_workbook_url("<html></html>") is None


def _monthly(start_year, end, value_for):
    out, y, m = [], start_year, 1
    while (y, m) <= end:
        out.append((date(y, m, 1), value_for(y, m)))
        y, m = (y + (m == 12), m % 12 + 1)
    return out


def test_world_bank_rows_convert_units_and_use_their_own_history():
    corn = next(c for _, _, items in ch.SECTIONS for c in items if c["id"] == "corn")
    maize = _monthly(1960, (2026, 11), lambda y, m: 200.0 if (y, m) != (2026, 11) else 212.0)  # $/mt
    card = ch.build_commodity(corn, {"Maize": maize}, quotes={}, futures_history={}, today=date(2026, 12, 14))

    futures, gulf = card["rows"]
    assert futures["price"] is None and futures["source"] == "world_bank"
    assert gulf["as_of"] == "2026-11"
    assert gulf["price"] == round(212.0 * ch.MT_PER_BU_CORN, 4)  # $5.39 a bushel
    assert gulf["changes"]["1y"] == 6.0  # 212 vs 200 a year earlier
    assert card["unit"] == "$/bu" and card["history_since"] == 1960
    assert card["averages"]["50"] is not None
    # No futures price: the chart ends at the last World Bank month, without a caption about futures.
    assert card["points"][-1][0] == "2026-11-01"
    assert "futures" not in card["caption"]


def test_futures_rows_use_their_own_monthly_closes_and_scale_cents():
    corn = next(c for _, _, items in ch.SECTIONS for c in items if c["id"] == "corn")
    maize = _monthly(2020, (2026, 11), lambda y, m: 200.0)
    quotes = {"ZC=F": {"price": 445.0, "previous_close": 440.0, "session": "2026-12-12"}}
    history = {"ZC=F": {(2025, 12): 400.0, (2026, 6): 445.0, (2021, 12): 500.0}}
    card = ch.build_commodity(corn, {"Maize": maize}, quotes, history, today=date(2026, 12, 14))

    futures, gulf = card["rows"]
    assert futures["price"] == 4.45 and futures["as_of"] == "2026-12-12"
    assert futures["changes"] == {"1d": 1.14, "6m": 0.0, "1y": 11.25, "5y": -11.0, "10y": None}
    # The World Bank row is a monthly average, so it has no daily move.
    assert gulf["changes"]["1d"] is None
    # Futures are the base; the Gulf price is compared with them.
    assert card["base_label"] == "CBOT futures"
    assert gulf["vs_base"] == round((200 * ch.MT_PER_BU_CORN / 4.45 - 1) * 100, 2)
    # Corn futures aren't the charted benchmark, so the chart stays World Bank only.
    assert card["points"][-1][0] == "2026-11-01"


def test_precious_metals_chart_ends_with_todays_futures_price():
    gold = next(c for _, _, items in ch.SECTIONS for c in items if c["id"] == "gold")
    wb = {"Gold": _monthly(1960, (2026, 11), lambda y, m: 35.0 if y < 1970 else 3600.0)}
    card = ch.build_commodity(gold, wb, {"GC=F": {"price": 3692.0}}, {}, today=date(2026, 12, 14))
    assert card["points"][-1] == ["2026-12-14", 3692.0]
    assert card["latest"] == 3692.0
    assert "today's futures price" in card["caption"]
    assert card["rows"][1]["vs_base"] == round((3600 / 3692 - 1) * 100, 2)


def test_oil_chart_uses_the_charted_markets_own_contract():
    crude = next(c for _, _, items in ch.SECTIONS for c in items if c["id"] == "crude")
    wb = {name: _monthly(1982, (2026, 11), lambda y, m: 80.0) for name in ("Crude oil, WTI", "Crude oil, Brent", "Crude oil, Dubai")}
    card = ch.build_commodity(crude, wb, {"CL=F": {"price": 83.46}, "BZ=F": {"price": 101.5}}, {}, today=date(2026, 12, 14))
    assert card["points"][-1] == ["2026-12-14", 83.46]  # WTI's contract, not Brent's
    assert [r["source"] for r in card["rows"]] == ["futures", "futures", "world_bank"]


def test_build_payload_keeps_section_order_and_reports_the_latest_month():
    wb = {"updated": "December 02, 2026", "series": {"Beef": [(date(2026, 11, 1), 7.0)]}}
    payload = ch.build_payload(wb, {}, {}, today=date(2026, 12, 14))
    assert [s["id"] for s in payload["sections"]] == ch.SECTION_IDS
    assert payload["world_bank_latest_month"] == "2026-11"
    beef = payload["sections"][-1]["commodities"][0]
    assert beef["rows"][0]["price"] == round(7.0 * ch.PER_KG_TO_CENTS_PER_LB, 4)


def test_futures_only_card_charts_its_own_monthly_closes():
    hogs = next(c for _, _, items in ch.SECTIONS for c in items if c["id"] == "leanhogs")
    history = {"HE=F": {(2016, 1): 60.0, (2026, 11): 58.0, (2026, 12): 59.5}}
    card = ch.build_commodity(hogs, {}, {"HE=F": {"price": 60.05}}, history, today=date(2026, 12, 23))
    assert card["points"] == [["2016-01-01", 60.0], ["2026-11-01", 58.0], ["2026-12-23", 60.05]]
    assert card["history_since"] == 2016 and card["latest"] == 60.05
    assert card["caption"].startswith("Chart: CME futures, monthly closes")
    assert "_history" not in card["rows"][0]


def test_new_world_bank_series_are_wired_to_real_column_names():
    sheet_names = {"Coal, Australian", "Coal, South African", "Lead", "Tin", "Iron ore, cfr spot",
                   "Urea", "DAP", "Potassium chloride", "Phosphate rock", "Chicken"}
    used = {row["wb"] for _, _, items in ch.SECTIONS for c in items for row in c["rows"] if row.get("wb")}
    assert sheet_names <= used
    fert = next(items for key, _, items in ch.SECTIONS if key == "fertilizers")
    assert [c["id"] for c in fert] == ["urea", "dap", "potash", "phosphaterock"]
    assert ch.SECTION_IDS.index("fertilizers") == ch.SECTION_IDS.index("grains") + 1
    assert {"RB=F", "HO=F", "PA=F", "LE=F", "GF=F", "HE=F"} <= set(ch.LIVE_SYMBOLS)
