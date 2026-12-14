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
    for (strike, oi, _, _), value in zip(legs, values):
        key = "call" if oi > 0 else "put"
        bucket = strikes.setdefault(float(strike), dict(strike=float(strike), call=0., put=0.))
        bucket[key] += abs(float(value))

    def wall(side):
        pool = [b for k, b in strikes.items() if (k < spot if side == "put" else k > spot)
                and b[side] > 0]
        if not pool:
            raise ValueError(f"No usable {side} wall")
        best = max(pool, key=lambda b: b[side])
        k = best["strike"]
        return dict(strike=k, share=round(100 * best[side] / sum(b[side] for b in pool), 1),
                    distance=round(100 * (k / spot - 1), 2),
                    change=round(k - prior[side]["strike"], 2) if prior else None)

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
                put=wall("put"), call=wall("call"), breach=breach, expiries=sorted(books),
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
