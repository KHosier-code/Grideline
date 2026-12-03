/**
 * Pool helpers for the Pick'em page: contrarian options for big confidence
 * pools and a survivor-pool planner. Win chances come from the betting line
 * (this week) and power ratings (later weeks). The survivor planner's pool
 * term assumes other entrants lean on the week's biggest favorites, which is
 * how survivor pools usually pick; back-test in research/pools/README.md.
 */
import { homeWinChance, mulberry32 } from './sim';

export type PoolPick = {
  gameId: string;
  /** Team we pick and its win chance (0.5 to 1). */
  team: string;
  opponent: string;
  chance: number;
  points: number;
  /** Whether Gridline's model leans the other way. */
  modelDisagrees: boolean;
  locked: boolean;
};

/** Expected confidence points for a sheet. */
export const expectedPoints = (picks: PoolPick[]) => picks.reduce((sum, pick) => sum + pick.points * pick.chance, 0);

/**
 * In a big pool, the favorite-on-every-game sheet looks like everyone else's,
 * so it rarely wins outright. Flipping a close game makes the sheet different
 * for the least expected cost: points x (2p - 1). Games where our model already
 * leans to the underdog come first, then the cheapest flips.
 */
export function contrarianOptions(picks: PoolPick[], limit = 3, maxChance = 0.65) {
  return picks
    .filter(pick => !pick.locked && pick.chance < maxChance)
    .map(pick => ({ ...pick, upset: pick.opponent, upsetChance: 1 - pick.chance, cost: pick.points * (2 * pick.chance - 1) }))
    .sort((a, b) => Number(b.modelDisagrees) - Number(a.modelDisagrees) || a.cost - b.cost)
    .slice(0, limit);
}

/** Typical NFL home-field edge, in points, for games more than a week out. */
export const HOME_FIELD = 1.5;

export type FutureGame = { week: number; home: string; away: string };

/**
 * Win chance for a future game from power ratings (each team's margin against
 * an average team), used only to look ahead for survivor pools. This week's
 * chances come from the betting line instead.
 */
export function ratingWinChance(ratings: Map<string, number>, game: FutureGame, team: string) {
  const home = ratings.get(game.home);
  const away = ratings.get(game.away);
  if (home === undefined || away === undefined) return null;
  const homeChance = homeWinChance(home - away + HOME_FIELD);
  return team === game.home ? homeChance : team === game.away ? 1 - homeChance : null;
}

/**
 * Minimum-cost assignment (Hungarian method): each row gets a different
 * column, rows <= columns. Returns the column chosen for each row.
 */
export function assign(cost: number[][]): number[] {
  const n = cost.length;
  const m = n ? cost[0].length : 0;
  if (n === 0) return [];
  if (n > m) throw new Error('assign: more rows than columns');
  const u = new Array<number>(n + 1).fill(0);
  const v = new Array<number>(m + 1).fill(0);
  const owner = new Array<number>(m + 1).fill(0); // row (1-based) holding each column
  const way = new Array<number>(m + 1).fill(0);
  for (let row = 1; row <= n; row++) {
    owner[0] = row;
    let col0 = 0;
    const minv = new Array<number>(m + 1).fill(Infinity);
    const seen = new Array<boolean>(m + 1).fill(false);
    do {
      seen[col0] = true;
      const r = owner[col0];
      let delta = Infinity;
      let col1 = 0;
      for (let col = 1; col <= m; col++) {
        if (seen[col]) continue;
        const reduced = cost[r - 1][col - 1] - u[r] - v[col];
        if (reduced < minv[col]) { minv[col] = reduced; way[col] = col0; }
        if (minv[col] < delta) { delta = minv[col]; col1 = col; }
      }
      for (let col = 0; col <= m; col++) {
        if (seen[col]) { u[owner[col]] += delta; v[col] -= delta; } else minv[col] -= delta;
      }
      col0 = col1;
    } while (owner[col0] !== 0);
    do {
      const col1 = way[col0];
      owner[col0] = owner[col1];
      col0 = col1;
    } while (col0);
  }
  const result = new Array<number>(n).fill(-1);
  for (let col = 1; col <= m; col++) if (owner[col]) result[owner[col] - 1] = col - 1;
  return result;
}

