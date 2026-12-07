"""Betting rules at the opener (Monday information) and at the close, with a learned line-move model.
Selection on 2021-2024 only; 2025-2026 is the holdout. Sign-flip null for best-of-N on dev."""
import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from game2_harness import *

df = load()
# "Monday-plus": assume a returning usual starter is known Monday, an unexpected new starter is not.
for side in ("home", "away"):
    keep = df[f"{side}_qb_new"] == 0
    df[f"{side}_qb_value_mp"] = np.where(keep, df[f"{side}_qb_value"], df[f"{side}_qb_value_prev"])
    df[f"{side}_qb_cpoe_mp"] = np.where(keep, df[f"{side}_qb_cpoe"], df[f"{side}_qb_cpoe_prev"])
    df[f"{side}_qb_new_mp"] = np.where(keep, 0, df[f"{side}_qb_new_prev"])
df["qb_edge_mp"] = df.home_qb_value_mp - df.away_qb_value_mp
df["qb_cpoe_edge_mp"] = df.home_qb_cpoe_mp.fillna(0) - df.away_qb_cpoe_mp.fillna(0)
df["qb_new_edge_mp"] = df.home_qb_new_mp - df.away_qb_new_mp

SIT = ["rest_diff", "hfa", "div_game"]
QB = {"actual": ["qb_edge", "qb_cpoe_edge", "qb_new_edge"], "monday": ["qb_edge_prev", "qb_cpoe_edge_prev", "qb_new_edge_prev"],
      "mondayplus": ["qb_edge_mp", "qb_cpoe_edge_mp", "qb_new_edge_mp"]}
TEAM = {"live": ["epa_edge", "pass_edge", "rush_edge", "success_edge"],
        "kf": ["kf_epa_edge", "kf_pass_epa_edge", "kf_rush_epa_edge", "kf_success_edge"],
        "kf+live": ["kf_epa_edge", "kf_pass_epa_edge", "kf_rush_epa_edge", "kf_success_edge", "epa_edge", "pass_edge", "rush_edge", "success_edge"],
        "live+pts": ["epa_edge", "pass_edge", "rush_edge", "success_edge", "pts_edge"]}
m, o, c, s = df.margin.values, df.open.values, df.spread_line.values, df.season.values
DEVM, HOLDM = np.isin(s, DEV), np.isin(s, HOLD)

preds = {}
for (tn, tf), (qn, qf), alpha in [(t, q, a) for t in TEAM.items() for q in QB.items() for a in (10, 100)]:
    preds[(tn, qn, alpha)] = walk(df, ridge(tf + qf + SIT, alpha))

# ---------------------------------------------------------------- line-move model (Monday info only)
move = c - o


def move_features(frame, pred):
    d = pred - frame.open.values
    key = np.isin(np.abs(frame.open.values), [3, 7]).astype(float)
    return np.column_stack([d, np.clip(d, -6, 6), d * key, key, frame.prev_share_edge.values, frame.qb_new_edge_prev.values,
                            frame.week.values, np.abs(frame.open.values), frame.rest_diff.values])


def walk_move(feats, alpha, learner):
    """For each test season: fit the rating on earlier seasons, use its in-sample predictions there to fit the
    move model (like evaluate_games.py's market-aware layer), predict the test season out of sample."""
    from sklearn.linear_model import Ridge as R_
    out = np.full(len(df), np.nan)
    for season in TEST:
        tr = (df.season.values < season) & (df.season.values >= 2020)
        te = df.season.values == season
        trd = df[tr].dropna(subset=feats)
        rating = make_pipeline(StandardScaler(), Ridge(alpha=alpha)).fit(trd[feats].values, trd.margin.values)
        p_all = rating.predict(df[feats].fillna(trd[feats].mean()).values)
        X = move_features(df, p_all)
        if learner == "ridge":
            mdl = R_(alpha=10).fit(X[tr][:, :2], move[tr]); out[te] = mdl.predict(X[te][:, :2])
        elif learner == "ridge+":
            mdl = R_(alpha=10).fit(X[tr], move[tr]); out[te] = mdl.predict(X[te])
        else:
            mdl = lgb.LGBMRegressor(n_estimators=300, learning_rate=0.02, num_leaves=7, min_child_samples=40, subsample=0.8,
                                    subsample_freq=1, colsample_bytree=0.8, n_jobs=1, verbose=-1, random_state=0)
            mdl.fit(X[tr], move[tr]); out[te] = mdl.predict(X[te])
    return out


