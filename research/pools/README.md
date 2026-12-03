# Pool tools research

Can a pick sheet built from betting odds, and from what other players
actually pick, win office pools more often than its fair share?

## Bowl pools

- `fetch_bowlmania.py`: downloads past ESPN Bowl Mania seasons (2022–2025).
  For each bowl it saves both teams' moneylines, the share of Bowl Mania
  players who picked each team, and the winner. ESPN's data is not committed;
  run the script to get it.
- `bowl_backtest.py`: simulates pools of 10 to 100 people who pick the way
  Bowl Mania players did. It then compares two sheets, in confidence-point and
  straight-pick pools:
  - the pick-every-favorite sheet ("chalk")
  - a sheet tuned to finish first

  Each sheet is scored twice: on outcomes drawn from the betting lines, and on
  the real results.
  `--sharp 0.2` makes a fifth of the opponents follow the betting favorites.

```
python fetch_bowlmania.py bowlmania.json
python bowl_backtest.py bowlmania.json --pools 10,25,100 --sharp 0.2
```

## Results (Nov 15, 2026, after review)

177 bowls, 2022–2025:
- confidence pools are played against Bowl Mania's confidence-format crowd
  (format 2)
- straight pools against its straight-up crowd (format 1)
- format 3 is against the spread and isn't used
- 1,500 simulations to tune each sheet and 4,000 fresh ones to score it

Each figure is the chance of finishing first:
- **Lines:** outcomes drawn from the betting lines, averaged over the four
  seasons.
- **Real:** the actual results, averaged over the four seasons, each with
  many draws of who else was in the pool.
- **Better/worse:** how many of the four real seasons the tuned sheet beat
  chalk, or lost to it, by more than 1 point.

The five opponent assumptions:
- **A, average.** Every opponent picks like the average Bowl Mania player
  and orders confidence points with moderate noise.
- **B, styles.** As A, but each opponent leans toward favorites or toward
  upsets (`--style 1`).
- **C, styles and sensible points.** As B, but opponents order their points
  more sensibly (`--noise 0.5`).
- **D, random points.** Opponents order their points very randomly
  (`--noise 2`).
- **E, tough.** As C, plus a fifth of opponents follow the betting favorites
  (`--sharp 0.2`).

**Confidence pools**

| Opponents | Pool | Fair | Chalk (lines) | Tuned (lines) | Chalk (real) | Tuned (real) | Better/worse |
|---|---|---|---|---|---|---|---|
| A, average | 25 | 3.8% | 31.8% | 32.0% | 41.7% | 41.2% | 2/1 |
| A, average | 100 | 1.0% | 16.2% | 17.1% | 16.1% | 28.0% | 2/1 |
| B, styles | 25 | 3.8% | 30.4% | 30.7% | 42.7% | 40.7% | 1/2 |
| B, styles | 100 | 1.0% | 14.2% | 16.0% | 17.9% | 44.3% | 2/0 |
| C, styles + sensible points | 25 | 3.8% | 33.6% | 33.6% | 45.4% | 46.9% | 2/1 |
| C, styles + sensible points | 100 | 1.0% | 18.2% | 19.9% | 26.4% | 26.8% | 1/1 |
| D, random points | 25 | 3.8% | 30.9% | 30.9% | 37.2% | 40.0% | 2/1 |
| D, random points | 100 | 1.0% | 13.7% | 14.6% | 8.0% | 24.6% | 2/1 |
| E, tough | 25 | 3.8% | 14.1% | 16.3% | 24.4% | 34.2% | 2/1 |
| E, tough | 100 | 1.0% | 1.7% | 5.2% | 3.2% | 25.5% | 2/0 |

**Straight-pick pools.** How opponents order points doesn't matter here, so
C matches B and D matches A.

| Opponents | Pool | Fair | Chalk (lines) | Tuned (lines) | Chalk (real) | Tuned (real) | Better/worse |
|---|---|---|---|---|---|---|---|
| A, average | 25 | 3.8% | 26.3% | 26.4% | 2.3% | 15.1% | 1/0 |
| A, average | 100 | 1.0% | 13.1% | 13.5% | 0.0% | 0.3% | 1/0 |
| B, styles | 25 | 3.8% | 17.9% | 19.9% | 2.2% | 47.3% | 3/0 |
| B, styles | 100 | 1.0% | 4.4% | 8.0% | 0.0% | 0.3% | 1/0 |
| E, tough | 25 | 3.8% | 8.5% | 14.6% | 0.8% | 21.0% | 3/0 |
| E, tough | 100 | 1.0% | 0.5% | 5.8% | 0.0% | 6.5% | 1/0 |

