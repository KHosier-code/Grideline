import { isBowlsPublic, isCbbPicksPublic, isCbbPublic } from '../../lib/launch/sports-launch.mjs';
import { prerenderBody } from './prerender.mjs';

// Public document metadata, shared by Vite development and the production web server.
const configuredOrigin = process.env.PUBLIC_SITE_URL || 'https://probablesports.com';
const origin = new URL(configuredOrigin).origin;
const defaultApiOrigin = process.env.INTERNAL_API_ORIGIN || 'http://127.0.0.1:80';
const base = `/${(process.env.BASE_PATH || '/').split('/').filter(Boolean).join('/')}`;
const prefix = base === '/' ? '' : base;
const escape = value => String(value).replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);
const url = path => `${origin}${prefix}${path}`;

const pages = {
  '/': ['Probable | Free NFL Touchdown Picks and Game Projections', 'Free weekly anytime touchdown picks and a projected score for every NFL game, adjusted for the starting quarterback, next to the Vegas line.'],
  '/nfl': ['NFL Picks This Week: Touchdowns, Game Lines and Pool Picks | Probable', 'This week\'s anytime touchdown picks, our projected score and line for every NFL game, early-line spread picks and the safest pool picks.'],
  '/touchdowns': ['Anytime Touchdown Picks This Week | Probable', 'Ranked anytime touchdown scorer picks for every NFL game, with each player\'s red-zone role, target and carry share, Vegas team total and defensive matchup.'],
  '/pickem': ['NFL Pool Picks This Week: Winners, Spreads and Totals | Probable', 'Every NFL game ranked for pick\'em, confidence, survivor, against-the-spread and over/under pools, with 100-game simulations of each matchup.'],
  '/power-ratings': ['NFL Power Ratings: All 32 Teams Ranked | Probable', 'Every NFL team ranked 1-32 by points better or worse than an average team, with offense, defense and quarterback ratings.'],
  '/qb-rankings': ['NFL QB Rankings by EPA per Dropback | Probable', 'Every team\'s expected starting quarterback ranked by value per dropback, and what each is worth to the team in points.'],
  '/games': ['NFL Games, Projections and Lines | Probable', 'Browse every NFL game by week with our projected score, the sportsbook line and final results.'],
  '/teams': ['NFL Team Rankings by EPA | Probable', 'Offense and defense for all 32 NFL teams from play-by-play data, updated after every game.'],
  '/usage': ['NFL Player Usage: Target, Carry and Red-Zone Share | Probable', 'Target share, carry share, air yards and red-zone looks for every NFL team and skill player, with week-by-week trends.'],
  '/red-zone': ['NFL Red Zone Stats: TD Rate and Red-Zone Looks | Probable', 'Red-zone trips and touchdown rate for every NFL offense and defense, plus the players who get the most looks inside the 20.'],
  '/matchups': ['NFL Matchups: Pressure, Blitz, Big Plays and Funnels | Probable', 'How every NFL offense and defense plays: pressure and blitz rates, explosive plays, pass and run funnels, play action and missed tackles, ranked 1-32.'],
  '/defense-vs-position': ['NFL Defense vs Position | Probable', 'Fantasy points and touchdowns each NFL defense allows to quarterbacks, running backs, receivers and tight ends.'],
  '/methodology': ['How Probable Makes Its Picks | Probable', 'What goes into Probable\'s game projections and touchdown picks, how they are tested, and how picks are graded.'],
  '/performance': ['NFL Model Performance | Probable', 'How Probable\'s game and touchdown models performed on seasons they never trained on, and this season\'s graded record.'],
  '/receipts': ['NFL Pick Receipts: Every Pick Timestamped Before Kickoff | Probable', 'Every NFL projection and touchdown pick as the site received it before kickoff, with the time it arrived, the result, and a link to the public GitHub copy.'],
};

