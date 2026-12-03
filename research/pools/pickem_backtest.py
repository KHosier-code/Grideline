"""NFL confidence pick'em back-test on real weeks (nflverse games.csv).

Each week you pick every game and rank them 1..n confidence points; the most
points wins the week's pool (ties split). Sheets compared:

- chalk:   every betting favorite, most points on the surest games (the
           site's sheet).
- flip-k:  chalk plus the site's first k "big pool" contrarian flips (close
           games under 65%, cheapest by points x (2p - 1) first).
- tuned:   start from chalk and keep any pick flip, point swap or flip-and-
           swap that raises the chance of finishing first against simulated
           rivals (bowl_engine.tune), judged on one set of simulations and
           scored on fresh ones.

There is no public NFL pick data in the repo, so rivals follow a model:
each picks team A with chance q = logistic(slope x logit(p) + game noise),
leaning toward favorites or upsets by style, and orders points by how sure
the crowd is, with noise (bowl_engine.opponents). The tuned sheet only sees
the model without the per-game noise (`--crowd-noise`), so it is judged
against a crowd it can't know exactly, as on the real site.

usage: python pickem_backtest.py games.csv [--pools 10,25,100] [--slope 1.6]
"""
from __future__ import annotations

import argparse
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import bowl_engine as engine  # noqa: E402
import nfl_pools as nfl  # noqa: E402


def logit(x):
    x = np.clip(x, 1e-4, 1 - 1e-4)
    return np.log(x / (1 - x))


def crowd(p, slope, noise=0.0, rng=None):
    """Share of rivals picking the home team."""
    z = slope * logit(p)
    if noise:
        z = z + rng.normal(0, noise, len(p))
    return np.clip(1 / (1 + np.exp(-z)), 0.01, 0.99)


def contrarian_flips(p, k, max_chance=0.65):
    """The site's contrarianOptions: chalk, then flip the k cheapest close games."""
    picks, points = engine.chalk(p, True)
    chance = np.maximum(p, 1 - p)
    cost = points * (2 * chance - 1)
    order = [i for i in np.argsort(cost, kind="stable") if chance[i] < max_chance][:k]
    picks = picks.copy()
    picks[order] = ~picks[order]
    return picks, points


MIX = (1.0, 1.6, 2.5)


def tune_sheet(p, pool, rng, args, settings):
    """bowl_engine.tune against the assumed crowd, or against equal parts of several crowds ('mix')."""
    if args.assume_slope != "mix":
        assumed = crowd(p, float(args.assume_slope or args.slope))
        return engine.tune(p, assumed, pool - 1, True, rng, sims=args.tune_sims, settings=settings, search=args.search)
    parts = [engine.simulate_rivals(p, crowd(p, slope), pool - 1, args.tune_sims // len(MIX), True, rng, **settings)
             for slope in MIX]
    outcomes = np.concatenate([o for o, _ in parts])
    rival = (np.concatenate([r[0] for _, r in parts]), np.concatenate([r[1] for _, r in parts]))
    return engine.tune(p, None, pool - 1, True, rng, settings=settings, search=args.search, simulated=(outcomes, rival))


def weeks_with_results(seasons, years):
    for year in years:
        for week, games in sorted(seasons[year]["weeks"].items()):
            games = games[~np.isnan(games.result.values)]
            if len(games) >= 8:
                yield year, week, games


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("games")
    parser.add_argument("--pools", default="10,25,100")
    parser.add_argument("--years", default="2019-2026")
    parser.add_argument("--tune-sims", type=int, default=2000)
    parser.add_argument("--eval", type=int, default=4000)
    parser.add_argument("--real", type=int, default=1000, help="rival draws per week on the real results")
    parser.add_argument("--slope", type=float, default=1.6, help="how much more the crowd backs favorites than the line")
    parser.add_argument("--crowd-noise", type=float, default=0.5, help="per-game crowd error the tuner can't see")
    parser.add_argument("--style", type=float, default=1.0)
    parser.add_argument("--noise", type=float, default=1.0)
    parser.add_argument("--sharp", type=float, default=0.0)
    parser.add_argument("--assume-slope", help="crowd slope the tuner assumes (default: --slope); 'mix' = 1.0, 1.6 "
                        "and 2.5 in equal parts")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--search", default="moves", choices=["moves", "classic"])
    args = parser.parse_args()
    a, b = (int(x) for x in args.years.split("-"))
    seasons = nfl.load_seasons(args.games, a, b)
    settings = {"style": args.style, "noise": args.noise, "sharp": args.sharp}
    weeks = list(weeks_with_results(seasons, range(a, b + 1)))
    names = ["chalk", "flip-1", "flip-2", "flip-3", "tuned"]
    print(f"{len(weeks)} weeks; crowd slope {args.slope} (+ per-game noise {args.crowd_noise}), "
          f"style {args.style}, point noise {args.noise}, sharp {args.sharp}")
    for pool in [int(x) for x in args.pools.split(",")]:
        rng = np.random.default_rng(args.seed + pool)
        lines = {n: [] for n in names}
        real = {n: [] for n in names}
        flips = []
        started = time.time()
        for year, week, games in weeks:
            p = games.p_home.values
            truth = crowd(p, args.slope, args.crowd_noise, rng)
            sheets = {"chalk": engine.chalk(p, True)}
            for k in (1, 2, 3):
                sheets[f"flip-{k}"] = contrarian_flips(p, k)
            sheets["tuned"] = tune_sheet(p, pool, rng, args, settings)
            flips.append(int((sheets["tuned"][0] != sheets["chalk"][0]).sum()))
            outcomes, rival = engine.simulate_rivals(p, truth, pool - 1, args.eval, True, rng, **settings)
            # A tied game scores for nobody, so it's left out of the real results.
            decided = games.result.values != 0.5
            actual = np.repeat((games.result.values[decided] == 1.0)[None, :], args.real, axis=0)
            _, real_rival = engine.simulate_rivals(p[decided], truth[decided], pool - 1, args.real, True, rng,
                                                   outcomes=actual, **settings)
            for n, (picks, points) in sheets.items():
                lines[n].append(engine.win_rate(picks, points, outcomes, rival, per_sim=True))
                real[n].append(engine.win_rate(picks[decided], points[decided], actual, real_rival, per_sim=True))
        print(f"\npool of {pool} (fair {1 / pool:.1%}), {time.time() - started:.0f}s; tuned sheet flips "
              f"{np.mean(flips):.1f} favorites a week on average")
        base_l = np.array([x.mean() for x in lines["chalk"]])
        base_r = np.array([x.mean() for x in real["chalk"]])
        for n in names:
            wl = np.array([x.mean() for x in lines[n]])
            wr = np.array([x.mean() for x in real[n]])
            gl, gr = wl - base_l, wr - base_r
            se_l = np.sqrt(sum((x - y).var() / len(x) for x, y in zip(lines[n], lines["chalk"]))) / len(wl)
            print(f"  {n:7} lines {wl.mean():6.2%} ({gl.mean():+.2%} +/- {2 * se_l:.2%}) | real {wr.mean():6.2%} "
                  f"({gr.mean():+.2%} +/- {2 * gr.std() / np.sqrt(len(gr)):.2%}; better/worse weeks "
                  f"{int((gr > 0.005).sum())}/{int((gr < -0.005).sum())})")


if __name__ == "__main__":
    main()
