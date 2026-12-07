"""Historical return comparisons and overlap-cluster helpers for Consolidation Analysis."""

import re

import numpy as np
import pandas as pd


# What a fund tracks, read from its description. Each theme counts the funds
# whose description matches; issuer names and strategy words ("income",
# "enhanced", "covered call") never name a cluster.
_ASSET_THEMES = (
    ("Bitcoin", r"\b(bitcoin|bitcn|btc)\b"),
    ("Ethereum", r"\b(ethereum|ether|eth)\b"),
    ("Solana", r"\bsolana\b"),
    ("XRP", r"\bxrp\b"),
    ("Crypto", r"\b(crypto\w*|blockchain|digital assets?)\b"),
    ("Gold", r"\bgold\b"),
    ("Silver", r"\bsilver\b"),
    ("Energy", r"\b(oil|crude|natural gas|energy|midstream|mlps?)\b"),
    ("S&P 500", r"(s\s*&\s*p\s*500|\bs&p\b|\bspx\b|\bspy\b)"),
    ("Nasdaq-100", r"\b(nasdaq|ndx|qqq)\b"),
    ("Dow", r"\b(dow jones|djia)\b"),
    ("Small Cap", r"(\brussell?\s*2000\b|\bsmall[\s-]*cap|\br2k\b|\biwm\b)"),
    ("Mid Cap", r"\bmid[\s-]*cap"),
    ("International", r"\b(eafe|international|intl|foreign|developed markets?|ex[\s-]*us)\b"),
    ("Emerging Markets", r"\bemerging\b"),
    ("US Stocks", r"(\bu\.?s\.? (stocks?|equit\w*|large[\s-]*cap)\b|\btotal (stock )?market\b)"),
    ("Treasuries", r"\b(treasur\w*|t-?bills?|govt|government)\b"),
    ("Bonds", r"\b(bonds?|fixed income|aggregate|corporate|high yield|credit)\b"),
    ("Munis", r"\b(municipal|munis?)\b"),
    ("Loans & CLOs", r"\b(clos?|senior loans?|bank loans?|floating rate)\b"),
    ("Preferreds", r"\bpreferreds?\b"),
    ("Real Estate", r"\b(reits?|real estate|realty)\b"),
    ("Utilities", r"\butilit\w*"),
    ("Technology", r"\b(tech|technology|software)\b"),
    # Chip funds move with each other far more than with broad tech, so they
    # get their own names. "Chip" alone would also match "blue chip".
    ("Semiconductors", r"\b(semiconductors?|chipmakers?)\b"),
    ("Memory", r"\bmemory\b"),
    ("Financials", r"\b(financials?|bdcs?)\b"),
    ("Health Care", r"\b(health\s*care|healthcare|biotech\w*|pharma\w*)\b"),
    ("Tesla", r"\b(tesla|tsla)\b"),
    ("Nvidia", r"\b(nvidia|nvda)\b"),
    ("Apple", r"\b(apple|aapl)\b"),
    ("Microsoft", r"\b(microsoft|msft)\b"),
    ("Amazon", r"\b(amazon|amzn)\b"),
    ("Meta", r"\bmeta\b"),
    ("Alphabet", r"\b(alphabet|google|googl)\b"),
    ("Netflix", r"\b(netflix|nflx)\b"),
    ("Coinbase", r"\b(coinbase|coin)\b"),
    ("MicroStrategy", r"\b(microstrategy|mstr)\b"),
    ("AMD", r"\bamd\b"),
    ("Palantir", r"\b(palantir|pltr)\b"),
)

# Used only when no fund in the cluster names an asset.
_STYLE_THEMES = (
    ("Covered Call", r"\b(covered call|buy[\s-]*write|option income|options?)\b"),
    ("Dividend", r"\bdividends?\b"),
    ("Equity Income", r"\bequity\b"),
)

# A broad theme adds nothing next to a narrower one from the same family.
_SUBSUMED_BY = {
    "Crypto": {"Bitcoin", "Ethereum", "Solana", "XRP", "Coinbase", "MicroStrategy"},
    "Bonds": {"Treasuries", "Munis", "Loans & CLOs"},
}

_COMPILED_THEMES = tuple(
    tuple((label, re.compile(pattern, re.IGNORECASE)) for label, pattern in tier)
    for tier in (_ASSET_THEMES, _STYLE_THEMES)
)


def cluster_name(members, max_themes=3):
    """Name a cluster after what its funds track.

    ``members`` is a list of dicts with ``ticker``, ``description`` and
    ``current_value``. Themes shared by two or more funds win; otherwise the
    largest single-fund themes are used. With no theme at all, the cluster is
    named after its largest holdings.
    """
    for tier in _COMPILED_THEMES:
        counts, values = {}, {}
        for member in members:
            text = member.get("description") or ""
            for label, pattern in tier:
                if pattern.search(text):
                    counts[label] = counts.get(label, 0) + 1
                    values[label] = values.get(label, 0.0) + float(member.get("current_value") or 0)
        if not counts:
            continue
        floor = 2 if max(counts.values()) >= 2 else 1
        chosen = [label for label in counts if counts[label] >= floor]
        chosen = [label for label in chosen
                  if not (_SUBSUMED_BY.get(label, set()) & set(chosen))]
        chosen.sort(key=lambda label: (-counts[label], -values[label]))
        return " · ".join(chosen[:max_themes])

    largest = sorted(members, key=lambda m: -float(m.get("current_value") or 0))
    return " · ".join(m["ticker"] for m in largest[:max_themes])


