"""Risk consensus for the Macro Regime Dashboard's Risk Consensus tab.

Six independent readings each vote risk-on (+1), neutral (0) or risk-off (-1)
every week, and the consensus is their average:

  * Scorecard       - percentile composite of 16 macro / market indicators
  * Hidden Markov   - Gaussian HMM on weekly S&P 500, 10y yield, gold and
                      equity realized vol (Bae, Kim & Mulvey 2014), state
                      count chosen by BIC
  * Jump model      - statistical jump model on S&P 500 return / vol /
                      downside-vol features (Nystrup et al. 2020; Shu, Yu &
                      Mulvey 2024)
  * Market quadrant - the Regime Quadrants tab's market-priced quadrant with
                      a 2-week filter
  * Hedged credit   - HYG hedged with 0.45x IEF, 13-week return, 2-week filter
  * App regime      - the Regime Quadrants tab's economic-data quadrant
                      checked against its market-priced quadrant

Everything here is pure computation on data the caller passes in, so it can be
tested without the network. It describes conditions; it does not recommend
positions.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.cluster.vq import kmeans2

ON, NEUTRAL, OFF = "on", "neutral", "off"
VOTE_VALUE = {ON: 1, NEUTRAL: 0, OFF: -1}
CONSENSUS_BAND = 1.0 / 3.0  # |average vote| needed to leave Neutral
HISTORY_WEEKS = 156

SECTOR_ETFS = ["XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]
PRICE_TICKERS = ["^GSPC", "^TNX", "GC=F", "HG=F", "^VIX", "^VIX3M", "SPY", "HYG", "IEF",
                 "RSP", "IWM", "XLY", "XLP", "^IRX"] + SECTOR_ETFS
FRED_IDS = ["DFII10", "T10Y2Y", "NFCI", "WALCL", "BAA10Y", "AAA10Y", "STLFSI4", "ICSA",
            "PAYEMS", "BAMLH0A0HYM2", "WTREGEN", "RRPONTSYD", "SOFR", "IORB", "NCBCEL", "GDP"]


def _weekly(series: pd.Series, ffill_limit: int = 6) -> pd.Series:
    s = series.dropna()
    if s.empty:
        return s
    return s.resample("W-FRI").last().ffill(limit=ffill_limit)


def _two_week_filter(raw: pd.Series, n: int = 2) -> pd.Series:
    """Hold the previous state until a new reading repeats n weeks running."""
    out, state, last, streak = [], None, None, 0
    for v in raw:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            out.append(state)
            continue
        streak = streak + 1 if v == last else 1
        last = v
        if state is None or streak >= n:
            state = v
        out.append(state)
    return pd.Series(out, index=raw.index, dtype=object)


def _runs(states) -> tuple[np.ndarray, int]:
    s = np.asarray(states)
    if len(s) == 0:
        return np.array([]), 0
    change = np.flatnonzero(s[1:] != s[:-1]) + 1
    bounds = np.r_[0, change, len(s)]
    return np.diff(bounds), int(len(change))


def _since(series: pd.Series):
    """First week of the current unbroken run in a weekly series."""
    s = series.dropna()
    if s.empty:
        return None
    last = s.iloc[-1]
    start = s.index[-1]
    for idx, v in zip(reversed(s.index), reversed(s.values)):
        if v != last:
            break
        start = idx
    return start.strftime("%Y-%m-%d")


def _r(v, nd=2):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) or math.isinf(f) else round(f, nd)


# ── Gaussian HMM (full covariance) ──────────────────────────────────────────

def _log_emissions(X, means, covs):
    T, d = X.shape
    out = np.empty((T, means.shape[0]))
    for k in range(means.shape[0]):
        L = np.linalg.cholesky(covs[k])
        z = np.linalg.solve(L, (X - means[k]).T)
        out[:, k] = -0.5 * (d * np.log(2 * np.pi) + 2.0 * np.log(np.diag(L)).sum() + (z ** 2).sum(0))
    return out


def _forward_backward(logB, A, pi):
    T, K = logB.shape
    m = logB.max(axis=1, keepdims=True)
    B = np.exp(logB - m)
    alpha = np.empty((T, K))
    c = np.empty(T)
    a = pi * B[0]
    c[0] = a.sum()
    alpha[0] = a / c[0]
    for t in range(1, T):
        a = (alpha[t - 1] @ A) * B[t]
        c[t] = a.sum()
        alpha[t] = a / c[t]
    beta = np.empty((T, K))
    beta[-1] = 1.0
    for t in range(T - 2, -1, -1):
        beta[t] = (A @ (B[t + 1] * beta[t + 1])) / c[t + 1]
    gamma = alpha * beta
    gamma /= gamma.sum(axis=1, keepdims=True)
    xi = (alpha[:-1].T @ (B[1:] * beta[1:] / c[1:, None])) * A
    return alpha, gamma, xi, float(np.log(c).sum() + m.sum())


def hmm_param_count(K: int, d: int) -> int:
    return K * d + K * d * (d + 1) // 2 + K * (K - 1) + (K - 1)


def fit_hmm(X, K, n_init=3, max_iter=200, tol=1e-4, seed=0, init=None):
    """Baum-Welch for a full-covariance Gaussian HMM; best of n_init starts."""
    X = np.asarray(X, dtype=float)
    rng = np.random.default_rng(seed)
    T, d = X.shape
    reg = 1e-4 * np.eye(d)
    starts = []
    if init is not None:
        starts.append({k: np.array(v, copy=True) for k, v in init.items()})
    for _ in range(max(n_init - len(starts), 0)):
        _, labels = kmeans2(X, K, minit="++", seed=int(rng.integers(1 << 31)))
        means = np.array([X[labels == k].mean(0) if (labels == k).sum() > d else X[rng.integers(T)]
                          for k in range(K)])
        covs = np.array([np.cov(X.T) + reg for _ in range(K)])
        A = np.full((K, K), 0.05 / max(K - 1, 1))
        np.fill_diagonal(A, 0.95)
        starts.append(dict(means=means, covs=covs, A=A, pi=np.full(K, 1.0 / K)))
    best = None
    for st in starts:
        means, covs, A, pi = st["means"], st["covs"].copy(), st["A"], st["pi"]
        prev, ll = -np.inf, -np.inf
        try:
            for _ in range(max_iter):
                alpha, gamma, xi, ll = _forward_backward(_log_emissions(X, means, covs), A, pi)
                pi = gamma[0] + 1e-6
                pi /= pi.sum()
                A = xi + 1e-8
                A /= A.sum(1, keepdims=True)
                w = gamma.sum(0) + 1e-10
                means = (gamma.T @ X) / w[:, None]
                for k in range(K):
                    D = X - means[k]
                    covs[k] = (gamma[:, k, None] * D).T @ D / w[k] + reg
                if ll - prev < tol:
                    break
                prev = ll
        except np.linalg.LinAlgError:
            continue
        if best is None or ll > best["loglik"]:
            best = dict(means=means.copy(), covs=covs.copy(), A=A.copy(), pi=pi.copy(), loglik=ll)
    if best is None:
        raise ValueError("HMM fit failed")
    alpha, gamma, _, ll = _forward_backward(_log_emissions(X, best["means"], best["covs"]), best["A"], best["pi"])
    best.update(filtered=alpha, smoothed=gamma, loglik=ll, K=K)
    return best


def hmm_filter(X, fit):
    alpha, _, _, _ = _forward_backward(_log_emissions(np.asarray(X, float), fit["means"], fit["covs"]),
                                       fit["A"], fit["pi"])
    return alpha


HMM_LABELS = ("CRISIS", "TRANSITIONAL", "CALM-BULL")
HMM_VOTE = {"CRISIS": OFF, "TRANSITIONAL": NEUTRAL, "CALM-BULL": ON}


def _hmm_state_labels(gamma, eq_ret, calm_sharpe=0.5):
    """Name states from their equity behaviour: the most volatile is CRISIS;
    any other state with an annualized Sharpe of at least calm_sharpe is
    CALM-BULL (the calmest always is); the rest are TRANSITIONAL."""
    K = gamma.shape[1]
    vols, sharpes = [], []
    for k in range(K):
        w = gamma[:, k]
        tot = max(w.sum(), 1e-12)
        mu = (w * eq_ret).sum() / tot
        sd = math.sqrt(((w * (eq_ret - mu) ** 2).sum()) / tot)
        vols.append(sd)
        sharpes.append(mu * 52 / (sd * math.sqrt(52)) if sd > 0 else 0.0)
    order = list(np.argsort(vols))
    labels = ["TRANSITIONAL"] * K
    labels[order[-1]] = "CRISIS"
    labels[order[0]] = "CALM-BULL"
    for k in order[1:-1]:
        if sharpes[k] >= calm_sharpe:
            labels[k] = "CALM-BULL"
    return labels


def _label_probs(probs, labels):
    out = np.zeros((probs.shape[0], len(HMM_LABELS)))
    for k, lab in enumerate(labels):
        out[:, HMM_LABELS.index(lab)] += probs[:, k]
    return out


def hmm_features(prices: pd.DataFrame) -> pd.DataFrame:
    """Weekly S&P 500 log return, 10y yield change, gold log return, and log
    within-week realized vol of the S&P 500 (annualized)."""
    d = prices[["^GSPC", "^TNX", "GC=F"]].dropna()
    rv = np.log(d["^GSPC"]).diff().resample("W-FRI").std() * np.sqrt(252)
    w = d.resample("W-FRI").last()
    f = pd.DataFrame({
        "eq": np.log(w["^GSPC"]).diff(),
        "tnx": w["^TNX"].diff(),
        "gold": np.log(w["GC=F"]).diff(),
        "rv": np.log(rv.where(rv > 0)),
    }).dropna()
    return f


def _standardize(f: pd.DataFrame):
    return ((f - f.mean()) / f.std()).values


def _quarter_refit_positions(index: pd.DatetimeIndex, start_pos: int):
    """Positions of the last week of each calendar quarter from start_pos on."""
    q = index.to_period("Q")
    pos = [i for i in range(start_pos, len(index) - 1) if q[i] != q[i + 1]]
    return sorted(set([start_pos] + pos))


def _profile_runs(hard, li):
    lens, pos = [], 0
    for ln in _runs(hard)[0]:
        if hard[pos] == li:
            lens.append(ln)
        pos += ln
    return lens


def fit_hmm_models(feats: pd.DataFrame, history_weeks=HISTORY_WEEKS, k_range=range(2, 7), min_occ=0.03):
    """The slow part: BIC sweep plus quarterly real-time refits. Depends only
    on completed weeks, so callers cache it and re-apply it daily."""
    mu, sd = feats.mean(), feats.std()
    X = ((feats - mu) / sd).values
    T, d = X.shape
    eq = np.expm1(feats["eq"].values)
    table, fits = [], {}
    for K in k_range:
        try:
            fit = fit_hmm(X, K, n_init=2, seed=K, tol=1e-3)
        except ValueError:
            continue
        occ = np.bincount(fit["smoothed"].argmax(1), minlength=K) / T
        p = hmm_param_count(K, d)
        table.append(dict(k=K, loglik=_r(fit["loglik"], 1), params=p,
                          bic=_r(-2 * fit["loglik"] + p * math.log(T), 1),
                          min_occ=_r(occ.min(), 3), refused=bool(occ.min() < min_occ)))
        fits[K] = fit
    eligible = [row for row in table if not row["refused"]] or table
    chosen_k = min(eligible, key=lambda row: row["bic"])["k"]
    for row in table:
        row["chosen"] = row["k"] == chosen_k
    fit = fits[chosen_k]
    params = lambda f: dict(means=f["means"], covs=f["covs"], A=f["A"], pi=f["pi"])
    full = dict(params(fit), labels=_hmm_state_labels(fit["smoothed"], eq))
    refits = []
    for p in _quarter_refit_positions(feats.index, max(T - history_weeks, 52)):
        try:
            f_p = fit_hmm(X[: p + 1], chosen_k, n_init=1, seed=p, tol=1e-3, init=params(fit))
        except ValueError:
            continue
        refits.append(dict(params(f_p), date=feats.index[p], labels=_hmm_state_labels(f_p["smoothed"], eq[: p + 1])))
    return dict(mu=mu, sd=sd, k=chosen_k, d=d, bic_table=table, full=full, refits=refits,
                fit_through=feats.index[-1])


def apply_hmm(feats: pd.DataFrame, model: dict):
    """Fast part: filter / smooth every week (including any newer ones) with
    the cached parameters."""
    X = ((feats - model["mu"]) / model["sd"]).values
    T = len(X)
    idx = feats.index
    eq = np.expm1(feats["eq"].values)
    full = model["full"]
    alpha, gamma, _, _ = _forward_backward(_log_emissions(X, full["means"], full["covs"]), full["A"], full["pi"])
    smoothed_lab = _label_probs(gamma, full["labels"])
    filtered_lab = _label_probs(alpha, full["labels"])
    hard = smoothed_lab.argmax(1)

    profiles = []
    for li, lab in enumerate(HMM_LABELS):
        mask = hard == li
        if not mask.any():
            continue
        r = eq[mask]
        vol = r.std() * math.sqrt(52) * 100 if len(r) > 1 else None
        ret = r.mean() * 52 * 100
        lens = _profile_runs(hard, li)
        profiles.append(dict(state=lab, occ=_r(mask.mean() * 100, 1), ret=_r(ret, 1), vol=_r(vol, 1),
                             sharpe=_r(ret / vol, 2) if vol else None, worst=_r(r.min() * 100, 1),
                             dur=_r(np.mean(lens), 1) if lens else None))

    # Real-time: each quarter's refit filters forward until the next refit.
    rt = np.full((T, len(HMM_LABELS)), np.nan)
    positions = [int(idx.get_indexer([rf["date"]])[0]) for rf in model["refits"]]
    for j, (rf, p) in enumerate(zip(model["refits"], positions)):
        if p < 0:
            continue
        end = positions[j + 1] if j + 1 < len(positions) else T - 1
        probs = _label_probs(hmm_filter(X[: end + 1], rf), rf["labels"])
        rt[p: end + 1] = probs[p: end + 1]
    rt[-1] = filtered_lab[-1]  # latest week: full-sample parameters, filtered (no look-ahead in the state)
    rt_table = []
    for p in [q for q in positions[1:] if q >= 0] + [T - 1]:
        if np.isnan(rt[p]).any():
            continue
        rt_table.append(dict(week=idx[p].strftime("%Y-%m-%d"), real_time=HMM_LABELS[int(rt[p].argmax())],
                             full_sample=HMM_LABELS[int(smoothed_lab[p].argmax())], conf=_r(rt[p].max(), 2)))

    rt_label = [HMM_LABELS[int(row.argmax())] if not np.isnan(row).any() else None for row in rt]
    off_calm = pd.Series(1.0 - rt[:, HMM_LABELS.index("CALM-BULL")], index=idx)
    tripwire = (off_calm > 0.10) & (off_calm.shift(1) > 0.10)
    votes = []
    for i, lab in enumerate(rt_label):
        if lab is None:
            votes.append(None)
            continue
        v = HMM_VOTE[lab]
        votes.append(NEUTRAL if v == ON and bool(tripwire.iloc[i]) else v)

    labels = full["labels"]
    counts = {lab: labels.count(lab) for lab in labels}
    seen, names = {}, []
    for lab in labels:
        seen[lab] = seen.get(lab, 0) + 1
        names.append(lab if counts[lab] == 1 else f"{lab} {seen[lab]}")
    now = filtered_lab[-1]
    return dict(
        k=model["k"], weeks=T, since=idx[0].strftime("%Y-%m-%d"), bic_table=model["bic_table"], state_names=names,
        transition=[[_r(x, 3) for x in row] for row in full["A"]], profiles=profiles, realtime_table=rt_table,
        now_state=HMM_LABELS[int(now.argmax())], now_probs={lab: _r(now[i], 3) for i, lab in enumerate(HMM_LABELS)},
        full_now_state=HMM_LABELS[int(smoothed_lab[-1].argmax())],
        off_calm_now=_r(off_calm.iloc[-1], 3), off_calm_prev=_r(off_calm.iloc[-2], 3) if T > 1 else None,
        tripwire_now=bool(tripwire.iloc[-1]), switches_52w=_runs(hard[-52:])[1],
        realtime_agreement=_r(np.mean([r["real_time"] == r["full_sample"] for r in rt_table]) * 100, 1) if rt_table else None,
        fit_through=model["fit_through"].strftime("%Y-%m-%d"),
        votes=pd.Series(votes, index=idx, dtype=object),
        full_votes=pd.Series([HMM_VOTE[HMM_LABELS[i]] for i in hard], index=idx, dtype=object),
    )


def run_hmm(feats: pd.DataFrame, history_weeks=HISTORY_WEEKS):
    return apply_hmm(feats, fit_hmm_models(feats, history_weeks))


# ── Statistical jump model ──────────────────────────────────────────────────

def _jump_dp(L, lam):
    T, K = L.shape
    pen = lam * (1 - np.eye(K))
    V = L[0].copy()
    back = np.zeros((T, K), dtype=int)
    online = np.empty(T, dtype=int)
    online[0] = int(V.argmin())
    for t in range(1, T):
        tot = V[:, None] + pen
        back[t] = tot.argmin(0)
        V = tot.min(0) + L[t]
        online[t] = int(V.argmin())
    s = np.empty(T, dtype=int)
    s[-1] = int(V.argmin())
    for t in range(T - 1, 0, -1):
        s[t - 1] = back[t, s[t]]
    return s, float(V.min()), online


def fit_jump(X, K=2, lam=50.0, n_init=10, max_iter=50, seed=0):
    X = np.asarray(X, float)
    rng = np.random.default_rng(seed)
    best = None
    for _ in range(n_init):
        _, s = kmeans2(X, K, minit="++", seed=int(rng.integers(1 << 31)))
        obj, th = np.inf, None
        for _ in range(max_iter):
            th = np.array([X[s == k].mean(0) if (s == k).any() else X[rng.integers(len(X))] for k in range(K)])
            L = 0.5 * ((X[:, None, :] - th[None]) ** 2).sum(-1)
            s_new, obj, _ = _jump_dp(L, lam)
            if (s_new == s).all():
                break
            s = s_new
        if best is None or obj < best["obj"]:
            best = dict(states=s.copy(), centers=th.copy(), obj=obj)
    return best


def jump_online_states(X, centers, lam):
    L = 0.5 * ((np.asarray(X, float)[:, None, :] - centers[None]) ** 2).sum(-1)
    return _jump_dp(L, lam)[2]


def jump_features(prices: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    w = prices["^GSPC"].dropna().resample("W-FRI").last()
    r = np.log(w).diff().dropna()
    feats = {}
    for hl in (6, 14):
        feats[f"ret_{hl}w"] = r.ewm(halflife=hl).mean() * 52
        feats[f"vol_{hl}w"] = np.sqrt((r ** 2).ewm(halflife=hl).mean() * 52)
        feats[f"downvol_{hl}w"] = np.sqrt((np.minimum(r, 0) ** 2).ewm(halflife=hl).mean() * 52)
    f = pd.DataFrame(feats).iloc[14:]
    return f, r.loc[f.index]


def _bear_state(states, simple):
    return int(np.argmin([simple[states == k].mean() if (states == k).any() else 0.0 for k in range(2)]))


def fit_jump_models(feats: pd.DataFrame, rets: pd.Series, history_weeks=HISTORY_WEEKS,
                    lams=(0, 5, 10, 25, 50, 100, 200, 400), min_median_run=26):
    """The slow part: penalty sweep, HMM comparison and quarterly refits."""
    mu, sd = feats.mean(), feats.std()
    X = ((feats - mu) / sd).values
    T = len(X)
    simple = np.expm1(rets.values)
    table, fits = [], {}
    for lam in lams:
        fit = fit_jump(X, lam=float(lam), n_init=5, seed=int(lam))
        lens, sw = _runs(fit["states"])
        occ = np.bincount(fit["states"], minlength=2) / T
        table.append(dict(lam=lam, switches=sw, median_run=_r(np.median(lens), 1), min_occ=_r(occ.min(), 3)))
        fits[lam] = fit
    ok = [row for row in table if row["lam"] > 0 and row["median_run"] >= min_median_run and row["min_occ"] > 0.03]
    chosen = (ok[0] if ok else max(table, key=lambda row: row["median_run"]))["lam"]
    for row in table:
        row["chosen"] = row["lam"] == chosen
    fit = fits[chosen]
    s = fit["states"]
    bear = _bear_state(s, simple)

    hmm_cmp = None
    try:
        h = fit_hmm(X, 2, n_init=2, seed=7, tol=1e-3)
        hs = h["smoothed"].argmax(1)
        h_bear = _bear_state(hs, simple)
        hmm_cmp = dict(agreement=_r(np.mean((hs == h_bear) == (s == bear)) * 100, 1), jm_switches=_runs(s)[1],
                       hmm_switches=_runs(hs)[1], jm_now="BEAR" if s[-1] == bear else "BULL",
                       hmm_now="BEAR" if hs[-1] == h_bear else "BULL")
    except ValueError:
        pass

    refits = []
    for p in _quarter_refit_positions(feats.index, max(T - history_weeks, 52)):
        f_p = fit_jump(X[: p + 1], lam=float(chosen), n_init=3, seed=p)
        refits.append(dict(date=feats.index[p], centers=f_p["centers"],
                           bear=_bear_state(f_p["states"], simple[: p + 1])))
    return dict(mu=mu, sd=sd, lam=chosen, lambda_table=table, centers=fit["centers"], bear=bear,
                hmm_compare=hmm_cmp, refits=refits, fit_through=feats.index[-1])


def apply_jump(feats: pd.DataFrame, rets: pd.Series, model: dict):
    """Fast part: assign every week with the cached centers and penalty."""
    X = ((feats - model["mu"]) / model["sd"]).values
    T = len(X)
    idx = feats.index
    simple = np.expm1(rets.values)
    lam = float(model["lam"])
    L = 0.5 * ((X[:, None, :] - model["centers"][None]) ** 2).sum(-1)
    s, _, online_full = _jump_dp(L, lam)
    bear = model["bear"]
    name = lambda k: "BEAR" if k == bear else "BULL"
    profiles = []
    for k in (bear, 1 - bear):
        r = simple[s == k]
        if not len(r):
            continue
        profiles.append(dict(state=name(k), occ=_r((s == k).mean() * 100, 1), ret=_r(r.mean() * 52 * 100, 1),
                             vol=_r(r.std() * math.sqrt(52) * 100, 1), worst=_r(r.min() * 100, 1)))
    lens, switches = _runs(s)

    rt = [None] * T
    positions = [int(idx.get_indexer([rf["date"]])[0]) for rf in model["refits"]]
    for j, (rf, p) in enumerate(zip(model["refits"], positions)):
        if p < 0:
            continue
        end = positions[j + 1] if j + 1 < len(positions) else T - 1
        online = jump_online_states(X[: end + 1], rf["centers"], lam)
        for i in range(p, end + 1):
            rt[i] = OFF if online[i] == rf["bear"] else ON
    rt[-1] = OFF if s[-1] == bear else ON
    full_votes = pd.Series([OFF if k == bear else ON for k in s], index=idx, dtype=object)
    return dict(
        lam=model["lam"], weeks=T, since=idx[0].strftime("%Y-%m-%d"), lambda_table=model["lambda_table"],
        profiles=profiles, switches=switches, median_run=_r(np.median(lens), 1), now_state=name(s[-1]),
        state_since=_since(full_votes), hmm_compare=model["hmm_compare"],
        recent=[dict(week=idx[i].strftime("%Y-%m-%d"), state=name(s[i])) for i in range(max(T - 12, 0), T)],
        fit_through=model["fit_through"].strftime("%Y-%m-%d"),
        votes=pd.Series(rt, index=idx, dtype=object), full_votes=full_votes,
    )


def run_jump(feats: pd.DataFrame, rets: pd.Series, history_weeks=HISTORY_WEEKS):
    return apply_jump(feats, rets, fit_jump_models(feats, rets, history_weeks))


# ── Rules ───────────────────────────────────────────────────────────────────

def hedged_credit(prices: pd.DataFrame, hedge_ratio=0.45, lookback=13, threshold=-0.02):
    w = prices[["HYG", "IEF"]].dropna().resample("W-FRI").last()
    hr = w["HYG"].pct_change() - hedge_ratio * w["IEF"].pct_change()
    idx = (1 + hr.fillna(0)).cumprod()
    ret13 = idx.pct_change(lookback)
    raw = pd.Series([None if pd.isna(v) else (OFF if v < threshold else ON) for v in ret13], index=idx.index, dtype=object)
    votes = _two_week_filter(raw)
    return dict(votes=votes, ret13=_r(ret13.iloc[-1] * 100, 2) if len(ret13) else None,
                ret13_prev=_r(ret13.iloc[-2] * 100, 2) if len(ret13) > 1 else None)


def market_quadrant_rule(weeks: list[str], quadrants: list[int]):
    s = pd.Series(quadrants, index=pd.to_datetime(weeks)).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    raw = s.map(lambda q: ON if q in (1, 2) else OFF).astype(object)
    return _two_week_filter(raw), s


def app_regime_votes(week_index: pd.DatetimeIndex, market_quads: pd.Series, fred_history: dict | None):
    """Economic-data quadrant (published ~2 months after the month it covers)
    checked against the market-priced quadrant: both growth-up = on, both
    growth-down = off, disagreement = neutral."""
    mq = market_quads.reindex(week_index, method="ffill")
    fq = pd.Series(np.nan, index=week_index)
    if fred_history and fred_history.get("months"):
        months = pd.PeriodIndex(fred_history["months"], freq="M")
        avail = (months + 2).to_timestamp()  # first usable day
        src = pd.Series(fred_history["quadrants"], index=avail).sort_index()
        fq = src.reindex(week_index, method="ffill")
    out = []
    for m, f in zip(mq.values, fq.values):
        if pd.isna(m) or pd.isna(f):
            out.append(None)
            continue
        m_up, f_up = int(m) in (1, 2), int(f) in (1, 2)
        out.append(ON if m_up and f_up else OFF if (not m_up and not f_up) else NEUTRAL)
    return pd.Series(out, index=week_index, dtype=object)


def app_regime_now(fred_quad, market_quad):
    if fred_quad is None or market_quad is None:
        return None
    m_up, f_up = market_quad in (1, 2), fred_quad in (1, 2)
    return ON if m_up and f_up else OFF if (not m_up and not f_up) else NEUTRAL


# ── Scorecard ───────────────────────────────────────────────────────────────

# (key, pillar, label, sign) — sign +1 means a higher value is more risk-on.
SCORECARD = [
    ("tips_real", "Policy & Liquidity", "10y TIPS real yield", -1),
    ("curve", "Policy & Liquidity", "10y-2y Treasury spread", 1),
    ("nfci", "Policy & Liquidity", "Chicago Fed NFCI", -1),
    ("fed_bs", "Policy & Liquidity", "Fed balance sheet, YoY %", 1),
    ("baa", "Credit & Stress", "Corporate spread, Baa - 10Y", -1),
    ("aaa", "Credit & Stress", "Corporate spread, Aaa - 10Y", -1),
    ("stlfsi", "Credit & Stress", "St. Louis Fed stress index", -1),
    ("vix", "Volatility", "VIX", -1),
    ("vix_term", "Volatility", "VIX3M / VIX term structure", 1),
    ("rvol", "Volatility", "S&P 500 realized vol, 21d", -1),
    ("ew_cap", "Market Structure", "Equal-weight / cap-weight (RSP:SPY), 13w chg", 1),
    ("disc_stap", "Market Structure", "Discretionary / Staples (XLY:XLP), 13w chg", 1),
    ("small_large", "Market Structure", "Small / large (IWM:SPY), 13w chg", 1),
    ("claims", "Growth", "Initial jobless claims, 4wk avg", -1),
    ("payrolls", "Growth", "Nonfarm payrolls, YoY %", 1),
    ("copper_gold", "Growth", "Copper / gold, 13w chg", 1),
]
PILLARS = ["Policy & Liquidity", "Credit & Stress", "Volatility", "Market Structure", "Growth"]


def scorecard_inputs(prices: pd.DataFrame, fred: dict) -> dict:
    """key -> (weekly scored series, weekly display series, latest observation date)."""
    out = {}

    def put(key, scored, display=None, raw=None):
        scored = scored.dropna()
        if scored.empty:
            return
        display = scored if display is None else display.reindex(scored.index)
        raw = raw.dropna() if raw is not None else scored
        out[key] = (scored, display, raw.index[-1] if len(raw) else None)

    def fr(i):
        s = fred.get(i)
        return s.dropna() if s is not None else pd.Series(dtype=float)

    def px(t):
        return prices[t].dropna() if t in prices else pd.Series(dtype=float)

    for key, fid in (("tips_real", "DFII10"), ("curve", "T10Y2Y"), ("nfci", "NFCI"), ("baa", "BAA10Y"),
                     ("aaa", "AAA10Y"), ("stlfsi", "STLFSI4")):
        s = fr(fid)
        if len(s):
            put(key, _weekly(s), raw=s)
    s = fr("WALCL")
    if len(s):
        w = _weekly(s)
        put("fed_bs", w.pct_change(52, fill_method=None) * 100, raw=s)
    s = fr("ICSA")
    if len(s):
        ma = s.rolling(4).mean()
        put("claims", _weekly(ma), raw=s)
    s = fr("PAYEMS")
    if len(s):
        yoy = s.pct_change(12, fill_method=None) * 100
        put("payrolls", _weekly(yoy, ffill_limit=8), raw=s)
    v = px("^VIX")
    if len(v):
        put("vix", _weekly(v), raw=v)
        v3 = px("^VIX3M")
        if len(v3):
            ratio = (v3 / v).dropna()
            put("vix_term", _weekly(ratio), raw=ratio)
    g = px("^GSPC")
    if len(g):
        rv = np.log(g).diff().rolling(21).std() * np.sqrt(252) * 100
        put("rvol", _weekly(rv), raw=g)
    for key, a, b in (("ew_cap", "RSP", "SPY"), ("disc_stap", "XLY", "XLP"), ("small_large", "IWM", "SPY"),
                      ("copper_gold", "HG=F", "GC=F")):
        pa, pb = px(a), px(b)
        if len(pa) and len(pb):
            ratio = (pa / pb).dropna()
            w = _weekly(ratio)
            put(key, w.pct_change(13, fill_method=None) * 100, display=w, raw=ratio)
    return out


def _pct_rank(window: np.ndarray, value: float) -> float:
    window = window[~np.isnan(window)]
    if len(window) < 52 or np.isnan(value):
        return np.nan
    return float(((window < value).sum() + 0.5 * (window == value).sum()) / len(window) * 100)


def run_scorecard(inputs: dict, week_index: pd.DatetimeIndex, history_weeks=HISTORY_WEEKS):
    win = {"15y": 52 * 15, "25y": 52 * 25}
    hist_idx = week_index[-history_weeks:]
    ind_rows, ind_hist = [], {}
    for key, pillar, label, sign in SCORECARD:
        if key not in inputs:
            continue
        scored, display, last_obs = inputs[key]
        s = scored.reindex(week_index.union(scored.index)).ffill(limit=8).reindex(week_index)
        vals = s.values
        row = dict(key=key, pillar=pillar, label=label, latest=_r(display.dropna().iloc[-1], 4) if display.notna().any() else None,
                   as_of=last_obs.strftime("%Y-%m-%d") if last_obs is not None else None)
        if key in ("ew_cap", "disc_stap", "small_large", "copper_gold"):
            row["change_13w"] = _r(scored.iloc[-1], 2)
        for name, n in win.items():
            p = _pct_rank(vals[max(len(vals) - n, 0):], vals[-1])
            row[name] = _r(p if sign > 0 else 100 - p, 1) if not np.isnan(p) else None
        row["gap"] = _r(row["15y"] - row["25y"], 0) if row["15y"] is not None and row["25y"] is not None else None
        ind_rows.append(row)
        hist = []
        for t in range(len(vals) - len(hist_idx), len(vals)):
            p = _pct_rank(vals[max(t + 1 - win["15y"], 0): t + 1], vals[t])
            hist.append(np.nan if np.isnan(p) else (p if sign > 0 else 100 - p))
        ind_hist[key] = pd.Series(hist, index=hist_idx)

    def pillar_scores(col):
        res = {}
        for p in PILLARS:
            vals = [r[col] for r in ind_rows if r["pillar"] == p and r[col] is not None]
            res[p] = float(np.mean(vals)) if vals else None
        return res

    p15, p25 = pillar_scores("15y"), pillar_scores("25y")
    comp = lambda d: _r(np.mean([v for v in d.values() if v is not None]), 1) if any(v is not None for v in d.values()) else None
    hist_df = pd.DataFrame(ind_hist)
    key_pillar = {k: p for k, p, _, _ in SCORECARD}
    pillar_hist = pd.DataFrame({p: hist_df[[k for k in hist_df.columns if key_pillar[k] == p]].mean(axis=1)
                                for p in PILLARS if any(key_pillar[k] == p for k in hist_df.columns)})
    comp_hist = pillar_hist.mean(axis=1)
    c15 = comp(p15)
    change_4w = _r(comp_hist.iloc[-1] - comp_hist.iloc[-5], 1) if len(comp_hist.dropna()) > 5 else None
    trend = None
    if change_4w is not None:
        trend = "IMPROVING" if change_4w >= 3 else "DETERIORATING" if change_4w <= -3 else "STEADY"
    vals15 = [v for v in p15.values() if v is not None]
    drivers = sorted([r for r in ind_rows if r["15y"] is not None], key=lambda r: r["15y"])[:3]
    votes = comp_hist.map(lambda v: None if pd.isna(v) else (ON if v >= 60 else OFF if v <= 40 else NEUTRAL)).astype(object)
    return dict(
        composite_15y=c15, composite_25y=comp(p25), change_4w=change_4w, trend=trend,
        dispersion=_r(max(vals15) - min(vals15), 0) if vals15 else None,
        pillars=[dict(name=p, s15=_r(p15[p], 0), s25=_r(p25[p], 0)) for p in PILLARS],
        indicators=ind_rows, drivers=[d["label"] for d in drivers],
        votes=votes, composite_history=[_r(v, 1) for v in comp_hist.values],
    )


# ── Context (no vote) ───────────────────────────────────────────────────────

def parse_sp500_members(html: str) -> list[str]:
    """Ticker column of Wikipedia's S&P 500 constituents table, Yahoo spelling."""
    import re
    start = html.find('id="constituents"')
    if start < 0:
        return []
    end = html.find("</table>", start)
    cells = re.findall(r"<tr[^>]*>\s*<td[^>]*>(.*?)</td>", html[start:end], re.S)
    syms = [re.sub(r"<[^>]+>", "", c).strip().replace(".", "-") for c in cells]
    return [s for s in dict.fromkeys(syms) if re.fullmatch(r"[A-Z][A-Z\-]{0,6}", s)]


