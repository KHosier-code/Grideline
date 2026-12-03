# Usage: td2_live_record.py <receipts dir> <nflverse data dir> [out.parquet]
"""Grade the published 2026 TD boards (receipts) the way the site builds them.

Board per week (artifacts/api-server/src/lib/touchdown-board.ts boardForWeek):
each player's entry is from the latest run locked before his kickoff; players
dropped from the latest run before their game started are removed; sorted by
probability. We cannot replay the site's own ESPN injury capture, so a player
the site removed for injury after the last run could still appear here.
lockedAt: the site uses max(generatedAt, receivedAt); receivedAt is not in the
receipts, so we use the receipt file's stamp (saved right after the POST) as a
conservative upper bound.
"""
import glob
import json
import os
import sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd

R = sys.argv[1]
DATA = sys.argv[2]
OUT = sys.argv[3] if len(sys.argv) > 3 else None


def ts(s):
    return pd.Timestamp(s).tz_convert("UTC") if pd.Timestamp(s).tzinfo else pd.Timestamp(s, tz="UTC")


stats = pd.read_parquet(f"{DATA}/stats_2026.parquet")
stats = stats[stats.season_type == "REG"]
stats["tds"] = stats.rushing_tds.fillna(0) + stats.receiving_tds.fillna(0)
played = {(int(r.week), r.player_id): int(r.tds > 0) for r in stats.itertuples()}
# Any non-passing TD from play-by-play (returns and fumble recoveries count at books).
pbp = pd.read_parquet(f"{DATA}/pbp_2026.parquet", columns=["week", "season_type", "td_player_id", "touchdown", "pass_touchdown",
                                                           "passer_player_id"])
pbp = pbp[(pbp.season_type == "REG") & pbp.td_player_id.notna()]
pbp = pbp[pbp.td_player_id != pbp.passer_player_id.fillna("")]
any_td = set(zip(pbp.week.astype(int), pbp.td_player_id))
# Who was on the field at all: snap counts if available (pfr ids), else stats rows.
snaps_path = os.environ.get("SNAPS")

rows = []
for wdir in sorted(glob.glob(f"{R}/2026/week-*")):
    week = int(wdir[-2:])
    runs = []
    for f in sorted(glob.glob(f"{wdir}/*-touchdowns.json")):
        d = json.load(open(f))
        stamp = os.path.basename(f).split("-touchdowns")[0]
        stamp = pd.Timestamp(datetime.strptime(stamp, "%Y-%m-%dT%H-%M-%SZ").replace(tzinfo=timezone.utc))
        gen = ts(d["generatedAt"])
        runs.append({"locked": max(gen, stamp), "gen": gen, "picks": d["picks"], "file": os.path.basename(f)})
    runs.sort(key=lambda r: r["locked"])
    board = {}
    for run in runs:
        for p in run["picks"]:
            k = ts(p["kickoff"]) if p.get("kickoff") else None
            if k is None or run["locked"] < k:
                board[p["playerId"]] = dict(p, locked=run["locked"], file=run["file"])
    latest = runs[-1]
    latest_ids = {p["playerId"] for p in latest["picks"]}
    keep = []
    for pid, e in board.items():
        k = ts(e["kickoff"]) if e.get("kickoff") else None
        started = True  # every game in weeks 4-12 has been played
        covered = k is not None and latest["locked"] < k
        if started or not covered or pid in latest_ids:
            keep.append(e)
    b = pd.DataFrame(keep).sort_values(["probability", "name"], ascending=[False, True]).reset_index(drop=True)
    b["rank"] = np.arange(1, len(b) + 1)
    b["week"] = week
    b["result"] = [played.get((week, pid), np.nan) for pid in b.playerId]
    b["any_td"] = [int((week, pid) in any_td) for pid in b.playerId]
    rows.append(b)

allb = pd.concat(rows, ignore_index=True)
allb = allb[allb.week <= 12]
allb.drop(columns=["factors"]).to_parquet(OUT or "live_boards.parquet")

print("week  runs-used  top1 top3 top5 top10  (void = no stat line that week)  expected-top10")
tot = {n: [0, 0, 0] for n in (1, 3, 5, 10)}
lines = []
for week, b in allb.groupby("week"):
    cells = []
    for n in (1, 3, 5, 10):
        t = b.head(n)
        g = t.result.notna().sum()
        h = int(t.result.sum())
        v = n - g
        tot[n][0] += h; tot[n][1] += g; tot[n][2] += v
        cells.append(f"{h}/{g}" + (f"+{v}v" if v else ""))
    exp10 = b.head(10).probability.sum()
    runs_used = b.head(10).file.nunique()
    site_graded = b.head(10).result.notna().all()
    lines.append((week, cells, exp10, site_graded))
    print(f"{week:4d}  {runs_used:2d}  " + "  ".join(f"{c:>8s}" for c in cells) + f"   exp10 {exp10:.2f}  site-graded {site_graded}")
print("total", {n: f"{h}/{g} = {h/g:.3f} (void {v})" for n, (h, g, v) in tot.items()})
# Mean predicted vs actual on all graded board players
g = allb[allb.result.notna()]
print("all graded board rows:", len(g), "pred", g.probability.mean().round(4), "actual", g.result.mean().round(4))
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
print("Brier", round(brier_score_loss(g.result, g.probability), 5), "logloss", round(log_loss(g.result, g.probability), 5),
      "AUC", round(roc_auc_score(g.result, g.probability), 4))
for n in (5, 10):
    t = allb[allb["rank"] <= n]
    t = t[t.result.notna()]
    print(f"top{n} predicted {t.probability.mean():.3f} actual {t.result.mean():.3f}")
print("label vs any_td disagreements:", int(((g.result == 1) != (g.any_td == 1)).sum()))
print(allb[(allb["rank"] <= 10) & allb.result.isna()][["week", "rank", "name", "team", "probability", "injuryStatus", "file"]].to_string())