/** How much later weeks count in the survivor plan: week k ahead is weighted 0.7^k (back-tested). */
export const PLAN_DISCOUNT = 0.7;
/** Survivor entrants pick team t with weight exp(15 x its win chance): the biggest favorite draws a crowd. */
export const PUBLIC_LEAN = 15;
const BYE_CHANCE = 1e-6;

/** Estimated share of a survivor pool on each team this week, from win chances alone. */
export function publicShares(chances: Map<string, number>, lean = PUBLIC_LEAN) {
  const top = Math.max(...chances.values());
  const weights = [...chances].map(([team, chance]) => [team, Math.exp(lean * (chance - top))] as const);
  const total = weights.reduce((sum, [, weight]) => sum + weight, 0);
  return new Map(weights.map(([team, weight]) => [team, weight / total]));
}

/**
 * Your expected share of the pot from this week's field alone: E[1 / (1 + rivals
 * still alive)] if `team` wins, when `rivals` others are alive and pick by
 * `shares`. Rivals left ~ Binomial(rivals, share of the pool whose team won),
 * averaged over seeded draws of the other games.
 */
export function fieldShare(
  games: Array<{ home: string; away: string; homeWin: number }>, shares: Map<string, number>, rivals: number, team: string, draws = 1000,
) {
  if (rivals <= 0) return 1;
  const random = mulberry32(7);
  const k = rivals + 1;
  let total = 0;
  for (let draw = 0; draw < draws; draw++) {
    let alive = 0;
    for (const game of games) {
      const homeWins = game.home === team ? true : game.away === team ? false : random() < game.homeWin;
      alive += shares.get(homeWins ? game.home : game.away) ?? 0;
    }
    const pi = Math.min(1, Math.max(alive, 1e-9));
    total += (1 - (1 - pi) ** k) / (k * pi);
  }
  return total / draws;
}

export type SurvivorPlanOption = {
  team: string;
  opponent: string;
  chance: number;
  /** Estimated share of a typical pool taking this team this week. */
  publicShare: number;
  /** Best use of your other unused teams over the next weeks, after this pick. */
  plan: Array<{ week: number; team: string; opponent: string; chance: number }>;
  /** Chance of surviving this week and the planned weeks shown. */
  planChance: number;
  /** Ranking score (log scale): survival now and later, plus how much of the pool this pick leaves behind. */
  score: number;
};

/**
 * Survivor pool planner. Each unused team playing this week is scored by its
 * chance now plus the best plan for your other unused teams in later weeks
 * (an optimal assignment, later weeks discounted by PLAN_DISCOUNT since
 * ratings are rough and pools rarely last). With `rivalsLeft` (other entries
 * still alive), it also counts how many of them a pick is likely to outlast:
 * when everyone is on the same big favorite, a nearly-as-safe team on its own
 * wins more pools. Best first.
 */
