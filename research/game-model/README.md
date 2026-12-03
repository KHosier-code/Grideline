# Game model backtest (spread, winners, totals)

Walk-forward test of the production game model configuration (Phase 6.1:
ridge regression for margin, logistic regression for winners, gradient
boosting for totals, same features). For each test season the models are
trained only on 2021 through the prior season, then graded against the
closing lines in nflverse `games.csv`. Picks and grading use the same rules
as the site (`artifacts/api-server/src/lib/pick-grading.ts`).

The Phase 6.1 pipeline and the `local-pipeline-cli.ts` / `local-backtest-cli.ts`
commands that produced these numbers have been retired; check out a commit
before their removal to reproduce them.

## Results (September 30, 2026)

| Season | Games | ATS | Winners: model | Winners: Vegas favorite | Avg margin miss: model / line | O/U |
|---|---:|---:|---:|---:|---:|---:|
| 2023 | 285 | 137-136-12 (50.2%) | 64.7% | 69.9% | 10.49 / 9.93 | 49.8% |
| 2024 | 285 | 137-145-3 (48.6%) | 63.8% | 69.4% | 10.33 / 9.79 | 51.1% |
| 2025 | 285 | 145-139-1 (51.1%) | 61.8% | 68.5% | 10.20 / 9.60 | 47.0% |
| 2026 wk 1-3 | 48 | 24-22-2 (52.2%) | 51.1% | 64.4% | 11.03 / 10.59 | 39.6% |

ATS by size of disagreement with the line (points):

| Season | 0-1.5 | 1.5-3 | 3-5 | 5+ |
|---|---:|---:|---:|---:|
| 2023 | 53.9% | 51.4% | 51.7% | 40.7% |
| 2024 | 42.1% | 42.2% | 51.8% | 59.3% |
| 2025 | 50.0% | 53.5% | 43.9% | 56.9% |

## What this means

- Against the spread the model is a coin flip. Break-even at -110 is 52.4%.
  Bigger disagreements do not win more often in a consistent way.
- Picking the Vegas favorite wins 5-7 points more often than the model's
  winner picks, and the closing line misses the final margin by less.
- The totals model varies by under 1 point across games, so over/under
  "picks" only restate whether the line is above or below about 45. Over/under
  picks are turned off on the site (`TOTAL_PICKS_ENABLED` in `pick-sheet.ts`).
- 2025 winner accuracy (61.8%) matches the earlier audit in
  `reports/gridline-2025-oos-model-audit.md`, which confirms this replication.

# New model: QB-adjusted power rating (September 30, 2026)

`build_games.py` builds one row per game from nflverse play-by-play and the
schedule; `evaluate_games.py` runs the walk-forward test (fit on seasons before
each test season only, graded against closing lines).

Features, all from games before kickoff:
- Starting QB value: EPA per dropback, recency-weighted, shrunk toward backup
  level (-0.08) with a 150-dropback prior; completion over expected; whether
  the starter differs from the team's usual starter over its last 4 games.
- Team offense and defense: EPA/play, success rate, pass and rush EPA,
  half-life 6 games, last season's games count half.
- Situation: home field (0 at neutral sites), rest difference, division game.
- Totals also use dome, wind and temperature.

Two versions: a power rating that never sees the line, and a market-aware
version that starts from the closing line and moves off it only as far as
the rating, QB and rest signals justify.

| Season | Margin miss: rating / market-aware / line | Winners: rating / Vegas favorite | ATS: rating | ATS: market-aware |
|---|---|---|---|---|
| 2021 | 11.07 / 10.76 / 10.67 | 62.7% / 62.3% | 49.8% | 50.2% |
| 2022 | 9.13 / 8.80 / 8.78 | 65.6% / 66.3% | 52.2% | 51.5% |
| 2023 | 10.45 / 10.01 / 9.98 | 61.4% / 67.4% | 48.7% | 53.9% |
| 2024 | 9.95 / 9.70 / 9.70 | 69.1% / 70.5% | 52.0% | 50.9% |
| 2025 | 10.12 / 9.70 / 9.67 | 63.0% / 65.8% | 46.5% | 47.9% |
| 2026 wk 1-3 | 11.41 / 10.46 / 10.41 | 56.2% / 66.7% | 37.8% | 48.9% |

Pooled 2021-2026 against the spread: rating 49.4%, market-aware 50.8%
(50.6% / 49.9% / 50.8% when only betting disagreements over 0.25 / 0.5 / 0.75
points). Over/under 49.2-49.5%. Break-even at -110 is 52.4%.

Conclusion: the new model forecasts nearly as well as the closing line and is
clearly better than the old one, but it does not beat closing lines, so the
site shows it as a projection ("Gridline line") and makes no spread or total
picks. Beating the market would need information the closing line does not
already have, for example betting earlier in the week than the close. That
needs historical opening lines to test.

