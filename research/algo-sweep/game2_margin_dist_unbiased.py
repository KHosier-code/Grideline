"""Key-number distribution with the kernel centre solved so E[margin] = line (unbiased). Fit 2010-2020."""
import json, sys, numpy as np, pandas as pd
from scipy.optimize import minimize
g = pd.read_csv(sys.argv[1]); g = g[g.result.notna() & g.spread_line.notna() & (g.season >= 2010)].copy()
MS = np.arange(-90, 91); K = 24
def wvec(lw):  # lw[0..K] for |m| = 1..K+1? -> |m|=1..K free, lw[K] tail for |m|>K; tie weight 0
    w = np.full(91, np.exp(lw[K])); w[1:K + 1] = np.exp(lw[:K]); w[0] = 0.0
    return w[np.abs(MS)]
def table(lw, sd, mus):
    WM = wvec(lw); c = mus.copy().astype(float)
    for _ in range(25):
        P = np.exp(-0.5 * ((MS[None, :] - c[:, None]) / sd) ** 2) * WM[None, :]; P /= P.sum(1, keepdims=True)
        c -= (P @ MS - mus) / 1.1
    P = np.exp(-0.5 * ((MS[None, :] - c[:, None]) / sd) ** 2) * WM[None, :]; return P / P.sum(1, keepdims=True), c
fit = g[g.season.between(2010, 2020) & (g.result != 0)]
mus = np.unique(fit.spread_line.values); idx = np.searchsorted(mus, fit.spread_line.values); Mi = fit.result.values.astype(int) + 90
def nll(th):
    P, _ = table(th[1:], np.exp(th[0]), mus)
    return -np.sum(np.log(P[idx, Mi] + 1e-12)) + 3.0 * np.sum(np.diff(th[1:K + 1]) ** 2)
th = minimize(nll, np.r_[np.log(12.0), np.zeros(K + 1)], method="L-BFGS-B", options={"maxiter": 300}).x
sd = float(np.exp(th[0])); lw = th[1:]; WM = wvec(lw); tail = float(np.exp(lw[K]))
weights = [0.0] + [round(float(np.exp(v)) / tail, 3) for v in lw[:K]]
print("sd", round(sd, 3), "weights |m|=0..24 (tail=1):", weights)
B = [(-np.inf, -14.5), (-14.5, -7.5), (-7.5, 0), (0, 7.5), (7.5, 14.5), (14.5, np.inf)]
from scipy.stats import norm
out = {"sd": sd, "weights": weights, "tail": 1.0, "fit": "2010-2020"}
rng = np.random.default_rng(5)
for lab, x in (("dev", g[g.season.between(2021, 2024)]), ("hold", g[g.season >= 2025])):
    x = x[x.result != 0]; M = x.result.values.astype(int); mu = x.spread_line.values
    P, _ = table(lw, sd, mu)
    pw = P[:, MS > 0].sum(1); y = M > 0
    bi = np.select([M <= -15, M <= -8, M < 0, M <= 7, M <= 14], [0, 1, 2, 3, 4], 5)
    bp = np.column_stack([P[:, (MS > lo) & (MS < hi)].sum(1) for lo, hi in B])
    pc = (P * (MS[None, :] > mu[:, None])).sum(1) / (1 - (P * (MS[None, :] == mu[:, None])).sum(1)); cov = M - mu; nz = cov != 0
    pn = norm.cdf(mu / 12); bn = np.diff(norm.cdf((np.array([-np.inf, -14.5, -7.5, 0, 7.5, 14.5, np.inf])[None, :] - mu[:, None]) / 12), axis=1)
    res = {}
    for name, a, b in (("winLogLoss", -np.where(y, np.log(pn), np.log(1 - pn)), -np.where(y, np.log(pw), np.log(1 - pw))),
                       ("bucketLogLoss", -np.log(bn[np.arange(len(M)), bi]), -np.log(bp[np.arange(len(M)), bi])),
                       ("coverLogLoss", np.full(nz.sum(), np.log(2)), -np.where(cov > 0, np.log(pc), np.log(1 - pc))[nz])):
        d = a - b; bs = rng.choice(d, size=(4000, len(d))).mean(1)
        res[name] = {"normal12": round(float(a.mean()), 4), "keyNumbers": round(float(b.mean()), 4), "improvement": round(float(d.mean()), 4),
                     "ci95": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)], "n": int(len(d))}
    out[lab] = res; print(lab, json.dumps(res))
Pt, _ = table(lw, sd, np.arange(-14, 14.5, 0.5))
out["winTable"] = {float(m): round(float(p), 4) for m, p in zip(np.arange(-14, 14.5, 0.5), Pt[:, MS > 0].sum(1))}
print("win at 3, 7, -10:", out["winTable"][3.0], out["winTable"][7.0], out["winTable"][-10.0])
json.dump(out, open("margin_dist_rc.json", "w"), indent=1)
