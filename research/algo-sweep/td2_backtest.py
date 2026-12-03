"""TD model search, December 2026: walk-forward backtest of the finalists.

Each test season is predicted by a model trained on FIRST..season-1. Configurations
were chosen on 2021-2024 (dev); 2025 and 2026 (weeks played) are the holdout.
39 configurations were tried on dev (out/td2_configs.csv); the two finalists
below were fixed before the holdout was scored.

Usage: td2_backtest.py <td_dataset.parquet> <nflverse data dir> <extra dir> <out.json>
<extra dir> holds snap_counts_<year>, injuries_<year>, roster_weekly_<year> and
players.parquet from nflverse-data releases (see td2_features.py).
"""
import json
import os
import sys
from functools import partial

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import SplineTransformer, StandardScaler

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, "..", "td-model"))
sys.path.insert(0, here)
from features import ALL, SeedAveragedGBM  # noqa: E402
from td2_features import add_features  # noqa: E402

DEV, HOLD = [2021, 2022, 2023, 2024], [2025, 2026]
SNAP = ["l1_offense_pct", "l3_offense_pct", "l8_offense_pct", "ew_offense_pct"]


class Avg:
    def __init__(self, make, seeds=(1, 7, 42, 99, 123)):
        self.make, self.seeds = make, seeds

    def fit(self, X, y):
        self.models = [self.make(s).fit(X, y) for s in self.seeds]
        return self

    def predict_proba(self, X):
        return sum(m.predict_proba(X) for m in self.models) / len(self.models)


class Blend:
    def __init__(self, parts):
        self.parts = parts

    def fit(self, X, y):
        for p in self.parts:
            p.fit(X, y)
        return self

    def predict_proba(self, X):
        p = np.mean([m.predict_proba(X)[:, 1] for m in self.parts], axis=0)
        return np.c_[1 - p, p]


def spline_logit():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), SplineTransformer(n_knots=5, degree=3),
                         LogisticRegression(C=0.05, max_iter=5000))


small_gbm = partial(lambda seed: HistGradientBoostingClassifier(max_iter=400, learning_rate=0.03, max_leaf_nodes=7,
                                                                min_samples_leaf=200, l2_regularization=1.0, random_state=seed))
CONFIGS = {
    "live model, trained from 2020 (td_backtest.py)": (ALL, SeedAveragedGBM, 2020),
    "live model, trained from 2019 (as publish.py)": (ALL, SeedAveragedGBM, 2019),
    "spline logistic + snap share": (ALL + SNAP, spline_logit, 2019),
    "blend: spline logistic + small GBM, + snap share": (ALL + SNAP, lambda: Blend([spline_logit(), Avg(small_gbm)]), 2019),
}
REF = "live model, trained from 2019 (as publish.py)"


def weekly(f, p, n):
    top = f.assign(p=p).sort_values("p", ascending=False, kind="mergesort").groupby(["season", "week"]).head(n)
    return top.groupby(["season", "week"]).label.agg(["sum", "count"])


def score(f, p):
    y, p = f.label.values, np.clip(p, 1e-4, 1 - 1e-4)
    r = {"n": len(y), "brier": brier_score_loss(y, p), "logloss": log_loss(y, p), "auc": roc_auc_score(y, p)}
    q = pd.qcut(p, 10)
    g = pd.DataFrame({"y": y, "p": p, "q": q}).groupby("q", observed=True)
    r["ece"] = float((g.size() / len(y) * (g.p.mean() - g.y.mean()).abs()).sum())
    for n in (1, 3, 5, 10):
        w = weekly(f, p, n)
        r[f"top{n}"] = [int(w["sum"].sum()), int(w["count"].sum())]
    return {k: round(v, 5) if isinstance(v, float) else v for k, v in r.items()}


def paired(f, pa, pb, n_boot=2000, seed=0):
    """Week-cluster bootstrap of B minus A: [point, 2.5%, 97.5%]."""
    rng = np.random.default_rng(seed)
    y = f.label.values
    pa, pb = np.clip(pa, 1e-4, 1 - 1e-4), np.clip(pb, 1e-4, 1 - 1e-4)
    d = f[["season", "week"]].assign(br=(pb - y) ** 2 - (pa - y) ** 2,
                                     ll=-(y * np.log(pb) + (1 - y) * np.log(1 - pb)) + (y * np.log(pa) + (1 - y) * np.log(1 - pa)))
    g = d.groupby(["season", "week"])
    s, c = g[["br", "ll"]].sum(), g.size()
    h5 = weekly(f, pb, 5)["sum"] - weekly(f, pa, 5)["sum"]
    h10 = weekly(f, pb, 10)["sum"] - weekly(f, pa, 10)["sum"]
    K, out = len(c), {"brier": [], "logloss": [], "top5": [], "top10": []}
    for _ in range(n_boot):
        i = rng.integers(0, K, K)
        n = c.values[i].sum()
        out["brier"].append(s.br.values[i].sum() / n)
        out["logloss"].append(s.ll.values[i].sum() / n)
        out["top5"].append(h5.values[i].sum() / (5 * K))
        out["top10"].append(h10.values[i].sum() / (10 * K))
    point = {"brier": d.br.mean(), "logloss": d.ll.mean(), "top5": h5.sum() / (5 * K), "top10": h10.sum() / (10 * K)}
    return {k: [round(point[k], 5), round(np.percentile(v, 2.5), 5), round(np.percentile(v, 97.5), 5)] for k, v in out.items()}


def main():
    base = pd.read_parquet(sys.argv[1])
    df = add_features(base, sys.argv[2], sys.argv[3])
    df = df[(df.prior_games >= 1) & df.implied.notna() & (df.upcoming == 0)].copy()
    for pos in ["QB", "RB", "WR", "TE"]:
        df[f"pos_{pos}"] = (df.position == pos).astype(int)
    df = df.sort_values(["season", "week", "game_id", "player_id"]).reset_index(drop=True)
    preds = {}
    for name, (feats, make, first) in CONFIGS.items():
        parts = []
        for season in DEV + HOLD:
            train, test = df[df.season.between(first, season - 1)], df[df.season == season]
            parts.append(pd.Series(make().fit(train[feats], train.label).predict_proba(test[feats])[:, 1], index=test.index))
        preds[name] = pd.concat(parts)
        print("fitted", name, flush=True)
    out = {"configsTriedOnDev": 39, "results": {}, "pairedHoldoutVsLive": {}}
    for name, p in preds.items():
        out["results"][name] = {split: score(df.loc[p.index][df.loc[p.index].season.isin(ss)], p[df.loc[p.index].season.isin(ss)].values)
                                for split, ss in [("dev", DEV), ("holdout", HOLD)]}
        print(name, json.dumps(out["results"][name]))
    hold = df.season.isin(HOLD)
    for name, p in preds.items():
        if name != REF:
            out["pairedHoldoutVsLive"][name] = paired(df[hold], preds[REF][hold].values, p[hold].values)
            print("holdout, minus live:", name, out["pairedHoldoutVsLive"][name])
    json.dump(out, open(sys.argv[4], "w"), indent=1)


if __name__ == "__main__":
    main()
