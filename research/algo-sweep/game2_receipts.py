"""Grade the live 2026 game projections from the receipts branch payloads.

Mirrors artifacts/api-server/src/lib/game-projections.ts:
  - early-line picks: first run posted on/after 12:00 UTC Monday of the game's week
    (earlyWindowOpens) and before kickoff, games kicking off >= 2026-10-19T12:00Z,
    gap >= 4 vs the line at posting. The site grades at the DraftKings/FanDuel quote
    closest to the post; the receipts only carry nflverse's consensus line at run
    time (marketMargin), so that is the stand-in. Also graded at nfelo's opener.
  - spread locks (week 5 only, LOCKS_START..LOCKS_PAUSED_FROM): latest run before
    Saturday 16:00 UTC (Sun/Mon games) or kickoff-6h, gap >= 1.5 lean, >= 4 play.
  - leans: latest run before kickoff (projectionsBeforeKickoff) vs the line, every game.
CLV: line at posting vs nflverse closing spread_line (positive = moved our way).
Usage: grade_receipts.py <receipts dir> <games.csv> <nfelo_games.csv> <out.json>
"""
import glob
import json
import sys
from datetime import timedelta

import numpy as np
import pandas as pd

RECEIPTS, GAMES, NFELO, OUT = sys.argv[1:5]
EARLY_START = pd.Timestamp("2026-10-19T12:00:00Z")
LOCKS_START = pd.Timestamp("2026-10-10T00:00:00Z")
LOCKS_PAUSED = pd.Timestamp("2026-10-13T12:00:00Z")
DAYS_TO_MONDAY = {"Tue": 1, "Wed": 2, "Thu": 3, "Fri": 4, "Sat": 5, "Sun": 6, "Mon": 7}

rows = []
for path in sorted(glob.glob(f"{RECEIPTS}/*/week-*/*-games.json")):
    d = json.load(open(path))
    gen = pd.Timestamp(d["generatedAt"])
    stamp = pd.Timestamp(path.split("/")[-1][:20].replace("T", " ").replace("-", ":").replace(":", "-", 2).replace(" ", "T"))
    for g in d["games"]:
        rows.append({"run": gen, "saved": stamp, "model": d["modelVersion"], "week": d["week"], "gameId": g["gameId"],
                     "nfl_id": g.get("nflverseGameId"), "home": g["homeTeam"], "away": g["awayTeam"],
                     "kickoff": pd.Timestamp(g["kickoff"]), "pred": g["projectedMargin"], "mkt": g.get("marketMargin"),
                     "homeWin": g.get("homeWinProbability"), "total": g.get("projectedTotal"), "mktTotal": g.get("marketTotal")})
runs = pd.DataFrame(rows).drop_duplicates(["run", "gameId"]).sort_values(["run", "gameId"]).reset_index(drop=True)
print("runs", runs.run.nunique(), "rows", len(runs), "models", runs.model.unique())

games = pd.read_csv(GAMES)
games = games[games.season == 2026][["game_id", "week", "home_score", "away_score", "spread_line", "total_line"]]
nf = pd.read_csv(NFELO)[["game_id", "home_line_open", "home_line_close"]]
games = games.merge(nf, on="game_id", how="left")
games["open"] = -games.home_line_open
fin = games.set_index("game_id")


def week_monday(kick):
    et = kick.tz_convert("America/New_York")
    back = DAYS_TO_MONDAY[et.strftime("%a")]
    return pd.Timestamp(year=et.year, month=et.month, day=et.day, tz="UTC") - timedelta(days=back) + timedelta(hours=12)


def lock_time(kick):
    et = kick.tz_convert("America/New_York")
    early = kick - timedelta(hours=6)
    back = {"Sun": 1, "Mon": 2}.get(et.strftime("%a"))
    if back is None:
        return early
    sat = pd.Timestamp(year=et.year, month=et.month, day=et.day, tz="UTC") - timedelta(days=back) + timedelta(hours=16)
    return min(sat, early)


