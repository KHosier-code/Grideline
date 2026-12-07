"""NFL pool helpers shared by the survivor and pick'em back-tests.

- load_seasons: nflverse games.csv -> regular-season weeks with each game's
  home win chance from the closing moneylines (cut removed; the spread when a
  moneyline is missing) and the result.
- market_ratings: team ratings (points better than average) fitted to the
  closing spreads posted so far, so later weeks can be estimated with only
  what was known at the time. The site's survivor planner uses power ratings
  for the same job.
"""
from __future__ import annotations

from math import erf, sqrt

import numpy as np
import pandas as pd

MARGIN_SD = 12.0  # artifacts/nfl-analytics/src/lib/sim.ts
HOME_FIELD = 1.5  # pool-strategy.ts HOME_FIELD, for weeks without a line


def normal_cdf(z):
    return 0.5 * (1 + np.vectorize(erf)(np.asarray(z, dtype=float) / sqrt(2)))


def spread_chance(home_margin):
    """Home win chance from the expected home margin (sim.ts homeWinChance)."""
    return normal_cdf(np.asarray(home_margin, dtype=float) / MARGIN_SD)


def implied(american):
    american = np.asarray(american, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(american > 0, 100 / (american + 100), -american / (-american + 100))


RENAMED = {"OAK": "LV", "SD": "LAC", "STL": "LA"}


def load_seasons(path, first=2019, last=2026):
    """{season: {"teams": [...], "weeks": {week: DataFrame}}} with columns
    home, away, p_home (closing chance), spread (home favored > 0), result
    (1 home win, 0 away win, 0.5 tie, NaN not played)."""
    games = pd.read_csv(path, low_memory=False)
    games = games[games.game_type == "REG"].copy()
    games["home_team"] = games.home_team.replace(RENAMED)
    games["away_team"] = games.away_team.replace(RENAMED)
    ml = games.home_moneyline.notna() & games.away_moneyline.notna()
    ph, pa = implied(games.home_moneyline.fillna(-110)), implied(games.away_moneyline.fillna(-110))
    games["p_home"] = np.where(ml, ph / (ph + pa), spread_chance(games.spread_line.fillna(0)))
    games["result01"] = np.where(games.result.isna(), np.nan,
                                 np.where(games.result > 0, 1.0, np.where(games.result < 0, 0.0, 0.5)))
    out = {}
    for season in range(first - 1, last + 1):  # the season before `first` seeds its ratings
        season_games = games[games.season == season]
        if season_games.empty:
            continue
        weeks = {}
        for week, wk in season_games.groupby("week"):
            wk = wk[wk.spread_line.notna()]
            weeks[int(week)] = pd.DataFrame({
                "week": int(week), "home": wk.home_team.values, "away": wk.away_team.values,
                "p_home": wk.p_home.values, "spread": wk.spread_line.values, "result": wk.result01.values,
            })
        schedule = {int(week): list(zip(wk.home_team, wk.away_team)) for week, wk in season_games.groupby("week")}
        teams = sorted(set(season_games.home_team) | set(season_games.away_team))
        out[season] = {"teams": teams, "weeks": weeks, "schedule": schedule,
                       "last_week": int(season_games.week.max())}
    return out


def fit_ratings(rows, teams, weights, prior=None, ridge=4.0):
    """Weighted least squares: spread = r_home - r_away + hfa, shrunk toward `prior`."""
    index = {team: i for i, team in enumerate(teams)}
    n = len(teams)
    if len(rows) == 0:
        return dict(zip(teams, prior if prior is not None else np.zeros(n))), HOME_FIELD
    X = np.zeros((len(rows), n + 1))
    for k, (home, away) in enumerate(zip(rows.home, rows.away)):
        X[k, index[home]] += 1
        X[k, index[away]] -= 1
        X[k, n] = 1
    W = np.asarray(weights, dtype=float)
    prior_vec = np.zeros(n + 1) if prior is None else np.append(prior, HOME_FIELD)
    penalty = np.full(n + 1, ridge)
    penalty[n] = 20.0  # home field: lean on the long-run value
    A = X.T @ (W[:, None] * X) + np.diag(penalty)
    b = X.T @ (W * rows.spread.values) + penalty * prior_vec
    sol = np.linalg.solve(A, b)
    return dict(zip(teams, sol[:n])), float(sol[n])


def market_ratings(seasons, season, week, half_life=6.0, carry=0.6):
    """Ratings using closing spreads from this season's weeks 1..week (all
    known by that week's kickoff) and last season's, regressed by `carry`."""
    data = seasons[season]
    teams = data["teams"]
    prior = None
    if season - 1 in seasons:
        last = seasons[season - 1]
        rows = pd.concat([w for w in last["weeks"].values()], ignore_index=True)
        end, _ = fit_ratings(rows, teams, 0.5 ** ((rows.week.max() - rows.week.values) / half_life))
        prior = carry * np.array([end[t] for t in teams])
    known = [(k, w) for k, w in data["weeks"].items() if k <= week]
    if not known:
        return dict(zip(teams, prior if prior is not None else np.zeros(len(teams)))), HOME_FIELD
    rows = pd.concat([w for _, w in known], ignore_index=True)
    return fit_ratings(rows, teams, 0.5 ** ((week - rows.week.values) / half_life), prior=prior)


def chance_table(seasons, season, week, ratings=None):
    """{week: {team: win chance}} for this week (closing line) and later weeks
    (from ratings known at `week`). Teams on bye are absent."""
    data = seasons[season]
    if ratings is None:
        ratings = market_ratings(seasons, season, week)
    r, hfa = ratings
    table = {}
    for k, games in data["schedule"].items():
        if k < week:
            continue
        chances = {}
        if k == week and k in data["weeks"]:
            for row in data["weeks"][k].itertuples():
                chances[row.home] = row.p_home
                chances[row.away] = 1 - row.p_home
        else:
            for home, away in games:
                p = float(spread_chance(r.get(home, 0) - r.get(away, 0) + hfa))
                chances[home], chances[away] = p, 1 - p
        table[k] = chances
    return table
