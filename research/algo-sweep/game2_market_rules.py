"""More honest (Monday-information) opener rules: market-rating Kalman filter on closing lines, last-week
overreaction features, a cover-vs-open residual model and key-number-aware cover probabilities.
Pooled with run2's honest rules for one sign-flip best-of-N null on 2021-2024."""
import json

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.linear_model import Ridge

from game2_harness import *

df = load()
m, o, c, s = df.margin.values, df.open.values, df.spread_line.values, df.season.values
DEVM, HOLDM = np.isin(s, DEV), np.isin(s, HOLD)

# ---------------------------------------------------------------- market rating: Kalman filter on closing lines
g = load_games(DATA)
teams = sorted(set(g.home_team) | set(g.away_team)); ix = {t: i for i, t in enumerate(teams)}; T = len(teams)
x = np.zeros(T + 1); x[T] = 2.0
P = np.diag(np.r_[np.full(T, 25.0), 1.0])
mr = np.full(len(g), np.nan); last = None
for i, r in enumerate(g.itertuples()):
    if r.season != last and last is not None:
        x[:T] *= 0.7; P[:T, :] *= 0.7; P[:, :T] *= 0.7; P[np.arange(T), np.arange(T)] += 9.0
    last = r.season
    hf = 0.0 if r.neutral else 1.0
    mr[i] = x[ix[r.home_team]] - x[ix[r.away_team]] + hf * x[T]
    if not r.played or np.isnan(r.spread_line):
        continue
    P[np.arange(T), np.arange(T)] += 0.25  # weekly drift
    h = np.zeros(T + 1); h[ix[r.home_team]], h[ix[r.away_team]], h[T] = 1, -1, hf
    S = h @ P @ h + 2.0 ** 2
    K = P @ h / S
    x = x + K * (r.spread_line - h @ x)
    P = P - np.outer(K, h @ P)
df = df.merge(pd.DataFrame({"game_id": g.game_id, "mkt_rating": mr}), on="game_id", how="left")
# last-week result surprise for each team (margin minus closing line, from the team's view), known Monday
long = pd.concat([g[["game_id", "kickoff", "home_team", "result", "spread_line"]].set_axis(["game_id", "kickoff", "team", "mg", "sl"], axis=1),
                  g[["game_id", "kickoff", "away_team", "result", "spread_line"]].set_axis(["game_id", "kickoff", "team", "mg", "sl"], axis=1)
                  .assign(mg=lambda f: -f.mg, sl=lambda f: -f.sl)]).sort_values("kickoff")
long["surprise"] = long.mg - long.sl
long["prev_surprise"] = long.groupby("team").surprise.shift(1)
ps = long.set_index(["game_id", "team"]).prev_surprise
df["home_prev_surprise"] = [ps.get((a, b), 0.0) for a, b in zip(df.game_id, df.home_team)]
df["away_prev_surprise"] = [ps.get((a, b), 0.0) for a, b in zip(df.game_id, df.away_team)]
df = df.fillna({"home_prev_surprise": 0.0, "away_prev_surprise": 0.0})
df["surprise_edge"] = df.home_prev_surprise - df.away_prev_surprise
mkt_d = df.mkt_rating.values - o
move = c - o
for lab, mask in (("dev", DEVM), ("hold", HOLDM)):
    print(f"{lab}: corr(market-rating - open, move) {np.corrcoef(mkt_d[mask], move[mask])[0, 1]:.3f}; "
          f"corr(last-week surprise edge, move) {np.corrcoef(df.surprise_edge.values[mask], move[mask])[0, 1]:.3f}; "
          f"corr(surprise edge, margin-open) {np.corrcoef(df.surprise_edge.values[mask], (m - o)[mask])[0, 1]:.3f}")

# ---------------------------------------------------------------- residual / move models with Monday information
FEATS = ["epa_edge", "pass_edge", "rush_edge", "success_edge", "qb_edge_prev", "qb_cpoe_edge_prev", "qb_new_edge_prev", "rest_diff", "hfa", "div_game"]
w = json.load(open("margin_dist_final.json"))
KW = np.array([w["weights"][str(k)] for k in range(41)])
MS = np.arange(-90, 91)
WM = np.where(np.abs(MS) <= 40, KW[np.minimum(np.abs(MS), 40)], 1.0)


def cover_prob(mu, line):
    """P(home covers line | not push) under the key-number distribution centred on mu (nflverse sign)."""
    dens = norm.pdf((MS[None, :] - mu[:, None]) / 12.0) * WM[None, :]
    dens /= dens.sum(1, keepdims=True)
    above = (dens * (MS[None, :] > line[:, None])).sum(1); at = (dens * (MS[None, :] == line[:, None])).sum(1)
    return above / (1 - at)


