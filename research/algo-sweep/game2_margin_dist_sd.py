import json, sys, numpy as np, pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm
g = pd.read_csv(sys.argv[1]); g = g[g.result.notna() & g.spread_line.notna() & (g.season >= 2010)].copy()
g["M"] = g.result.astype(int); g["mu"] = g.spread_line.astype(float)
MS = np.arange(-80, 81); K = 30
FIT, DEV, HOLD = g.season.between(2010, 2020).values, g.season.between(2021, 2024).values, g.season.between(2025, 2026).values
# SD that minimizes win log loss, by era
for lab, mask in (("2010-20", FIT), ("2021-24", DEV), ("2025-26", HOLD), ("2021-26", DEV | HOLD)):
    mu, M = g.mu.values[mask], g.M.values[mask]; d = M != 0
    f = lambda s: -np.mean(np.where(M[d] > 0, np.log(norm.cdf(mu[d] / s)), np.log(norm.cdf(-mu[d] / s))))
    ss = np.arange(9.5, 15.01, 0.25); ll = [f(s) for s in ss]
    print("best win-LL SD", lab, ss[int(np.argmin(ll))], "LL at 11.25/12/13:", round(f(11.25), 4), round(f(12), 4), round(f(13), 4), "n", int(d.sum()))
def disc(mu, sd, logw):
    w = np.ones(81); w[:K + 1] = np.exp(logw)
    dens = norm.pdf((MS[None, :] - mu[:, None]) / sd) * w[np.abs(MS)][None, :]
    return dens / dens.sum(1, keepdims=True)
def fit_w(sd, reg):
    mu, M = g.mu.values[FIT], g.M.values[FIT]
    f = lambda lw: -np.sum(np.log(disc(mu, sd, lw)[np.arange(len(M)), M + 80] + 1e-12)) + reg * np.sum(np.diff(lw[1:]) ** 2)
    return minimize(f, np.zeros(K + 1), method="L-BFGS-B").x
EDGES = [-np.inf, -14.5, -7.5, 0, 7.5, 14.5, np.inf]
def bucket_ll(Bp, M):
    b = np.select([M <= -15, M <= -8, M < 0, M <= 7, M <= 14], [0, 1, 2, 3, 4], 5); ok = M != 0
    return float(-np.mean(np.log(Bp[np.arange(len(M)), b])[ok]))
def buckets_from(P):
    return np.column_stack([P[:, MS <= -15].sum(1), P[:, (MS >= -14) & (MS <= -8)].sum(1), P[:, (MS >= -7) & (MS <= -1)].sum(1),
                            P[:, (MS >= 1) & (MS <= 7)].sum(1), P[:, (MS >= 8) & (MS <= 14)].sum(1), P[:, MS >= 15].sum(1)])
out = {}
for sd, reg in ((12.0, 0.5), (12.0, 3.0), (12.94, 3.0)):
    lw = fit_w(sd, reg); key = f"key sd{sd} reg{reg}"; out[key] = {"sd": sd, "w": np.exp(lw).round(4).tolist()}
    for lab, mask in (("dev", DEV), ("hold", HOLD)):
        mu, M = g.mu.values[mask], g.M.values[mask]; P = disc(mu, sd, lw); d = M != 0
        pw = P[:, MS > 0].sum(1) / (1 - P[:, 80]); y = M > 0
        wll = float(-np.mean(np.where(y, np.log(pw), np.log(1 - pw))[d]))
        B = buckets_from(P); B = B / B.sum(1, keepdims=True)
        # hybrid: side totals from normal(12) win chance, split within side from the key-number model
        hw = norm.cdf(mu / 12.0)
        Bh = np.column_stack([B[:, :3] / B[:, :3].sum(1, keepdims=True) * (1 - hw)[:, None], B[:, 3:] / B[:, 3:].sum(1, keepdims=True) * hw[:, None]])
        Bn = np.diff(norm.cdf((np.array(EDGES)[None, :] - mu[:, None]) / 12.0), axis=1)
        out[key][lab] = {"winLL": round(wll, 4), "bucketLL": round(bucket_ll(B, M), 4), "hybridBucketLL": round(bucket_ll(Bh, M), 4),
                         "normal12BucketLL": round(bucket_ll(Bn, M), 4), "exactLL": round(float(np.mean(np.log(P[np.arange(len(M)), M + 80]))), 4)}
    print(key, out[key]["dev"], out[key]["hold"])
    print("   w:", out[key]["w"][:21])
json.dump(out, open("margin_dist2.json", "w"), indent=1)
