"""Rank the next week's anytime-TD candidates and send them to the site.

Usage: publish.py <dataset.parquet> <data dir> <metrics.json>
Environment:
  GRIDLINE_INGEST_URL    site origin, e.g. https://probablesports.com
  GRIDLINE_INGEST_TOKEN  shared secret (same value as the site's secret)
Without both variables the payload is written to td_payload.json and not sent.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

DATASET, DATA, METRICS = sys.argv[1], sys.argv[2], sys.argv[3]
MODEL_VERSION = "gridline-td-gbm-v4-seed-avg"
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "features.py")).read())

df = pd.read_parquet(DATASET)
for p in ["QB", "RB", "WR", "TE"]:
    df[f"pos_{p}"] = (df.position == p).astype(int)
history = df[(df.upcoming == 0) & (df.prior_games >= 1) & df.implied.notna()]
model = SeedAveragedGBM().fit(history[ALL], history.label)

upcoming = df[(df.upcoming == 1) & (df.prior_games >= 1) & df.implied.notna()].copy()
if upcoming.empty:
    print("No upcoming week with lines; nothing to publish.")
    sys.exit(0)
season, week = int(upcoming.season.iloc[0]), int(upcoming.week.iloc[0])
# A feature that is blank for every upcoming player means the dataset build
# couldn't compute it for unplayed games. The model would quietly treat it as
# "no history" and skew every probability, so stop instead of publishing.
blank = [c for c in ALL if upcoming[c].isna().all()]
if blank:
    sys.exit(f"Refusing to publish: {', '.join(blank)} missing for every upcoming player.")

# Availability: active roster for this week, then this week's injury report if it exists.
rosters = pd.read_parquet(f"{DATA}/rosters_{season}.parquet")
active_rows = rosters[(rosters.week == week) & (rosters.status == "ACT")]
active = active_rows.gsis_id
if len(active):
    upcoming = upcoming[upcoming.player_id.isin(set(active))]
injuries = pd.read_parquet(f"{DATA}/injuries_{season}.parquet")
# Players back from two or more missed games (build_dataset.upcoming_rows) need
# this week's roster to list them active for the same team (without a roster for
# the week they're left off; they may still be hurt), and an Out or Doubtful
# listing after their last game, so the absence was an injury, not a benching:
# a benched regular would otherwise be ranked on usage he no longer gets.
if "returning" in upcoming.columns:
    on_team = set(zip(active_rows.gsis_id, active_rows.team))
    hurt = injuries[injuries.report_status.isin(["Out", "Doubtful"])].groupby("gsis_id").week.max()
    back = (upcoming.returning.fillna(0) == 1).to_numpy()
    ok = np.array([(p, t) in on_team and hurt.get(p, -1) > last
                   for p, t, last in zip(upcoming.player_id, upcoming.team, upcoming.last_week.fillna(99))], dtype=bool)
    upcoming = upcoming[~back | ok]
this_week = injuries[injuries.week == week][["gsis_id", "report_status"]]
if len(this_week):
    status = dict(zip(this_week.gsis_id, this_week.report_status))
    upcoming["injury"] = upcoming.player_id.map(status)
    upcoming = upcoming[upcoming.injury != "Out"]
else:
    last = injuries[injuries.week == week - 1]
    out_last_week = set(last[last.report_status.isin(["Out", "Doubtful"])].gsis_id)
    upcoming["injury"] = np.where(upcoming.player_id.isin(out_last_week), "Out last week", None)

# nflverse posts the injury report days late (or not before the games), so
# also read ESPN's live report and match players through nflverse's ESPN ids.
# Entries older than 6 days are stale (ESPN never marks a player cleared).
# Any failure keeps the picks publishing with what we have.
RULED_OUT = {"out", "injured reserve", "suspension", "physically unable to perform", "pup", "non-football injury"}
try:
    request = urllib.request.Request("https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries",
                                     headers={"User-Agent": "gridline-weekly-picks"})
    with urllib.request.urlopen(request, timeout=30) as response:
        feed = json.loads(response.read())
    cutoff = datetime.now(timezone.utc) - pd.Timedelta(days=6)
    espn_status = {}
    for group in feed.get("injuries", []):
        for entry in group.get("injuries", []):
            athlete = entry.get("athlete") or {}
            athlete_id = str(athlete.get("id") or "")
            if not athlete_id:
                # ESPN usually carries the id only in the athlete's links (.../id/4870808/...).
                for link in athlete.get("links") or []:
                    found = re.search(r"/id/(\d+)", (link or {}).get("href") or "")
                    if found:
                        athlete_id = found.group(1)
                        break
            status = entry.get("status") or (entry.get("type") or {}).get("description")
            reported = pd.to_datetime(entry.get("date"), utc=True, errors="coerce")
            if athlete_id and status and (pd.isna(reported) or reported >= cutoff):
                espn_status[athlete_id] = status
    espn_ids = rosters.dropna(subset=["espn_id"]).sort_values("week").drop_duplicates("gsis_id", keep="last")
    espn_by_gsis = dict(zip(espn_ids.gsis_id, espn_ids.espn_id.astype(str).str.replace(r"\.0$", "", regex=True)))
    live = upcoming.player_id.map(lambda gsis: espn_status.get(espn_by_gsis.get(gsis, ""), None))
    ruled_out = live.fillna("").str.lower().isin(RULED_OUT)
    print(f"ESPN injury report: {len(espn_status)} listed, {int(live.notna().sum())} on the board, "
          f"{int(ruled_out.sum())} ruled out: {', '.join(upcoming.loc[ruled_out, 'name'].tolist()) or 'none'}")
    upcoming["injury"] = live.where(live.notna(), upcoming.injury)
    upcoming = upcoming[~ruled_out]
except Exception as error:  # noqa: BLE001 - never block the picks on this
    print(f"ESPN injury report unavailable ({error}); using nflverse only.")

upcoming["probability"] = model.predict_proba(upcoming[ALL])[:, 1]

games = pd.read_csv(f"{DATA}/games.csv")
games = games[(games.season == season) & (games.game_type == "REG")]
eastern = ZoneInfo("America/New_York")


def kickoff(row):
    try:
        local = datetime.strptime(f"{row.gameday} {row.gametime}", "%Y-%m-%d %H:%M").replace(tzinfo=eastern)
        return local.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError):
        return None


kickoffs = {row.game_id: kickoff(row) for row in games.itertuples()}


def num(value, digits=3):
    return None if value is None or pd.isna(value) else round(float(value), digits)


picks = []
for row in upcoming.sort_values("probability", ascending=False).itertuples():
    picks.append({
        "playerId": row.player_id,
        "name": row.name,
        "position": row.position,
        "team": row.team,
        "opponent": row.opponent,
        "isHome": bool(row.is_home),
        "kickoff": kickoffs.get(row.game_id),
        "probability": round(float(row.probability), 4),
        "injuryStatus": row.injury if isinstance(row.injury, str) else None,
        "factors": {
            "targetsPerGame": num(row.l8_targets, 2),
            "carriesPerGame": num(row.l8_carries, 2),
            "targetShare": num(row.tgt_share8),
            "carryShare": num(row.car_share8),
            "redZoneTouchesPerGame": num(row.rz_opps8, 2),
            "redZoneShare": num(max(row.rz20_tgt_share8 if pd.notna(row.rz20_tgt_share8) else 0,
                                    row.rz20_car_share8 if pd.notna(row.rz20_car_share8) else 0)),
            "goalLineShare": num(row.rz5_car_share8),
            "teamImpliedPoints": num(row.implied, 1),
            "opponentTdsAllowedRatio": num(row.opp_pos_tds_ratio, 2),
            "recentTdRate": num(row.td_rate_shrunk),
        },
    })

# Results for the two most recent completed weeks, so the site can grade picks.
played = df[(df.upcoming == 0) & (df.season == season)]
recent_weeks = sorted(played.week.unique())[-2:]
results = [{"season": season, "week": int(r.week), "playerId": r.player_id, "scored": bool(r.label)}
           for r in played[played.week.isin(recent_weeks)].itertuples()]

payload = {
    "season": season,
    "week": week,
    "generatedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    "modelVersion": MODEL_VERSION,
    "evaluation": json.load(open(METRICS)),
    "picks": picks,
    "results": results,
}
print(f"{season} week {week}: {len(picks)} players ranked, {len(results)} results for weeks {[int(w) for w in recent_weeks]}")
for pick in picks[:10]:
    print(f"  {pick['probability']:.1%}  {pick['name']} ({pick['position']}, {pick['team']} vs {pick['opponent']})")

# Kept for share_card.py and for inspecting a run.
json.dump(payload, open("td_payload.json", "w"), indent=1)
origin, token = os.environ.get("GRIDLINE_INGEST_URL"), os.environ.get("GRIDLINE_INGEST_TOKEN")
if not origin or not token:
    print("GRIDLINE_INGEST_URL/TOKEN not set: wrote td_payload.json instead of sending.")
    sys.exit(0)
url = f"{origin.rstrip('/')}/api/touchdowns/ingest"
request = urllib.request.Request(url, data=json.dumps(payload).encode(), method="POST", headers={
    "Content-Type": "application/json", "Authorization": f"Bearer {token}", "User-Agent": "gridline-td-model"})
try:
    with urllib.request.urlopen(request, timeout=60) as response:
        print("Sent:", response.status, response.read().decode()[:200])
except urllib.error.HTTPError as error:
    print(f"Upload failed: HTTP {error.code} {error.read().decode(errors='replace')[:500]}")
    sys.exit(1)
