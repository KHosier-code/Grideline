import json, numpy as np, pandas as pd
from scipy.stats import norm
from sklearn.linear_model import LogisticRegression, Ridge
from game2_harness import *
df = load()
P = pd.read_parquet("preds_run2.parquet")
m, o, c, s = df.margin.values, df.open.values, df.spread_line.values, df.season.values
DEVM, HOLDM = np.isin(s, DEV), np.isin(s, HOLD)
out = {}
# 1) the exact live rule (live features, ridge a10, gap>=4 vs open) under three QB-information assumptions
print("Live rule: gap>=4 vs nfelo open, by QB information")
for q in ("actual", "mondayplus", "monday"):
    p = P[str(("live", q, 10))].values; d = p - o
    pk = np.where(np.abs(d) >= 4, np.sign(d), 0)
    r = res(pk, m - o); rc = res(pk, m - c)
    mv = (c - o) * np.sign(d); sel = pk != 0
    row = {}
    for lab, mask in (("dev", DEVM), ("hold", HOLDM), ("all", DEVM | HOLDM)):
        x = rec(r, mask); row[lab] = x | {"ci": boot_ci(r[mask]), "p_vs_524": p_vs(x["w"], x["l"]), "atClose": rec(rc, mask),
                                         "avgMoveToward": round(float(mv[sel & mask].mean()), 2)}
    for yr in TEST:
        row[str(yr)] = rec(r, s == yr)
    out[f"live_gap4_{q}"] = row
    print(" ", q, {k: (v if k in ('dev', 'hold', 'all') else f"{v['w']}-{v['l']}") for k, v in row.items()})
# 2) paired bootstrap: MAE difference vs the live model (actual QB) on holdout
rng = np.random.default_rng(3)
base = P[str(("live", "actual", 10))].values
print("\nMAE vs live (actual QB a10); positive = candidate better; paired bootstrap 95% CI")
for k in [("kf", "actual", 100), ("kf+live", "actual", 100), ("live+pts", "actual", 100), ("live", "actual", 100)]:
    p = P[str(k)].values
    for lab, mask in (("dev", DEVM), ("hold", HOLDM)):
        diff = (np.abs(base - m) - np.abs(p - m))[mask]
        bs = rng.choice(diff, size=(4000, len(diff))).mean(1)
        print(f"  {str(k):30s} {lab}: {diff.mean():+.3f} ({np.percentile(bs, 2.5):+.3f}, {np.percentile(bs, 97.5):+.3f})")
# 3) blend with the market: margin_hat = line + k (pred - line), k fit on earlier seasons (in-sample rating preds)
print("\nBlends with the line (k fit walk-forward):")
def blend(pred_col, line, label):
    p = P[pred_col].values
    kk = np.full(len(df), np.nan)
    for season in TEST:
        tr = (s < season) & (s >= 2021) & ~np.isnan(p)
        if tr.sum() < 100:   # 2021 has no earlier walk-forward predictions; use k fit on 2021 only for 2022 onward
            continue
        x = (p - line)[tr]; y = (m - line)[tr]
        kk[s == season] = float(np.sum(x * y) / np.sum(x * x))
    bl = line + kk * (p - line)
    for lab, mask in (("dev22-24", np.isin(s, [2022, 2023, 2024])), ("hold", HOLDM)):
        ok = mask & ~np.isnan(bl)
        print(f"  {label:42s} {lab}: k~{np.nanmean(kk[ok]):.2f} MAE blend {np.mean(np.abs(bl - m)[ok]):.3f} line {np.mean(np.abs(line - m)[ok]):.3f} model {np.mean(np.abs(p - m)[ok]):.3f}")
    return bl
blend(str(("live", "monday", 10)), o, "Monday-QB rating + OPEN")
blend(str(("live", "mondayplus", 10)), o, "Monday+-QB rating + OPEN")
blend(str(("live", "actual", 10)), o, "actual-QB rating + OPEN (leaky)")
blend(str(("live", "actual", 10)), c, "actual-QB rating + CLOSE")
blend(str(("kf", "actual", 100)), c, "KF actual-QB rating + CLOSE")
# 4) win probabilities: live logistic on rating vs normal around the close / open / rating
print("\nWin-probability log loss / Brier (decided games):")
dec = m != 0; y = (m > 0).astype(float)
live = P[str(("live", "actual", 10))].values
pl = np.full(len(df), np.nan)
for season in TEST:   # live: logistic (no intercept) on in-sample rating of earlier seasons
    tr = (s < season) & (s >= 2020)
    feats = ["epa_edge", "pass_edge", "rush_edge", "success_edge", "qb_edge", "qb_cpoe_edge", "qb_new_edge", "rest_diff", "hfa", "div_game"]
    trd = df[tr].dropna(subset=feats)
    rt = make_pipeline(StandardScaler(), Ridge(alpha=10)).fit(trd[feats], trd.margin)
    lg = LogisticRegression(fit_intercept=False, max_iter=2000).fit(rt.predict(trd[feats]).reshape(-1, 1), (trd.margin > 0).astype(int))
    te = s == season
    pl[te] = lg.predict_proba(live[te].reshape(-1, 1))[:, 1]
cands = {"live site model (logistic on rating)": pl, "normal(close, 12)": norm.cdf(c / 12), "normal(close, 11.25)": norm.cdf(c / 11.25),
         "normal(open, 12)": norm.cdf(o / 12), "normal(rating, 12)": norm.cdf(live / 12),
         "normal(0.8 close + 0.2 rating, 12)": norm.cdf((0.8 * c + 0.2 * live) / 12)}
wp = {}
for name, p in cands.items():
    p = np.clip(p, 1e-6, 1 - 1e-6)
    row = {}
    for lab, mask in (("dev", DEVM & dec), ("hold", HOLDM & dec)):
        row[lab] = {"logloss": round(float(-np.mean((y * np.log(p) + (1 - y) * np.log(1 - p))[mask])), 4), "brier": round(float(np.mean(((p - y) ** 2)[mask])), 4)}
    wp[name] = row
    print(f"  {name:40s} dev {row['dev']}  hold {row['hold']}")
out["winProb"] = wp
# 5) totals baseline
json.dump(out, open("run3.json", "w"), indent=1, default=str)