export function survivorPlan(
  thisWeek: Array<{ home: string; away: string; homeWin: number; locked: boolean }>,
  future: FutureGame[],
  ratings: Map<string, number>,
  used: Set<string>,
  { rivalsLeft = 0, week = 0, planWeeks = 3, candidates = 8 }: { rivalsLeft?: number; week?: number; planWeeks?: number; candidates?: number } = {},
): SurvivorPlanOption[] {
  const now = new Map<string, { opponent: string; chance: number }>();
  for (const game of thisWeek) {
    if (game.locked) continue;
    if (!used.has(game.home)) now.set(game.home, { opponent: game.away, chance: game.homeWin });
    if (!used.has(game.away)) now.set(game.away, { opponent: game.home, chance: 1 - game.homeWin });
  }
  if (!now.size) return [];
  // Later weeks: team -> chance and opponent, from ratings plus home field.
  const later = new Map<number, Map<string, { opponent: string; chance: number }>>();
  for (const game of future) {
    if (game.week <= week) continue;
    const byTeam = later.get(game.week) ?? new Map();
    const homeChance = ratingWinChance(ratings, game, game.home) ?? 0.5;
    byTeam.set(game.home, { opponent: game.away, chance: homeChance });
    byTeam.set(game.away, { opponent: game.home, chance: 1 - homeChance });
    later.set(game.week, byTeam);
  }
  const weeks = [...later.keys()].sort((a, b) => a - b);
  const teams = [...new Set([...now.keys(), ...weeks.flatMap(k => [...later.get(k)!.keys()])])].filter(team => !used.has(team)).sort();
  const planFor = (team: string) => {
    const rest = teams.filter(other => other !== team);
    if (!weeks.length || rest.length < weeks.length) return { value: 0, plan: [] as SurvivorPlanOption['plan'] };
    const cost = weeks.map((k, index) => rest.map(other => -Math.log(Math.max(later.get(k)!.get(other)?.chance ?? BYE_CHANCE, BYE_CHANCE)) * PLAN_DISCOUNT ** (week ? k - week : index + 1)));
    const columns = assign(cost);
    const plan = weeks.map((k, index) => {
      const pick = rest[columns[index]];
      const spot = later.get(k)!.get(pick);
      return { week: k, team: pick, opponent: spot?.opponent ?? 'bye', chance: spot?.chance ?? 0 };
    });
    return { value: -columns.reduce((sum, column, index) => sum + cost[index][column], 0), plan };
  };
  const shares = publicShares(new Map(thisWeek.flatMap(game => [[game.home, game.homeWin], [game.away, 1 - game.homeWin]] as const)));
  const scored = [...now].map(([team, { opponent, chance }]) => {
    const { value, plan } = planFor(team);
    return { team, opponent, chance, plan, base: Math.log(Math.max(chance, BYE_CHANCE)) + value };
  }).sort((a, b) => b.base - a.base || a.team.localeCompare(b.team));
  // The pool term only reorders the strongest few options, and never toward an underdog while a favorite is left.
  const anyFavorite = scored.some(option => option.chance >= 0.5);
  return scored.map((option, index) => {
    const shown = option.plan.slice(0, planWeeks);
    const eligible = index < candidates && (option.chance >= 0.5 || !anyFavorite);
    const score = option.base + (rivalsLeft > 0 && eligible ? Math.log(fieldShare(thisWeek, shares, rivalsLeft, option.team)) : 0)
      - (eligible || index === 0 ? 0 : 1e6);
    return {
      team: option.team, opponent: option.opponent, chance: option.chance, publicShare: shares.get(option.team) ?? 0,
      plan: shown, planChance: shown.reduce((product, spot) => product * spot.chance, option.chance), score,
    };
  }).sort((a, b) => b.score - a.score || a.team.localeCompare(b.team));
}

/** One plain-language line on why the top survivor pick beats the safest team, or null when they're the same. */
export function survivorReason(options: SurvivorPlanOption[], rivalsLeft: number) {
  if (options.length < 2) return null;
  const best = options[0];
  const safest = options.reduce((top, option) => option.chance > top.chance ? option : top, options[0]);
  if (safest.team === best.team) return null;
  const pct = (value: number) => `${Math.round(value * 100)}%`;
  const crowd = rivalsLeft > 0 && safest.publicShare > best.publicShare + 0.1;
  const saves = safest.chance - best.chance < 0.08;
  if (crowd) {
    return `${best.team} wins ${pct(best.chance)} of the time, close to ${safest.team}'s ${pct(safest.chance)}, but about ${pct(safest.publicShare)} of a typical pool will be on ${safest.team} and only ${pct(best.publicShare)} on ${best.team}. If ${safest.team} loses, that part of your pool goes out with it.`;
  }
  return `${best.team} (${pct(best.chance)}) is nearly as safe as ${safest.team} (${pct(safest.chance)})${saves ? `, and saving ${safest.team} keeps a strong team for a later week` : ''}.`;
}
