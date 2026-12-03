import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { documentForPath, injectMetadata, sitemapPages } from '../metadata.mjs';

test('public routes have distinct crawler-visible metadata', async () => {
  for (const [path, fragment] of [['/', 'Touchdown Picks'], ['/games', 'Projections and Lines'], ['/methodology', 'How Probable Makes Its Picks'], ['/performance', 'Model Performance'], ['/receipts', 'NFL Pick Receipts']]) {
    // Before the college launch; the home page's title changes after it (tested below).
    const result = await documentForPath(path, { now: Date.parse('2026-11-15T12:00:00Z') });
    assert.equal(result.status, 200);
    assert.match(result.tags, new RegExp(fragment));
    assert.match(result.tags, /name="robots" content="index, follow"/);
    assert.match(result.tags, new RegExp(`rel="canonical" href="https://probablesports.com${path}"`));
    // Home and TD pages preview this week's picks card; the rest use the brand image.
    assert.match(result.tags, path === '/' ? /og:image.*td-card.png/ : /og:image.*probable-share.png/);
    assert.match(injectMetadata('<!-- GRIDLINE_META -->', result), /<title>/);
  }
});

test('private routes and unverified games are not promoted', async () => {
  for (const path of ['/admin/settings', '/sign-in', '/props', '/games/invalid%2Fid']) {
    const result = await documentForPath(path);
    assert.match(result.tags, /noindex, nofollow/);
    assert.doesNotMatch(result.tags, /rel="canonical"/);
  }
});