move_preds = {}
print("line-move forecasts (MAE of predicted close vs actual close; 'open' = no move):")
for key in [("live", "monday", 10), ("kf+live", "monday", 100), ("live+pts", "monday", 10)]:
    for learner in ("ridge", "ridge+", "lgbm"):
        mp = walk_move(TEAM[key[0]] + QB[key[1]] + SIT, key[2], learner)
        move_preds[(key, learner)] = mp
        for lab, mask in (("dev", DEVM), ("hold", HOLDM)):
            ok = mask & ~np.isnan(mp)
            print(f"  {str(key):32s} {learner:6s} {lab}: MAE close-hat {np.mean(np.abs(o + mp - c)[ok]):.3f} vs open {np.mean(np.abs(o - c)[ok]):.3f}; "
                  f"corr(pred move, move) {np.corrcoef(mp[ok], move[ok])[0, 1]:.3f}")

# ---------------------------------------------------------------- rule registry
rules = []   # (name, results vector, basis)
for (tn, qn, alpha), p in preds.items():
    d_open, d_close = p - o, p - c
    for g in (2, 3, 4, 5, 6):
        if qn != "actual":
            pk = np.where(np.abs(d_open) >= g, np.sign(d_open), 0)
            rules.append((f"open gap>={g} {tn} QB={qn} a{alpha}", res(pk, m - o), "open", qn))
        if qn == "actual":
            pk = np.where(np.abs(d_close) >= g, np.sign(d_close), 0)
            rules.append((f"close gap>={g} {tn} QB=actual a{alpha}", res(pk, m - c), "close", qn))
    if qn == "actual":  # the leaky version, kept for comparison but excluded from the honest family
        for g in (3, 4):
            pk = np.where(np.abs(d_open) >= g, np.sign(d_open), 0)
            rules.append((f"[leaky] open gap>={g} {tn} QB=actual a{alpha}", res(pk, m - o), "leaky", qn))
for (key, learner), mp in move_preds.items():
    for t in (0.25, 0.5, 0.75, 1.0, 1.5):
        pk = np.where(np.abs(mp) >= t, np.sign(mp), 0)
        rules.append((f"open move-model {learner} {key[0]} |pred move|>={t}", res(pk, m - o), "open", "monday"))

names = [r[0] for r in rules]
R = np.array([r[1] for r in rules])
basis = np.array([r[2] for r in rules])
honest = basis != "leaky"
print("rules tried:", len(rules), "honest:", int(honest.sum()))
np.save("run2_R.npy", R[honest]); json.dump([n for n, h in zip(names, honest) if h], open("run2_names.json", "w"))

rng = np.random.default_rng(20261203)


def sign_flip_max(Rm, mask, sims=4000, min_bets=100):
    sub = Rm[:, mask]
    n = (~np.isnan(sub) & (sub != 0)).sum(1)
    elig = n >= min_bets
    S = np.nan_to_num(sub)
    mx = np.empty(sims)
    for i in range(sims):
        f = rng.choice([-1.0, 1.0], size=sub.shape[1])
        mx[i] = (((S * f) == 1).sum(1) / np.maximum(n, 1))[elig].max()
    return mx, n, elig


mx, n_dev, elig = sign_flip_max(R[honest], DEVM)
print("best-of-N null on dev (honest rules, 100+ bets): p50 %.4f p95 %.4f p99 %.4f; eligible %d" %
      (np.percentile(mx, 50), np.percentile(mx, 95), np.percentile(mx, 99), elig.sum()))