// College basketball pages, listed only once college basketball is public.
const cbbPages = {
  '/cbb': ['College Basketball Picks Today: Every D-I Game vs the Line | Probable', 'Our projected line for every Division I game today and tomorrow next to the sportsbook spread, with a pick wherever we disagree by 2+ points.'],
  '/cbb/ratings': ['College Basketball Power Ratings: Every D-I Team | Probable', 'Every Division I team ranked by points per 100 possessions better than average, with offense, defense, tempo, Four Factors and strength of schedule.'],
  '/cbb/record': ['College Basketball Picks Record | Probable', 'Every college basketball spread pick, saved before tip-off and graded at the line posted, tracked in public since November 2.'],
  '/cbb/how-it-works': ['How Our College Basketball Model Works | Probable', 'How Probable rates every Division I team, projects each game and decides when to make a college basketball spread pick.'],
};
// The bowl pool page, listed once it opens on matchup day.
const bowlsPages = {
  '/pools/bowls': ['Bowl Pool Picks 2026: A Sheet Built to Win Your Pool | Probable', 'Free bowl pool picks for confidence and straight-up pools, built from the betting market and how ESPN Bowl Mania players pick, with the upsets that raise your chance of finishing first.'],
};
// The home page covers both sports once college basketball is public.
const bothSportsHome = ['Probable | NFL and College Basketball Picks Priced Against the Books', 'Today\'s best NFL and college basketball picks next to the sportsbook line, each sport with its own model and its own public record.'];

/** Indexed pages right now: the NFL pages always, college pages once launched. */
// Without college picks (CBB_PICKS_PUBLIC), only the ratings pages are listed, and the home page says so.
const cbbRatingsPages = { '/cbb/ratings': cbbPages['/cbb/ratings'], '/cbb/how-it-works': cbbPages['/cbb/how-it-works'] };
const ratingsHome = ['Probable | NFL Picks and College Basketball Power Ratings', 'Free NFL touchdown picks and game projections priced against the books, plus power ratings for every Division I college basketball team.'];

export function publicPages(now = Date.now()) {
  const sports = !isCbbPublic(now) ? pages
    : isCbbPicksPublic(now) ? { ...pages, '/': bothSportsHome, ...cbbPages }
    : { ...pages, '/': ratingsHome, ...cbbRatingsPages };
  return isBowlsPublic(now) ? { ...sports, ...bowlsPages } : sports;
}

/** Paths for the sitemap, in the same launch state. */
export const sitemapPages = (now = Date.now()) => Object.keys(publicPages(now));

/** Breadcrumb trail for structured data: Home, then the section, then the page. */
const sections = {
  '/cbb/ratings': ['College Basketball', '/cbb/ratings'], '/cbb/how-it-works': ['College Basketball', '/cbb/ratings'],
  '/cbb': ['College Basketball', '/cbb'], '/cbb/record': ['College Basketball', '/cbb'], '/pools/bowls': ['Pools', '/pools/bowls'],
};
function breadcrumb(path, name) {
  const trail = [['Probable', '/']];
  if (path !== '/') {
    const [section, href] = sections[path] ?? (path.startsWith('/td/') ? ['Touchdown picks', '/touchdowns'] : path.startsWith('/games/') ? ['Games', '/games'] : ['NFL', '/nfl']);
    if (href !== path) trail.push([section, href]);
    trail.push([name, path]);
  }
  return { '@type': 'BreadcrumbList', itemListElement: trail.map(([itemName, href], index) => ({ '@type': 'ListItem', position: index + 1, name: itemName, item: url(href) })) };
}

const datasets = {
  '/power-ratings': 'NFL power ratings',
  '/cbb/ratings': 'College basketball power ratings',
  '/receipts': 'Probable NFL pick receipts',
};

/** schema.org JSON-LD for an indexed page: who publishes it, where it sits, and what it is. */
export function structuredData({ title, description, path, extra = [] }) {
  const organization = { '@type': 'Organization', '@id': `${origin}/#organization`, name: 'Probable', url: url('/'), logo: url('/logo-icon.png') };
  const website = { '@type': 'WebSite', '@id': `${origin}/#website`, name: 'Probable', url: url('/'), publisher: { '@id': organization['@id'] }, inLanguage: 'en-US' };
  const name = title.replace(/ \| Probable$/, '').replace(/^Probable \| /, '');
  const page = { '@type': 'WebPage', '@id': `${url(path)}#webpage`, url: url(path), name, description, isPartOf: { '@id': website['@id'] }, breadcrumb: breadcrumb(path, name), inLanguage: 'en-US' };
  const graph = [organization, website, page, ...extra];
  if (datasets[path]) graph.push({ '@type': 'Dataset', name: datasets[path], description, url: url(path), creator: { '@id': organization['@id'] }, isAccessibleForFree: true });
  // "<" is escaped so no value can close the script element.
  return `<script type="application/ld+json">${JSON.stringify({ '@context': 'https://schema.org', '@graph': graph }).replace(/</g, '\\u003c')}</script>`;
}

