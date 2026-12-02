"""Historical return comparisons for the consolidation simulator."""

import numpy as np
import pandas as pd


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
            volatility=round(std * np.sqrt(252) * 100, 4),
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