table = []
for i, (name, r, b, q) in enumerate(rules):
    dv, hd = rec(r, DEVM), rec(r, HOLDM)
    row = {"rule": name, "basis": b, "qb": q, "dev": dv, "hold": hd}
    if b != "leaky":
        j = int(np.where(honest)[0].tolist().index(i))
        row["dev_adj_p"] = round(float((mx >= dv["pct"]).mean()), 4) if elig[j] and dv["pct"] is not None else None
    hr = r[HOLDM]
    row["hold_ci"] = boot_ci(hr)
    row["hold_p_vs_524"] = p_vs(hd["w"], hd["l"])
    row["dev_p_vs_524"] = p_vs(dv["w"], dv["l"])
    table.append(row)
T = pd.DataFrame(table)
T["dev_n"] = T.dev.map(lambda x: x["w"] + x["l"])
T["dev_pct"] = T.dev.map(lambda x: x["pct"])
T["hold_pct"] = T.hold.map(lambda x: x["pct"])
T["hold_wl"] = T.hold.map(lambda x: f"{x['w']}-{x['l']}")
T["dev_wl"] = T.dev.map(lambda x: f"{x['w']}-{x['l']}")
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 70)
cols = ["rule", "dev_wl", "dev_pct", "dev_adj_p", "hold_wl", "hold_pct", "hold_ci", "hold_p_vs_524"]
for b in ("open", "close"):
    print(f"\nTop 12 {b} rules by dev win% (100+ dev bets):")
    print(T[(T.basis == b) & (T.dev_n >= 100)].sort_values("dev_pct", ascending=False)[cols].head(12).to_string(index=False))
print("\nLeaky (actual QB at the open) for comparison:")
print(T[T.basis == "leaky"].sort_values("dev_pct", ascending=False)[cols].head(8).to_string(index=False))
# Holdout of the top-10 honest open rules picked on dev, pooled (overlapping bets counted per rule)
top = T[(T.basis == "open") & (T.dev_n >= 100)].sort_values("dev_pct", ascending=False).head(10)
hw = sum(x["w"] for x in top.hold); hl = sum(x["l"] for x in top.hold)
print(f"\nTop-10 honest open rules picked on dev: holdout {hw}-{hl} ({hw / (hw + hl):.3f})")
top = T[(T.basis == "close") & (T.dev_n >= 100)].sort_values("dev_pct", ascending=False).head(10)
hw = sum(x["w"] for x in top.hold); hl = sum(x["l"] for x in top.hold)
print(f"Top-10 close rules picked on dev: holdout {hw}-{hl} ({hw / (hw + hl):.3f})")
T.drop(columns=["dev_n"]).to_json("run2_rules.json", orient="records", indent=1)
json.dump({"nullDev": {"p50": float(np.percentile(mx, 50)), "p95": float(np.percentile(mx, 95)), "p99": float(np.percentile(mx, 99)),
                       "eligible": int(elig.sum()), "honestRules": int(honest.sum())}}, open("run2_null.json", "w"))
# forecast metrics per margin model
fm = []
for key, p in preds.items():
    e = evaluate(df, p, str(key))
    fm.append({"model": str(key), "dev_mae": e["dev"]["mae"], "hold_mae": e["hold"]["mae"], "dev_ll": e["dev"]["logloss"], "hold_ll": e["hold"]["logloss"],
               "dev_clv_corr": e["dev"]["clv_corr"], "hold_clv_corr": e["hold"]["clv_corr"], "dev_ats_close": e["dev"]["ats_close"]["pct"],
               "hold_ats_close": e["hold"]["ats_close"]["pct"]})
print(pd.DataFrame(fm).sort_values("dev_mae").to_string(index=False))
pd.DataFrame({str(k): v for k, v in preds.items()} | {f"move {k[0]} {k[1]}": v for k, v in move_preds.items()}).assign(game_id=df.game_id.values).to_parquet("preds_run2.parquet")