# Opening lines (September 30, 2026)

Test of the same walk-forward rating against **opening** lines, with a
market-aware layer fit on earlier seasons that predicts the cover margin
against the opener. Opening lines for this test came from the public output
of the nfelo project (github.com/greerreNFL/nfelo, `output_data/nfelo_games.csv`).
That repository has no license, so the data is not copied into this repo.

| Bet only when predicted edge vs open exceeds | 2021-2025 record | Win rate |
|---|---:|---:|
| 0 pts | 624-596 | 51.1% |
| 0.5 pts | 405-370 | 52.3% |
| 1.0 pts | 243-211 | 53.5% |
| 1.5 pts | 131-112 | 53.9% |
| 2.0 pts | 70-67 | 51.1% |
| raw rating 3+ pts off the open | 232-199 | 53.8% |

Against the close the same model was 49-51%. Selective bets against the
opener clear break-even (52.4%) but the samples are small (a 95% range of
about +/-4.6 points at n=454), so this is a lead, not proof. nfelo's own
published projections, tuned on the same seasons, went 55.2% at the open and
52.1% at the close over 2021-2025, which points the same way.

Next steps to make this real: capture opening lines ourselves each week (the
site's first-line odds capture already does this when ODDS_API_KEY is set),
grade every recommendation against both the open and the close, and track
closing line value.

# Follow-ups: line movement and windy totals (September 30, 2026)

`followups.py` re-runs the walk-forward rating (each season fit only on earlier
seasons; tested on 2021 through the 2026 games played so far) and asks two questions. Results are in
`followups.json`; opening lines again come from nfelo's public output, read
from disk and not committed.

**Does the line move toward Gridline after it opens?** Yes, consistently.
When the rating disagrees with the opener, the closing line ends up closer to
Gridline's number about two times out of three:

| Rating vs opener | Games | Moved toward Gridline | Moved away | Unchanged | Toward rate (95% CI) | Avg move toward |
|---|---:|---:|---:|---:|---:|---:|
| 0.5+ pts | 1,134 | 501 | 262 | 371 | 65.7% (62–69%) | +0.48 |
| 1+ pts | 985 | 434 | 227 | 324 | 65.7% (62–69%) | +0.52 |
| 2+ pts | 711 | 336 | 152 | 223 | 68.9% (65–73%) | +0.69 |
| 3+ pts | 477 | 240 | 91 | 146 | 72.5% (68–77%) | +0.87 |

The rating knows each game's starting quarterback, which the opener may not
have. Leaving out every game where either team had a new or ruled-out starter
(799 games) the pattern holds: 64% toward at 0.5+ points, 70% at 3+. So the
rating reads games the way the market eventually does, and the value is in
getting the number early. This is the same signal the site's closing line
value card now tracks on live games.

**Windy totals.** The totals model does not beat the closing total in wind
either: 46–47 in outdoor games with 15+ mph wind (all games: 49.0%). Taking
the under in those games went 57–36 (61.3%, 95 games), but the sample is too
small to separate from luck and the wind values are recorded at kickoff, not
forecast when you'd bet. Totals picks stay off.

What changes on the site: nothing is presented as a pick. Closing line value
on Model Performance and the "where we disagree with Vegas" list on the home
page are the live test of the first result.

## Kickoff forecasts in the totals model (October 2, 2026)

nflverse fills in wind and temperature only after a game is played, so before
kickoff every outdoor game used to be projected as calm and 65F.
`publish_games.py` now reads the site's National Weather Service kickoff
forecasts (`GET /api/weather/kickoff-forecasts`) and uses their wind and
temperature for outdoor games. Walk-forward test, 2021 through 2026 week 3,
using actual game-day conditions as a stand-in for the forecast:

| Weather input | Avg total miss (pts) | O/U vs closing total |
|---|---:|---:|
| Calm 65F for every outdoor game (before) | 11.00 | 47.2% |
| Game-day wind and temperature (after) | 10.77 | 49.0% |

The projection gets closer to the final score, but it still doesn't beat the
closing total, so over/under picks stay off.

# Second algorithm search (December 3, 2026)

Scripts are `research/algo-sweep/game2_*.py` and results `research/algo-sweep/out/game2_*.json`.
Each test season is predicted by a fit on 2020 through the season before. Everything
was chosen on 2021-2024; 2025 and 2026 (through week 12) were looked at only at the end.
Break-even at -110 is 52.4%. **Nothing beat the live model, so the pipeline and
`gridline-qb-rating-v1` are unchanged.**

Live model, reproduced (`build_games.py` + `evaluate_games.py`):

| | 2021-2024 | 2025-2026 |
|---|---:|---:|
| Margin miss: model / closing line / opening line | 10.10 / 9.79 / 9.90 | 9.84 / 9.53 / 9.63 |
| ATS at the close | 562-545 (50.8%) | 223-233 (48.9%) |
| ATS at the opener | 580-535 (52.0%) | 225-227 (49.8%) |
| Winners: model | 65.5% | 62.6% |
| Win chance log loss / Brier: model / normal(close, 12) | 0.634 / 0.221 vs 0.611 / 0.212 | 0.621 / 0.217 vs 0.608 / 0.211 |

## The opener-gap edge comes from knowing the starting QB

For a played game, `build_games.py` uses the QB who actually took the snaps. On
Monday, when an opening line is bet, that isn't known. Rebuilding the features with
the team's previous starter instead (`*_prev` columns in `game2_build_features.py`):

| Gap of 4+ vs the opener, live model | 2021-2024 | 2025-2026 |
|---|---:|---:|
| Actual starter (what earlier backtests used) | 133-110 (54.7%) | 49-39 (55.7%) |
| Usual starter known, surprise starters not | 127-120 (51.4%) | 41-44 (48.2%) |
| Previous week's starter (what Monday knows) | 120-115 (51.1%) | 37-42 (46.8%) |

With the actual starter, games where a team's starter changed went 67-41 and the
rest 115-108. With Monday's information the changed games go 47-55. The opening
line doesn't know about a QB injury later in the week; the backtest did. The same
look-ahead explains much of the "line moves toward Gridline" result above (the
correlation of our gap with the open-to-close move drops from 0.36 to 0.26 in
2021-2024 and from 0.30 to 0.15 in 2025-2026).

## What was tried (all with Monday information at the opener)

- Kalman-filter team ratings: offense and defense for every team, opponent
  adjusted, updated game by game, with weekly drift and a pull to the mean plus
  extra uncertainty each new season. Tuned on 2020-2024 filter error, not on margins.
  Same margin miss as the live features (paired difference +0.03, 95% range
  -0.06 to +0.12 in 2021-2024; 0.00 in 2025-2026).
- Garbage-time-filtered EPA, early-down EPA, decayed points, pass and rush terms,
  last game's QB dropback share (starter left early): none better.
- Blending the rating with the opener: the best weight on the rating is 0.04-0.16,
  and the blend misses by the same as the opener alone. With honest QB information
  the rating adds nothing the opening line doesn't have.
- A line-movement model (predict close minus open), a cover-vs-open model, a
  "market rating" filtered on past closing lines, fading or following last week's
  cover surprise, and key-number-aware cover probabilities.

271 betting rules in all. The best on 2021-2024 went 63-46 (57.8%); the best of
271 coin-flip rules typically reaches 56.5% and 5% of the time 62.1%. The ten best
on 2021-2024 went 270-290 (48.2%) on 2025-2026. At the close, the ten best went
281-280.

## Live 2026 record (receipts, weeks 4-13)

Graded with the nflverse consensus line in each payload (the site grades at
DraftKings/FanDuel quotes, which the receipts don't carry):

- Early-line picks (first run on or after Monday 12:00 UTC, 4+ points off): 10-9-1
  through week 12 at the posted line, 11-9 at the close; the line moved our way in
  8, away in 6, unchanged in 6 (average +0.7 points). Week 13 has 7 picks pending.
- Every-game leans (last run before kickoff): 63-62-4. Week 5 locks: 1-7.
- From week 10 on, no Monday-morning run reached the receipts; early picks were
  posted Monday evening Eastern instead.

## Margin distribution for win chances and "100 games" counts

`game2_margin_dist.py` fits how often each final margin happens around the closing
line (2010-2020), then scores 2021-2024 and 2025-2026. Normal with SD 12 (the site
today) vs the normal curve times a weight for each margin (3, 7, 10, 14 are common;
1, 2, 9 are rare):

| Log loss, lower is better | 2021-2024 | 2025-2026 |
|---|---:|---:|
| Win chance: normal 12 / key numbers | 0.6105 / 0.6102 | 0.6081 / 0.6075 |
| 100-game outcome split (6 groups): normal 12 / key numbers within each side | 1.640 / 1.621 | 1.620 / 1.595 |

The win-chance difference is noise (the best normal SD is 11.0-11.25, also within
noise). The outcome split is clearly better with key numbers (95% range of the
improvement 0.010-0.027 and 0.011-0.039). The proposed site change keeps win chances
from normal(line, 12) and uses the key-number weights only to split margins within
each side. Cover chances at the closing line don't improve in 2021-2024, so this is
not a betting edge.