test('game identity comes from API, not the URL or unavailable projections', async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(JSON.stringify({
      gameId: 'game-1',
      matchup: { away: { name: 'Away Team' }, home: { name: 'Home Team' } },
    }), { status: 200 });
    const found = await documentForPath('/games/game-1');
    assert.match(found.tags, /Away Team at Home Team/);
    assert.doesNotMatch(found.tags, /guaranteed|winning pick/i);
    globalThis.fetch = async () => new Response('', { status: 404 });
    const missing = await documentForPath('/games/missing');
    assert.equal(missing.status, 404);
    assert.match(missing.tags, /noindex, nofollow/);
    globalThis.fetch = async () => { throw new Error('offline'); };
    const offline = await documentForPath('/games/game-1');
    assert.equal(offline.status, 503);
    assert.match(offline.tags, /noindex, nofollow/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
test('college ratings pages are indexed from the launch date; college picks pages are not', async () => {
  const before = Date.parse('2026-11-30T12:00:00Z');
  const after = Date.parse('2026-12-01T12:00:00Z');
  for (const path of ['/cbb/ratings', '/cbb/how-it-works']) {
    assert.match((await documentForPath(path, { now: before })).tags, /noindex, nofollow/);
    const launched = await documentForPath(path, { now: after });
    assert.match(launched.tags, /College Basketball/);
    assert.match(launched.tags, /name="robots" content="index, follow"/);
  }
  // College picks stay admin-only (CBB_PICKS_PUBLIC is false), so their pages are never listed.
  for (const path of ['/cbb', '/cbb/record']) {
    assert.match((await documentForPath(path, { now: after })).tags, /noindex, nofollow/);
  }
  assert.ok(!sitemapPages(before).some(path => path.startsWith('/cbb')));
  assert.ok(sitemapPages(after).includes('/cbb/ratings'));
  assert.ok(!sitemapPages(after).includes('/cbb'));
  assert.ok(!sitemapPages(after).includes('/cbb/record'));
  assert.ok(sitemapPages(before).includes('/receipts'));
  assert.match((await documentForPath('/', { now: before })).tags, /<title>Probable \| Free NFL Touchdown Picks/);
  assert.match((await documentForPath('/', { now: after })).tags, /NFL Picks and College Basketball Power Ratings/);
  // NFL pages keep working through the launch.
  for (const now of [before, after]) {
    for (const path of ['/nfl', '/touchdowns', '/games', '/performance']) assert.match((await documentForPath(path, { now })).tags, /index, follow/);
  }
});
test('the bowl pool page is indexed only from noon Eastern on matchup day', async () => {
  const before = Date.parse('2026-12-06T16:00:00Z');
  const after = Date.parse('2026-12-06T18:00:00Z');
  assert.match((await documentForPath('/pools/bowls', { now: before })).tags, /noindex, nofollow/);
  const launched = await documentForPath('/pools/bowls', { now: after });
  assert.match(launched.tags, /Bowl Pool Picks/);
  assert.match(launched.tags, /name="robots" content="index, follow"/);
  assert.ok(!sitemapPages(before).includes('/pools/bowls'));
  assert.ok(sitemapPages(after).includes('/pools/bowls'));
});

test('indexed pages carry structured data and a server-rendered heading for crawlers', async () => {
  const now = Date.parse('2026-12-03T12:00:00Z');
  const home = await documentForPath('/', { now, apiOrigin: 'http://127.0.0.1:9' });
  assert.match(home.tags, /<script type="application\/ld\+json">/);
  const graph = JSON.parse(home.tags.match(/<script type="application\/ld\+json">(.*?)<\/script>/)[1])['@graph'];
  assert.deepEqual(graph.map(node => node['@type']).slice(0, 3), ['Organization', 'WebSite', 'WebPage']);
  assert.match(home.body, /<h1 class="gl-title">Today’s best picks, <span>priced against the books\.<\/span><\/h1>/);
  assert.match(home.body, /href="\/receipts"/);
  const html = injectMetadata('<head><!-- GRIDLINE_META --></head><body><div id="root"></div></body>', home);
  assert.match(html, /<div id="root"><div class="consumer-shell gl-app/);
  // With the API unreachable, no list is shown rather than a made-up one.
  assert.doesNotMatch(home.body, /gl-sport-list/);
  const ratings = await documentForPath('/power-ratings', { now, apiOrigin: 'http://127.0.0.1:9' });
  assert.match(ratings.tags, /"@type":"Dataset"/);
  // Private pages keep an empty root and no structured data.
  const admin = await documentForPath('/admin/settings', { now });
  assert.equal(admin.body, undefined);
  assert.doesNotMatch(admin.tags, /ld\+json/);
});

test('unknown addresses answer 404, known app routes do not', async () => {
  const missing = await documentForPath('/not-a-page');
  assert.equal(missing.status, 404);
  assert.match(missing.tags, /noindex, nofollow/);
  assert.match(missing.tags, /Page not found/);
  for (const path of ['/my-picks', '/share', '/sign-in/factor-one', '/admin', '/cbb', '/pools/bowls']) {
    assert.equal((await documentForPath(path, { now: Date.parse('2026-12-03T12:00:00Z') })).status, 200, path);
  }
});

test('every fixed route in App.tsx is known to the server, so a new page never ships as a 404', async () => {
  const app = readFileSync(new URL('../src/App.tsx', import.meta.url), 'utf8');
  const routes = [...new Set([...app.matchAll(/path="([^"]+)"/g)].map(match => match[1]))]
    .filter(path => !path.includes(':') && !path.includes('*'));
  assert.ok(routes.length > 20, 'expected to find the app routes');
  for (const path of routes) {
    const result = await documentForPath(path, { apiOrigin: 'http://127.0.0.1:9', now: Date.parse('2026-12-03T12:00:00Z') });
    assert.notEqual(result.status, 404, `${path} is routed in App.tsx but the server answers 404; add it to metadata.mjs`);
  }
});

test('touchdown lists in the first paint come from the API answer, escaped', async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async url => new Response(JSON.stringify(String(url).endsWith('/api/consumer/touchdowns') ? {
      status: 'available', season: 2026, week: 14,
      picks: [{ rank: 1, name: 'A.J. <Test>', position: 'WR', team: 'KC', opponent: 'BUF', isHome: true, kickoff: '2099-01-01T18:00:00Z', probability: 0.412 }],
    } : {}), { status: 200 });
    const result = await documentForPath('/touchdowns', { apiOrigin: 'http://127.0.0.1:8', now: Date.parse('2026-12-03T12:00:00Z') });
    assert.match(result.body, /href="\/td\/aj-test"/);
    assert.match(result.body, /A\.J\. &lt;Test&gt;/);
    assert.match(result.body, /41%/);
    assert.match(result.body, /2026 season · Week 14/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('game pages describe the event with the API kickoff time', async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = async () => new Response(JSON.stringify({
      gameId: 'game-2', season: 2026, week: 14, kickoffTime: '2026-12-06T18:00:00.000Z', venue: 'Arrowhead Stadium', gameState: 'scheduled',
      matchup: { away: { name: 'Away Team', abbreviation: 'AWY' }, home: { name: 'Home Team', abbreviation: 'HOM' } }, finalScore: null,
    }), { status: 200 });
    const found = await documentForPath('/games/game-2');
    assert.match(found.tags, /"@type":"SportsEvent"/);
    assert.match(found.tags, /"startDate":"2026-12-06T18:00:00.000Z"/);
    assert.match(found.body, /Away Team at Home Team/);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