def participation(px: pd.DataFrame, universe: str):
    """Share of a universe's members above their 200- and 50-day averages,
    plus 52-week new highs minus new lows."""
    px = px.dropna(axis=1, how="all")
    ma200 = px.rolling(200, min_periods=200).mean()
    ma50 = px.rolling(50, min_periods=50).mean()
    above200 = (px > ma200).astype(float).where(ma200.notna() & px.notna())
    above50 = (px > ma50).astype(float).where(ma50.notna() & px.notna())
    n200 = above200.notna().sum(axis=1)
    pct200 = (above200.sum(axis=1) / n200.where(n200 > 0) * 100).where(n200 >= max(5, 0.5 * px.shape[1]))
    n50 = above50.notna().sum(axis=1)
    pct50 = (above50.sum(axis=1) / n50.where(n50 > 0) * 100).where(n50 > 0)
    hi = px.rolling(252, min_periods=200).max()
    lo = px.rolling(252, min_periods=200).min()
    n_hl = (hi.notna() & px.notna()).sum(axis=1)
    net_hl = (((px >= hi) & hi.notna()).sum(axis=1) - ((px <= lo) & lo.notna()).sum(axis=1)) / n_hl.where(n_hl > 0) * 100
    w200 = pct200.resample("W-FRI").last()
    valid = pct200.dropna()
    last_day = valid.index[-1] if len(valid) else None
    return dict(
        universe=universe,
        weekly_pct200=w200,
        above200=int(above200.loc[last_day].sum()) if last_day is not None else None,
        total=int(above200.loc[last_day].notna().sum()) if last_day is not None else None,
        pct200=_r(valid.iloc[-1], 0) if len(valid) else None,
        pct200_4w=_r(w200.dropna().iloc[-5], 0) if w200.notna().sum() > 5 else None,
        pct50=_r(pct50.dropna().iloc[-1], 0) if pct50.notna().any() else None,
        net_highs_lows=_r(net_hl.dropna().iloc[-1], 1) if net_hl.notna().any() else None,
    )