function tags({ title, description, path, index, extra }) {
  const canonical = url(path);
  // TD Picks and Home preview with this week's picks card. The version changes
  // every Tuesday so X and iMessage don't keep showing last week's card.
  const nflWeek = Math.floor((Date.now() - Date.UTC(2020, 0, 7, 12)) / (7 * 86_400_000));
  const image = path === '/touchdowns' || path === '/' || path === '/nfl'
    ? `${origin}/api/share/td-card.png?v=${nflWeek}`
    : url('/probable-share.png');
  const brandImage = image.endsWith('/probable-share.png');
  return [
    `<title>${escape(title)}</title>`,
    `<meta name="description" content="${escape(description)}" />`,
    `<meta name="robots" content="${index ? 'index, follow' : 'noindex, nofollow'}" />`,
    index ? `<link rel="canonical" href="${escape(canonical)}" />` : '',
    `<meta property="og:title" content="${escape(title)}" />`,
    `<meta property="og:description" content="${escape(description)}" />`,
    `<meta property="og:type" content="website" />`,
    `<meta property="og:site_name" content="Probable" />`,
    `<meta property="og:locale" content="en_US" />`,
    index ? `<meta property="og:url" content="${escape(canonical)}" />` : '',
    `<meta property="og:image" content="${escape(image)}" />`,
    brandImage ? '<meta property="og:image:width" content="1200" />' : '',
    brandImage ? '<meta property="og:image:height" content="630" />' : '',
    `<meta property="og:image:alt" content="${escape(brandImage ? 'Probable: NFL and college basketball picks priced against the books' : 'This week\'s top anytime touchdown picks from Probable')}" />`,
    `<meta name="twitter:card" content="summary_large_image" />`,
    `<meta name="twitter:title" content="${escape(title)}" />`,
    `<meta name="twitter:description" content="${escape(description)}" />`,
    `<meta name="twitter:image" content="${escape(image)}" />`,
    index ? structuredData({ title, description, path, extra }) : '',
  ].filter(Boolean).join('\n    ');
}

async function fetchApi(endpoint, apiOrigin) {
  try {
    return await fetch(new URL(endpoint, apiOrigin), { signal: AbortSignal.timeout(6000) });
  } catch (error) {
    if (apiOrigin === origin || apiOrigin !== defaultApiOrigin) throw error;
    // Deployment layouts need not expose the workspace's local proxy.
    return fetch(new URL(endpoint, origin), { signal: AbortSignal.timeout(6000) });
  }
}

const pct = value => `${Math.round(value * 100)}%`;
const price = value => value > 0 ? `+${value}` : String(value);

// Live lists for the server-rendered first paint. Only the local API is asked
// (never the public origin), with a short timeout, and answers are kept for a
// minute so crawlers and busy weeks don't add API load. A failed read leaves
// the list out rather than showing anything stale or made up.
const pageDataCache = new Map();
const PAGE_DATA_TTL_MS = 60_000;
const PAGE_DATA_FAILURE_TTL_MS = 15_000;
async function pageData(endpoint, apiOrigin) {
  const key = `${apiOrigin}${endpoint}`;
  const cached = pageDataCache.get(key);
  if (cached && cached.expires > Date.now()) return cached.value;
  const value = await fetch(new URL(endpoint, apiOrigin), { signal: AbortSignal.timeout(1500) })
    .then(response => response.ok ? response.json() : null).catch(() => null);
  pageDataCache.set(key, { value, expires: Date.now() + (value ? PAGE_DATA_TTL_MS : PAGE_DATA_FAILURE_TTL_MS) });
  if (pageDataCache.size > 50) pageDataCache.delete(pageDataCache.keys().next().value);
  return value;
}
const pageEndpoints = {
  '/': { touchdowns: '/api/consumer/touchdowns', cbb: '/api/consumer/cbb' },
  '/nfl': { touchdowns: '/api/consumer/touchdowns' },
  '/touchdowns': { touchdowns: '/api/consumer/touchdowns' },
  '/power-ratings': { ratings: '/api/consumer/power-ratings' },
  '/games': { dashboard: '/api/consumer/dashboard' },
  '/cbb/ratings': { cbb: '/api/consumer/cbb' },
};
async function dataForPage(path, apiOrigin, now) {
  const wanted = Object.entries(pageEndpoints[path] ?? {}).filter(([name]) => name !== 'cbb' || isCbbPublic(now));
  return Object.fromEntries(await Promise.all(wanted.map(async ([name, endpoint]) => [name, await pageData(endpoint, apiOrigin)])));
}

