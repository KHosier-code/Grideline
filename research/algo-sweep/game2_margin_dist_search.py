"""Which final-margin distribution around the line gives the best win/cover/outcome probabilities?

Fit on 2010-2020, select on 2021-2024, holdout 2025-2026 (closing lines from nflverse games.csv).
Candidates:
  normal12      continuous normal, SD 12 (sim.ts today)
  normalFit     continuous normal, SD fitted by win log loss on 2010-2020
  keyNormal     discrete: P(M=m) ~ phi((m-mu)/sd) * w(|m|), w fitted by max likelihood (key numbers 3, 7, 10...)
  keyNormalS    same with sd = a + b*|mu|
Metrics: win log loss (decided games), cover log loss at the closing line (non-push), push rate calibration,
six-bucket log loss (sim.ts outcomeCounts buckets), exact-margin log likelihood.
"""
import json
import sys

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm

GAMES, OUT = sys.argv[1], sys.argv[2]
g = pd.read_csv(GAMES)
g = g[g.result.notna() & g.spread_line.notna() & (g.season >= 2010)].copy()
g["M"] = g.result.astype(int)          # home margin
g["mu"] = g.spread_line.astype(float)   # expected home margin (nflverse sign)
FIT = g.season.between(2010, 2020).values
DEV = g.season.between(2021, 2024).values
HOLD = g.season.between(2025, 2026).values
MS = np.arange(-80, 81)
K = 30  # free key-number weights for |m| = 0..K; |m| > K share weight 1


def disc_probs(mu, sd, logw):
    """Rows: games; cols: margins MS."""
    w = np.ones(81)
    w[:K + 1] = np.exp(logw)
    absm = np.abs(MS)
    wm = np.where(absm <= 80, w[np.minimum(absm, 80)], 1.0)
    dens = norm.pdf((MS[None, :] - mu[:, None]) / sd[:, None]) * wm[None, :]
    return dens / dens.sum(axis=1, keepdims=True)


def unpack(theta, mode):
    if mode == "keyNormal":
        return (lambda mu: np.full_like(mu, np.exp(theta[0]))), theta[1:]
    a, b = np.exp(theta[0]), theta[1]
    return (lambda mu: a + b * np.abs(mu)), theta[2:]


def nll(theta, mode, mu, M, reg=0.5):
    sdf, logw = unpack(theta, mode)
    P = disc_probs(mu, sdf(mu), logw)
    p = P[np.arange(len(M)), M + 80]
    # light smoothness penalty on neighbouring weights (keeps rare margins sane)
    return -np.sum(np.log(p + 1e-12)) + reg * np.sum(np.diff(logw[1:]) ** 2)


mu_f, M_f = g.mu.values[FIT], g.M.values[FIT]
models = {}
th0 = np.r_[np.log(13.0), np.zeros(K + 1)]
r = minimize(nll, th0, args=("keyNormal", mu_f, M_f), method="L-BFGS-B")
models["keyNormal"] = r.x
th0 = np.r_[np.log(13.0), 0.0, np.zeros(K + 1)]
r2 = minimize(nll, th0, args=("keyNormalS", mu_f, M_f), method="L-BFGS-B")
models["keyNormalS"] = r2.x
# normal SD fitted by win log loss on 2010-2020
dec_f = M_f != 0
fit_sd = minimize(lambda s: -np.mean(np.where(M_f[dec_f] > 0, np.log(norm.cdf(mu_f[dec_f] / s[0])), np.log(norm.cdf(-mu_f[dec_f] / s[0])))),
                  [13.0], bounds=[(5, 25)]).x[0]
print("fitted normal SD", round(fit_sd, 3), "| keyNormal sd", round(float(np.exp(models['keyNormal'][0])), 3),
      "| keyNormalS sd = %.3f + %.4f|mu|" % (np.exp(models["keyNormalS"][0]), models["keyNormalS"][1]))

BUCKETS = [(-np.inf, -14.5), (-14.5, -7.5), (-7.5, 0), (0, 7.5), (7.5, 14.5), (14.5, np.inf)]


def probs(name, mu):
    """Matrix of P(M = m) for discrete models; for continuous normals, mass on integer bins (m-0.5, m+0.5]."""
    if name in ("normal12", "normalFit"):
        sd = 12.0 if name == "normal12" else fit_sd
        hi = norm.cdf((MS[None, :] + 0.5 - mu[:, None]) / sd)
        lo = norm.cdf((MS[None, :] - 0.5 - mu[:, None]) / sd)
        return hi - lo, sd
    sdf, logw = unpack(models[name], name)
    return disc_probs(mu, sdf(mu), logw), None


