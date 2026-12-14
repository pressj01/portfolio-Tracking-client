"""Daily ETF options positioning. Gamma signs are scenarios, not observed inventory."""
from datetime import date, timedelta
import math

import numpy as np

from market_calendar import is_nyse_trading_day

SYMBOLS = ("SPY", "QQQ", "IWM", "DIA")


def expirations(available, day):
    """Sample three tenors to bound requests and avoid expiring contracts."""
    choices = {s: (date.fromisoformat(s) - day).days for s in available}
    selected = {}
    for low, high, target in ((1, 9, 7), (10, 20, 14), (21, 40, 30)):
        group = [s for s, n in choices.items() if low <= n <= high]
        if group:
            key = min(group, key=lambda s: (abs(choices[s] - target), s))
            selected[key] = choices[key]
    for key in sorted(choices):
        expiry = date.fromisoformat(key)
        if 1 <= choices[key] <= 40 and expiry.weekday() == 4 and 15 <= expiry.day <= 21:
            selected[key] = choices[key]
            break
    return selected


def contracts(chain, spot, days):
    """Regular contracts with usable OI and IV. Exclude Yahoo's near-zero IV placeholders."""
    for side, frame in ((1, chain.calls), (-1, chain.puts)):
        for row in frame.itertuples():
            try:
                strike, oi, iv = map(float, (row.strike, row.openInterest, row.impliedVolatility))
            except (AttributeError, ValueError, TypeError):
                continue
            if (getattr(row, 'contractSize', 'REGULAR') == 'REGULAR'
                    and .8 * spot <= strike <= 1.2 * spot and .03 <= iv <= 3
                    and math.isfinite(oi) and oi > 0):
                yield strike, side * oi, iv, days


def exposure(spot, legs):
    # Black-Scholes gamma × OI × 100 shares × spot × a 1% move in spot.
    strike, signed_oi, iv, days = legs.T
    t = days / 365
    vol = iv * np.sqrt(t)
    d1 = (np.log(spot / strike) + (.0375 + .5 * iv ** 2) * t) / vol
    return np.exp(-.5 * d1 ** 2) * signed_oi * spot / (vol * math.sqrt(2 * math.pi))


def gamma_flip(spot, legs):
    """Nearest sign change in the ±10% scenario grid, holding IV fixed."""
    grid = np.linspace(.90 * spot, 1.10 * spot, 81)
    net = [float(exposure(s, legs).sum()) for s in grid]
    crossings = []
    for a, b, x, y in zip(grid, grid[1:], net, net[1:]):
        if x * y < 0:
            crossings.append(a - x * (b - a) / (y - x))
    for i in range(1, len(net) - 1):
        if net[i] == 0 and net[i - 1] * net[i + 1] < 0:
            crossings.append(grid[i])
    return round(float(min(crossings, key=lambda s: abs(s - spot))), 2) if crossings else None


def analyze(symbol, spot, momentum, books, prior=None):
    """books maps expiry date to (days remaining, eligible contract rows)."""
    legs = np.array([leg for _, rows in books.values() for leg in rows], dtype=float)
    if not len(legs):
        raise ValueError("No usable open interest and IV")
    values = exposure(spot, legs)
    strikes = {}
    mix = {}  # (strike, field) -> {days to expiry: weight}, to date each wall
    for (strike, oi, _, days), value in zip(legs, values):
        key = "call" if oi > 0 else "put"
        bucket = strikes.setdefault(float(strike), dict(strike=float(strike), call=0., put=0.,
                                                        call_oi=0., put_oi=0.))
        for field, weight in ((key, abs(float(value))), (key + "_oi", abs(float(oi)))):
            bucket[field] += weight
            spread = mix.setdefault((float(strike), field), {})
            spread[int(days)] = spread.get(int(days), 0.) + weight
    expiry_on = {int(days): expiry for expiry, (days, _) in books.items()}

    def horizon(strike, field):
        """The expiration by which half of the wall's weight is gone.

        After that date most of the contracts behind the wall have expired, so
        it should be treated as stale even if tomorrow's chain still shows it.
        """
        spread = mix[(strike, field)]
        total, running = sum(spread.values()), 0.
        for days in sorted(spread):
            running += spread[days]
            if running >= total / 2:
                return dict(good_through=expiry_on.get(days), days=days,
                            nearest=round(100 * spread[min(spread)] / total, 1))

    def wall(side):
        pool = [b for k, b in strikes.items() if (k < spot if side == "put" else k > spot)
                and b[side] > 0]
        if not pool:
            raise ValueError(f"No usable {side} wall")
        best = max(pool, key=lambda b: b[side])
        k = best["strike"]
        return dict(strike=k, share=round(100 * best[side] / sum(b[side] for b in pool), 1),
                    distance=round(100 * (k / spot - 1), 2),
                    change=round(k - prior[side]["strike"], 2) if prior else None,
                    **horizon(k, side))

    def oi_wall(side):
        # Same strikes and expirations as the gamma walls, ranked by open contracts alone.
        field = side + "_oi"
        pool = [b for k, b in strikes.items() if (k < spot if side == "put" else k > spot)
                and b[field] > 0]
        if not pool:
            raise ValueError(f"No usable {side} open interest")
        best = max(pool, key=lambda b: b[field])
        k = best["strike"]
        before = (prior or {}).get("oi", {}).get(side)
        return dict(strike=k, contracts=int(best[field]),
                    share=round(100 * best[field] / sum(b[field] for b in pool), 1),
                    distance=round(100 * (k / spot - 1), 2),
                    change=round(k - before["strike"], 2) if before else None,
                    **horizon(k, field))

    oi = dict(put=oi_wall("put"), call=oi_wall("call"), breach=None)
    if (prior or {}).get("oi"):
        oi["breach"] = ("Below prior put" if spot < prior["oi"]["put"]["strike"] else
                        "Above prior call" if spot > prior["oi"]["call"]["strike"]
                        else "Inside prior walls")

    # Use the expiry nearest a week and near-money IV for a five-session move.
    _, rows = min(books.values(), key=lambda pair: abs(pair[0] - 7))
    near = sorted((leg for leg in rows if abs(leg[0] / spot - 1) <= .02),
                  key=lambda leg: abs(leg[0] - spot))[:6]
    move = float(np.median([leg[2] for leg in near])) * math.sqrt(5 / 252) * spot if near else None
    breach = None
    if prior:
        breach = ("Below prior put" if spot < prior["put"]["strike"] else
                  "Above prior call" if spot > prior["call"]["strike"] else "Inside prior walls")
    return dict(symbol=symbol, spot=round(spot, 2), momentum=round(momentum, 2),
                put=wall("put"), call=wall("call"), breach=breach, oi=oi, expiries=sorted(books),
                gex=round(float(values.sum()), 2), flip=gamma_flip(spot, legs),
                band=[round(spot - move, 2), round(spot + move, 2)] if move else None,
                profile=sorted(strikes.values(), key=lambda b: b["strike"]))