def sector_breadth(prices: pd.DataFrame):
    return participation(prices[[t for t in SECTOR_ETFS if t in prices]], "11 SPDR sector ETFs")


def pct200_vote(v):
    if v is None or pd.isna(v):
        return None
    return ON if v >= 60 else OFF if v < 40 else NEUTRAL


def build_context(prices: pd.DataFrame, fred: dict, quadrant: dict | None, breadth: dict):
    rows = []
    b = breadth
    if b.get("pct200") is not None:
        d4 = b["pct200"] - b["pct200_4w"] if b.get("pct200_4w") is not None else None
        lean = "broad" if b["pct200"] >= 60 else "narrow" if b["pct200"] < 40 else "mixed"
        rows.append(dict(key="participation", layer="Stock participation", sub=b.get("universe"),
                         reading=f"{b['pct200']:.0f}% above their 200-day ({b['above200']} of {b['total']}"
                                 + (f", {d4:+.0f} pts in 4 wks" if d4 is not None else "") + ")"
                                 + (f" · {b['pct50']:.0f}% above 50-day" if b.get("pct50") is not None else "")
                                 + (f" · new highs - lows {b['net_highs_lows']:+.1f}%" if b.get("net_highs_lows") is not None else ""),
                         lean=lean, tone=ON if lean == "broad" else OFF if lean == "narrow" else NEUTRAL))
    g = prices["^GSPC"].dropna() if "^GSPC" in prices else pd.Series(dtype=float)
    hy = fred.get("BAMLH0A0HYM2")
    if len(g) and hy is not None and len(hy.dropna()) > 70:
        gw, hw = _weekly(g), _weekly(hy.dropna())
        spx13 = (gw.iloc[-1] / gw.iloc[-14] - 1) * 100
        hy13 = (hw.iloc[-1] - hw.iloc[-14]) * 100
        if hy13 >= 25 and spx13 <= 2:
            lean, tone = "credit widening", OFF
        elif hy13 >= 25:
            lean, tone = "stocks up, credit not", NEUTRAL
        elif hy13 <= -25:
            lean, tone = "credit tightening", ON
        else:
            lean, tone = "in step", NEUTRAL
        rows.append(dict(key="stocks_credit", layer="Stocks vs credit", sub="S&P 500 against high-yield spreads",
                         reading=f"S&P {spx13:+.1f}% over 13 wks · HY spread {hw.iloc[-1]:.2f}% ({hy13:+.0f}bp)",
                         lean=lean, tone=tone))
    if quadrant and quadrant.get("history"):
        hq = quadrant["history"]["quadrants"]
        q = hq[-1]
        held = 1
        for prev in reversed(hq[:-1]):
            if prev != q:
                break
            held += 1
        names = {1: "Goldilocks", 2: "Reflation", 3: "Stagflation", 4: "Deflation"}
        mg, mi = quadrant.get("market_growth_score"), quadrant.get("market_inflation_score")
        fq = quadrant.get("current_quadrant") if quadrant.get("classification_source") == "FRED" else None
        rows.append(dict(key="market_quadrant", layer="Market-priced quadrant", sub="weekly · what markets are pricing",
                         reading=f"{names[q]} · {held} wk{'s' if held != 1 else ''} · growth {mg:+.2f}, inflation {mi:+.2f}"
                                 + (f" · economic data says {names[fq]}" if fq else ""),
                         lean="growth near zero" if mg is not None and abs(mg) < 1 else ("growth up" if q in (1, 2) else "growth down"),
                         tone=ON if q in (1, 2) else OFF))
    walcl, tga, rrp = fred.get("WALCL"), fred.get("WTREGEN"), fred.get("RRPONTSYD")
    if walcl is not None and tga is not None and rrp is not None and len(walcl) and len(tga) and len(rrp):
        df = pd.DataFrame({"a": _weekly(walcl.dropna(), 2), "t": _weekly(tga.dropna(), 2),
                           "r": _weekly(rrp.dropna(), 2) * 1000}).dropna()
        if len(df) > 14:
            net = (df["a"] - df["t"] - df["r"]) / 1e6  # trillions
            chg = (net.iloc[-1] - net.iloc[-14]) * 1000  # billions
            reading = f"${net.iloc[-1]:.2f}T · {chg:+,.0f}B over 13 wks"
            sofr, iorb = fred.get("SOFR"), fred.get("IORB")
            if sofr is not None and iorb is not None and len(sofr.dropna()) and len(iorb.dropna()):
                reading += f" · SOFR - IORB {(sofr.dropna().iloc[-1] - iorb.dropna().iloc[-1]) * 100:+.0f}bp"
            lean = "rising" if chg > 0 else "falling" if chg < 0 else "flat"
            rows.append(dict(key="liquidity", layer="Fed net liquidity", sub="assets - Treasury account - reverse repo",
                             reading=reading, lean=lean, tone=ON if lean == "rising" else OFF if lean == "falling" else NEUTRAL))
    v, v3 = (prices.get("^VIX"), prices.get("^VIX3M"))
    if v is not None and v3 is not None and len(v.dropna()) and len(v3.dropna()):
        vl, v3l = v.dropna().iloc[-1], v3.dropna().iloc[-1]
        lean = "contango" if v3l > vl * 1.02 else "inverted" if v3l < vl else "flat"
        rows.append(dict(key="vix_term", layer="VIX term structure", sub="VIX vs 3-month VIX",
                         reading=f"VIX {vl:.2f} · VIX3M {v3l:.2f} · ratio {v3l / vl:.2f}",
                         lean=lean, tone=ON if lean == "contango" else OFF if lean == "inverted" else NEUTRAL))
    return rows