def metrics(name, mask):
    mu, M = g.mu.values[mask], g.M.values[mask]
    P, sd = probs(name, mu)
    out = {}
    dec = M != 0
    if sd is not None:   # continuous: win prob straight from the CDF, as sim.ts does
        pw = norm.cdf(mu / sd)
    else:
        pw = P[:, MS > 0].sum(1) / (1 - P[:, MS == 0][:, 0])
    pw = np.clip(pw, 1e-9, 1 - 1e-9)
    y = (M > 0).astype(float)
    out["winLogLoss"] = float(-np.mean((y * np.log(pw) + (1 - y) * np.log(1 - pw))[dec]))
    out["winBrier"] = float(np.mean(((pw - y) ** 2)[dec]))
    # cover at the closing line: home covers if M > mu (exclude pushes)
    cover = M - mu
    nonpush = cover != 0
    if sd is not None:
        pc = np.full(len(mu), 0.5)
        ppush = np.zeros(len(mu))
        whole = (mu == np.round(mu))
        ppush[whole] = P[whole][:, None].squeeze(1)[np.arange(whole.sum()), (mu[whole] + 80).astype(int)] if whole.any() else 0
    else:
        above = MS[None, :] > mu[:, None]
        at = MS[None, :] == mu[:, None]
        pa, pp = (P * above).sum(1), (P * at).sum(1)
        pc = pa / (1 - pp)
        ppush = pp
    pc = np.clip(pc, 1e-9, 1 - 1e-9)
    yc = (cover > 0).astype(float)
    out["coverLogLoss"] = float(-np.mean((yc * np.log(pc) + (1 - yc) * np.log(1 - pc))[nonpush]))
    whole = mu == np.round(mu)
    out["pushRateActual_wholeLines"] = float((cover[whole] == 0).mean())
    out["pushRatePred_wholeLines"] = float(ppush[whole].mean())
    # six outcome buckets as in sim.ts (ties count to neither; drop them)
    bidx = np.digitize(M, [-14.5, -7.5, 0, 7.5, 14.5])  # 0..5 with 0 -> bucket 3 boundary handled below
    Bp = np.column_stack([P[:, (MS > lo) & (MS <= hi)].sum(1) if lo != -np.inf else P[:, MS <= hi].sum(1) for lo, hi in BUCKETS])
    if sd is not None:  # continuous version exactly as sim.ts computes buckets
        edges = [-np.inf, -14.5, -7.5, 0, 7.5, 14.5, np.inf]
        cdf = norm.cdf((np.array(edges)[None, :] - mu[:, None]) / sd)
        Bp = np.diff(cdf, axis=1)
    Bp = Bp / Bp.sum(1, keepdims=True)
    bucket = np.select([M <= -15, M <= -8, M < 0, M <= 7, M <= 14], [0, 1, 2, 3, 4], 5)
    ok = M != 0
    out["bucketLogLoss"] = float(-np.mean(np.log(Bp[np.arange(len(M)), bucket] + 1e-12)[ok]))
    out["exactMarginLogLik"] = float(np.mean(np.log(P[np.arange(len(M)), M + 80] + 1e-12)))
    return out


NAMES = ["normal12", "normalFit", "keyNormal", "keyNormalS"]
result = {"fittedNormalSD": fit_sd, "games": {"fit": int(FIT.sum()), "dev": int(DEV.sum()), "hold": int(HOLD.sum())}}
for split, mask in (("fit", FIT), ("dev", DEV), ("hold", HOLD)):
    result[split] = {n: metrics(n, mask) for n in NAMES}
    print(split)
    print(pd.DataFrame(result[split]).T.round(4).to_string())

# A table the site could use: key-number weights and sd
sd_key = float(np.exp(models["keyNormal"][0]))
w = np.exp(models["keyNormal"][1:])
result["keyNormal"] = {"sd": sd_key, "weights": {int(k): round(float(v), 4) for k, v in enumerate(w)}}
print("keyNormal weights |m|=0..30:", np.round(w, 3).tolist())
# win probability table by line
lines = np.arange(-14, 14.5, 0.5)
P, _ = probs("keyNormal", lines)
pwin_key = P[:, MS > 0].sum(1) / (1 - P[:, MS == 0][:, 0])
result["winTable"] = [{"homeMargin": float(l), "normal12": round(float(norm.cdf(l / 12)), 4),
                       "normalFit": round(float(norm.cdf(l / fit_sd)), 4), "keyNormal": round(float(pk), 4)}
                      for l, pk in zip(lines, pwin_key)]
# empirical win rate by closing line, 2010-2025
emp = g[(g.season <= 2025) & (g.M != 0)].groupby("mu").apply(lambda x: pd.Series({"n": len(x), "homeWin": (x.M > 0).mean()}))
result["empiricalWinByLine"] = {float(k): {"n": int(v.n), "homeWin": round(float(v.homeWin), 4)} for k, v in emp.iterrows() if v.n >= 20}
json.dump(result, open(OUT, "w"), indent=1)
