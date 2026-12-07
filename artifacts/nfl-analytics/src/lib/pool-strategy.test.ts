import assert from 'node:assert/strict';
import test from 'node:test';
import {
  assign, contrarianOptions, expectedPoints, fieldShare, publicShares, ratingWinChance, survivorPlan, survivorReason,
  type PoolPick,
} from './pool-strategy.ts';

const pick = (gameId: string, chance: number, points: number, modelDisagrees = false, locked = false): PoolPick =>
  ({ gameId, team: `F${gameId}`, opponent: `D${gameId}`, chance, points, modelDisagrees, locked });

test('expected points weight each pick by its chance', () => {
  assert.equal(expectedPoints([pick('a', 0.8, 2), pick('b', 0.5, 1)]), 2.1);
});

test('contrarian options put model upset leans first, then the cheapest flips', () => {
  const options = contrarianOptions([
    pick('a', 0.9, 16), pick('b', 0.55, 3), pick('c', 0.52, 1), pick('d', 0.6, 5, true), pick('e', 0.51, 2, false, true),
  ]);
  assert.deepEqual(options.map(option => option.gameId), ['d', 'c', 'b']);
  assert.equal(options[1].cost.toFixed(2), '0.04');
  assert.equal(options[0].upset, 'Dd');
});

test('rating win chance favors the better team and the home side', () => {
  const ratings = new Map([['GB', 5], ['CHI', -2]]);
  const home = ratingWinChance(ratings, { week: 6, home: 'GB', away: 'CHI' }, 'GB')!;
  const away = ratingWinChance(ratings, { week: 6, home: 'CHI', away: 'GB' }, 'GB')!;
  assert.ok(home > away && away > 0.5);
  assert.equal(ratingWinChance(ratings, { week: 6, home: 'GB', away: 'NYJ' }, 'GB'), null);
});

test('assignment finds the cheapest way to give each row its own column', () => {
  assert.deepEqual(assign([[4, 1, 3], [2, 0, 5]]), [1, 0]);
  assert.deepEqual(assign([[1, 2], [1, 9]]), [1, 0]);
  assert.deepEqual(assign([]), []);
});

test('public shares pile onto the biggest favorite', () => {
  const shares = publicShares(new Map([['BUF', 0.85], ['KC', 0.75], ['NYJ', 0.15]]));
  assert.ok(shares.get('BUF')! > 0.75 && shares.get('NYJ')! < 0.001);
  assert.ok(Math.abs([...shares.values()].reduce((a, b) => a + b, 0) - 1) < 1e-9);
});

test('field share: a pick the pool avoids leaves fewer rivals alive when the favorite loses', () => {
  const games = [{ home: 'BUF', away: 'MIA', homeWin: 0.8 }, { home: 'KC', away: 'LV', homeWin: 0.75 }];
  const shares = new Map([['BUF', 0.9], ['KC', 0.1]]);
  assert.equal(fieldShare(games, shares, 0, 'BUF'), 1);
  const withCrowd = fieldShare(games, shares, 20, 'BUF');
  const alone = fieldShare(games, shares, 20, 'KC');
  assert.ok(alone > withCrowd, `${alone} > ${withCrowd}`);
  assert.ok(withCrowd > 1 / 21 && withCrowd < 0.06);
});

const week5 = [
  { home: 'BUF', away: 'NE', homeWin: 0.82, locked: false },
  { home: 'KC', away: 'LV', homeWin: 0.79, locked: false },
  { home: 'DAL', away: 'NYG', homeWin: 0.6, locked: true },
];
const planRatings = new Map([['BUF', 6], ['NE', -6], ['KC', 5], ['LV', -5], ['DAL', 1], ['NYG', -3], ['MIA', -4], ['DEN', 0]]);

test('survivor plan saves a team whose later spot is far better and lists the plan', () => {
  // BUF gets the worst team at home next week; KC has nothing comparable later.
  const future = [{ week: 6, home: 'BUF', away: 'NE' }, { week: 6, home: 'KC', away: 'DEN' }, { week: 6, home: 'MIA', away: 'LV' }];
  const options = survivorPlan(week5, future, planRatings, new Set(['DAL']), { week: 5 });
  assert.equal(options[0].team, 'KC');
  assert.deepEqual(options[0].plan.map(spot => [spot.week, spot.team]), [[6, 'BUF']]);
  assert.ok(Math.abs(options[0].planChance - 0.79 * options[0].plan[0].chance) < 1e-9);
  assert.ok(!options.some(option => option.team === 'DAL' || option.team === 'NYG')); // locked
  assert.ok(options.some(option => option.team === 'BUF'));
});

test('survivor plan without later weeks is the safest team; a crowded pool can move it', () => {
  const alone = survivorPlan(week5, [], planRatings, new Set(), { week: 5 });
  assert.equal(alone[0].team, 'BUF');
  assert.equal(survivorReason(alone, 0), null);
  const crowded = survivorPlan(week5, [], planRatings, new Set(), { week: 5, rivalsLeft: 50 });
  assert.equal(crowded[0].team, 'KC');
  assert.ok(crowded.find(option => option.team === 'BUF')!.publicShare > crowded[0].publicShare);
  assert.match(survivorReason(crowded, 50)!, /typical pool will be on BUF/);
  assert.ok(!survivorPlan(week5, [], planRatings, new Set(['BUF', 'NE', 'KC', 'LV']), { week: 5 }).length);
});

test('survivor plan ignores weeks already played', () => {
  const options = survivorPlan(week5, [{ week: 4, home: 'BUF', away: 'NE' }], planRatings, new Set(), { week: 5 });
  assert.deepEqual(options[0].plan, []);
});