def valuation_backdrop(prices: pd.DataFrame, fred: dict):
    """Corporate equities (Fed Z.1, nonfinancial corporates) over GDP, rolled
    forward to today with the S&P 500's change since the last published quarter."""
    eq, gdp = fred.get("NCBCEL"), fred.get("GDP")
    if eq is None or gdp is None or not len(eq.dropna()) or not len(gdp.dropna()):
        return None
    ratio = (eq.dropna() / 1000.0 / gdp.dropna()).dropna()
    if len(ratio) < 40:
        return None
    last_q = ratio.index[-1]
    q_end = (last_q + pd.offsets.QuarterEnd(0))
    g = prices["^GSPC"].dropna() if "^GSPC" in prices else pd.Series(dtype=float)
    spx_chg = None
    est = float(ratio.iloc[-1])
    if len(g):
        base = g.loc[:q_end]
        if len(base):
            spx_chg = float(g.iloc[-1] / base.iloc[-1] - 1)
            est = est * (1 + spx_chg)
    pct = float((ratio.values < est).mean() * 100)
    return dict(estimate=_r(est, 2), published=_r(ratio.iloc[-1], 2), published_q=f"Q{last_q.quarter} {last_q.year}",
                percentile=_r(pct, 0), median=_r(ratio.median(), 2), since=str(ratio.index[0].year),
                spx_change=_r(spx_chg * 100, 1) if spx_chg is not None else None)


