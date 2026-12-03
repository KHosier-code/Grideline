"""Player availability: who sat out a team's most recent game.

A player who didn't play in his team's last game is assumed to still be out.
The team's "missing production" is the share of its season-to-date production
(game score, positive part) from those players. Our margin moves by
POINTS_PER_SHARE x (away missing - home missing); the total is unchanged.

Backtest (README.md): fit only on earlier seasons the coefficient is 5.9-6.7;
on the untouched 2025 and 2026 seasons it cut the average miss on the margin
by 0.016 points overall (95% CI 0.005-0.028) and by 0.20 in games where the
two teams' missing production differs by 20%+. It did not change the record
against the spread. Set POINTS_PER_SHARE = 0 to turn it off.
"""
import numpy as np
import pandas as pd

POINTS_PER_SHARE = 6.0


def game_score(s: dict) -> float:
    """Hollinger game score from a player's box line (keys as in STAT_KEYS)."""
    return (s["pts"] + 0.4 * s["fgm"] - 0.7 * s["fga"] - 0.4 * (s["fta"] - s["ftm"]) + 0.7 * s["oreb"]
            + 0.3 * s["dreb"] + s["stl"] + 0.7 * s["ast"] + 0.7 * s["blk"] - 0.4 * s["pf"] - s["tov"])


def missing_share(games: list[tuple]) -> dict[str, float]:
    """games: [(date, team, {athlete: (minutes, production)})] for finished games,
    any order. Returns {team: missing production share before its next game}."""
    by_team: dict[str, list] = {}
    for date, team, players in games:
        by_team.setdefault(team, []).append((date, players))
    out = {}
    for team, played in by_team.items():
        played.sort(key=lambda x: x[0])
        prod: dict[str, float] = {}
        for _, players in played:
            for ath, (minutes, p) in players.items():
                if minutes > 0:
                    prod[ath] = prod.get(ath, 0.0) + p
        pos = {a: max(v, 0.0) for a, v in prod.items()}
        total = sum(pos.values())
        last = played[-1][1]
        # No player minutes for the last game (missing box): assume nobody is out.
        if total <= 0 or not any(m > 0 for m, _ in last.values()):
            out[team] = 0.0
            continue
        out[team] = sum(v for a, v in pos.items() if last.get(a, (0, 0))[0] <= 0) / total
    return out


def backtest_features(player_box: pd.DataFrame, game_ids=None) -> pd.DataFrame:
    """Pre-game missing share for every (game_id, team) in a sportsdataverse
    player box season, using only that team's earlier games. Pass the D-I vs
    D-I game ids (ratings.load_games) to match the live job, which only reads
    box scores of those games."""
    p = player_box[player_box.athlete_id.notna()]
    if game_ids is not None:
        p = p[p.game_id.astype(str).isin({str(g) for g in game_ids})]
    num = lambda c: pd.to_numeric(p[c], errors="coerce").fillna(0)  # noqa: E731
    minutes = num("minutes").where(p.did_not_play != True, 0)  # noqa: E712
    gs = game_score({"pts": num("points"), "fgm": num("field_goals_made"), "fga": num("field_goals_attempted"),
                     "ftm": num("free_throws_made"), "fta": num("free_throws_attempted"), "oreb": num("offensive_rebounds"),
                     "dreb": num("defensive_rebounds"), "stl": num("steals"), "ast": num("assists"), "blk": num("blocks"),
                     "pf": num("fouls"), "tov": num("turnovers")})
    q = pd.DataFrame({"game_id": p.game_id.astype(str), "team": p.team_id.astype(str), "ath": p.athlete_id.astype("int64").astype(str),
                      "date": pd.to_datetime(p.game_date_time, utc=True), "min": minutes, "prod": gs.where(minutes > 0, 0)})
    q = q.groupby(["team", "game_id", "ath"], as_index=False).agg(date=("date", "first"), min=("min", "sum"), prod=("prod", "sum"))
    rows = []
    for team, t in q.groupby("team"):
        order = t.groupby("game_id").date.first().sort_values().index
        games = {g: dict(zip(x.ath, zip(x["min"], x["prod"]))) for g, x in t.groupby("game_id")}
        for i, g in enumerate(order):
            share = missing_share([(j, team, games[h]) for j, h in enumerate(order[:i])]).get(team, 0.0) if i else 0.0
            rows.append((g, team, share))
    return pd.DataFrame(rows, columns=["game_id", "team", "missing"])
