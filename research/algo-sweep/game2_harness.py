"""Experiment harness for the game2 search: walk-forward margin models, graded vs close and open.
Run the game2 scripts from one work directory (see research/game-model/README.md, December 2026).

Each test season S in 2021..2026 is predicted by a fit on 2020..S-1.
DEV = 2021-2024 (selection), HOLD = 2025-2026 (untouched until the end).
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from game2_kalman import kalman, load_games

DATA = os.environ.get("GAME2_DATA", "data")  # games.csv, pbp_*.parquet, nfelo_games.csv
TEST = [2021, 2022, 2023, 2024, 2025, 2026]
DEV, HOLD = [2021, 2022, 2023, 2024], [2025, 2026]


def nfelo_open():
    nf = pd.read_csv(f"{DATA}/nfelo_games.csv")[["game_id", "home_line_open", "home_line_close", "total_line_open"]]
    nf["game_id"] = nf.game_id.str.replace(r"_(OAK|LAR|SD|STL)(?=_|$)",
                                           lambda m: "_" + {"OAK": "LV", "LAR": "LA", "SD": "LAC", "STL": "LA"}[m.group(1)], regex=True)
    return nf


def kf_features():
    games = load_games(DATA)
    tg = pd.read_parquet("kf_teamgames.parquet")
    best = json.load(open("kf_best.json"))
    feats = pd.DataFrame({"game_id": games.game_id})
    for metric, params in best.items():
        o = kalman(games, tg, metric, *params)
        feats[f"kf_{metric}_edge"] = (o[:, 0] + o[:, 3]) - (o[:, 2] + o[:, 1]) + 2 * o[:, 4]
        feats[f"kf_{metric}_sum"] = o[:, 0] + o[:, 3] + o[:, 2] + o[:, 1] + 2 * o[:, 5]
        feats[f"kf_{metric}_hoff"], feats[f"kf_{metric}_hdef"] = o[:, 0], o[:, 1]
        feats[f"kf_{metric}_aoff"], feats[f"kf_{metric}_adef"] = o[:, 2], o[:, 3]
    return feats


def load(build="games_v2.parquet"):
    df = pd.read_parquet(build)
    df = df.merge(kf_features(), on="game_id", how="left").merge(nfelo_open(), on="game_id", how="left")
    df["hfa"] = 1 - df.neutral
    df["open"] = -df.home_line_open
    df["wind_out"] = np.where(df.dome == 1, 0.0, df.wind)
    df = df[df.played & df.spread_line.notna() & (df.season >= 2020)].sort_values(["kickoff", "game_id"]).reset_index(drop=True)
    df["qb_change_any"] = ((df.home_qb_changed == 1) | (df.away_qb_changed == 1)).astype(int)
    return df


def walk(df, fit_predict, first=2020):
    out = np.full(len(df), np.nan)
    for s in TEST:
        tr = df[(df.season < s) & (df.season >= first)]
        te = df[df.season == s]
        if len(te):
            out[te.index] = fit_predict(tr, te)
    return out


def ridge(features, alpha=10, target="margin"):
    def fp(tr, te):
        tr = tr.dropna(subset=features + [target])
        m = make_pipeline(StandardScaler(), Ridge(alpha=alpha)).fit(tr[features].values, tr[target].values)
        return m.predict(te[features].fillna(tr[features].mean()).values)
    return fp


def res(pick, cover):
    """+1/-1/0 for a pick sign vs cover margin; nan for no bet."""
    out = np.full(len(pick), np.nan)
    bet = (pick != 0) & ~np.isnan(pick) & ~np.isnan(cover)
    out[bet] = np.where(cover[bet] == 0, 0, np.where(np.sign(cover[bet]) == pick[bet], 1, -1))
    return out


def rec(r, mask=None):
    r = r if mask is None else r[mask]
    w, l, p = int(np.sum(r == 1)), int(np.sum(r == -1)), int(np.sum(r == 0))
    return {"w": w, "l": l, "p": p, "pct": round(w / (w + l), 4) if w + l else None}


def boot_ci(r, sims=4000, seed=0):
    r = r[~np.isnan(r) & (r != 0)]
    if len(r) == 0:
        return (None, None)
    rng = np.random.default_rng(seed)
    x = (r == 1).astype(float)
    b = rng.choice(x, size=(sims, len(x)), replace=True).mean(axis=1)
    return (round(float(np.percentile(b, 2.5)), 3), round(float(np.percentile(b, 97.5)), 3))


def p_vs(w, l, p0=0.5238):
    """One-sided exact binomial P(X >= w) at p0."""
    from scipy.stats import binom
    n = w + l
    return round(float(binom.sf(w - 1, n, p0)), 4) if n else None


def evaluate(df, pred, name="", sd_fit=True):
    """Forecast and betting metrics for a margin prediction (array aligned with df)."""
    s = df.season.values
    m = df.margin.values
    out = {"name": name}
    for label, mask in (("dev", np.isin(s, DEV)), ("hold", np.isin(s, HOLD))):
        ok = mask & ~np.isnan(pred)
        o = {}
        o["n"] = int(ok.sum())
        o["mae"] = round(float(np.mean(np.abs(pred - m)[ok])), 3)
        o["mae_close"] = round(float(np.mean(np.abs(df.spread_line.values - m)[ok])), 3)
        oo = ok & ~np.isnan(df.open.values)
        o["mae_open"] = round(float(np.mean(np.abs(df.open.values - m)[oo])), 3)
        o["ats_close"] = rec(res(np.sign(pred - df.spread_line.values), m - df.spread_line.values), ok)
        o["ats_open"] = rec(res(np.sign(pred - df.open.values), m - df.open.values), oo)
        d = pred - df.open.values
        for g in (3, 4):
            pk = np.where(np.abs(d) >= g, np.sign(d), 0)
            o[f"open{g}"] = rec(res(pk, m - df.open.values), oo)
            o[f"open{g}_atclose"] = rec(res(pk, m - df.spread_line.values), oo)
        move = df.spread_line.values - df.open.values
        sel = oo & (np.abs(d) >= 1) & (move != 0)
        o["clv_toward"] = round(float((np.sign(move[sel]) == np.sign(d[sel])).mean()), 4)
        o["clv_corr"] = round(float(np.corrcoef(d[oo], move[oo])[0, 1]), 4)
        # win probability: normal around the prediction with SD from the dev-era residuals of this model
        dec = ok & (m != 0)
        sd = 13.0
        p = norm.cdf(pred[dec] / sd)
        y = (m[dec] > 0).astype(float)
        p = np.clip(p, 1e-6, 1 - 1e-6)
        o["logloss"] = round(float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), 4)
        o["brier"] = round(float(np.mean((p - y) ** 2)), 4)
        o["su"] = round(float((np.sign(pred[dec]) == np.sign(m[dec])).mean()), 4)
        out[label] = o
    return out


if __name__ == "__main__":
    df = load()
    print(len(df), df.groupby("season").size().to_dict(), "missing open", int(df.open.isna().sum()))
