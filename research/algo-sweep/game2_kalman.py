"""Dynamic (Kalman filter) offense/defense ratings, pre-game, for every game.

State: offense and defense for every team plus league mean and home edge.
Observation per game: home offense metric = mu + off_H + def_A + h,
                      away offense metric = mu + off_A + def_H - h,
noise variance = per-play variance / plays (points: fixed). Each new week adds
process noise q to every team's state; each new season shrinks team states by
rho toward 0 and adds season variance. Everything for a game is computed before
that game is added, so the ratings are strictly pre-game.

Usage: kf_ratings.py <data dir> <out.parquet>   (also importable)
"""
import sys

import numpy as np
import pandas as pd

TEAM_ALIASES = {"OAK": "LV", "SD": "LAC", "STL": "LA"}


def team_games(data, seasons=range(2019, 2027)):
    rows = []
    for season in seasons:
        p = pd.read_parquet(f"{data}/pbp_{season}.parquet", columns=[
            "game_id", "posteam", "defteam", "play_type", "epa", "success", "pass", "rush", "two_point_attempt",
            "qb_kneel", "qb_spike", "wp"])
        p = p[p.play_type.isin(["pass", "run"]) & p.epa.notna() & (p.two_point_attempt != 1) & (p.qb_kneel != 1) & (p.qb_spike != 1)].copy()
        for c in ("posteam", "defteam"):
            p[c] = p[c].replace(TEAM_ALIASES)
        live = (p.wp >= 0.1) & (p.wp <= 0.9)
        p["w_live"] = np.where(live, 1.0, 0.25)  # garbage time counts a quarter
        p["epa_w"] = p.epa * p.w_live
        p["pass_epa"] = np.where(p["pass"] == 1, p.epa, np.nan)
        p["rush_epa"] = np.where(p["rush"] == 1, p.epa, np.nan)
        g = p.groupby(["game_id", "posteam", "defteam"])
        agg = g.agg(plays=("epa", "size"), epa=("epa", "mean"), success=("success", "mean"),
                    pass_epa=("pass_epa", "mean"), rush_epa=("rush_epa", "mean"),
                    n_pass=("pass_epa", "count"), n_rush=("rush_epa", "count"),
                    epa_w_sum=("epa_w", "sum"), w_sum=("w_live", "sum")).reset_index()
        agg["wepa"] = agg.epa_w_sum / agg.w_sum
        rows.append(agg)
    return pd.concat(rows, ignore_index=True)


# per-observation noise: variance per play (EPA ~1.45^2) or per game (points)
NOISE = {"epa": ("plays", 2.1), "wepa": ("w_sum", 2.1), "pass_epa": ("n_pass", 2.9), "rush_epa": ("n_rush", 1.2),
         "success": ("plays", 0.245), "pts": (None, 75.0)}


def kalman(games, tg, metric, prior_sd, q_week, rho, season_sd, r_mult=1.0):
    """Returns pre-game (home_off, home_def, away_off, away_def, h, mu) arrays and post-season-update nothing."""
    teams = sorted(set(games.home_team) | set(games.away_team))
    idx = {t: i for i, t in enumerate(teams)}
    T = len(teams)
    n = 2 * T + 2
    MU, H = 2 * T, 2 * T + 1
    x = np.zeros(n)
    P = np.diag(np.r_[np.full(2 * T, prior_sd ** 2), 1.0, 1.0])
    if metric == "pts":
        x[MU], P[MU, MU], P[H, H] = 22.0, 9.0, 1.0
    elif metric == "success":
        x[MU], P[MU, MU], P[H, H] = 0.44, 0.01 ** 2, 0.01 ** 2
    else:
        x[MU], P[MU, MU], P[H, H] = 0.0, 0.05 ** 2, 0.02 ** 2
    q_mu = (P[MU, MU] ** 0.5 * 0.05) ** 2
    obs = {(r.game_id, r.posteam): r for r in tg.itertuples()} if metric != "pts" else None
    count_col, per = NOISE[metric]
    out = np.full((len(games), 6), np.nan)
    last_key, last_season = None, None
    for i, g in enumerate(games.itertuples()):
        key = (g.season, g.week)
        if key != last_key:
            if last_season is not None and g.season != last_season:
                x[:2 * T] *= rho
                P[:2 * T, :] *= rho
                P[:, :2 * T] *= rho
                P[np.arange(2 * T), np.arange(2 * T)] += season_sd ** 2
            P[np.arange(2 * T), np.arange(2 * T)] += q_week ** 2
            P[MU, MU] += q_mu
            last_key, last_season = key, g.season
        h_, a_ = idx[g.home_team], idx[g.away_team]
        hf = 0.0 if g.neutral else 1.0
        out[i] = [x[h_], x[T + h_], x[a_], x[T + a_], x[H] * hf, x[MU]]
        if not g.played:
            continue
        ys, Hs, Rs = [], [], []
        for off, de, sign, team in ((h_, a_, 1, g.home_team), (a_, h_, -1, g.away_team)):
            if metric == "pts":
                y = g.home_score if sign == 1 else g.away_score
                r = per
            else:
                o = obs.get((g.game_id, team))
                if o is None or not np.isfinite(getattr(o, metric)) or getattr(o, count_col) < 5:
                    continue
                y = getattr(o, metric)
                r = per / getattr(o, count_col)
            row = np.zeros(n)
            row[off], row[T + de], row[MU], row[H] = 1, 1, 1, sign * hf
            ys.append(y); Hs.append(row); Rs.append(r * r_mult)
        if not ys:
            continue
        Hm = np.array(Hs)
        S = Hm @ P @ Hm.T + np.diag(Rs)
        K = P @ Hm.T @ np.linalg.inv(S)
        x = x + K @ (np.array(ys) - Hm @ x)
        P = P - K @ Hm @ P
        P = (P + P.T) / 2
    return out


def predictive_loglik(games, tg, metric, params, seasons):
    """Gaussian log-likelihood of each team-game observation from the pre-game rating (filter quality, margin-free)."""
    out = kalman(games, tg, metric, *params)
    pre_h = out[:, 5] + out[:, 0] + out[:, 3] + out[:, 4]
    pre_a = out[:, 5] + out[:, 2] + out[:, 1] - out[:, 4]
    if metric == "pts":
        yh, ya = games.home_score.values, games.away_score.values
    else:
        m = tg.set_index(["game_id", "posteam"])[metric]
        yh = np.array([m.get((g, t), np.nan) for g, t in zip(games.game_id, games.home_team)])
        ya = np.array([m.get((g, t), np.nan) for g, t in zip(games.game_id, games.away_team)])
    mask = games.season.isin(seasons).values
    err = np.r_[(yh - pre_h)[mask], (ya - pre_a)[mask]]
    return float(np.nanmean(err ** 2))


def load_games(data):
    games = pd.read_csv(f"{data}/games.csv")
    games = games[games.season >= 2019].copy()
    for side in ("home_team", "away_team"):
        games[side] = games[side].replace(TEAM_ALIASES)
    games["kickoff"] = pd.to_datetime(games.gameday + " " + games.gametime.fillna("13:00"))
    games = games.sort_values(["kickoff", "game_id"]).reset_index(drop=True)
    games["played"] = games.home_score.notna() & games.away_score.notna()
    games["neutral"] = (games.location == "Neutral").astype(int)
    return games


if __name__ == "__main__":
    DATA, OUT = sys.argv[1], sys.argv[2]
    games = load_games(DATA)
    tg = team_games(DATA)
    tg.to_parquet(OUT.replace(".parquet", "_teamgames.parquet"))
    print("team-games", len(tg))