def outlook(markets, context):
    """An exploratory directional vote. Net gamma affects volatility, not direction."""
    def sign(x):
        return int(x > 0) - int(x < 0)

    votes = {}
    if markets:
        votes["5-session trend"] = sign(sum(sign(m["momentum"]) for m in markets))
    shifts = [sign(m["put"]["change"]) + sign(m["call"]["change"]) for m in markets
              if m["put"]["change"] is not None]
    if len(shifts) >= 2:
        votes["Wall movement"] = sign(sum(shifts))
        votes["Prior wall breaks"] = sign(sum((m["breach"] == "Above prior call") -
                                             (m["breach"] == "Below prior put") for m in markets))
    if context.get("vix_change") is not None:
        votes["VIX trend"] = -sign(context["vix_change"])
    if context.get("breadth") is not None:
        votes["Breadth"] = sign(context["breadth"] - 50)
    if context.get("liquidity") in ("pos", "neg"):
        votes["Liquidity"] = 1 if context["liquidity"] == "pos" else -1
    score = sum(votes.values())
    ready = len(markets) >= 3 and any(m["symbol"] == "SPY" for m in markets) and len(votes) >= 2
    bias = ("Insufficient data" if not ready else "Bullish" if score >= 2
            else "Bearish" if score <= -2 else "Mixed")
    return dict(bias=bias, votes=votes)


def accuracy(history, closes):
    """Score only directional calls against the exact future SPY trading session."""
    scores = []
    for horizon in (1, 5):
        hits = up = count = 0
        for report in history:
            bias = report["bias"]
            if bias not in ("Bullish", "Bearish"):
                continue
            day = date.fromisoformat(report["session"])
            for _ in range(horizon):
                day += timedelta(days=1)
                while not is_nyse_trading_day(day):
                    day += timedelta(days=1)
            if day not in closes:
                continue
            start = next(m["spot"] for m in report["markets"] if m["symbol"] == "SPY")
            change = round(closes[day], 2) - start
            hits += int(change > 0 if bias == "Bullish" else change < 0)
            up += int(change > 0)
            count += 1
        scores.append(dict(horizon=horizon, hits=hits, count=count, up=up))
    return scores


TEST_BAND = .005  # a wall counts as tested when the day's range comes within 0.5% of it


def _sessions_after(day, count):
    days = []
    while len(days) < count:
        day += timedelta(days=1)
        if is_nyse_trading_day(day):
            days.append(day)
    return days


def wall_accuracy(history, bars):
    """Paired score of gamma and open-interest walls from the same recorded close.

    bars maps symbol -> {session date: (low, high, close)}. A floor holds when no
    close in the window ends below it, a ceiling when none ends above it. Tested
    means the intraday range reached within TEST_BAND of the wall, so a far-away
    wall cannot look reliable just because price never went near it.
    """
    rows = []
    for horizon in (1, 5):
        for side, key in (("floor", "put"), ("ceiling", "call")):
            stats = {kind: dict(count=0, held=0, tested=0, tested_held=0, distance=0., same=0)
                     for kind in ("gamma", "oi")}
            for report in history:
                after = _sessions_after(date.fromisoformat(report["session"]), horizon)
                for m in report["markets"]:
                    if not m.get("oi"):
                        continue
                    window = [bars.get(m["symbol"], {}).get(d) for d in after]
                    if None in window:
                        continue
                    same = m[key]["strike"] == m["oi"][key]["strike"]
                    for kind, walls in (("gamma", m), ("oi", m["oi"])):
                        k = walls[key]["strike"]
                        if side == "floor":
                            broke = any(c < k for _, _, c in window)
                            tested = any(lo <= k * (1 + TEST_BAND) for lo, _, _ in window)
                        else:
                            broke = any(c > k for _, _, c in window)
                            tested = any(hi >= k * (1 - TEST_BAND) for _, hi, _ in window)
                        s = stats[kind]
                        s["count"] += 1
                        s["held"] += int(not broke)
                        s["tested"] += int(tested)
                        s["tested_held"] += int(tested and not broke)
                        s["distance"] += abs(k / m["spot"] - 1) * 100
                        s["same"] += int(same)
            for kind, s in stats.items():
                s["distance"] = round(s["distance"] / s["count"], 2) if s["count"] else None
                rows.append(dict(horizon=horizon, side=side, kind=kind, **s))
    return rows