def cover(side, home_line_margin, g):
    """side +1 home/-1 away, home_line_margin = expected home margin of the line (nflverse sign)."""
    m = g.home_score - g.away_score
    c = m - home_line_margin
    if np.isnan(c):
        return None
    return "push" if c == 0 else ("win" if np.sign(c) == side else "loss")


def summarize(frame, col="result"):
    w = int((frame[col] == "win").sum()); l = int((frame[col] == "loss").sum()); p = int((frame[col] == "push").sum())
    return {"w": w, "l": l, "p": p, "pct": round(w / (w + l), 3) if w + l else None}


out = {}
# ---------------- early-line picks
early = []
for gid, grp in runs.groupby("gameId"):
    kick = grp.kickoff.iloc[0]
    if kick < EARLY_START:
        continue
    opens = week_monday(kick)
    cand = grp[(grp.run >= opens) & (grp.run < kick)].sort_values("run")
    if cand.empty:
        continue
    r = cand.iloc[0]
    g = fin.loc[r.nfl_id] if r.nfl_id in fin.index else None
    for basis, line in (("posted", r.mkt), ("open", g.open if g is not None else np.nan)):
        if line is None or np.isnan(line):
            continue
        gap = round(abs(r.pred - line), 1)
        side = 1 if r.pred > line else -1
        early.append({"basis": basis, "gameId": gid, "nfl_id": r.nfl_id, "week": int(r.week), "posted": str(r.run),
                      "matchup": f"{r.away}@{r.home}", "pred": r.pred, "line": line, "gap": gap, "side": "home" if side > 0 else "away",
                      "close": g.spread_line if g is not None else np.nan,
                      "clv": (g.spread_line - line) * side if g is not None else np.nan,
                      "result": cover(side, line, g) if g is not None else None,
                      "result_close": cover(side, g.spread_line, g) if g is not None else None, "pick": gap >= 4})
early = pd.DataFrame(early)
out["early"] = {}
for basis in ("posted", "open"):
    e = early[(early.basis == basis) & early.pick].sort_values(["week", "gameId"])
    graded = e[e.result.notna()]
    out["early"][basis] = {
        "total": summarize(graded), "atClose": summarize(graded, "result_close"),
        "clv": {"toward": int((graded.clv > 0).sum()), "away": int((graded.clv < 0).sum()), "same": int((graded.clv == 0).sum()),
                "avg": round(float(graded.clv.mean()), 2) if len(graded) else None},
        "byWeek": {int(w): summarize(x) | {"clvAvg": round(float(x.clv.mean()), 2)} for w, x in graded.groupby("week")},
        "games": e.drop(columns=["basis"]).to_dict("records"),
    }
    # every game posted Monday (all gaps): CLV vs gap
    allg = early[(early.basis == basis) & early.result.notna()]
    out["early"][basis]["allGames"] = {f"gap>={t}": summarize(allg[allg.gap >= t]) | {
        "clvToward": int((allg[allg.gap >= t].clv > 0).sum()), "clvAway": int((allg[allg.gap >= t].clv < 0).sum())}
        for t in (0, 1, 2, 3, 4, 5)}

# ---------------- leans: latest projection before kickoff vs line at that run and vs close
last = runs[runs.run < runs.kickoff].sort_values("run").groupby("gameId").tail(1)
leans = []
for r in last.itertuples():
    if r.nfl_id not in fin.index:
        continue
    g = fin.loc[r.nfl_id]
    if np.isnan(g.home_score):
        continue
    for basis, line in (("posted", r.mkt), ("close", g.spread_line)):
        if line is None or np.isnan(line) or abs(r.pred - line) < 0.05:
            continue
        side = 1 if r.pred > line else -1
        leans.append({"basis": basis, "week": int(r.week), "gap": abs(r.pred - line), "result": cover(side, line, g),
                      "clv": (g.spread_line - r.mkt) * side if r.mkt is not None else np.nan, "matchup": f"{r.away}@{r.home}"})