def unique_names(names):
    """Number repeated cluster names so each one points at a single cluster."""
    seen, result = {}, []
    for name in names:
        seen[name] = seen.get(name, 0) + 1
        result.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    return result


def period_total_return(series):
    """Total return (%) of a dividend-adjusted close series over its own history."""
    values = pd.to_numeric(series, errors="coerce")
    values = values[(values > 0) & np.isfinite(values)].sort_index()
    if len(values) < 2:
        return None
    return {
        "total_return": round(float((values.iloc[-1] / values.iloc[0] - 1) * 100), 8),
        "return_start": values.index[0].strftime("%Y-%m-%d"),
        "return_days": int((values.index[-1] - values.index[0]).days),
    }


def flag_partial_periods(members, share=0.9):
    """Mark returns that cover less than ``share`` of the longest history.

    A fund that launched mid-year has a shorter return window, so its number
    is not comparable with a full-year return.
    """
    longest = max((m.get("return_days") or 0 for m in members), default=0)
    for member in members:
        days = member.get("return_days")
        member["return_partial"] = None if days is None else days < longest * share


def best_return_ticker(members):
    """Highest full-period total return in a cluster, or None.

    Needs at least two funds with full-period returns; otherwise there is
    nothing comparable to rank.
    """
    comparable = [m for m in members
                  if m.get("total_return") is not None and m.get("return_partial") is False]
    if len(comparable) < 2:
        return None
    return max(comparable, key=lambda m: m["total_return"])["ticker"]


def _market_field(history, field, tickers):
    if field not in history.columns.get_level_values(0):
        return pd.DataFrame(index=history.index)
    values = history[field]
    if isinstance(values, pd.Series):
        values = values.to_frame(tickers[0])
    values = values.reindex(columns=tickers).apply(pd.to_numeric, errors="coerce").sort_index()
    return values.loc[~values.index.duplicated(keep="last")]


def return_inputs(history, tickers):
    # With auto_adjust=False, Close is split-adjusted and Adj Close also
    # reflects distributions. Both series are restated to the latest share count.
    def positive(values):
        return values.where((values > 0) & np.isfinite(values))

    prices = positive(_market_field(history, "Close", tickers))
    total = positive(_market_field(history, "Adj Close", tickers))
    dividends = _market_field(history, "Dividends", tickers)
    gains = _market_field(history, "Capital Gains", tickers)
    return prices, total, dividends, gains


def compare_returns(inputs, first, second):
    """Compare both return series over the same trading dates."""
    prices, total, dividends, gains = inputs
    pair = prices.reindex(columns=[first, second]).dropna()
    dates = pair.index
    performance, history = {}, {"dates": []}
    for label, ticker in (("sell", first), ("buy", second)):
        metrics = dict.fromkeys(("price_return", "total_return", "volatility", "max_drawdown", "sharpe"))
        performance[f"{label}_ticker"] = metrics
        history[f"{label}_price_return"] = []
        history[f"{label}_total_return"] = []
        if len(dates) < 2:
            continue

        price = pair[ticker]
        price_return = (price / price.iloc[0] - 1) * 100
        metrics["price_return"] = round(float(price_return.iloc[-1]), 4)
        history[f"{label}_price_return"] = price_return.round(4).tolist()

        adjusted = total[ticker].reindex(dates) if ticker in total else pd.Series(dtype=float)
        if adjusted.empty or adjusted.isna().any():
            adjusted = pd.Series(dtype=float)
            if ticker in dividends and dividends[ticker].notna().any():
                # Include payments on this ticker's trading days even if the
                # other ticker is closed, then display the shared dates.
                traded = prices[ticker].dropna().loc[dates[0]:dates[-1]]
                cash = dividends[ticker].reindex(traded.index, fill_value=0).fillna(0)
                if ticker in gains:
                    cash += gains[ticker].reindex(traded.index, fill_value=0).fillna(0)
                cash.iloc[0] = 0.0
                adjusted = (traded * (1 + cash / traded).cumprod()).reindex(dates)

        if adjusted.empty:
            history[f"{label}_total_return"] = [None] * len(dates)
            continue

        total_return = (adjusted / adjusted.iloc[0] - 1) * 100
        daily = adjusted.pct_change(fill_method=None).dropna()
        std = float(daily.std(ddof=0))
        drawdown = (adjusted / adjusted.cummax() - 1) * 100
        metrics.update(
            total_return=round(float(total_return.iloc[-1]), 4),
            volatility=round(std * np.sqrt(252) * 100, 8),
            max_drawdown=round(float(drawdown.min()), 4),
            sharpe=round(float(daily.mean()) / std * np.sqrt(252), 4) if std > 0 else 0.0,
        )
        history[f"{label}_total_return"] = total_return.round(4).tolist()

    if len(dates) >= 2:
        history.update(
            start=dates[0].strftime("%Y-%m-%d"),
            end=dates[-1].strftime("%Y-%m-%d"),
            dates=dates.strftime("%Y-%m-%d").tolist(),
        )
    return performance, history