What this says:
- **Confidence pools: betting-favorite picks, ranked by win chance, are most
  of the edge.** That sheet won a 25-person pool 14–34% of the time in every
  scenario, against a fair 3.8%. The crowd backed the betting underdog in 44
  of 177 bowls and spread points poorly.
- **Tuning matters in big or sharp pools, and in straight pools.** In the
  tough 100-person confidence pool it roughly triples the chance, from 1.7%
  to 5.2%. In straight pools, chalk ties too many people.
- **The tuned sheet rarely loses to chalk in real seasons.** Over 64
  distinct season comparisons, it beat chalk by more than a point in 28,
  lost by more than a point in 9, and was within a point in 27.
- **The lines are trustworthy.** A calibration fit gives k = 0.94 ± 0.22,
  where 1.0 is perfect. Shrinking toward 50% made held-out seasons slightly
  worse, so the lines are used as they are. Bowl Mania's crowd adds nothing
  to the line: its coefficient is -0.16 ± 0.15 when added to the line.

- **A crowd estimated from the odds alone is worse than no estimate.**
  Fitting the public's pick share from the betting line misses by 15–17
  points on average (`crowd_model.py`). Sheets tuned to that estimate lost
  to plain chalk: 18–23% against 26–34% in 25-person mixed confidence
  pools, leaving each season out. Without ESPN's real pick data, the tool
  publishes the chalk sheet.

What it doesn't:
- **Opponents' confidence-point habits and styles are assumed.** That's why
  there are five scenarios.
- **The "real" columns rest on four seasons, so they swing hard.** For
  example, the tuned straight sheet's 47% average comes mostly from one
  season. Read them as direction, not size.
- **Lines are as ESPN attached them to each game, not closing lines.**

## NFL survivor pools (Dec 3, 2026)

