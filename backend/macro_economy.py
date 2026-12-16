"""Source series and transformations for the comparison charts in Macro History."""
from datetime import date

import requests


GDP_NOW = "GDPNOW"
OTHER_CPI = "CUSR0000SA0L12E"
RECESSIONS = "USREC"

# Series order is also the order of traces and legend entries on each chart.
CHART_SERIES = {
    "gdp": ("A191RL1Q225SBEA", "DPCERY2Q224SBEA", "A008RY2Q224SBEA", "A011RY2Q224SBEA",
            "A014RY2Q224SBEA", "A019RY2Q224SBEA", "A822RY2Q224SBEA", GDP_NOW),
    "households": ("PCEC96", "DSPIC96", "PSAVERT"),
    "labor": ("PAYEMS", "ICSA", "IC4WSA", "CCSA"),
    "housing": ("PERMIT", "HOUST", "MORTGAGE30US"),
    "inflation-drivers": ("CPIAUCSL", "CUSR0000SAH1", "CPIUFDSL", "CPIENGSL", OTHER_CPI),
    "bank-credit": ("DRTSCILM", "DRCCLACBS"),
}
SECTION_CHARTS = {
    "economy": ("gdp", "households", "labor", "housing"),
    "inflation": ("inflation-drivers",),
    "credit": ("bank-credit",),
}
UPDATE_DATES = {
    "A191RL1Q225SBEA", GDP_NOW, "PCEC96", "PAYEMS", "ICSA",
    "PERMIT", "MORTGAGE30US", "CPIAUCSL", "DRTSCILM", "DRCCLACBS",
}


def month_offset(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, 1)


def monthly_change(points, months, *, annualized=False, difference=False):
    """Compare calendar months so a missing observation never shifts the lag."""
    by_month = dict(points)
    result = []
    for day, value in points:
        prior = by_month.get(month_offset(day, -months))
        if prior is None or (not difference and prior == 0):
            continue
        change = value - prior if difference else ((value / prior) ** (12 / months if annualized else 1) - 1) * 100
        result.append((day, change))
    return result


def payroll_average(points):
    changes = dict(points)
    result = []
    for day, value in points:
        prior = changes.get(month_offset(day, -1))
        earlier = changes.get(month_offset(day, -2))
        if prior is not None and earlier is not None:
            result.append((day, (value + prior + earlier) / 3))
    return result


def recession_bands(points):
    bands = []
    start = None
    for month, value in points:
        if value and start is None:
            start = month
        elif not value and start is not None:
            bands.append((start.isoformat(), month.isoformat()))
            start = None
    if start is not None:
        bands.append((start.isoformat(), month_offset(points[-1][0], 1).isoformat()))
    return bands


def download_other_cpi():
    """Fetch the BLS exclusion index, which is absent from FRED."""
    observations = []
    year = date.today().year
    # The public API accepts at most ten years per request without a key.
    for start in range(1967, year + 1, 10):
        response = requests.get(
            f"https://api.bls.gov/publicAPI/v2/timeseries/data/{OTHER_CPI}",
            params={"startyear": start, "endyear": min(start + 9, year)}, timeout=10,
        )
        response.raise_for_status()
        payload = response.json()
        if payload.get("status") != "REQUEST_SUCCEEDED":
            raise ValueError("BLS CPI data is unavailable")
        series = payload.get("Results", {}).get("series", [])
        for row in series[0]["data"] if series else []:
            month = int(row["period"][1:])
            if 1 <= month <= 12 and row["value"] != "-":
                observations.append((date(int(row["year"]), month, 1), float(row["value"])))
    return sorted(observations)


def comparison_series(source, points, updated=None, stale=False):
    def encode(values):
        return [[day.isoformat(), round(value, 4)] for day, value in values]

    series = {"id": source, "points": encode(points), "updated": updated, "stale": stale}
    if source in CHART_SERIES["inflation-drivers"]:
        series["points"] = encode(monthly_change(points, 12))
        series["short_points"] = encode(monthly_change(points, 3, annualized=True))
    elif source in ("PCEC96", "DSPIC96"):
        series["points"] = encode(monthly_change(points, 12))
    elif source == "PAYEMS":
        changes = monthly_change(points, 1, difference=True)
        series["points"] = encode(changes)
        series["average_points"] = encode(payroll_average(changes))
    elif source in ("ICSA", "IC4WSA", "CCSA"):
        series["points"] = encode((day, value / 1000) for day, value in points)
    return series
