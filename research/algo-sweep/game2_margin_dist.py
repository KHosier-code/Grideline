"""Final margin distribution: discrete key-number weights x normal(line, 12). Fit 2010-2020, evaluate 2021-24 and 2025-26."""
import json, sys, numpy as np, pandas as pd
from scipy.optimize import minimize
from scipy.stats import norm
g = pd.read_csv(sys.argv[1]); g = g[g.result.notna() & g.spread_line.notna() & (g.season >= 2010)].copy()
g["M"] = g.result.astype(int); g["mu"] = g.spread_line.astype(float)
MS = np.arange(-90, 91); K = 40; SD = 12.0
FIT, DEV, HOLD = g.season.between(2010, 2020).values, g.season.between(2021, 2024).values, g.season.between(2025, 2026).values
def weights(lw):  # lw[0..K] for |m|=0..K, lw[K+1] tail
    w = np.full(91, np.exp(lw[K + 1])); w[:K + 1] = np.exp(lw[:K + 1]); return w
def disc(mu, lw):
    dens = norm.pdf((MS[None, :] - mu[:, None]) / SD) * weights(lw)[np.abs(MS)][None, :]
    return dens / dens.sum(1, keepdims=True)
mu_f, M_f = g.mu.values[FIT], g.M.values[FIT]
f = lambda lw: -np.sum(np.log(disc(mu_f, lw)[np.arange(len(M_f)), M_f + 90] + 1e-12)) + 3.0 * np.sum(np.diff(lw[1:K + 1]) ** 2) + 100 * lw[K + 1] ** 2 * 0
lw = minimize(f, np.zeros(K + 2), method="L-BFGS-B").x
w = weights(lw); w = w / w[K + 1]  # tail weight = 1
print("weights |m|=0..40 (tail=1):", np.round(w[:K + 1], 3).tolist())
def bucket_idx(M): return np.select([M <= -15, M <= -8, M < 0, M <= 7, M <= 14], [0, 1, 2, 3, 4], 5)
def per_game(mask, model):
    mu, M = g.mu.values[mask], g.M.values[mask]
    if model == "normal12":
        pw = norm.cdf(mu / 12)
        B = np.diff(norm.cdf((np.array([-np.inf, -14.5, -7.5, 0, 7.5, 14.5, np.inf])[None, :] - mu[:, None]) / 12), axis=1)
        pc = np.full(len(mu), 0.5)
    else:
        P = disc(mu, lw)
        pw = P[:, MS > 0].sum(1) / (1 - P[:, 90])
        B = np.column_stack([P[:, MS <= -15].sum(1), P[:, (MS >= -14) & (MS <= -8)].sum(1), P[:, (MS >= -7) & (MS <= -1)].sum(1),
                             P[:, (MS >= 1) & (MS <= 7)].sum(1), P[:, (MS >= 8) & (MS <= 14)].sum(1), P[:, MS >= 15].sum(1)])
        pa = (P * (MS[None, :] > mu[:, None])).sum(1); pp = (P * (MS[None, :] == mu[:, None])).sum(1); pc = pa / (1 - pp)
    B = B / B.sum(1, keepdims=True)
    y = M > 0; d = M != 0
    win = np.where(d, -np.where(y, np.log(pw), np.log(1 - pw)), np.nan)
    bk = np.where(d, -np.log(B[np.arange(len(M)), bucket_idx(M)]), np.nan)
    cov = M - mu; yc = cov > 0
    cv = np.where(cov != 0, -np.where(yc, np.log(pc), np.log(1 - pc)), np.nan)
    return win, bk, cv
rng = np.random.default_rng(1)
res = {"sd": SD, "fitSeasons": "2010-2020", "weights": {int(k): round(float(v), 4) for k, v in enumerate(w[:K + 1])}, "tailWeight": 1.0}
for lab, mask in (("dev 2021-24", DEV), ("hold 2025-26", HOLD)):
    a = per_game(mask, "normal12"); b = per_game(mask, "key")
    row = {}
    for i, name in enumerate(("winLogLoss", "bucketLogLoss", "coverLogLoss")):
        x, z = a[i], b[i]; ok = ~np.isnan(x) & ~np.isnan(z); diff = (x - z)[ok]
        bs = rng.choice(diff, size=(4000, len(diff))).mean(1)
        row[name] = {"normal12": round(float(np.mean(x[ok])), 4), "keyNumbers": round(float(np.mean(z[ok])), 4),
                     "improvement": round(float(diff.mean()), 4), "ci95": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)], "n": int(ok.sum())}
    res[lab] = row
    print(lab, json.dumps(row))