- `nfl_pools.py`: loads nflverse `games.csv` (regular season). This week's
  win chance comes from the closing moneylines with the cut removed (the
  spread when a moneyline is missing). Later weeks come from team ratings
  fitted only to the spreads posted so far (plus last season's, regressed),
  so a plan never sees a line before it existed. Those ratings miss the
  eventual closing spread by 3.1 points a week ahead and 3.8 six weeks ahead.
- `survivor_backtest.py`: plays every 2019–2026 season week by week.

```
python survivor_backtest.py games.csv --sims 4000 --pools 10,25,100
```

Strategies:
- **Safest:** the unused team most likely to win this week (the old
  planner's top row).
- **Full-season plan:** the team that starts the best plan for every
  remaining week. This is an optimal assignment of unused teams to weeks
  (the Hungarian method on log win chances), solved again each week.
- **New (live on the site):** the same plan, but week k ahead counts
  0.7^k. Its top eight options are then re-scored by how much of the pool
  each pick leaves behind:
  `log chance + discounted plan + log E[1 / (1 + rivals left)]`.
  Rivals are assumed to pick team t with weight exp(15 × win chance) using
  only this week's lines, as the site does. The pool term never moves the
  pick to an underdog.

**Surviving.** These are the chance a path is still alive, if the closing
lines are right, averaged over 2019–2026. "Real" counts the seasons the path
actually survived.

| Strategy | Week 4 | Week 8 | Week 10 | Week 12 |
|---|---|---|---|---|
| Safest | 44.8% (6/8) | 21.1% (3/8) | 13.2% (1/8) | 8.4% (1/8) |
| Full-season plan | 41.8% (4/8) | 18.4% (2/8) | 11.2% (1/8) | 7.4% (0/8) |
| Plan, later weeks × 0.7 (the new tool with no pool size given) | 44.8% (6/8) | 21.1% (3/8) | 13.4% (1/8) | 8.6% (1/8) |
| New, for a 25-entry pool | 38.9% (4/8) | 15.9% (3/8) | 10.1% (1/8) | 6.1% (0/8) |

Planning ahead barely helps you survive. The textbook full-season plan
gives up early weeks for late ones and survives to week 10 less often
(11.2% against 13.2%). Even with perfect knowledge of every future closing
line, the best discounted plan reaches only 13.9% at week 10. The safest
team each week is close to the best possible for surviving.

**Winning the pool.** Simulated pools are 2019–2025 (2026 isn't finished),
3,000 runs a season, with the same rivals and outcomes for every strategy.
Each figure is your share of the pot, counting splits; ± is 2 standard
errors of the gap. "Seasons" counts the seasons (of 7) the new strategy beat
the safest team. If everyone left loses in the same week, they split the
pot.

| Rivals | Pool | Fair | Safest | Full-season plan | New | Gap, new − safest | Seasons |
|---|---|---|---|---|---|---|---|
| Lean on favorites (β 15) | 10 | 10% | 13.1% | 13.2% | **14.4%** | +1.3 ± 0.6 | 5/7 |
| | 25 | 4% | 4.5% | 5.6% | **6.3%** | +1.8 ± 0.4 | 5/7 |
| | 100 | 1% | 1.05% | 1.55% | **1.72%** | +0.67 ± 0.18 | 6/7 |
| Pile on the top favorite (β 25) | 10 | 10% | 8.4% | 11.1% | **13.1%** | +4.7 ± 0.5 | 6/7 |
| | 25 | 4% | 2.3% | 4.5% | **6.2%** | +3.9 ± 0.3 | 7/7 |
| | 100 | 1% | 0.37% | 1.27% | **1.93%** | +1.56 ± 0.17 | 7/7 |
| A fifth follow the full-season plan | 10 | 10% | 12.4% | 6.5% | **14.4%** | +2.0 ± 0.6 | 5/7 |
| | 25 | 4% | 4.7% | 1.6% | **6.9%** | +2.2 ± 0.4 | 7/7 |
| | 100 | 1% | 1.26% | 0.17% | **2.02%** | +0.76 ± 0.21 | 5/7 |
| Spread out (β 8) | 10 | 10% | **22.3%** | 20.0% | 20.7% | −1.6 ± 0.7 | 2/7 |
| | 25 | 4% | **10.9%** | 10.3% | 10.3% | −0.6 ± 0.5 | 2/7 |
| | 100 | 1% | **3.7%** | 3.7% | 3.5% | −0.15 ± 0.3 | 3/7 |

What this says:
- **In a typical pool, the new pick wins about 1.4× as often as taking the
  safest team.** That holds when rivals mostly take the week's biggest
  favorites: 6.3% against 4.5% in a 25-entry pool, and 1.7% against 1.05%
  in 100.
- **It does this by surviving less but outlasting more.** It survives to
  week 10 10% of the time, against 13%. But when the popular favorite
  loses, most of the pool goes out with it.
- **The full-season plan alone helps only in big pools, and only if no one
  else plays it.** When a fifth of the pool follows that plan, it falls far
  below chance, because everyone using it makes the same picks.
- **The one case it loses: a pool that spreads its picks around.** With
  rivals who often take 60% teams (β 8), the safest team wins more (22%
  against 21% in a pool of 10). The site says this next to the pick.
- **Real results are too few to judge.** There are seven seasons, one path
  each. Taking the safest team's picks and the new rule's picks on the real
  results, each with many draws of the rest of the pool:
  - 10-entry pool: 13.8% against 11.1%
  - 25-entry pool: 5.0% against 2.2%
  - 100-entry pool: 0.08% against 0.00%

  Each rule wins big in the one or two seasons its picks survived (the new
  rule in 2019 and 2023, the safest team in 2020). Read it as direction
  only. A separate run on a fresh seed gave the same picture on simulated
  outcomes: 14.2% against 12.8% (10 entries), 6.3% against 4.6% (25, better
  in 7 of 7 seasons) and 1.8% against 1.0% (100).

Not modeled:
- Real public pick shares; the site has none, so rivals follow the model
  above.
- Buybacks and double-pick weeks.
- Ties count as losses.

## NFL confidence pick'em (Dec 3, 2026)

`pickem_backtest.py` plays 136 real weeks, 2019–2026 (weeks with at least
8 finished games). Each week every game is picked and ranked 1..n; the most
points finishes first, and ties are split.

```
python pickem_backtest.py games.csv --pools 10,25,100 --tune-sims 3000 --eval 6000
```

The site has no NFL public pick data, so rivals follow a model, as in the
bowl back-test (`bowl_engine.opponents`):
- each rival picks the home team with chance logistic(slope × logit(p)),
  plus a per-game error (sd 0.5) the tuner can't see
- styles lean toward favorites or upsets (1.0)
- points are ordered by the crowd's confidence with noise (1.0)

Slope 1.6 is the main case, the fit for Bowl Mania's confidence crowd.

The sheets:
- **chalk:** the site's sheet.
- **flip-1/2/3:** chalk plus the first one, two or three of the site's
  big-pool flips.
- **tuned:** `bowl_engine.tune` aimed at finishing first.

Each figure is the chance of finishing first. "Lines" means outcomes drawn
from the closing lines, 6,000 pools a week; ± is 2 standard errors of the
gap to chalk. "Real" means the actual results, with 2,000 draws of the
rivals each week.

| Crowd (truth) | Tuner assumes | Pool | Fair | Chalk | Flip-3 | Tuned | Real: chalk / flip-3 / tuned |
|---|---|---|---|---|---|---|---|
| slope 1.6 | 1.6 | 10 | 10% | 16.0% | 15.7% (−0.3) | 16.3% (+0.3 ± 0.1) | 17.8 / 19.3 / 21.4% |
| slope 1.6 | 1.6 | 25 | 4% | 4.5% | 5.5% (+0.9) | 7.8% (+3.3 ± 0.1) | 5.7 / 7.8 / 7.4% |
| slope 1.6 | 1.6 | 100 | 1% | 0.38% | 0.93% (+0.55) | 2.83% (+2.46) | 1.1 / 2.0 / 2.1% |
| slope 1.0 (crowd = line) | 1.6 | 10 | 10% | 24.2% | 22.9% (−1.3) | 18.1% (−6.1) | 26.3 / 26.8 / 23.3% |
| slope 1.0 | 1.6 | 25 | 4% | 9.3% | 9.6% (+0.3) | 7.9% (−1.4) | 10.9 / 12.0 / 9.0% |
| slope 1.0 | 1.6 | 100 | 1% | 1.32% | 2.04% (+0.72) | 2.44% (+1.12) | 2.2 / 3.5 / 1.7% |
| slope 2.5 (heavy chalk) | 1.6 | 10 | 10% | 10.0% | 11.0% (+1.0) | 17.0% (+7.0) | 11.6 / 14.7 / 20.7% |
| slope 2.5 | 1.6 | 25 | 4% | 2.0% | 3.4% (+1.4) | 10.1% (+8.1) | 3.2 / 5.6 / 10.5% |
| slope 1.6 | mix of 1.0/1.6/2.5 | 10 | 10% | 16.4% | 16.3% (−0.1) | 16.1% (−0.3) | 17.5 / 17.7 / 14.3% |
| slope 1.6 | mix | 25 | 4% | 4.8% | 5.7% (+0.9) | 8.2% (+3.4) | 8.0 / 9.1 / 8.1% |
| slope 1.6 | mix | 100 | 1% | 0.45% | 1.01% (+0.56) | 3.02% (+2.57) | 1.5 / 2.2 / 2.5% |
| slope 1.0 | mix | 10 | 10% | 24.6% | 23.6% (−1.1) | 18.0% (−6.6) | 26.1 / 26.1 / 16.4% |
| slope 1.0 | mix | 25 | 4% | 9.7% | 9.9% (+0.2) | 8.0% (−1.7) | 13.7 / 13.8 / 8.2% |
| slope 1.0 | mix | 100 | 1% | 1.46% | 2.19% (+0.73) | 2.53% (+1.07) | 3.1 / 3.5 / 1.9% |
| slope 2.5 | mix | 10 | 10% | 10.3% | 11.5% (+1.3) | 16.9% (+6.7) | 11.0 / 12.6 / 14.5% |
| slope 2.5 | mix | 25 | 4% | 2.1% | 3.4% (+1.4) | 10.2% (+8.1) | 4.4 / 6.6 / 10.2% |
| slope 2.5 | mix | 100 | 1% | 0.12% | 0.52% (+0.41) | 4.52% (+4.40) | 0.9 / 1.6 / 4.1% |

What this says:
- **In a pool of 10, play chalk.** The site's sheet was best or within a
  point in every crowd. The flips cost 0.1–1.3 points unless the crowd is
  very chalky.
- **In pools of 25 or more, the site's three flips help in every crowd
  tried, a little.** That's +0.2 to +1.4 points in 25-person pools and +0.4
  to +0.7 in 100-person pools, about double the chalk rate in the biggest
  pools. On the real results, flip-3 matched or beat chalk at every size and
  in every crowd (−0.0 to +3.1 points), including pools of 10, though
  136 weeks are noisy. It stays on the site, now with these
  numbers next to it.
- **A tuned sheet wins big only if the crowd is what it assumes.** If the
  crowd is as chalky as the tuner assumes, or more, it roughly doubles
  flip-3's gain: 7.8% against 5.5% in 25-person pools, and 2.8% against
  0.9% in 100. If the crowd picks closer to the line, it loses to chalk in
  pools of 10 and 25 (−6.6 and −1.7 points). Tuning against a mix of crowds
  didn't fix that.
- On the real results it was no better than flip-3, and in 10- and
  25-person pools it lost more weeks than it won.
- This is the same lesson as the bowl crowd estimate. Without real NFL pick
  shares (ESPN or Yahoo pick'em percentages), the site doesn't publish a
  tuned sheet. With them, the tuner is ready (`bowl_engine.tune`).

## Bowl engine review (Dec 3, 2026)

**What was wrong.** The tuner accepted any flip or swap that looked better
on the same 1,500 simulations it was searching. With hundreds of candidate
moves a round, some looked better only by luck. On fresh simulations, the
published sheet lost to plain chalk in small pools:
- 10-person confidence pools: −0.79 (casual), −0.75 (mixed) and −1.01
  (sharp) points
- one-point pools: −0.3 (casual, 10 and 25 people)

The page would then have shown "this sheet 44%" next to "every favorite
45%".

**What changed (`bowl_engine.py`):**
- **Wider search.** Every pick flip, every point swap and every
  flip-plus-swap (an upset moved to a different point value in one step)
  is scored at once, vectorized, and the best is taken. Single flips and
  swaps can't reach a flip-plus-swap when each alone makes the sheet worse.
- **More simulations.** 4,000 to tune, up from 1,500.
- **Checked against chalk.** `build_sheet` checks the tuned sheet against
  chalk on 4,000 fresh simulations and publishes chalk if the tuned sheet
  isn't better. The published estimate comes from another fresh set.
- An optional `min_z` rule (keep a move only if it gains that many standard
  errors) was tested and left at 0. With the chalk check in place, a
  stricter rule stopped too early in big and one-point pools.

Results on 6 synthetic 40-bowl slates (4 for the new column), each scored
on 8,000–10,000 fresh simulated pools. Crowds are drawn to miss the line
like Bowl Mania's (about 23% of bowls with the crowd on the underdog). Each
cell is the gain over chalk, in points:

| Scoring | Pool type | Pool | Chalk | Old tuner | New |
|---|---|---|---|---|---|
| confidence | casual | 10 | 46.9% | −0.79 ± 0.18 | +0.00 |
| confidence | sharp | 10 | 31.0% | −1.01 ± 0.27 | +0.40 ± 0.21 |
| confidence | mixed | 100 | 11.9% | +1.73 ± 0.24 | +2.74 ± 0.30 |
| straight | mixed | 25 | 13.9% | +1.99 ± 0.36 | +2.53 ± 0.39 |
| straight | mixed | 100 | 2.1% | +3.80 ± 0.23 | +4.09 ± 0.27 |
| straight | casual | 250 | 4.7% | +0.44 ± 0.19 | +0.75 ± 0.24 |

In big pools, where tuning matters, the new search also finds more: in a
confidence casual 250-person pool, moves +1.64 against classic +1.46 at
the same 1,500 simulations, and +2.25 with 4,000.

**Daily job (`bowls_daily.py`), readiness for this season:**
- A fetch that fails (403, 5xx, timeout) is now logged and skipped.
  Before, one bad Bowl Mania response ended the run with nothing
  published.
- If Bowl Mania is missing, the bowls come from ESPN's scoreboard
  (`games_from_scoreboard`) with chalk sheets. Before, nothing was
  published.
- A bowl with no picks yet (0% and 0%) counts as missing pick data. Before,
  it was read as "1% pick team A", and the tuner faded that team.
- Offline tests: `test_bowls_daily.py`.
- Time: all 30 sheets for 41 bowls took 67 s (search with `min_z` 2), well
  inside the 30-minute job limit.
- Not checkable from here (ESPN is blocked): whether the 2026 Bowl Mania
  slug and the scoreboard's `dates=2026&seasontype=3` query return this
  season's bowls. Run the workflow by hand with upload off once matchups
  are set on Sunday, Dec 6.
