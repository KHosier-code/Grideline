/**
 * "If they played 100 times": win chances and outcome counts for a game.
 *
 * The final margin is modeled as normal around the expected home margin with a
 * 12-point standard deviation, the spread that best fit 1,468 games (2021-2026)
 * against the closing line. In that backtest the betting line gave more
 * accurate win chances than Gridline's model or any blend of the two, so the
 * line is the default center and our model is shown as a second opinion.
 *
 * Win chances come straight from that normal curve. How the wins split by
 * margin also weights key numbers (3, 7, 10, 14), which fits real games
 * better (see KEY_WEIGHTS); it doesn't change who wins or cover chances.
 */
export const MARGIN_SD = 12;

/** Standard normal CDF (Abramowitz-Stegun 7.1.26, error < 1.5e-7). */
export function normalCdf(z: number) {
  const t = 1 / (1 + 0.3275911 * Math.abs(z) / Math.SQRT2);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t
    * Math.exp(-(z * z) / 2);
  return z >= 0 ? (1 + y) / 2 : (1 - y) / 2;
}

export const homeWinChance = (expectedHomeMargin: number) => normalCdf(expectedHomeMargin / MARGIN_SD);

/** Rounds shares to whole counts that add up to `total` (largest remainder). */
export function toCounts(shares: number[], total = 100) {
  const raw = shares.map(share => share * total);
  const counts = raw.map(Math.floor);
  let left = total - counts.reduce((sum, value) => sum + value, 0);
  const order = raw.map((value, index) => [value - Math.floor(value), index] as const).sort((a, b) => b[0] - a[0]);
  for (const [, index] of order) {
    if (left <= 0) break;
    counts[index] += 1;
    left -= 1;
  }
  return counts;
}

export type Outcome = { side: 'home' | 'away'; label: string; min: number; max: number; count: number };

/**
 * How often each final margin comes up next to a smooth curve, by points
 * (index = |home margin|, 0-40; bigger margins count 1). Games land on 3, 7, 10
 * and 14 far more often than on 1, 2 or 9. Fitted on 2010-2020 closing lines
 * (research/algo-sweep/game2_margin_dist.py); on 2021-2026 games it split the 100
 * games by margin better than the plain normal curve. A tie counts 0: overtime
 * settles it.
 */
export const KEY_WEIGHTS = [
  0, 0.289, 0.297, 0.97, 0.37, 0.303, 0.493, 0.701, 0.33, 0.145, 0.446, 0.237, 0.172, 0.277, 0.59, 0.234, 0.357,
  0.448, 0.398, 0.225, 0.402, 0.569, 0.286, 0.306, 0.611, 0.446, 0.414, 0.611, 0.821, 0.554, 0.574, 0.94, 0.641,
  0.56, 0.808, 1.057, 0.561, 0.783, 1.046, 0.651, 0.693,
];
export const MAX_MARGIN = 90;

/**
 * Chance of each home margin from -MAX_MARGIN to MAX_MARGIN (index - MAX_MARGIN).
 * The home team wins homeWinChance of the time, as before; within each side the
 * margin follows the normal curve times KEY_WEIGHTS.
 */
export function marginChances(expectedHomeMargin: number) {
  const raw = Array.from({ length: 2 * MAX_MARGIN + 1 }, (_, index) => {
    const margin = index - MAX_MARGIN;
    const z = (margin - expectedHomeMargin) / MARGIN_SD;
    return Math.exp(-(z * z) / 2) * (KEY_WEIGHTS[Math.abs(margin)] ?? 1);
  });
  const home = homeWinChance(expectedHomeMargin);
  const homeSum = raw.slice(MAX_MARGIN + 1).reduce((sum, value) => sum + value, 0);
  const awaySum = raw.slice(0, MAX_MARGIN).reduce((sum, value) => sum + value, 0);
  return raw.map((value, index) => (index > MAX_MARGIN ? value / homeSum * home : index < MAX_MARGIN ? value / awaySum * (1 - home) : 0));
}

/**
 * How 100 games split by winner and margin: by 15+, by 8-14 (two scores), by
 * 1-7 (one score), for each side. Counts add to 100.
 */
export function outcomeCounts(expectedHomeMargin: number): Outcome[] {
  const chances = marginChances(expectedHomeMargin);
  const edges: Array<[Outcome['side'], string, number, number]> = [
    ['away', '15+', -Infinity, -14.5], ['away', '8-14', -14.5, -7.5], ['away', '1-7', -7.5, 0],
    ['home', '1-7', 0, 7.5], ['home', '8-14', 7.5, 14.5], ['home', '15+', 14.5, Infinity],
  ];
  const shares = edges.map(([, , lo, hi]) => chances.reduce((sum, chance, index) => {
    const margin = index - MAX_MARGIN;
    return margin > lo && margin < hi ? sum + chance : sum;
  }, 0));
  const counts = toCounts(shares);
  return edges.map(([side, label, min, max], index) => ({ side, label, min, max, count: counts[index] }));
}

/** Small deterministic PRNG so a run can be replayed from its seed. */
export function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** 100 simulated home margins (whole points, no ties: overtime settles them). */
export function simulateMargins(expectedHomeMargin: number, seed: number, games = 100) {
  const random = mulberry32(seed);
  const chances = marginChances(expectedHomeMargin);
  const margins: number[] = [];
  while (margins.length < games) {
    let left = random();
    let index = 0;
    while (index < chances.length - 1 && left >= chances[index]) {
      left -= chances[index];
      index += 1;
    }
    margins.push(index - MAX_MARGIN);
  }
  return margins;
}

/**
 * Where a run's win count usually lands: about 19 of 20 runs of `games` fall
 * inside this range (normal approximation to the binomial, clamped to 0-games).
 * An 80% favorite: 72-88.
 */
export function winRange(winChance: number, games = 100) {
  const mean = winChance * games;
  const spread = 1.96 * Math.sqrt(games * winChance * (1 - winChance));
  return { low: Math.max(0, Math.round(mean - spread)), high: Math.min(games, Math.round(mean + spread)) };
}

/** "as of Sep 30, 2:15 PM" for a capture time, or null when missing or unreadable. */
export function capturedText(capturedAt: string | null | undefined) {
  if (!capturedAt) return null;
  const when = new Date(capturedAt);
  if (Number.isNaN(when.getTime())) return null;
  return `as of ${when.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' })}`;
}