# ── Consensus ───────────────────────────────────────────────────────────────

def consensus_label(score):
    if score is None:
        return None
    return ON if score >= CONSENSUS_BAND else OFF if score <= -CONSENSUS_BAND else NEUTRAL


def combine_votes(vote_frame: pd.DataFrame):
    vals = vote_frame.apply(lambda col: col.map(lambda v: float(VOTE_VALUE[v]) if v in VOTE_VALUE else np.nan)).astype(float)
    score = vals.mean(axis=1, skipna=True)
    labels = score.map(lambda s: None if pd.isna(s) else consensus_label(float(s))).astype(object)
    return score, labels


BLEND_MODELS = ("hmm", "jump", "market_rule", "hedged_credit")


def four_model_blend(hmm, jump, market_rule, hedged_credit):
    """The four-model Blend from the screenshot's Regime page: risk-off when
    hedged credit or the jump model says so; caution (neutral) when the
    ORCA-style market quadrant rule says risk-off or the HMM is off calm (its
    tripwire); risk-on otherwise. Returns (vote, firing inputs)."""
    votes = dict(hmm=hmm, jump=jump, market_rule=market_rule, hedged_credit=hedged_credit)
    if all(v not in VOTE_VALUE for v in votes.values()):
        return None, []
    off = [k for k in ("hedged_credit", "jump") if votes[k] == OFF]
    caution = [k for k in ("market_rule",) if votes[k] == OFF] + [k for k in ("hmm",) if votes[k] in (NEUTRAL, OFF)]
    if off:
        return OFF, off + caution
    if caution:
        return NEUTRAL, caution
    return ON, []


