"""Which risk rules have worked: an honest backtest of every Risk Consensus vote.

Each rule's weekly vote is rebuilt across its whole history using only data
known at the time (the HMM and jump model are refit each quarter on the data to
date), then scored against what the S&P 500 did next:

  * average forward 4- and 13-week return after each vote
  * the on-minus-off spread, with a block-bootstrap confidence range
  * sell-offs of 10% or more: flagged before -10%, flagged late, or missed
  * false alarms: risk-off stretches the S&P 500 shrugged off
  * a simple timing test (fully invested on, half neutral, T-bills off)
    against buy-and-hold, including whether the edge survives resampling
  * switches per year

Bootstrap resamples whole 13-week blocks so that overlapping forward windows
and volatility clusters are not treated as independent weeks. The same
resample is used for every rule, so differences between rules are paired.
Describes the past; it does not recommend positions.
"""
from __future__ import annotations

import math
import warnings

import numpy as np
import pandas as pd

import risk_consensus as rc

ON, NEUTRAL, OFF = rc.ON, rc.NEUTRAL, rc.OFF
EXPOSURE = {ON: 1.0, NEUTRAL: 0.5, OFF: 0.0}
BLOCK_WEEKS = 13
N_BOOT = 1000
SELLOFF = -0.10
FALSE_ALARM_DIP = -0.05

# Rules whose cut-offs were chosen in this app while looking at this history
# (date they were set). Their past results are in-sample.
TUNED = {
    "hedged_credit": "2026-12-06",
    "scorecard": "2026-12-06",
    "consensus": "2026-12-06",
}
RULE_NAMES = {
    "hmm": "Hidden Markov model",
    "jump": "Jump model",
    "market_rule": "Market quadrant rule (ORCA-based)",
    "hedged_credit": "Hedged HYG",
    "scorecard": "Scorecard",
    "app_regime": "App regime",
    "app_econ": "Regime Quadrants headline (economic data alone)",
    "blend4": "Blend (his 4)",
    "consensus": "Consensus (your 6)",
}


# ── Real-time vote histories ────────────────────────────────────────────────

def hmm_realtime_votes(feats: pd.DataFrame, K: int, min_weeks=208) -> pd.Series:
    """Quarterly refits on data to date (standardized with that data's own
    mean and spread), each filtering forward until the next refit."""
    idx = feats.index
    T = len(feats)
    eq = np.expm1(feats["eq"].values)
    probs = np.full((T, len(rc.HMM_LABELS)), np.nan)
    positions = rc._quarter_refit_positions(idx, min_weeks)
    prev = None
    for j, p in enumerate(positions):
        end = positions[j + 1] if j + 1 < len(positions) else T - 1
        hist = feats.iloc[: p + 1]
        mu, sd = hist.mean(), hist.std()
        X = ((feats.iloc[: end + 1] - mu) / sd).values
        try:
            fit = rc.fit_hmm(X[: p + 1], K, n_init=1 if prev else 2, seed=p, tol=1e-3, max_iter=100, init=prev)
        except ValueError:
            continue
        prev = dict(means=fit["means"], covs=fit["covs"], A=fit["A"], pi=fit["pi"])
        labels = rc._hmm_state_labels(fit["smoothed"], eq[: p + 1])
        probs[p: end + 1] = rc._label_probs(rc.hmm_filter(X, fit), labels)[p: end + 1]
    calm = pd.Series(probs[:, rc.HMM_LABELS.index("CALM-BULL")], index=idx)
    off_calm = 1.0 - calm
    tripwire = (off_calm > 0.10) & (off_calm.shift(1) > 0.10)
    out = []
    for i in range(T):
        row = probs[i]
        if np.isnan(row).any():
            out.append(None)
            continue
        v = rc.HMM_VOTE[rc.HMM_LABELS[int(row.argmax())]]
        out.append(NEUTRAL if v == ON and bool(tripwire.iloc[i]) else v)
    return pd.Series(out, index=idx, dtype=object)


