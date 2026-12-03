"""Survivor pool back-test on real NFL seasons (nflverse games.csv).

Each week you pick one team you haven't used; if it loses (or ties) you're
out. Strategies compared:

- greedy:   the safest unused team this week (the top row of the site's
            planner before this change).
- save:     greedy, but skip a team whose best later week is at least 5
            points safer when another pick is within 3 points this week
            (how the old planner's "better spot later" column reads).
- plan:     the team that starts the best full-season plan: an optimal
            assignment of unused teams to the remaining weeks (Hungarian
            method on log win chances), re-solved every week. This week uses
            the closing line; later weeks use ratings fitted to the spreads
            known at the time, never later lines.
- plan-0.7: plan with week k ahead weighted 0.7^k (log scale).
- pool:     plan-0.7, then the top 8 favorites re-scored by how many other
            entrants a pick leaves alive: log chance + discounted plan +
            log E[1 / (1 + rivals left)], with rivals assumed to pick team t
            with weight exp(15 x this week's chance). The site's planner
            (pool-strategy.ts survivorPlan). Aims at winning the pool.

Survival is scored two ways: the chance a path survives each week if the
closing lines are right (product of its win chances) and whether it actually
survived. Pools are simulated with rivals who favor the week's biggest
favorites, on outcomes drawn from the closing lines and on the real results.

usage: python survivor_backtest.py games.csv [--sims 4000] [--pools 10,25,100] [--beta 8] [--smart 0.2]
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from functools import lru_cache

import numpy as np
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, os.path.dirname(__file__))
import nfl_pools as nfl  # noqa: E402

BYE = 1e-6  # chance used for a team that doesn't play that week
PUBLIC_BETA = 15.0  # rivals pick team t with weight exp(beta * win chance)


# ---------- strategies: every one sees only what was known that week ----------

def future_values(table, week, used, horizon=None, discount=1.0):
    """For each team playable this week: log of its chance now plus the best
    plan for the later weeks without it (assignment over unused teams)."""
    weeks = [k for k in sorted(table) if k > week and (horizon is None or k < week + horizon)]
    teams = sorted({t for k in table for t in table[k]} - set(used))
    now = {t: p for t, p in table[week].items() if t not in used}
    out = {}
    if not weeks:
        return {t: np.log(max(p, BYE)) for t, p in now.items()}, {t: 0.0 for t in now}
    cost = np.array([[-np.log(max(table[k].get(t, BYE), BYE)) * discount ** (k - week) for k in weeks] for t in teams])
    later = {}
    for t in now:
        keep = [i for i, team in enumerate(teams) if team != t]
        sub = cost[keep]
        rows, cols = linear_sum_assignment(sub)
        later[t] = -float(sub[rows, cols].sum())
        out[t] = np.log(max(now[t], BYE)) + later[t]
    return out, later


def pick_greedy(table, week, used, **_):
    options = {t: p for t, p in table[week].items() if t not in used}
    return max(options, key=lambda t: (options[t], t))


def pick_save(table, week, used, gap=0.05, near=0.03, **_):
    options = sorted(((p, t) for t, p in table[week].items() if t not in used), reverse=True)
    top = options[0][0]
    for p, t in options:
        if top - p > near:
            break
        best_later = max((table[k].get(t, 0) for k in table if k > week), default=0)
        if best_later < p + gap:
            return t
    return options[0][1]


def pick_plan(table, week, used, horizon=None, discount=1.0, **_):
    values, _ = future_values(table, week, used, horizon, discount)
    return max(values, key=lambda t: (values[t], t))


def public_shares(chances, used_share=None, beta=PUBLIC_BETA):
    """Estimated share of rivals on each team: weight exp(beta x chance), less
    the share of rivals who already used it."""
    teams = list(chances)
    w = np.exp(beta * (np.array([chances[t] for t in teams]) - max(chances.values())))
    if used_share is not None:
        w = w * np.clip(1 - np.array([used_share.get(t, 0.0) for t in teams]), 0.02, 1)
    w = w / w.sum()
    return dict(zip(teams, w))


def share_left(chances, opponent_of, shares, rivals, pick, draws=400, rng=None):
    """E[1 / (1 + rivals still alive)] if `pick` wins this week, for `rivals`
    alive now picking by `shares`. Rivals alive after the week ~ Binomial(rivals,
    share of picks that won), averaged over draws of the other games."""
    if rivals == 0:
        return 1.0
    rng = rng or np.random.default_rng(0)
    homes = sorted({t if t < opponent_of[t] else opponent_of[t] for t in chances})
    p = np.array([chances[h] for h in homes])
    win_home = rng.random((draws, len(homes))) < p
    win = {}
    for i, h in enumerate(homes):
        win[h], win[opponent_of[h]] = win_home[:, i], ~win_home[:, i]
    win[pick] = np.ones(draws, bool)
    win[opponent_of[pick]] = np.zeros(draws, bool)
    pi = sum(shares.get(t, 0) * win[t] for t in win)
    pi = np.clip(pi, 1e-9, 1)
    k = rivals + 1
    return float(np.mean((1 - (1 - pi) ** k) / (k * pi)))


def pick_pool(table, week, used, rivals=0, shares=None, opponent_of=None, crowd=1.0, discount=0.7, horizon=None,
              candidates=8, values=None, left=None, **_):
    """The plan's score plus `crowd` x log E[1 / (1 + rivals left)]. `values`
    (future_values) and `left` (share_left by team) can be passed in when cached."""
    if values is None:
        values, _ = future_values(table, week, used, horizon, discount)
    best = sorted(values, key=lambda t: (-values[t], t))[:candidates]
    # Never move toward an underdog while a favorite is left (pool-strategy.ts does the same).
    favorites = [t for t in best if table[week][t] >= 0.5]
    best = favorites or best
    if rivals == 0 or shares is None or crowd == 0:
        return best[0]
    left = left or (lambda t: share_left(table[week], opponent_of, shares, rivals, t))
    score = {t: values[t] + crowd * np.log(left(t)) for t in best}
    return max(score, key=lambda t: (score[t], t))


STRATEGIES = {
    "greedy": pick_greedy,
    "save": pick_save,
    "plan": pick_plan,
    "plan-8wk": lambda *a, **k: pick_plan(*a, horizon=8, **k),
    "plan-0.7": lambda *a, **k: pick_plan(*a, discount=0.7, **k),
    "pool": pick_pool,
}


# ---------- the season, one week at a time ----------

class Season:
    """Cached per-week chance tables (this week from the closing line, later
    weeks from ratings known that week) and real results."""

    def __init__(self, seasons, season):
        self.season = season
        self.data = seasons[season]
        self.weeks = [k for k in sorted(self.data["weeks"]) if len(self.data["weeks"][k])]
        self.tables = {w: nfl.chance_table(seasons, season, w) for w in self.weeks}
        # Pools only run through weeks with lines; 2026 stops at its last week with lines.
        self.tables = {w: {k: v for k, v in t.items() if k in self.weeks} for w, t in self.tables.items()}
        self.closing = {w: self.tables[w][w] for w in self.weeks}
        self.opponent = {}
        self.real = {}
        for w in self.weeks:
            g = self.data["weeks"][w]
            self.opponent[w] = {**dict(zip(g.home, g.away)), **dict(zip(g.away, g.home))}
            r = {}
            for row in g.itertuples():
                if np.isnan(row.result):
                    continue
                r[row.home] = row.result == 1.0
                r[row.away] = row.result == 0.0  # a tie loses for both
            self.real[w] = r

    def path(self, strategy, **kwargs):
        """Picks assuming you survive each week."""
        used, picks = [], []
        for w in self.weeks:
            if not any(t not in used for t in self.closing[w]):
                break
            t = STRATEGIES[strategy](self.tables[w], w, frozenset(used), **kwargs)
            picks.append(t)
            used.append(t)
        return picks


def survival_table(seasons, years, strategies, checkpoints=(4, 8, 10, 12, 14, 18)):
    rows = []
    for year in years:
        s = Season(seasons, year)
        for name in strategies:
            picks = s.path(name)
            chance, alive = 1.0, True
            by_week = {}
            for w, t in zip(s.weeks, picks):
                chance *= s.closing[w][t]
                if t in s.real[w]:
                    alive = alive and s.real[w][t]
                    by_week[w] = (chance, alive)
                else:
                    by_week[w] = (chance, None)
            rows.append({"season": year, "strategy": name, "picks": picks, "by_week": by_week})
    return rows


# ---------- pools ----------

def simulate_pool(s: Season, pool, sims, rng, strategy, real=False, beta=PUBLIC_BETA, beta_spread=0.4,
                  smart_share=0.0, chunk=500, strategy_kwargs=None, per_sim=False, forecast_used=False,
                  forecast_beta=PUBLIC_BETA):
    """Your share of the pot (1 = sole winner, 1/k for a k-way split), averaged
    over simulated pools of `pool` entrants (you and pool-1 rivals).

    Rivals pick each week with weight exp(beta_i x win chance) over their
    unused teams (beta_i varies by rival); `smart_share` of them follow the
    full-season plan instead. If every entrant left loses in the same week,
    they split the pot; anyone alive after the last week splits it too.
    """
    strategy_kwargs = strategy_kwargs or {}
    teams = s.data["teams"]
    tix = {t: i for i, t in enumerate(teams)}
    T, R = len(teams), pool - 1
    adaptive = strategy.startswith("pool")
    fixed = None if adaptive else s.path(strategy, **strategy_kwargs)
    smart_path = s.path("plan") if smart_share > 0 else None
    shares = []
    decision_cache, fv_cache, left_cache = {}, {}, {}
    # The public's estimated share of rivals who've used each team, for the adaptive strategy's forecast.
    used_share, forecast = {}, {}
    for w in s.weeks:
        forecast[w] = public_shares(s.closing[w], used_share if forecast_used else None, forecast_beta)
        for t, x in forecast[w].items():
            used_share[t] = used_share.get(t, 0) + x * (1 - used_share.get(t, 0))
    for start in range(0, sims, chunk):
        n = min(chunk, sims - start)
        betas = (beta * np.exp(rng.normal(0, beta_spread, (n, R)))).astype(np.float32)
        smart = np.zeros(R, bool)
        smart[: int(round(smart_share * R))] = True
        r_used = np.zeros((n, R, T), bool)
        r_alive = np.ones((n, R), bool)
        u_used = [frozenset() for _ in range(n)] if adaptive else None
        u_alive = np.ones(n, bool)
        done = np.zeros(n, bool)
        share = np.zeros(n)
        for wi, w in enumerate(s.weeks):
            chances = s.closing[w]
            p = np.zeros(T, np.float32)
            playable = np.zeros(T, bool)
            for t, x in chances.items():
                p[tix[t]], playable[tix[t]] = x, True
            # outcomes
            if real:
                wins = np.zeros((n, T), bool)
                for t, won in s.real[w].items():
                    wins[:, tix[t]] = won
            else:
                wins = np.zeros((n, T), bool)
                for t, x in chances.items():
                    o = s.opponent[w][t]
                    if t < o:
                        h = rng.random(n) < x
                        wins[:, tix[t]], wins[:, tix[o]] = h, ~h
            # rivals pick
            ok = playable[None, None, :] & ~r_used
            logits = betas[:, :, None] * (p[None, None, :] - 1)
            weight = np.where(ok, np.exp(logits), 0)
            cum = weight.cumsum(axis=2)
            u = rng.random((n, R, 1)) * cum[:, :, -1:]
            pick = (cum < u).sum(axis=2).clip(0, T - 1)
            if smart_path is not None and wi < len(smart_path):
                pick[:, smart] = tix[smart_path[wi]]
            has = cum[:, :, -1] > 0
            r_used[np.arange(n)[:, None], np.arange(R)[None, :], pick] |= has & r_alive
            r_win = wins[np.arange(n)[:, None], pick] & has
            # you pick
            if adaptive:
                mine = np.zeros(n, int)
                rivals = r_alive.sum(axis=1)
                for i in np.flatnonzero(u_alive & ~done):
                    k = int(rivals[i])
                    key = (w, u_used[i], k)
                    if key not in decision_cache:
                        fv = (w, u_used[i])
                        if fv not in fv_cache:
                            fv_cache[fv] = future_values(s.tables[w], w, u_used[i], strategy_kwargs.get("horizon"),
                                                         strategy_kwargs.get("discount", 1.0))[0]

                        def left(t, k=k, w=w):
                            if (w, k, t) not in left_cache:
                                left_cache[(w, k, t)] = share_left(s.closing[w], s.opponent[w], forecast[w], k, t)
                            return left_cache[(w, k, t)]
                        decision_cache[key] = pick_pool(s.tables[w], w, u_used[i], rivals=k, shares=forecast[w],
                                                        opponent_of=s.opponent[w], values=fv_cache[fv], left=left,
                                                        **strategy_kwargs)
                    t = decision_cache[key]
                    mine[i] = tix[t]
                    u_used[i] = u_used[i] | {t}
            else:
                mine = np.full(n, tix[fixed[wi]] if wi < len(fixed) else 0)
            u_win = wins[np.arange(n), mine] & (adaptive or wi < len(fixed))
            live = ~done
            before = live & (u_alive | r_alive.any(axis=1))
            new_u = u_alive & u_win
            new_r = r_alive & r_win
            left = new_u.astype(int) + new_r.sum(axis=1)
            # everyone left lost: they split
            wipe = before & (left == 0)
            share[wipe & u_alive] += 1.0 / (u_alive[wipe & u_alive].astype(int) + r_alive[wipe & u_alive].sum(axis=1))
            done |= wipe
            u_alive = np.where(done, u_alive, new_u)
            r_alive = np.where(done[:, None], r_alive, new_r)
            # one left: the winner
            solo = ~done & (left == 1)
            share[solo & u_alive] += 1.0
            done |= solo
            # pool over for you if you're out
            done |= ~u_alive
        last = ~done & u_alive
        share[last] += 1.0 / (1 + r_alive[last].sum(axis=1))
        shares.append(share)
    shares = np.concatenate(shares)
    return shares if per_sim else float(shares.mean())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("games")
    parser.add_argument("--sims", type=int, default=4000)
    parser.add_argument("--pools", default="10,25,100")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--strategies", default="greedy,plan,plan-0.7,pool")
    parser.add_argument("--years", default="2019-2026")
    parser.add_argument("--skip-pools", action="store_true")
    parser.add_argument("--smart", type=float, default=0.0, help="share of rivals who use the full-season plan")
    parser.add_argument("--beta", type=float, default=PUBLIC_BETA)
    args = parser.parse_args()
    a, b = (int(x) for x in args.years.split("-"))
    seasons = nfl.load_seasons(args.games, a, b)
    strategies = args.strategies.split(",")
    rows = survival_table(seasons, range(a, b + 1), [x for x in strategies if x != "pool"])
    print("Survival by week: chance if the closing lines are right (and real survivors / seasons)")
    for checkpoint in (4, 8, 10, 12, 14, 18):
        line = [f"week {checkpoint:2d}:"]
        for name in [x for x in strategies if x != "pool"]:
            got = [r["by_week"].get(checkpoint) for r in rows if r["strategy"] == name]
            got = [g for g in got if g is not None]
            exp = np.mean([g[0] for g in got])
            real = [g[1] for g in got if g[1] is not None]
            line.append(f"{name} {exp:6.1%} ({sum(real)}/{len(real)})")
        print("  ".join(line))
    for r in rows:
        print(r["season"], f"{r['strategy']:9}", " ".join(r["picks"]))
    if args.skip_pools:
        return
    print("\nChance of winning the pool (share of the pot), outcomes from the closing lines | real results.")
    print("Same random rivals and outcomes for every strategy; +/- is 2 standard errors of the paired gap to greedy.")
    full = {year: Season(seasons, year) for year in range(a, b + 1) if year != 2026}  # 2026 isn't finished
    for pool in [int(x) for x in args.pools.split(",")]:
        base = {}
        for name in strategies:
            sim_all, real_all = [], []
            started = time.time()
            for year, s in full.items():
                sim_all.append(simulate_pool(s, pool, args.sims, np.random.default_rng(args.seed + year), name,
                                             beta=args.beta, smart_share=args.smart, per_sim=True))
                real_all.append(simulate_pool(s, pool, max(args.sims // 4, 500), np.random.default_rng(args.seed + year),
                                              name, real=True, beta=args.beta, smart_share=args.smart, per_sim=True))
            sim_all, real_all = np.array(sim_all), np.array(real_all)
            base.setdefault("sim", sim_all); base.setdefault("real", real_all)
            gap = (sim_all - base["sim"]).mean(axis=0)
            gap_real = (real_all - base["real"]).mean(axis=0)
            print(f"pool {pool:3d} {name:9}: lines {sim_all.mean():6.2%} ({gap.mean():+.2%} +/- {2 * gap.std() / np.sqrt(len(gap)):.2%}) "
                  f"seasons {' '.join(f'{x:.3f}' for x in sim_all.mean(axis=1))} | real {real_all.mean():6.2%} "
                  f"({gap_real.mean():+.2%}) seasons {' '.join(f'{x:.3f}' for x in real_all.mean(axis=1))} "
                  f"| fair {1 / pool:.2%} ({time.time() - started:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