def build_report(prices: pd.DataFrame, fred: dict, quadrant: dict | None, *, as_of=None, hmm=None, jump=None,
                 members: pd.DataFrame | None = None):
    """Assemble the full tab payload. hmm / jump may be passed in from a cache.
    members: daily closes of today's S&P 500 members for participation; the
    11 sector ETFs stand in when it is missing."""
    prices = prices.sort_index()
    feats_h = hmm_features(prices)
    hmm = hmm or run_hmm(feats_h)
    jf, jr = jump_features(prices)
    jump = jump or run_jump(jf, jr)

    week_index = prices["^GSPC"].dropna().resample("W-FRI").last().index
    hist_idx = week_index[-HISTORY_WEEKS:]

    credit = hedged_credit(prices) if {"HYG", "IEF"} <= set(prices.columns) else None
    market_votes, market_q = (market_quadrant_rule(quadrant["history"]["dates"], quadrant["history"]["quadrants"])
                              if quadrant and quadrant.get("history") else (pd.Series(dtype=object), pd.Series(dtype=float)))
    fred_hist = quadrant.get("fred_history") if quadrant else None
    app_votes = app_regime_votes(week_index, market_q, fred_hist) if len(market_q) else pd.Series(None, index=week_index, dtype=object)
    sc = run_scorecard(scorecard_inputs(prices, fred), week_index)
    breadth = (participation(members, f"S&P 500 members ({members.shape[1]}), today's list")
               if members is not None and members.shape[1] >= 100 else sector_breadth(prices))

    def align(s):
        if s is None or not len(s):
            return pd.Series(None, index=hist_idx, dtype=object)
        s = s[~s.index.duplicated(keep="last")]
        return s.reindex(week_index.union(s.index)).ffill(limit=1).reindex(hist_idx).astype(object).where(lambda x: x.notna(), None)

    fred_quad = quadrant.get("current_quadrant") if quadrant and quadrant.get("classification_source") == "FRED" else None
    mkt_quad_now = quadrant.get("transition_anchor_quadrant") if quadrant else None
    app_now = app_regime_now(fred_quad, mkt_quad_now)

    vote_rows = {
        "scorecard": align(sc["votes"]),
        "hmm": align(hmm["votes"]),
        "jump": align(jump["votes"]),
        "market_rule": align(market_votes),
        "hedged_credit": align(credit["votes"]) if credit else align(None),
        "app_regime": align(app_votes),
    }
    # The latest week reads each model's live value.
    live = {
        "scorecard": sc["votes"].iloc[-1] if len(sc["votes"]) else None,
        "hmm": hmm["votes"].iloc[-1],
        "jump": jump["votes"].iloc[-1],
        "market_rule": market_votes.iloc[-1] if len(market_votes) else None,
        "hedged_credit": credit["votes"].iloc[-1] if credit and len(credit["votes"]) else None,
        "app_regime": app_now,
    }
    for k, v in live.items():
        vote_rows[k].iloc[-1] = v
    vf = pd.DataFrame(vote_rows)
    score, labels = combine_votes(vf)
    now_votes = vf.iloc[-1].to_dict()
    now_score = score.iloc[-1]
    now_label = labels.iloc[-1]
    prev_label = labels.iloc[-2] if len(labels) > 1 else None

    blend_pairs = [four_model_blend(*(vf[k].iloc[i] for k in BLEND_MODELS)) for i in range(len(vf))]
    blend = pd.Series([b[0] for b in blend_pairs], index=vf.index, dtype=object)
    both = [(a, b) for a, b in zip(labels.values, blend.values) if a in VOTE_VALUE and b in VOTE_VALUE]
    blend_info = dict(
        label=blend.iloc[-1], since=_since(blend), firing=blend_pairs[-1][1],
        agree_now=blend.iloc[-1] == now_label,
        agreement_pct=_r(np.mean([a == b for a, b in both]) * 100, 1) if both else None,
        weeks_compared=len(both),
        consensus_more_cautious=sum(VOTE_VALUE[a] < VOTE_VALUE[b] for a, b in both),
        blend_more_cautious=sum(VOTE_VALUE[b] < VOTE_VALUE[a] for a, b in both),
    )

    names = {1: "Q1 Goldilocks", 2: "Q2 Reflation", 3: "Q3 Stagflation", 4: "Q4 Deflation"}
    models = [
        dict(key="scorecard", name="Scorecard", input="Percentile composite of 16 indicators (15y window) · on >= 60, off <= 40",
             reading=f"{sc['composite_15y']}/100 · {sc['trend'] or ''}".strip(" ·"), vote=now_votes["scorecard"]),
        dict(key="hmm", name="Hidden Markov model", input=f"Gaussian HMM, {hmm['k']} states by BIC · real-time posterior; tripwire: off-calm > 10% two weeks",
             reading=f"{hmm['now_state']} {round((hmm['now_probs'].get(hmm['now_state']) or 0) * 100)}% · off-calm "
                     f"{round((hmm['off_calm_prev'] or 0) * 100)}% -> {round((hmm['off_calm_now'] or 0) * 100)}%",
             vote=now_votes["hmm"]),
        dict(key="jump", name="Jump model", input=f"Statistical jump model, penalty lambda = {jump['lam']} · judged by persistence",
             reading=f"{jump['now_state']} since {jump['state_since']}", vote=now_votes["jump"]),
        dict(key="market_rule", name="Market quadrant rule", note="Based on the ORCA rule (Vukovic); ORCA's exact inputs are not public", input="Market-priced quadrant (SPY + XLI vs TIP / IEF) · 2-week filter · growth-down = off",
             reading=names.get(int(market_q.iloc[-1])) if len(market_q) else "n/a", vote=now_votes["market_rule"]),
        dict(key="hedged_credit", name="Hedged credit", input="HYG - 0.45 x IEF, 13-week return below -2% · 2-week filter",
             reading=f"13-wk hedged return {credit['ret13']:+.2f}%" if credit and credit["ret13"] is not None else "n/a",
             vote=now_votes["hedged_credit"]),
        dict(key="app_regime", name="App regime (Regime Quadrants)", input="Economic-data quadrant vs market-priced quadrant · agree = vote, disagree = neutral",
             reading=(f"Economic data {names.get(fred_quad, 'n/a')} · markets {names.get(mkt_quad_now, 'n/a')}"
                      if fred_quad else "Needs a FRED key for the economic-data side"),
             vote=now_votes["app_regime"]),
    ]
    for m in models:
        m["since"] = _since(vf[m["key"]]) if m["vote"] is not None else None

    counts = {ON: 0, NEUTRAL: 0, OFF: 0}
    for v in now_votes.values():
        if v in counts:
            counts[v] += 1
    voting = sum(counts.values())
    agree = max(counts.values()) if voting else 0
    if voting and agree == voting:
        headline = "All models agree"
    elif voting and counts[ON] and counts[OFF]:
        headline = "Models split"
    else:
        headline = f"{agree} of {voting} agree"

    pct200 = breadth["weekly_pct200"]
    clean = lambda vals: [v if v in VOTE_VALUE else None for v in vals]
    hist_rows = {k: clean(vf[k].values) for k in vf.columns}
    hist_rows["consensus"] = clean(labels.values)
    hist_rows["hmm_full"] = clean(align(hmm["full_votes"]).values)
    hist_rows["jump_full"] = clean(align(jump["full_votes"]).values)
    p200 = pct200.reindex(week_index.union(pct200.index)).ffill(limit=1).reindex(hist_idx)
    hist_rows["pct_above_200"] = [pct200_vote(v) for v in p200.values]
    wq = market_q.reindex(week_index.union(market_q.index)).ffill(limit=1).reindex(hist_idx) if len(market_q) else pd.Series(np.nan, index=hist_idx)
    hist_rows["weekly_quadrant"] = [None if pd.isna(q) else (ON if int(q) in (1, 2) else OFF) for q in wq.values]
    hist_rows["blend4"] = clean(blend.values)
    hist_rows["dealer_gamma"] = [None] * len(hist_idx)  # not collected

    last_daily = prices["^GSPC"].dropna().index[-1]
    vix = prices["^VIX"].dropna() if "^VIX" in prices else pd.Series(dtype=float)
    vix3 = prices["^VIX3M"].dropna() if "^VIX3M" in prices else pd.Series(dtype=float)
    context = build_context(prices, fred, quadrant, breadth)
    liq = next((c for c in context if c["key"] == "liquidity"), None)

    hmm_out = {k: v for k, v in hmm.items() if k not in ("votes", "full_votes")}
    jump_out = {k: v for k, v in jump.items() if k not in ("votes", "full_votes")}
    return dict(
        as_of=as_of or last_daily.strftime("%Y-%m-%d"),
        consensus=dict(label=now_label, score=_r(now_score, 2), counts=counts, voting=voting, headline=headline,
                       since=_since(labels), previous=prev_label, changed=prev_label is not None and prev_label != now_label),
        blend4=blend_info,
        models=models,
        scorecard={k: v for k, v in sc.items() if k != "votes"},
        hmm=hmm_out, jump=jump_out,
        context=context,
        valuation=valuation_backdrop(prices, fred),
        strip=dict(vix=_r(vix.iloc[-1]) if len(vix) else None, vix3m=_r(vix3.iloc[-1]) if len(vix3) else None,
                   pct_above_200=breadth.get("pct200"), above_200=breadth.get("above200"),
                   members_total=breadth.get("total"), participation_universe=breadth.get("universe"),
                   ew_cap_13w=next((r.get("change_13w") for r in sc["indicators"] if r["key"] == "ew_cap"), None),
                   liquidity=liq["reading"] if liq else None, liquidity_lean=liq["lean"] if liq else None),
        history=dict(weeks=[d.strftime("%Y-%m-%d") for d in hist_idx], rows=hist_rows,
                     scores=[_r(v, 2) for v in score.values], market=market_history(prices, hist_idx)),
    )


