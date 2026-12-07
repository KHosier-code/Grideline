# College basketball model (men's D-I)

Power ratings and game lines for gridelineanalytics.com. `daily.py` is the live
job; everything else is research.

| file | what it does |
|---|---|
| `ratings.py` | opponent-adjusted offense, defense and tempo (weighted ridge: half-life 200 days, home-court term, pull toward a preseason prior) |
| `roster.py` | preseason prior from last season's ratings, returning production and transfers |
| `availability.py` | players who sat out their team's last game are assumed out; the margin moves about 0.6 points per 10% of a team's production missing |
| `factors.py` | Four Factors and shot profile for the team pages |
| `daily.py` | live run: ratings, today's and tomorrow's games, picks (2+ points off the line), recent finals |
| `backtest.py`, `backtest_roster.py`, `ats.py` | walk-forward tests (below) |
| `lines/` | ESPN lines for 2023-2026 (one number per game; 2026 also has DraftKings open and close) |

Seasons are named by the year they end (2026 = 2025-26).

## How it was tested

Every game is predicted only from games before it. Settings (half-life,
ridge, prior) were chosen on 2021-2023 (`backtest.py`, `backtest_roster.py`).
The December 2026 review used 2021-2024 to choose among new ideas and kept
**2025 and 2026 untouched** until the end.

```
python ats.py DATA_DIR lines                 # 2024-2026, predicted as daily.py predicts
python ats.py DATA_DIR lines 2025,2026       # holdout seasons only
python ats.py DATA_DIR lines --original      # the first backtest (UTC days, no availability)
```

`backtest_roster.run(..., live=True)` (the default) does what the live job
does: game days in Eastern time (a morning run has every earlier game, so the
backtest uses all of them), league averages anchored to last season's until
this season's games take over, and the availability adjustment. The original
backtest split days at midnight UTC (7 PM Eastern), so a game was predicted
without the previous evening's results. That made the model look slightly
worse than it is live (2024-26: 9.06 vs 8.98 average miss).

## Results

Average miss on the final margin (points), games with a line:

| | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|
| closing line | 8.91 | 8.85 | 8.79 | 8.86 |
| our line (as live, with availability) | 8.94 | 9.10 | 9.00 | 9.18 |

Our line is about 0.15-0.25 points less accurate than the closing line. That
is normal for a ratings-only model: the line also knows injuries, lineups and
everything bettors know.

### Against the spread: no edge

Every pick `daily.py` emits (2+ points off the line), against the line ESPN
stored (closing, or the only number for 2023-25). 95% intervals are bootstrap
by game day. Break-even at -110 is 52.4%.

| season | record | win % | 95% CI |
|---|---|---|---|
| 2023 | 908-880 | 50.8% | 48.4-53.2 |
| 2024 | 1053-990 | 51.5% | 49.7-53.6 |
| 2025 | 855-918 | 48.2% | 46.0-50.6 |
| 2026 | 752-697 | 51.9% | 49.5-54.5 |
| 2025-26 (holdout) | 1607-1615 | 49.9% | 48.3-51.5 |

The site's graded card (up to 5 picks a day, 2 to 6 points off the line):
2023 49.1%, 2024 52.7%, 2025 48.0%, 2026 51.4%; 2025-26 556-567 (49.5%,
CI 46.6-52.4).

Against 2025-26 **opening** lines (the only season with openers), 2-6 point
gaps went 666-614 (52.0%, CI 49.3-54.8; 2-4 points 51.7%, 4-6 points 54.7%).
The closing line moved toward our number in 51% of those games and away in
20%, so the model does carry some information sharp bettors also have. But
the win rate is not significantly above break-even, and the 2-6 point window
was chosen after looking at this same season. In the private 2026-27 card
(November 2026) the picks went 43-57.

**Big disagreements are mostly bad line data.** Where the stored spread
contradicts the same book's moneyline by more than 4 points, 6+ point
disagreements won 72.7%. Where the two agree, they won 53.0% (n=355,
2023-26). Against 2026 openers, 6+ point gaps won 74%, but the line then
moved 8.5 points our way on average: stale or mistaken openers that were
fixed within hours. Don't read any record built on them as skill.

### What was tried (December 2026)

Chosen on 2021-2024, before looking at 2025-26:

- **Rating settings**: half-life 30-400 days, ridge 3-12, separate ridge for
  tempo and for defense, stronger or weaker roster prior, extra early-season
  prior weight, league anchor, possession weighting. All within ±0.01 points
  of average miss, i.e. noise. The settings are near a flat optimum.
- **Blowout dampening** (cap the per-game efficiency margin, hard or soft),
  **Huber-robust fit**, **per-team home court**: no better, some worse.
- **Player availability** (`availability.py`): dev 9.088 → 9.075. On the
  holdout, with the coefficient fixed beforehand: 2025 9.010 → 8.996,
  2026 9.194 → 9.176, combined -0.016 points (95% CI -0.028 to -0.005). In
  games where the two teams' missing production differs by 20%+ (730
  holdout games): 9.31 → 9.11. **Adopted.** No change against the spread
  (2025 49.3% → 49.9%, 2026 50.6% → 50.8% at close).
- **Betting-rule search**: 590 combinations of model × disagreement window
  × conference tier (both / one / no power-conference team) × time of season
  × spread size, on 2023-24 closing lines. The best went 58.0% (n=188), but
  a no-skill simulation over the same 590 rules produced a best that good 40%
  of the time. The five rules that won in both dev seasons went 41-49% on the
  holdout at closing lines and 49-53% at 2026 openers.
- **Conference tier on the holdout** (2-6 points, closing lines): both
  power-conference teams 48.7%, one 49.6%, neither 50.0%. Small-conference
  lines were not softer for this model.
- **Win probability**: `MARGIN_SD = 11.5` is right. The best fit on dev is 12.0
  with identical log loss, and 11.5 is slightly better on the holdout
  (log loss 0.519 / 0.523). The spread is wider early in the season
  (about 12.75 before teams have played 8 games, 11.25 after 15), but this
  barely moves log loss.
- **Totals**: our total misses by about 0.2-0.4 more than the total line and
  runs 1-2 points above it, about 0.5-0.9 above the actual result
  (mostly November and March). Over/under picks won 49.4-51.2% by season (2023-26).
  No edge, so totals are shown, not picked.

### Known differences between backtest and live

- **Rosters**: the backtest's roster prior treats everyone who played that
  season as on the preseason roster. Live it comes from ESPN's roster pages,
  which include players who will redshirt or miss the season and miss
  late additions. So the backtest's early-season accuracy is a little
  optimistic.
- **D-I filter**: `ratings.load_games` counts any team with 8+ games in the
  file as Division I, which lets in a few non-D-I teams that play mostly D-I
  schedules (e.g. College of Biblical Studies in 2025-26). Live uses ESPN's
  D-I list. The effect on test numbers is tiny.
- **Line timing**: the site grades at the line shown at the first run after
  7 AM Eastern, which sits somewhere between the opener and the close. We have
  openers for 2026 only.

### Going back to the old behavior

- Availability off: `availability.POINTS_PER_SHARE = 0`.
- The original backtest: `ats.py ... --original` or `run(..., live=False)`.
- The box score cache moved from `boxes_v2_<season>.json` to
  `boxes_v3_<season>.json` (adds player minutes). The first run after the
  change re-reads every finished game's box score from ESPN once.