// App routes that exist but stay out of search (accounts, admin, gated pages).
const appRoutes = new Set(['/share', '/my-picks', '/saved-games', '/props', '/parlays', '/weekly-picks',
  '/cbb', '/cbb/record', '/cbb/ratings', '/cbb/how-it-works', '/pools/bowls', '/sign-in', '/sign-up', '/admin']);
const isAppRoute = path => appRoutes.has(path) || /^\/(admin|sign-in|sign-up)(\/|$)/.test(path);

/** This week's game pages (/games/:id) for the sitemap, from the live schedule; empty if the API is unreachable. */
export async function gameSitemapPaths({ apiOrigin = defaultApiOrigin } = {}) {
  try {
    const response = await fetchApi('/api/consumer/dashboard', apiOrigin);
    if (!response.ok) return [];
    const body = await response.json();
    return [...new Set((body.games ?? []).map(game => game.gameId).filter(id => typeof id === 'string' && /^[a-zA-Z0-9_-]{1,100}$/.test(id)))].map(id => `/games/${id}`);
  } catch {
    return [];
  }
}

/** This week's player pages (/td/:slug) for the sitemap; empty if the API is unreachable. */
export async function playerSitemapPaths({ apiOrigin = defaultApiOrigin } = {}) {
  try {
    const response = await fetchApi('/api/consumer/touchdowns/players', apiOrigin);
    if (!response.ok) return [];
    const body = await response.json();
    return [...new Set((body.players ?? []).map(player => player.slug).filter(slug => /^[a-z0-9-]{2,80}$/.test(slug)))].map(slug => `/td/${slug}`);
  } catch {
    return [];
  }
}