def jump_realtime_votes(feats: pd.DataFrame, rets: pd.Series, lam: float, min_weeks=260) -> pd.Series:
    idx = feats.index
    T = len(feats)
    simple = np.expm1(rets.values)
    out = [None] * T
    positions = rc._quarter_refit_positions(idx, min_weeks)
    for j, p in enumerate(positions):
        end = positions[j + 1] if j + 1 < len(positions) else T - 1
        hist = feats.iloc[: p + 1]
        mu, sd = hist.mean(), hist.std()
        X = ((feats.iloc[: end + 1] - mu) / sd).values
        fit = rc.fit_jump(X[: p + 1], lam=float(lam), n_init=2, max_iter=30, seed=p)
        bear = rc._bear_state(fit["states"], simple[: p + 1])
        online = rc.jump_online_states(X, fit["centers"], float(lam))
        for i in range(p, end + 1):
            out[i] = OFF if online[i] == bear else ON
    return pd.Series(out, index=idx, dtype=object)


def econ_quadrant_votes(week_index: pd.DatetimeIndex, fred_history: dict | None) -> pd.Series:
    """The Regime Quadrants headline by itself: growth-up quadrants (Q1, Q2)
    on, growth-down (Q3, Q4) off. A month's data is used from two months
    later, when it has been published. Scored only; it is not a vote."""
    if not fred_history or not fred_history.get("months"):
        return pd.Series(None, index=week_index, dtype=object)
    months = pd.PeriodIndex(fred_history["months"], freq="M")
    src = pd.Series(fred_history["quadrants"], index=(months + 2).to_timestamp()).sort_index()
    q = src.reindex(week_index, method="ffill")
    return pd.Series([None if pd.isna(x) else (ON if int(x) in (1, 2) else OFF) for x in q.values],
                     index=week_index, dtype=object)


def vote_histories(prices: pd.DataFrame, fred: dict, quadrant: dict | None, *, hmm_k: int, jump_lam: float):
    """Weekly real-time vote for each rule, plus the Blend and Consensus."""
    prices = prices.sort_index()
    week_index = prices["^GSPC"].dropna().resample("W-FRI").last().index

    def on_weeks(s):
        if s is None or not len(s):
            return pd.Series(None, index=week_index, dtype=object)
        s = s[~s.index.duplicated(keep="last")]
        s = s.reindex(week_index.union(s.index)).ffill(limit=1).reindex(week_index)
        return s.astype(object).where(s.notna(), None)

    feats_h = rc.hmm_features(prices)
    feats_j, rets_j = rc.jump_features(prices)
    votes = {
        "hmm": on_weeks(hmm_realtime_votes(feats_h, hmm_k)),
        "jump": on_weeks(jump_realtime_votes(feats_j, rets_j, jump_lam)),
    }
    if quadrant and quadrant.get("history"):
        mvotes, mq = rc.market_quadrant_rule(quadrant["history"]["dates"], quadrant["history"]["quadrants"])
        votes["market_rule"] = on_weeks(mvotes)
        votes["app_regime"] = on_weeks(rc.app_regime_votes(week_index, mq, quadrant.get("fred_history")))
        votes["app_econ"] = on_weeks(econ_quadrant_votes(week_index, quadrant.get("fred_history")))
    else:
        votes["market_rule"] = on_weeks(None)
        votes["app_regime"] = on_weeks(None)
        votes["app_econ"] = on_weeks(None)
    votes["hedged_credit"] = on_weeks(rc.hedged_credit(prices)["votes"]) if {"HYG", "IEF"} <= set(prices.columns) else on_weeks(None)
    sc = rc.run_scorecard(rc.scorecard_inputs(prices, fred), week_index, history_weeks=len(week_index))
    # Weekly FRED inputs publish a few days after the week they cover, so the
    # scorecard is read a week late to keep it real-time.
    votes["scorecard"] = on_weeks(sc["votes"].shift(1))

    order = ["scorecard", "hmm", "jump", "market_rule", "hedged_credit", "app_regime"]
    vf = pd.DataFrame({k: votes[k] for k in order})
    _, labels = rc.combine_votes(vf)
    votes["consensus"] = labels.astype(object).where(labels.notna(), None)
    votes["blend4"] = pd.Series(
        [rc.four_model_blend(*(vf[k].iloc[i] for k in rc.BLEND_MODELS))[0] for i in range(len(vf))],
        index=week_index, dtype=object)
    for k, s in votes.items():
        votes[k] = s.map(lambda v: v if v in EXPOSURE else None)
    return votes, week_index


# ── Scoring ─────────────────────────────────────────────────────────────────