def walk_resid(target, extra, alpha_r):
    """target 'move' or 'cover': fit rating on earlier seasons, in-sample rating gap + extras -> target."""
    out = np.full(len(df), np.nan)
    for season in TEST:
        tr = (s < season) & (s >= 2020); te = s == season
        trd = df[tr].dropna(subset=FEATS)
        rating = make_pipeline(StandardScaler(), Ridge(alpha=10)).fit(trd[FEATS].values, trd.margin.values)
        d = rating.predict(df[FEATS].fillna(trd[FEATS].mean()).values) - o
        X = np.column_stack([d] + [df[e].values if isinstance(e, str) else e for e in extra])
        y = move if target == "move" else m - o
        mdl = make_pipeline(StandardScaler(), Ridge(alpha=alpha_r)).fit(X[tr], y[tr])
        out[te] = mdl.predict(X[te])
    return out


EXTRA = {"rating only": [], "+market rating": [mkt_d], "+last-week surprise": ["surprise_edge"],
         "+market rating +surprise +QB-left-early": [mkt_d, "surprise_edge", "prev_share_edge"]}
rules = []
for ename, extra in EXTRA.items():
    for target in ("move", "cover"):
        for alpha_r in (10, 1000):
            pr = walk_resid(target, extra, alpha_r)
            ts = (0.25, 0.5, 0.75, 1.0) if target == "move" else (0.5, 1.0, 1.5, 2.0)
            for t in ts:
                pk = np.where(np.abs(pr) >= t, np.sign(pr), 0)
                rules.append((f"{target} model {ename} a{alpha_r} |pred|>={t}", res(pk, m - o)))
            if target == "cover":  # key-number-aware: centre = open + predicted cover margin
                pc = cover_prob(o + np.nan_to_num(pr), o)
                for pstar in (0.52, 0.53, 0.54, 0.55):
                    pk = np.where(pc >= pstar, 1, np.where(1 - pc >= pstar, -1, 0)) * ~np.isnan(pr)
                    rules.append((f"key-number cover prob {ename} a{alpha_r} P>={pstar}", res(pk, m - o)))
for t in (1, 2, 3, 4):  # bet the opener toward the market's own rating
    pk = np.where(np.abs(mkt_d) >= t, np.sign(mkt_d), 0)
    rules.append((f"market rating vs open gap>={t}", res(pk, m - o)))
for t in (7, 10, 14):  # fade / follow last week's surprise
    pk = np.where(np.abs(df.surprise_edge.values) >= t, -np.sign(df.surprise_edge.values), 0)
    rules.append((f"fade last-week surprise edge>={t}", res(pk, m - o)))
    rules.append((f"follow last-week surprise edge>={t}", res(-pk, m - o)))
print("new rules:", len(rules))

R2 = np.load("run2_R.npy"); names2 = json.load(open("run2_names.json"))
names = names2 + [r[0] for r in rules]
R = np.vstack([R2, np.array([r[1] for r in rules])])
rng = np.random.default_rng(20261203)
sub = R[:, DEVM]; n = (~np.isnan(sub) & (sub != 0)).sum(1); elig = n >= 100; S = np.nan_to_num(sub)
mx = np.array([(((S * rng.choice([-1.0, 1.0], size=S.shape[1])) == 1).sum(1) / np.maximum(n, 1))[elig].max() for _ in range(4000)])
print(f"pooled honest rules: {len(names)} ({int(elig.sum())} with 100+ dev bets); best-of-N null p50 {np.percentile(mx, 50):.4f} "
      f"p95 {np.percentile(mx, 95):.4f} p99 {np.percentile(mx, 99):.4f}")
rows = []
for i, name in enumerate(names):
    dv, hd = rec(R[i], DEVM), rec(R[i], HOLDM)
    if dv["w"] + dv["l"] < 100:
        continue
    rows.append({"rule": name, "dev": f"{dv['w']}-{dv['l']}", "dev_pct": dv["pct"], "dev_adj_p": round(float((mx >= dv["pct"]).mean()), 3),
                 "dev_p_524": p_vs(dv["w"], dv["l"]), "hold": f"{hd['w']}-{hd['l']}", "hold_pct": hd["pct"],
                 "hold_ci": boot_ci(R[i][HOLDM]), "hold_p_524": p_vs(hd["w"], hd["l"]), "new": i >= len(names2)})
Tb = pd.DataFrame(rows).sort_values("dev_pct", ascending=False)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 75)
print(Tb.head(15).to_string(index=False))
top = Tb.head(10)
hw = sum(int(h.split("-")[0]) for h in top.hold); hl = sum(int(h.split("-")[1]) for h in top.hold)
print(f"top-10 by dev -> holdout {hw}-{hl} ({hw / (hw + hl):.3f})")
print("best NEW rules:"); print(Tb[Tb.new].head(6).to_string(index=False))
Tb.to_json("run4_rules.json", orient="records", indent=1)
json.dump({"rules": len(names), "eligible": int(elig.sum()), "p50": float(np.percentile(mx, 50)), "p95": float(np.percentile(mx, 95)),
           "p99": float(np.percentile(mx, 99)), "top10_hold": [hw, hl]}, open("run4_null.json", "w"))
