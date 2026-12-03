"""Extra pre-kickoff features for the anytime-TD model (research).

add_features(df, data_dir, extra_dir) takes the build_dataset.py output (all
rows, upcoming included) and returns it with extra columns. Every rolling
feature uses games strictly before the row's game.

Groups
- xtd:     expected TDs from each carry/target, by yard line (and end-zone
           target flag), fitted on 2019-2020 plays only; end-zone targets;
           designed QB runs inside the 10.
- snaps:   offensive snap share (pfr snap counts) last 1/3/8 games.
- vac_*:   teammates' recent volume that is missing this game. Two versions:
           "orc" = teammate did not record a stat line (who actually played;
           known at inactives, 90 min before kickoff, but slightly leaky), and
           "rep" = teammate listed Out/Doubtful on that week's injury report or
           not on the active/inactive roster that week (known days before).
- ret_*:   (oracle) teammates back this game after missing the team's last game.
- prior:   previous-season TD rate and xTD per game, years in league.
- ctx:     dome, wind, total and spread.
"""
import numpy as np
import pandas as pd

PBP_COLS = ["game_id", "season", "week", "season_type", "posteam", "defteam", "yardline_100", "pass_attempt", "rush_attempt",
            "receiver_player_id", "rusher_player_id", "two_point_attempt", "qb_kneel", "qb_spike", "play_type",
            "air_yards", "qb_scramble", "rush_touchdown", "pass_touchdown", "td_player_id"]


def _rolling(df, cols, window, prefix, keys=("player_id",)):
    g = df.groupby(list(keys), sort=False)[cols]
    out = g.transform(lambda x: x.shift(1).rolling(window, min_periods=1).mean())
    out.columns = [f"{prefix}{c}" for c in cols]
    return out


def load_plays(data, seasons):
    frames = []
    for s in seasons:
        try:
            p = pd.read_parquet(f"{data}/pbp_{s}.parquet", columns=PBP_COLS)
        except FileNotFoundError:
            continue
        p = p[(p.season_type == "REG") & p.yardline_100.notna() & (p.two_point_attempt != 1) & (p.qb_kneel != 1)
              & (p.qb_spike != 1) & p.play_type.isin(["pass", "run"])]
        frames.append(p)
    p = pd.concat(frames, ignore_index=True)
    rush = p[(p.rush_attempt == 1) & p.rusher_player_id.notna()].copy()
    rush["player_id"] = rush.rusher_player_id
    rush["kind"] = "rush"
    rush["td"] = ((rush.rush_touchdown == 1) & (rush.td_player_id == rush.rusher_player_id)).astype(int)
    rush["ez"] = 0
    tgt = p[(p.pass_attempt == 1) & p.receiver_player_id.notna()].copy()
    tgt["player_id"] = tgt.receiver_player_id
    tgt["kind"] = "tgt"
    tgt["td"] = ((tgt.pass_touchdown == 1) & (tgt.td_player_id == tgt.receiver_player_id)).astype(int)
    tgt["ez"] = (tgt.air_yards.notna() & (tgt.air_yards >= tgt.yardline_100)).astype(int)
    return pd.concat([rush, tgt], ignore_index=True)