leans = pd.DataFrame(leans)
out["leans"] = {}
for basis in ("posted", "close"):
    L = leans[leans.basis == basis]
    out["leans"][basis] = {f"gap>={t}": summarize(L[L.gap >= t]) for t in (0, 1.5, 4)}
    out["leans"][basis]["byWeek"] = {int(w): summarize(x) for w, x in L.groupby("week")}
    out["leans"][basis]["byWeek1.5"] = {int(w): summarize(x[x.gap >= 1.5]) for w, x in L.groupby("week")}
    if basis == "posted":
        out["leans"][basis]["clv"] = {"toward": int((L.clv > 0).sum()), "away": int((L.clv < 0).sum()), "same": int((L.clv == 0).sum())}

# ---------------- week-5 locks
locks = []
for gid, grp in runs.groupby("gameId"):
    kick = grp.kickoff.iloc[0]
    if not (LOCKS_START <= kick < LOCKS_PAUSED):
        continue
    lt = lock_time(kick)
    cand = grp[(grp.run <= lt) & (grp.run < kick)].sort_values("run")
    if cand.empty:
        continue
    r = cand.iloc[-1]
    g = fin.loc[r.nfl_id]
    gap = round(abs(r.pred - r.mkt), 1)
    if gap < 1.5:
        continue
    side = 1 if r.pred > r.mkt else -1
    locks.append({"matchup": f"{r.away}@{r.home}", "tier": "play" if gap >= 4 else "lean", "gap": gap, "line": r.mkt,
                  "close": g.spread_line, "clv": (g.spread_line - r.mkt) * side, "result": cover(side, r.mkt, g)})
locks = pd.DataFrame(locks)
out["locksWeek5"] = {"all": summarize(locks), "plays": summarize(locks[locks.tier == "play"]),
                     "leans": summarize(locks[locks.tier == "lean"]), "games": locks.to_dict("records")}

# ---------------- forecast quality of the live projections (latest pre-kickoff run)
fq = []
for r in last.itertuples():
    if r.nfl_id in fin.index and not np.isnan(fin.loc[r.nfl_id].home_score):
        g = fin.loc[r.nfl_id]
        m = g.home_score - g.away_score
        fq.append({"week": int(r.week), "abs_model": abs(r.pred - m), "abs_close": abs(g.spread_line - m), "abs_posted": abs(r.mkt - m),
                   "su": (np.sign(r.pred) == np.sign(m)) if m != 0 else np.nan, "su_fav": (np.sign(g.spread_line) == np.sign(m)) if m != 0 and g.spread_line != 0 else np.nan,
                   "p": r.homeWin, "y": float(m > 0) if m != 0 else np.nan,
                   "tot_model": abs(r.total - (g.home_score + g.away_score)), "tot_close": abs(g.total_line - (g.home_score + g.away_score))})
fq = pd.DataFrame(fq)
y = fq.dropna(subset=["y"])
out["forecast"] = {"games": len(fq), "maeModel": round(fq.abs_model.mean(), 2), "maeClose": round(fq.abs_close.mean(), 2),
                   "winnersModel": round(fq.su.mean(), 3), "winnersFav": round(fq.su_fav.mean(), 3),
                   "logLossModel": round(float(-np.mean(y.y * np.log(y.p) + (1 - y.y) * np.log(1 - y.p))), 4),
                   "brierModel": round(float(np.mean((y.p - y.y) ** 2)), 4),
                   "totalMaeModel": round(fq.tot_model.mean(), 2), "totalMaeClose": round(fq.tot_close.mean(), 2)}
json.dump(out, open(OUT, "w"), indent=1, default=str)
for basis in ("posted", "open"):
    e = out["early"][basis]
    print(f"EARLY ({basis} line):", e["total"], "atClose", e["atClose"], "CLV", e["clv"])
    for w, v in e["byWeek"].items():
        print("   wk", w, v)
    print("   all Monday games by gap:", e["allGames"])
for basis in ("posted", "close"):
    print(f"LEANS ({basis}):", {k: v for k, v in out["leans"][basis].items() if k.startswith("gap")})
    print("   by week (1.5+):", out["leans"][basis]["byWeek1.5"])
print("LEANS CLV", out["leans"]["posted"].get("clv"))
print("LOCKS wk5", out["locksWeek5"]["all"], out["locksWeek5"]["plays"], out["locksWeek5"]["leans"])
print("FORECAST", out["forecast"])