# table: win chance and buckets by line
tab = []
for mu in np.arange(-14, 14.5, 0.5):
    P = disc(np.array([mu]), lw)[0]
    pw = P[MS > 0].sum() / (1 - P[90])
    tab.append({"homeMargin": float(mu), "normal12": round(float(norm.cdf(mu / 12)), 4), "keyNumbers": round(float(pw), 4)})
res["winTable"] = tab
emp = g[(g.season <= 2025) & (g.M != 0)]
res["empirical"] = {f"{lo}..{hi}": {"n": int(len(x)), "favWin": round(float((np.sign(x.M) == np.sign(x.mu)).mean()), 4)}
                    for lo, hi in ((1, 2.5), (3, 3), (3.5, 6.5), (7, 7), (7.5, 9.5), (10, 13.5), (14, 30))
                    for x in [emp[(emp.mu.abs() >= lo) & (emp.mu.abs() <= hi)]]}
for t in tab[::4]: print(t)
print(res["empirical"])
json.dump(res, open("margin_dist_final.json", "w"), indent=1)

# ---------------------------------------------------------------- the version proposed for sim.ts
# Hybrid: the side comes from normal(line, 12) exactly as today (win chances unchanged); the margin
# within each side follows normal(line, 12) x the key-number weights above, ties dropped.
wk = np.array([0.0] + [round(float(v), 3) for v in w[1:K + 1]])
WH = np.array([wk[abs(x)] if abs(x) <= K else 1.0 for x in MS])
def hybrid(mu):
    q = np.exp(-0.5 * ((MS[None, :] - mu[:, None]) / SD) ** 2) * WH[None, :]
    hw = norm.cdf(mu / SD)[:, None]
    return np.where(MS[None, :] > 0, hw * q / (q * (MS > 0)).sum(1, keepdims=True),
                    np.where(MS[None, :] < 0, (1 - hw) * q / (q * (MS < 0)).sum(1, keepdims=True), 0.0))
res["hybrid"] = {"weights": wk.tolist()}
for lab, mask in (("dev 2021-24", DEV), ("hold 2025-26", HOLD)):
    mu, M = g.mu.values[mask], g.M.values[mask]
    ok = M != 0; mu, M = mu[ok], M[ok]
    Hm = hybrid(mu)
    B = np.column_stack([Hm[:, MS <= -15].sum(1), Hm[:, (MS >= -14) & (MS <= -8)].sum(1), Hm[:, (MS >= -7) & (MS <= -1)].sum(1),
                         Hm[:, (MS >= 1) & (MS <= 7)].sum(1), Hm[:, (MS >= 8) & (MS <= 14)].sum(1), Hm[:, MS >= 15].sum(1)])
    Bn = np.diff(norm.cdf((np.array([-np.inf, -14.5, -7.5, 0, 7.5, 14.5, np.inf])[None, :] - mu[:, None]) / 12), axis=1)
    b = bucket_idx(M)
    diff = -np.log(Bn[np.arange(len(M)), b]) + np.log(B[np.arange(len(M)), b])
    bs = rng.choice(diff, size=(4000, len(diff))).mean(1)
    res["hybrid"][lab] = {"bucketLogLossNormal12": round(float(-np.log(Bn[np.arange(len(M)), b]).mean()), 4),
                          "bucketLogLossHybrid": round(float(-np.log(B[np.arange(len(M)), b]).mean()), 4),
                          "improvement": round(float(diff.mean()), 4),
                          "ci95": [round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)], "n": int(len(M))}
    print("hybrid", lab, res["hybrid"][lab])
json.dump(res, open(sys.argv[2], "w"), indent=1)