def market_history(prices: pd.DataFrame, hist_idx: pd.DatetimeIndex) -> dict:
    """Weekly closes of the S&P 500 and the equal-weight S&P 500 (RSP) on the
    strip's weeks, and the S&P 500's 10%+ sell-offs that touch those weeks, so
    the tab can draw the market above the votes."""
    from risk_accuracy import selloffs  # risk_accuracy imports this module

    def weekly(ticker):
        if ticker not in prices:
            return pd.Series(dtype=float)
        return prices[ticker].dropna().resample("W-FRI").last()

    def on_strip(w):
        vals = w.reindex(hist_idx) if len(w) else pd.Series(np.nan, index=hist_idx)
        return [None if pd.isna(v) else _r(float(v), 2) for v in vals.values]

    spx = weekly("^GSPC")
    start = hist_idx[0] if len(hist_idx) else None
    events = []
    for e in selloffs(spx.dropna()) if len(spx) else []:
        # Keep the sell-offs still under way when the strip begins.
        if start is not None and e["trough"] < start and not e.get("ongoing"):
            continue
        events.append(dict(peak=e["peak"].strftime("%Y-%m-%d"), cross=e["cross"].strftime("%Y-%m-%d"),
                           trough=e["trough"].strftime("%Y-%m-%d"), depth=_r(e["depth"] * 100, 1),
                           ongoing=bool(e.get("ongoing"))))
    return dict(spx=on_strip(spx), rsp=on_strip(weekly("RSP")), selloffs=events)