def xtd_table(plays, fit_seasons=(2019, 2020)):
    """TD rate per opportunity by kind, yard line and (targets) end-zone flag. Fit on early seasons only."""
    f = plays[plays.season.isin(fit_seasons)].copy()
    f["yl"] = f.yardline_100.clip(1, 99).astype(int)
    # Coarser bins beyond the 20 (few TDs there; the rate is small and smooth).
    f["ylb"] = np.where(f.yl <= 20, f.yl, np.where(f.yl <= 40, 20 + (f.yl - 20) // 5 * 5, 99))
    tab = f.groupby(["kind", "ez", "ylb"]).td.agg(["sum", "count"]).reset_index()
    prior = f.groupby(["kind", "ez"]).td.mean().rename("prior").reset_index()
    tab = tab.merge(prior, on=["kind", "ez"])
    tab["rate"] = (tab["sum"] + 5 * tab.prior) / (tab["count"] + 5)
    return tab[["kind", "ez", "ylb", "rate"]]


def per_game_opportunity(plays, tab):
    p = plays.copy()
    p["yl"] = p.yardline_100.clip(1, 99).astype(int)
    p["ylb"] = np.where(p.yl <= 20, p.yl, np.where(p.yl <= 40, 20 + (p.yl - 20) // 5 * 5, 99))
    p = p.merge(tab, on=["kind", "ez", "ylb"], how="left")
    p["rate"] = p.rate.fillna(0.0)
    p["xtd_rush"] = np.where(p.kind == "rush", p.rate, 0.0)
    p["xtd_rec"] = np.where(p.kind == "tgt", p.rate, 0.0)
    p["ez_tgt"] = np.where(p.kind == "tgt", p.ez, 0)
    p["designed_rz10"] = ((p.kind == "rush") & (p.qb_scramble != 1) & (p.yardline_100 <= 10)).astype(int)
    p["scramble"] = ((p.kind == "rush") & (p.qb_scramble == 1)).astype(int)
    p["deep_rz_tgt"] = ((p.kind == "tgt") & (p.yardline_100 <= 20) & (p.ez == 1)).astype(int)
    g = p.groupby(["game_id", "posteam", "player_id"])[["xtd_rush", "xtd_rec", "ez_tgt", "designed_rz10", "scramble"]].sum()
    g.index.names = ["game_id", "team", "player_id"]
    g = g.reset_index()
    g["xtd"] = g.xtd_rush + g.xtd_rec
    team = g.groupby(["game_id", "team"])[["xtd", "xtd_rush", "xtd_rec", "ez_tgt"]].sum().reset_index()
    team.columns = ["game_id", "team", "team_xtd", "team_xtd_rush", "team_xtd_rec", "team_ez_tgt"]
    return g, team


def load_snaps(extra, seasons, players_path):
    frames = []
    for s in seasons:
        try:
            frames.append(pd.read_parquet(f"{extra}/snap_counts_{s}.parquet"))
        except FileNotFoundError:
            pass
    s = pd.concat(frames, ignore_index=True)
    s = s[s.game_type == "REG"]
    pl = pd.read_parquet(players_path, columns=["gsis_id", "pfr_id"]).dropna()
    s = s.merge(pl.rename(columns={"pfr_id": "pfr_player_id", "gsis_id": "player_id"}), on="pfr_player_id", how="left")
    return s[["game_id", "team", "player_id", "player", "offense_pct", "offense_snaps", "st_snaps"]]


def add_features(df, data, extra, players_path=None, fit_seasons=(2019, 2020)):
    players_path = players_path or f"{extra}/players.parquet"
    df = df.copy()
    seasons = sorted(df.season.unique())
    plays = load_plays(data, seasons)
    tab = xtd_table(plays, fit_seasons)
    opp, team_opp = per_game_opportunity(plays, tab)
    df = df.merge(opp, on=["game_id", "team", "player_id"], how="left")
    new = ["xtd_rush", "xtd_rec", "xtd", "ez_tgt", "designed_rz10", "scramble"]
    df[new] = df[new].fillna(0)
    df = df.merge(team_opp, on=["game_id", "team"], how="left")

    # Snaps: match by gsis id via pfr id; fall back to name within the team-game.
    sn = None
    try:
        sn = load_snaps(extra, seasons, players_path)
        by_id = sn.dropna(subset=["player_id"]).drop_duplicates(["game_id", "player_id"])
        df = df.merge(by_id[["game_id", "player_id", "offense_pct"]], on=["game_id", "player_id"], how="left")
        miss = df.offense_pct.isna() & (df.upcoming == 0)
        by_name = sn.drop_duplicates(["game_id", "team", "player"]).rename(columns={"player": "name", "offense_pct": "_pct"})
        fill = df.loc[miss, ["game_id", "team", "name"]].merge(by_name[["game_id", "team", "name", "_pct"]],
                                                               on=["game_id", "team", "name"], how="left")
        df.loc[miss, "offense_pct"] = fill._pct.values
        df["snap_known"] = df.offense_pct.notna().astype(float)
        print("snap match rate (played rows):", round(df.loc[df.upcoming == 0, "offense_pct"].notna().mean(), 4))
    except ValueError:
        df["offense_pct"] = np.nan
        df["snap_known"] = 0.0

    df = df.sort_values(["player_id", "kickoff_order"]).reset_index(drop=True)
    roll_cols = ["xtd", "xtd_rush", "xtd_rec", "ez_tgt", "designed_rz10", "scramble", "team_xtd", "offense_pct"]
    # Rolling windows skip NaN (no snap row) naturally.
    for w, pre in [(1, "l1_"), (3, "l3_"), (8, "l8_"), (17, "l17_")]:
        df = pd.concat([df, _rolling(df, roll_cols, w, pre)], axis=1)
    df["xtd_share8"] = np.where(df.l8_team_xtd > 0, df.l8_xtd / df.l8_team_xtd.replace(0, np.nan), np.nan)
    df["xtd_share17"] = np.where(df.l17_team_xtd > 0, df.l17_xtd / df.l17_team_xtd.replace(0, np.nan), np.nan)
    df["implied_xtd_share"] = df.implied * df.xtd_share8.fillna(0)
    # TD finishing over/under expectation, shrunk (17 games).
    df["l17_td_minus_xtd"] = df.l17_tds - df.l17_xtd
    # Exponentially weighted usage (half-life 4 games), carries across seasons.
    for c in ["xtd", "targets", "carries", "offense_pct"]:
        df[f"ew_{c}"] = df.groupby("player_id", sort=False)[c].transform(
            lambda x: x.shift(1).ewm(halflife=4, min_periods=1, ignore_na=True).mean())

    # Previous-season priors.
    season_tot = df[df.upcoming == 0].groupby(["player_id", "season"]).agg(
        ps_games=("label", "size"), ps_td_rate=("label", "mean"), ps_xtd_pg=("xtd", "mean")).reset_index()
    season_tot["season"] += 1
    df = df.merge(season_tot, on=["player_id", "season"], how="left")
    df["ps_games"] = df.ps_games.fillna(0)

    # Opponent defense: xTD allowed per game (last 8), from the full schedule.
    t = team_opp.copy()
    games = df[["game_id", "team", "opponent", "kickoff_order"]].drop_duplicates(["game_id", "team"])
    t = games.merge(t, on=["game_id", "team"], how="left").sort_values(["opponent", "kickoff_order"])
    t["opp_xtd_allowed8"] = t.groupby("opponent").team_xtd.transform(lambda x: x.shift(1).rolling(8, min_periods=1).mean())
    t["opp_ez_allowed8"] = t.groupby("opponent").team_ez_tgt.transform(lambda x: x.shift(1).rolling(8, min_periods=1).mean())
    df = df.merge(t[["game_id", "opponent", "opp_xtd_allowed8", "opp_ez_allowed8"]], on=["game_id", "opponent"], how="left")
    t2 = t.sort_values(["team", "kickoff_order"])
    t2["team_xtd_pg8"] = t2.groupby("team").team_xtd.transform(lambda x: x.shift(1).rolling(8, min_periods=1).mean())
    df = df.merge(t2[["game_id", "team", "team_xtd_pg8"]], on=["game_id", "team"], how="left")

    # Context.
    df["dome"] = df.roof.isin(["dome", "closed"]).astype(int)
    df["wind_f"] = np.where(df.dome == 1, 0, df.wind.fillna(df.wind.median()))
    df["spread_team"] = np.where(df.is_home == 1, df.spread_line, -df.spread_line)

    df = add_vacated(df, data, extra, sn)
    return df


def add_vacated(df, data, extra, sn=None):
    """Teammates' recent volume missing from this game (oracle and report versions)."""
    df = df.sort_values(["player_id", "kickoff_order"]).reset_index(drop=True)
    # Each player's usage including the game just played ("post" values), to describe him when he is absent next.
    for c, w in [("targets", 3), ("carries", 3), ("xtd", 8)]:
        df[f"post_{c}"] = df.groupby("player_id", sort=False)[c].transform(lambda x: x.rolling(w, min_periods=1).mean())
    df["post_rz"] = df.groupby("player_id", sort=False).apply(
        lambda g: (g.rz20_tgt + g.rz20_car).rolling(8, min_periods=1).mean(), include_groups=False).reset_index(level=0, drop=True)

    tg = df[["game_id", "team", "season", "week", "kickoff_order"]].drop_duplicates(["game_id", "team"]).sort_values(["team", "kickoff_order"])
    tg["prev1"] = tg.groupby("team").game_id.shift(1)
    tg["prev2"] = tg.groupby("team").game_id.shift(2)
    rows = df[["game_id", "team", "player_id", "position", "post_targets", "post_carries", "post_xtd", "post_rz", "targets", "carries"]]
    # Candidates: had a target or carry for the team in one of its two previous games (same rule as upcoming_rows).
    cand = []
    for k in ("prev1", "prev2"):
        c = tg[["game_id", "team", "season", "week", k]].merge(rows.rename(columns={"game_id": k}), on=[k, "team"])
        c["lag"] = 1 if k == "prev1" else 2
        cand.append(c)
    cand = pd.concat(cand)
    cand = cand[(cand.targets + cand.carries) > 0].sort_values("lag").drop_duplicates(["game_id", "team", "player_id"])
    # Oracle: no snap at all this game (offense or special teams) = inactive / not with the team.
    if sn is not None:
        played = set(zip(sn.game_id, sn.player_id))
        snap_games = set(sn.game_id)
        name_of = df.drop_duplicates("player_id").set_index("player_id").name.to_dict()
        played_name = set(zip(sn.game_id, sn.team, sn.player))
        cand["absent_orc"] = [(g in snap_games) and ((g, p) not in played) and ((g, t, name_of.get(p)) not in played_name)
                              for g, t, p in zip(cand.game_id, cand.team, cand.player_id)]
    else:
        present = set(zip(df.game_id, df.team, df.player_id))
        cand["absent_orc"] = [(g, t, p) not in present for g, t, p in zip(cand.game_id, cand.team, cand.player_id)]

    # Report version: injury report Out/Doubtful, or not ACT/INA on that week's roster.
    inj, ros = [], []
    for s in sorted(df.season.unique()):
        for path, store in [(f"{extra}/injuries_{s}.parquet", inj), (f"{data}/injuries_{s}.parquet", inj),
                            (f"{extra}/roster_weekly_{s}.parquet", ros), (f"{data}/rosters_{s}.parquet", ros)]:
            try:
                store.append(pd.read_parquet(path).assign(season=s))
            except FileNotFoundError:
                pass
    inj = pd.concat(inj).drop_duplicates(["season", "week", "gsis_id"], keep="last")
    inj = inj[inj.report_status.isin(["Out", "Doubtful"])]
    out_rep = set(zip(inj.season, inj.week, inj.gsis_id))
    ros = pd.concat(ros).drop_duplicates(["season", "week", "gsis_id"], keep="last")
    ros_status = dict(zip(zip(ros.season, ros.week, ros.gsis_id), ros.status))
    ros_weeks = set(zip(ros.season, ros.week))
    rep = []
    for s, w, p in zip(cand.season, cand.week, cand.player_id):
        if (s, w, p) in out_rep:
            rep.append(True)
        elif (s, w) in ros_weeks:
            st = ros_status.get((s, w, p))
            rep.append(st not in ("ACT", "INA"))
        else:
            rep.append(False)
    cand["absent_rep"] = rep

    feats = {}
    for ver in ("orc", "rep"):
        a = cand[cand[f"absent_{ver}"]]
        team = a.groupby(["game_id", "team"]).agg(**{f"vac_{ver}_tgt": ("post_targets", "sum"), f"vac_{ver}_car": ("post_carries", "sum"),
                                                    f"vac_{ver}_xtd": ("post_xtd", "sum"), f"vac_{ver}_rz": ("post_rz", "sum")}).reset_index()
        pos = a.groupby(["game_id", "team", "position"]).agg(**{f"vacpos_{ver}_tgt": ("post_targets", "sum"),
                                                               f"vacpos_{ver}_car": ("post_carries", "sum"),
                                                               f"vacpos_{ver}_xtd": ("post_xtd", "sum")}).reset_index()
        feats[ver] = (team, pos)
    for ver, (team, pos) in feats.items():
        df = df.merge(team, on=["game_id", "team"], how="left").merge(pos, on=["game_id", "team", "position"], how="left")
    vcols = [c for c in df.columns if c.startswith("vac")]
    df[vcols] = df[vcols].fillna(0)

    # Returning teammates (oracle): played this game, did not play the team's previous game, has history.
    df = df.merge(tg[["game_id", "team", "prev1"]], on=["game_id", "team"], how="left")
    prev_present = set(zip(df.game_id, df.team, df.player_id))
    df["missed_last"] = [int(pd.notna(p1) and (p1, t, p) not in prev_present) for p1, t, p in zip(df.prev1, df.team, df.player_id)]
    df["missed_last"] = np.where(df.prior_games > 0, df.missed_last, 0)
    ret = df[df.missed_last == 1].groupby(["game_id", "team"]).agg(ret_orc_tgt=("l8_targets", "sum"), ret_orc_car=("l8_carries", "sum"),
                                                                   ret_orc_xtd=("l8_xtd", "sum")).reset_index()
    df = df.merge(ret, on=["game_id", "team"], how="left")
    rc = ["ret_orc_tgt", "ret_orc_car", "ret_orc_xtd"]
    df[rc] = df[rc].fillna(0)
    # Exclude the player's own contribution from the returning total.
    own = df.missed_last == 1
    df.loc[own, "ret_orc_tgt"] -= df.loc[own, "l8_targets"].fillna(0)
    df.loc[own, "ret_orc_car"] -= df.loc[own, "l8_carries"].fillna(0)
    df.loc[own, "ret_orc_xtd"] -= df.loc[own, "l8_xtd"].fillna(0)
    print("absent rates: orc", round(cand.absent_orc.mean(), 4), "rep", round(cand.absent_rep.mean(), 4),
          "rep&orc", round((cand.absent_rep & cand.absent_orc).mean(), 4), "rep&~orc", round((cand.absent_rep & ~cand.absent_orc).mean(), 4))
    return df.drop(columns=["post_targets", "post_carries", "post_xtd", "post_rz", "prev1"])


if __name__ == "__main__":
    import sys
    base = pd.read_parquet(sys.argv[1])
    out = add_features(base, sys.argv[2], sys.argv[3])
    out.to_parquet(sys.argv[4])
    print(out.shape)