def selloffs(close: pd.Series, threshold=SELLOFF):
    """Peak-to-trough declines of at least `threshold` in weekly closes:
    (peak date, date it first crossed the threshold, trough date, depth)."""
    out = []
    peak_i, in_dd, cross_i = 0, False, None
    vals = close.values
    for i in range(1, len(vals)):
        if vals[i] >= vals[peak_i]:
            if in_dd:
                seg = vals[peak_i:i]
                tr = peak_i + int(np.argmin(seg))
                out.append(dict(peak=close.index[peak_i], cross=close.index[cross_i], trough=close.index[tr],
                                depth=float(vals[tr] / vals[peak_i] - 1)))
                in_dd, cross_i = False, None
            peak_i = i
            continue
        if not in_dd and vals[i] / vals[peak_i] - 1 <= threshold:
            in_dd, cross_i = True, i
    if in_dd:
        seg = vals[peak_i:]
        tr = peak_i + int(np.argmin(seg))
        out.append(dict(peak=close.index[peak_i], cross=close.index[cross_i], trough=close.index[tr],
                        depth=float(vals[tr] / vals[peak_i] - 1), ongoing=True))
    return out


def _block_indices(n, rng, n_boot=N_BOOT, block=BLOCK_WEEKS):
    """Moving-block bootstrap row indices, shape (n_boot, n)."""
    if n <= block:
        return rng.integers(0, n, size=(n_boot, n))
    starts = rng.integers(0, n - block + 1, size=(n_boot, math.ceil(n / block)))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_boot, -1)[:, :n]
    return idx


def _ann_stats(r: np.ndarray, rf: np.ndarray):
    if len(r) < 26:
        return None
    growth = np.cumprod(1 + r)
    years = len(r) / 52
    cagr = growth[-1] ** (1 / years) - 1
    vol = r.std() * math.sqrt(52)
    ex = r - rf
    sharpe = ex.mean() / ex.std() * math.sqrt(52) if ex.std() > 0 else None
    peak = np.maximum.accumulate(growth)
    maxdd = float((growth / peak - 1).min())
    return dict(cagr=cagr * 100, vol=vol * 100, sharpe=sharpe, max_dd=maxdd * 100)