export async function documentForPath(pathname, { apiOrigin = defaultApiOrigin, now = Date.now() } = {}) {
  const path = pathname.slice(prefix.length) || '/';
  if (pathname !== `${prefix}${path}` || (!pathname.startsWith(`${prefix}/`) && pathname !== prefix)) {
    return { status: 404, tags: tags({ title: 'Page not found | Probable', description: 'This page is unavailable.', path: '/', index: false }) };
  }
  const normalized = path.length > 1 ? path.replace(/\/$/, '') : path;
  const indexed = publicPages(now);
  if (indexed[normalized]) {
    const [title, description] = indexed[normalized];
    const data = await dataForPage(normalized, apiOrigin, now);
    return { status: 200, tags: tags({ title, description, path: normalized, index: true }), body: prerenderBody({ path: normalized, title, description, now, data }) };
  }
  if (normalized === '/share') {
    return { status: 200, tags: tags({ title: 'Share This Week | Probable', description: 'This week\'s TD picks card, post and email.', path: '/touchdowns', index: false }) };
  }
  const player = /^\/td\/([^/]+)$/.exec(normalized);
  if (player) {
    const slug = player[1];
    const missing = { status: 404, tags: tags({ title: 'Player not found | Probable', description: 'This player is not on our touchdown board.', path: '/touchdowns', index: false }) };
    if (!/^[a-z0-9-]{2,80}$/.test(slug)) return missing;
    try {
      const response = await fetchApi(`/api/consumer/touchdowns/player/${slug}`, apiOrigin);
      if (response.status === 404) return missing;
      if (!response.ok) throw new Error(`Player lookup failed: ${response.status}`);
      const data = await response.json();
      if (data?.slug !== slug || typeof data.name !== 'string') throw new Error('Incomplete player identity');
      const pick = data.pick;
      const title = pick
        ? `Will ${data.name} Score a TD in Week ${data.week}? ${pct(pick.probability)} Chance | Probable`
        : `${data.name} Anytime TD Picks | Probable`;
      const description = pick
        ? `${data.name} (${data.position}, ${data.team}) has a ${pct(pick.probability)} chance to score an anytime touchdown ${pick.isHome ? 'vs' : 'at'} ${pick.opponent} in week ${data.week}, by our model. Fair odds ${price(pick.fairOdds)}${pick.bookOdds ? `; best book price ${price(pick.bookOdds.price)}` : ''}.`
        : `Every week ${data.name} has been on Probable's anytime touchdown board this season, with our chance and the result.`;
      return { status: 200, tags: tags({ title, description, path: normalized, index: true }), body: prerenderBody({ path: normalized, kind: 'player', title, description, now, player: data }) };
    } catch {
      return { status: 503, tags: tags({ title: 'Player unavailable | Probable', description: 'Touchdown picks are being refreshed.', path: '/touchdowns', index: false }) };
    }
  }
  const match = /^\/games\/([^/]+)$/.exec(normalized);
  if (match) {
    const gameId = match[1];
    if (!/^[a-zA-Z0-9_-]{1,100}$/.test(gameId)) return { status: 404, tags: tags({ title: 'Game not found | Probable', description: 'This matchup is unavailable.', path: '/', index: false }) };
    try {
      const endpoint = `/api/consumer/games/${encodeURIComponent(gameId)}`;
      let response;
      try {
        response = await fetch(new URL(endpoint, apiOrigin), { signal: AbortSignal.timeout(6000) });
      } catch (error) {
        if (apiOrigin === origin || apiOrigin !== defaultApiOrigin) throw error;
        // Deployment layouts need not expose the workspace's local proxy.
        response = await fetch(new URL(endpoint, origin), { signal: AbortSignal.timeout(6000) });
      }
      if (response.status === 404) return { status: 404, tags: tags({ title: 'Game not found | Probable', description: 'This matchup is unavailable.', path: '/', index: false }) };
      if (!response.ok) throw new Error(`Game lookup failed: ${response.status}`);
      const game = await response.json();
      const away = game?.matchup?.away?.name;
      const home = game?.matchup?.home?.name;
      if (game?.gameId !== gameId || typeof away !== 'string' || typeof home !== 'string') throw new Error('Incomplete game identity');
      const title = `${away} at ${home} | Probable`;
      const description = `View the ${away} at ${home} matchup, schedule and available saved model evidence. Predictions and market comparisons appear only when eligible data exists.`;
      const startDate = typeof game.kickoffTime === 'string' && Number.isFinite(Date.parse(game.kickoffTime)) ? game.kickoffTime : null;
      const event = startDate ? [{
        '@type': 'SportsEvent', name: `${away} at ${home}`, sport: 'American football', startDate, url: url(normalized),
        homeTeam: { '@type': 'SportsTeam', name: home }, awayTeam: { '@type': 'SportsTeam', name: away },
        ...(typeof game.venue === 'string' && game.venue ? { location: { '@type': 'Place', name: game.venue } } : {}),
        eventStatus: game.gameState === 'postponed' ? 'https://schema.org/EventPostponed' : game.gameState === 'cancelled' ? 'https://schema.org/EventCancelled' : 'https://schema.org/EventScheduled',
      }] : [];
      return { status: 200, tags: tags({ title, description, path: normalized, index: true, extra: event }), body: prerenderBody({ path: normalized, kind: 'game', title, description, now, game }) };
    } catch {
      // A provider outage must not advertise an unverified game as a real result.
      return { status: 503, tags: tags({ title: 'Game detail unavailable | Probable', description: 'Game identity could not be verified right now.', path: '/', index: false }) };
    }
  }
  if (isAppRoute(normalized)) {
    return { status: 200, tags: tags({ title: 'Probable | Private or unavailable page', description: 'This page is not included in public search results.', path: '/', index: false }) };
  }
  // Anything else is a real 404 (not a soft one); the app still renders its not-found page.
  const notFound = { title: 'Page not found | Probable', description: 'This page doesn’t exist. Try this week’s picks, the game lines or the record.' };
  return { status: 404, tags: tags({ ...notFound, path: '/', index: false }), body: prerenderBody({ path: normalized, ...notFound, now }) };
}

export function injectMetadata(html, metadata) {
  const withTags = html.replace('<!-- GRIDLINE_META -->', metadata.tags);
  return metadata.body ? withTags.replace('<div id="root"></div>', `<div id="root">${metadata.body}</div>`) : withTags;
}