def score_rules(votes: dict, week_index: pd.DatetimeIndex, close: pd.Series, cash_yield: pd.Series | None,
                seed=11, common_start=None):
    """Score every rule over its own span and over the common span."""
    close = close.reindex(week_index).ffill()
    r_next = close.pct_change().shift(-1)  # return earned after the week's vote
    fwd4 = close.shift(-4) / close - 1
    fwd13 = close.shift(-13) / close - 1
    if cash_yield is not None and len(cash_yield.dropna()):
        rf = (cash_yield.reindex(week_index).ffill().fillna(0) / 100 / 52).shift(-1)
    else:
        rf = pd.Series(0.0, index=week_index)
    events = selloffs(close.dropna())

    votes = {k: s.reindex(week_index).astype(object).where(lambda x: x.notna(), None) for k, s in votes.items()}
    starts = {k: (s.first_valid_index() if s.notna().any() else None) for k, s in votes.items()}
    if common_start is None:
        valid = [d for k, d in starts.items() if d is not None and k not in ("blend4", "consensus", "app_econ")]
        common_start = max(valid) if valid else week_index[0]
    rng = np.random.default_rng(seed)

    def span_mask(start):
        m = (week_index >= start) & r_next.notna().values
        return m

    common = span_mask(common_start)
    n_common = int(common.sum())
    boot_idx = _block_indices(n_common, rng)
    bh_common = r_next[common].values
    rf_common = rf[common].values

    def boot_sharpe(r):
        ex = r - rf_common
        sims = ex[boot_idx]
        sd = sims.std(axis=1)
        return np.where(sd > 0, sims.mean(axis=1) / np.where(sd > 0, sd, 1) * math.sqrt(52), np.nan)

    bh_boot = boot_sharpe(bh_common)
    results, strat_common, boot_store = {}, {}, {}
    for key, s in votes.items():
        if starts[key] is None:
            continue
        v = s.copy()
        row = dict(key=key, name=RULE_NAMES.get(key, key), since=starts[key].strftime("%Y-%m-%d"),
                   tuned_on=TUNED.get(key), weeks=int(v.notna().sum()))
        # Forward returns by vote (own span, weeks with a full forward window).
        by_vote = {}
        for lab in (ON, NEUTRAL, OFF):
            m = (v == lab).values
            f4 = fwd4[m].dropna()
            f13 = fwd13[m].dropna()
            by_vote[lab] = dict(weeks=int(m.sum()), fwd4=rc._r(f4.mean() * 100, 2) if len(f4) else None,
                                fwd13=rc._r(f13.mean() * 100, 2) if len(f13) else None,
                                share_down13=rc._r((f13 < 0).mean() * 100, 0) if len(f13) else None)
        row["by_vote"] = by_vote

        # On-minus-off 13-week spread with a bootstrap range (own span).
        own = span_mask(starts[key]) & fwd13.notna().values
        vv = v[own].values
        f13v = fwd13[own].values
        spread = None
        if (vv == ON).sum() >= 10 and (vv == OFF).sum() >= 10:
            spread = float(f13v[vv == ON].mean() - f13v[vv == OFF].mean())
            bidx = _block_indices(len(vv), rng, n_boot=500)
            sv, sf = vv[bidx], f13v[bidx]
            on_m = np.where(sv == ON, sf, np.nan)
            off_m = np.where(sv == OFF, sf, np.nan)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)  # a resample can hold no risk-off weeks
                diffs = np.nanmean(on_m, axis=1) - np.nanmean(off_m, axis=1)
            diffs = diffs[~np.isnan(diffs)]
            lo, hi = (np.percentile(diffs, [5, 95]) if len(diffs) else (None, None))
            row["spread13"] = dict(value=rc._r(spread * 100, 2), lo=rc._r(lo * 100, 2) if lo is not None else None,
                                   hi=rc._r(hi * 100, 2) if hi is not None else None,
                                   clear=bool(lo is not None and lo > 0))
        else:
            row["spread13"] = dict(value=None, lo=None, hi=None, clear=False)

        # Sell-offs: a risk-off vote between the peak and the week the index
        # was first down 10% is an early warning. Neutral alone is only
        # "cautious" (a rule that sits at neutral would otherwise catch every
        # sell-off for free). Risk-off after -10% but before the trough is late.
        caught = []
        for ev in events:
            if ev["peak"] < starts[key]:
                continue
            pre = v[(v.index >= ev["peak"]) & (v.index <= ev["cross"])]
            late = v[(v.index > ev["cross"]) & (v.index <= ev["trough"])]
            off_pre = pre[pre == OFF]
            lead = None
            if len(off_pre):
                status = "early"
                lead = int(((ev["cross"] - off_pre.index[0]).days) // 7)
            elif (late == OFF).any():
                status = "late"
            elif pre.isin([NEUTRAL]).any():
                status = "cautious"
            else:
                status = "missed"
            caught.append(dict(peak=ev["peak"].strftime("%Y-%m-%d"), status=status, lead_weeks=lead))
        row["selloffs"] = caught
        for st in ("early", "late", "cautious", "missed"):
            row[st] = sum(c["status"] == st for c in caught)
        row["selloffs_seen"] = len(caught)
        leads = [c["lead_weeks"] for c in caught if c["lead_weeks"] is not None]
        row["median_lead_weeks"] = int(np.median(leads)) if leads else None
        own_votes = v.dropna()
        row["pct_off"] = rc._r((own_votes == OFF).mean() * 100, 0) if len(own_votes) else None
        row["pct_neutral"] = rc._r((own_votes == NEUTRAL).mean() * 100, 0) if len(own_votes) else None

        # False alarms: risk-off stretches after which the S&P 500 never fell 5% in 13 weeks.
        alarms, false = 0, 0
        prev = None
        for i, (d, lab) in enumerate(v.items()):
            if lab == OFF and prev != OFF:
                window = close.iloc[i: i + 14]
                if len(window) >= 14:
                    alarms += 1
                    if (window / window.iloc[0] - 1).min() > FALSE_ALARM_DIP:
                        false += 1
            prev = lab
        row["alarms"] = alarms
        row["false_alarms"] = false
        row["false_alarm_pct"] = rc._r(false / alarms * 100, 0) if alarms else None

        # Switches per year (own span).
        vs = v.dropna()
        switches = int((vs.values[1:] != vs.values[:-1]).sum()) if len(vs) > 1 else 0
        row["switches_per_year"] = rc._r(switches / max(len(vs) / 52, 1e-9), 1)

        # Timing test: exposure from this week's vote earns next week's return.
        exp = v.map(lambda x: EXPOSURE.get(x, np.nan)).astype(float)
        strat = exp * r_next + (1 - exp) * rf
        m_own = span_mask(starts[key]) & exp.notna().values
        row["timing_own"] = _round_stats(_ann_stats(strat[m_own].values, rf[m_own].values))
        row["bh_own"] = _round_stats(_ann_stats(r_next[m_own].values, rf[m_own].values))
        if exp[common].notna().all():
            sc = strat[common].values
            strat_common[key] = sc
            row["timing_common"] = _round_stats(_ann_stats(sc, rf_common))
            sb = boot_sharpe(sc)
            boot_store[key] = sb
            d = sb - bh_boot
            d = d[~np.isnan(d)]
            row["beats_bh_pct"] = rc._r((d > 0).mean() * 100, 0) if len(d) else None
            row["sharpe_vs_bh"] = dict(lo=rc._r(np.percentile(d, 5), 2), hi=rc._r(np.percentile(d, 95), 2)) if len(d) else None
            row["avg_exposure"] = rc._r(exp[common].mean() * 100, 0)
        results[key] = row

    # Paired comparison with the best rule on the common span.
    ranked = sorted([k for k in boot_store], key=lambda k: -(results[k]["timing_common"] or {}).get("sharpe", -9))
    best = ranked[0] if ranked else None
    for k in ranked:
        if k == best:
            results[k]["vs_best"] = "best"
            continue
        d = boot_store[best] - boot_store[k]
        d = d[~np.isnan(d)]
        results[k]["vs_best"] = "clearly behind" if len(d) and np.percentile(d, 5) > 0 else "not clearly different"

    bh = _round_stats(_ann_stats(bh_common, rf_common))
    curve_weeks = week_index[common]
    curves = {"buy_hold": _curve(bh_common)}
    for k, sc in strat_common.items():
        curves[k] = _curve(sc)
    return dict(
        common_start=common_start.strftime("%Y-%m-%d"), common_weeks=n_common,
        buy_hold=bh, rules=[results[k] for k in RULE_NAMES if k in results], ranking=ranked,
        selloff_events=[dict(peak=e["peak"].strftime("%Y-%m-%d"), cross=e["cross"].strftime("%Y-%m-%d"),
                             trough=e["trough"].strftime("%Y-%m-%d"), depth=rc._r(e["depth"] * 100, 1),
                             ongoing=bool(e.get("ongoing"))) for e in events],
        curves=dict(weeks=[d.strftime("%Y-%m-%d") for d in curve_weeks], series=curves),
        method=dict(block_weeks=BLOCK_WEEKS, n_boot=N_BOOT, selloff=SELLOFF * 100, false_alarm_dip=FALSE_ALARM_DIP * 100,
                    exposure=EXPOSURE),
    )


def _curve(r):
    return [round(float(x), 4) for x in np.cumprod(1 + r)]


def _round_stats(st):
    if not st:
        return None
    return {k: (round(float(v), 2) if v is not None and not (isinstance(v, float) and math.isnan(v)) else None)
            for k, v in st.items()}


def live_record(rows: list[dict], close: pd.Series):
    """Out-of-sample record from votes saved each week since the tab went live.
    rows: [{"week": "YYYY-MM-DD", "model": key, "vote": on/neutral/off}]."""
    if not rows:
        return dict(weeks=0, since=None, scored=0)
    df = pd.DataFrame(rows)
    df["week"] = pd.to_datetime(df["week"])
    close = close.dropna()
    weeks = sorted(df["week"].unique())
    out = dict(weeks=len(weeks), since=pd.Timestamp(weeks[0]).strftime("%Y-%m-%d"), models={})
    fwd4 = close.shift(-4) / close - 1
    scored = 0
    for key, g in df.groupby("model"):
        f = fwd4.reindex(g["week"]).values
        ok = ~np.isnan(f)
        scored = max(scored, int(ok.sum()))
        by = {}
        for lab in (ON, NEUTRAL, OFF):
            m = ok & (g["vote"].values == lab)
            by[lab] = dict(weeks=int(m.sum()), fwd4=rc._r(f[m].mean() * 100, 2) if m.any() else None)
        out["models"][key] = by
    out["scored"] = scored
    return out
