import { isBowlsPublic, isCbbPicksPublic, isCbbPublic } from '../../lib/launch/sports-launch.mjs';

// Server-rendered first paint for public pages: the site shell, each page's
// heading and introduction, and (where the API answered) the same live list the
// page shows. Crawlers and link previews that don't run JavaScript read it, and
// visitors see the page's heading before the app loads. React replaces all of
// it on its first render, so the wording here must match what the page renders.
// Nothing is invented: lists come from the same public API the page reads, and
// are left out when the API didn't answer.

const escape = value => String(value ?? '').replace(/[&<>"']/g, char => ({
  '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
})[char]);

/** "D.J. Moore Jr." -> "dj-moore-jr". Same as src/lib/player-slug.ts and the API. */
export function playerSlug(name) {
  return String(name).normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
    .replace(/['’.]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}

const TEAM_NAMES = {
  ARI: 'Cardinals', ATL: 'Falcons', BAL: 'Ravens', BUF: 'Bills', CAR: 'Panthers', CHI: 'Bears', CIN: 'Bengals',
  CLE: 'Browns', DAL: 'Cowboys', DEN: 'Broncos', DET: 'Lions', GB: 'Packers', HOU: 'Texans', IND: 'Colts',
  JAX: 'Jaguars', KC: 'Chiefs', LV: 'Raiders', LAC: 'Chargers', LA: 'Rams', LAR: 'Rams', MIA: 'Dolphins',
  MIN: 'Vikings', NE: 'Patriots', NO: 'Saints', NYG: 'Giants', NYJ: 'Jets', PHI: 'Eagles', PIT: 'Steelers',
  SF: '49ers', SEA: 'Seahawks', TB: 'Buccaneers', TEN: 'Titans', WAS: 'Commanders', WSH: 'Commanders',
};
const teamName = code => TEAM_NAMES[String(code).toUpperCase()] ?? code;
const pct = value => `${Math.round(value * 100)}%`;
const signed = value => `${value > 0 ? '+' : value < 0 ? '−' : ''}${Math.abs(value).toFixed(1)}`;
const price = value => value > 0 ? `+${value}` : String(value);
const eastern = (iso, options) => new Date(iso).toLocaleString('en-US', { timeZone: 'America/New_York', ...options });
const kickoffText = iso => iso && Number.isFinite(Date.parse(iso))
  ? `${eastern(iso, { weekday: 'short', month: 'short', day: 'numeric' })}, ${eastern(iso, { hour: 'numeric', minute: '2-digit' })} ET` : null;

const nflNav = [
  ['NFL picks', [['/nfl', 'This week'], ['/touchdowns', 'TD Picks'], ['/games', 'Game lines'], ['/pickem', 'Pool Picks'], ['/performance', 'NFL Record']]],
  ['How we grade', [['/methodology', 'How it works'], ['/receipts', 'Receipts']]],
  ['More NFL research', [['/power-ratings', 'Power Ratings'], ['/qb-rankings', 'QB Rankings'], ['/teams', 'Team Charts'], ['/usage', 'Player Usage'],
    ['/matchups', 'Matchups'], ['/defense-vs-position', 'Defense vs Position'], ['/red-zone', 'Red Zone']]],
];
const cbbNav = now => [['College basketball', [
  ...(isCbbPicksPublic(now) ? [['/cbb', "Today's games"]] : []),
  ['/cbb/ratings', 'Power Ratings'],
  ...(isCbbPicksPublic(now) ? [['/cbb/record', 'College Record']] : []),
  ['/cbb/how-it-works', 'How it works'],
]]];

function navGroups(sport, now) {
  const pools = isBowlsPublic(now) ? [['Pools', [['/pools/bowls', 'Bowl Pool Picks']]]] : [];
  if (sport === 'cbb') return [...cbbNav(now), ...pools];
  if (sport === 'home' && isCbbPublic(now)) return [nflNav[0], ...pools, ...cbbNav(now), ...nflNav.slice(1)];
  return [nflNav[0], ...pools, ...nflNav.slice(1)];
}

const link = (href, label, current) => `<a href="${escape(href)}"${current === href ? ' aria-current="page"' : ''}>${escape(label)}</a>`;

/** A ranked list in the home card style: rank, name with a detail line, a number on the right. */
function rowList(rows) {
  return `<ol class="gl-sport-list">${rows.map((row, index) => `<li><a href="${escape(row.href)}" class="gl-sport-row">`
    + `<span class="gl-sport-rank">${index + 1}</span>`
    + `<span class="gl-sport-main"><b>${escape(row.name)}</b><small>${escape(row.detail)}</small></span>`
    + `<span class="gl-sport-num"><b>${escape(row.value)}</b><small>${escape(row.unit)}</small></span></a></li>`).join('')}</ol>`;
}

const card = (title, body, more) => `<section class="gl-card gl-sport-card"><header class="gl-sport-card-head"><div><h2>${escape(title)}</h2></div>`
  + `${more ? `<div class="gl-sport-card-side">${link(more[0], `${more[1]} ›`).replace('<a ', '<a class="gl-link" ')}</div>` : ''}</header>${body}</section>`;

const prose = sections => `<div class="gl-prose">${sections.map(([title, ...paragraphs]) =>
  `<section class="gl-card"><h2>${escape(title)}</h2>${paragraphs.map(text => `<p>${escape(text)}</p>`).join('')}</section>`).join('')}</div>`;

function tdRows(picks, limit) {
  return picks.slice(0, limit).map(pick => ({
    href: `/td/${playerSlug(pick.name)}`, name: pick.name,
    detail: `${pick.position} · ${pick.team} ${pick.isHome ? 'vs' : 'at'} ${pick.opponent}`,
    value: pct(pick.probability), unit: 'chance',
  }));
}

const upcoming = (picks, now) => (picks ?? []).filter(pick => !pick.kickoff || Date.parse(pick.kickoff) > now);

function tdCard(data, now, limit, title) {
  const picks = data?.status === 'available' ? upcoming(data.picks, now) : [];
  if (!picks.length) return '';
  return card(title, `<h3 class="gl-label">Top anytime TD picks</h3>${rowList(tdRows(picks, limit))}`, ['/touchdowns', 'All TD picks']);
}

function ratingsTable(data) {
  const teams = data?.status === 'available' ? data.teams ?? [] : [];
  if (!teams.length) return '';
  return `<div class="gl-card gl-table-wrap"><table class="gl-table"><thead><tr><th scope="col">Rank</th><th scope="col">Team</th><th scope="col">Rating</th><th scope="col">Offense</th><th scope="col">Defense</th><th scope="col">Quarterback</th></tr></thead><tbody>`
    + teams.map(team => `<tr><td>${escape(team.ratingRank)}</td><td><b>${escape(teamName(team.team))}</b>${team.record ? ` <small>${escape(`${team.record.wins}-${team.record.losses}${team.record.ties ? `-${team.record.ties}` : ''}`)}</small>` : ''}</td>`
      + `<td>${escape(signed(team.rating))}</td><td>${escape(signed(team.offense))}</td><td>${escape(signed(team.defense))}</td><td>${escape(team.qbName ?? '—')}</td></tr>`).join('')
    + '</tbody></table></div>';
}

function cbbTable(data, limit) {
  const teams = data?.status === 'available' ? [...(data.report?.teams ?? [])].sort((a, b) => a.rank - b.rank).slice(0, limit) : [];
  if (!teams.length) return '';
  return `<div class="gl-card gl-table-wrap"><table class="gl-table"><caption class="gl-table-caption">Top ${teams.length}</caption><thead><tr><th scope="col">Rank</th><th scope="col">Team</th><th scope="col">Record</th><th scope="col">Net per 100</th></tr></thead><tbody>`
    + teams.map(team => `<tr><td>${escape(team.rank)}</td><td><b>${escape(team.name ?? team.short)}</b></td><td>${escape(`${team.wins}-${team.losses}`)}</td><td>${escape(signed(team.net))}</td></tr>`).join('')
    + '</tbody></table></div>';
}

function gamesList(data) {
  const games = data?.status === 'available' ? data.games ?? [] : [];
  if (!games.length) return '';
  const week = games[0];
  return card(`Week ${week.week} games`, `<ul class="gl-sport-list">${games.map(game => {
    const score = game.finalScore ? `Final ${game.matchup.away.abbreviation} ${game.finalScore.away}, ${game.matchup.home.abbreviation} ${game.finalScore.home}` : kickoffText(game.kickoffTime) ?? game.gameStatus;
    return `<li><a href="/games/${encodeURIComponent(game.gameId)}" class="gl-sport-row"><span class="gl-sport-rank"></span><span class="gl-sport-main"><b>${escape(`${game.matchup.away.name} at ${game.matchup.home.name}`)}</b><small>${escape(score)}</small></span><span class="gl-sport-num"></span></a></li>`;
  }).join('')}</ul>`);
}

/** Heading, introduction and body for each public page. */
function pageContent(path, ctx) {
  const { now, data = {}, title, description } = ctx;
  const td = data.touchdowns?.status === 'available' ? data.touchdowns : null;
  const weekLabel = (fallback) => td?.season && td?.week ? `${td.season} season · Week ${td.week}` : fallback;
  switch (path) {
    case '/': {
      const lede = isCbbPublic(now) && isCbbPicksPublic(now)
        ? 'NFL and college basketball, each with its own model and its own public record. Every pick is timestamped before kickoff or tip-off.'
        : isCbbPublic(now)
          ? 'Anytime touchdown chances and a projected score for every NFL game, plus power ratings for every college basketball team. Every NFL pick is timestamped before kickoff.'
          : 'Anytime touchdown chances and a projected score for every NFL game, from play-by-play data. Every pick is timestamped before kickoff.';
      return {
        label: eastern(now, { weekday: 'long', month: 'long', day: 'numeric' }),
        h1: ['Today’s best picks, ', 'priced against the books.'], lede,
        actions: `<div class="gl-hero-actions">${link('/touchdowns', 'This week’s TD picks').replace('<a ', '<a class="button button-primary" ')}${link('/performance', 'See our record').replace('<a ', '<a class="button button-subtle" ')}</div>`,
        body: `<div class="gl-sport-cards${isCbbPublic(now) ? '' : ' single'}">${tdCard(td, now, 3, td?.week ? `NFL · Week ${td.week}` : 'NFL')}${isCbbPublic(now) ? card('College Basketball · Power Ratings', cbbTable(data.cbb, 8), ['/cbb/ratings', 'All teams']) : ''}</div>`
          // Same wording as TrustRow in src/pages/consumer/Home.tsx.
          + '<section class="gl-trust" aria-label="How we keep score">'
          + `<div><b>Timestamped before kickoff</b><p>Every pick is saved before the game starts and never edited afterward.</p>${link('/receipts', 'See the receipts ›').replace('<a ', '<a class="gl-link" ')}</div>`
          + `<div><b>Graded in public</b><p>Wins and losses alike, every week, on the record page.</p>${link('/performance', 'NFL record ›').replace('<a ', '<a class="gl-link" ')}</div>`
          + `<div><b>Honest about the limits</b><p>We show where a model hasn’t beaten the betting line, not just where it has.</p>${link('/methodology', 'How it works ›').replace('<a ', '<a class="gl-link" ')}</div>`
          + '</section>',
      };
    }
    case '/nfl': return {
      label: weekLabel('NFL picks'), h1: ['Who’s likely to score, ', 'priced against the books.'],
      lede: 'Anytime touchdown chances for every player and a projected score for every game, from NFL play-by-play data. Every pick is timestamped before kickoff.',
      body: tdCard(td, now, 10, 'This week’s touchdown picks'),
    };
    case '/touchdowns': return {
      label: weekLabel('Anytime touchdown'), h1: ['Touchdown ', 'picks'],
      lede: 'The chance each player scores a rushing or receiving touchdown this week. The ranking weighs how often the ball comes their way, their role near the goal line, how many points Vegas expects their team to score, and the defense they face.',
      body: td && td.picks?.length ? card(`Week ${td.week} anytime TD board`, rowList(tdRows(td.picks, 25))) : '',
    };
    case '/pickem': return {
      label: 'Pool Picks', h1: ['Pool ', 'Picks'],
      lede: 'Every game ranked for your office pool: straight-up winners from surest thing to coin flip, plus our side of every spread and total.',
    };
    case '/power-ratings': return {
      label: data.ratings?.season ? `${data.ratings.season} season · before week ${data.ratings.week}` : 'Power ratings', h1: ['Power ', 'Ratings'],
      lede: 'Every team ranked 1–32 by how many points better or worse it is than an average NFL team on a neutral field, with its current starting quarterback. Built from every play this season and last, weighted toward recent games.',
      body: ratingsTable(data.ratings),
    };
    case '/qb-rankings': return {
      label: 'Quarterbacks', h1: ['QB ', 'Rankings'],
      lede: 'Every team’s expected starting quarterback, ranked by value per dropback (EPA), with recent games weighted most. New and backup starters begin near backup level until they build a sample.',
    };
    case '/games': return {
      label: 'Games', h1: ['Every ', 'game'],
      lede: 'Our projected score and line for every game next to the sportsbook’s, with final scores once games are played. Pick any week this season or past seasons.',
      body: gamesList(data.dashboard),
    };
    case '/teams': return { label: 'Team charts', h1: ['The league, in context.', ''], lede: 'See where each team stands on both sides of the ball. Every point is backed by final-game play data, not a projection.' };
    case '/usage': return { label: 'Player usage', h1: ['Player ', 'Usage'], lede: 'Who gets the ball. Each team’s targets, carries and red-zone looks, and how those shares are trending week to week.' };
    case '/red-zone': return { label: 'Red zone', h1: ['Red ', 'Zone'], lede: 'Which offenses get inside the 20 and finish with touchdowns, which defenses hold, and the players who get the ball when it matters most.' };
    case '/matchups': return { label: 'Matchups', h1: ['Match', 'ups'], lede: 'How every offense and defense actually plays: who brings pressure, who blitzes, who gives up big plays, who misses tackles, and which defenses teams avoid running or throwing on.' };
    case '/defense-vs-position': return { label: 'Defense vs position', h1: ['Defense vs ', 'Position'], lede: 'What every defense gives up to quarterbacks, running backs, receivers and tight ends. Rank 1 allows the most, so green marks the matchups to target.' };
    case '/methodology': return {
      label: 'How it works', h1: ['How Probable ', 'picks'],
      lede: 'What goes into our touchdown picks and game projections, how we test them, and what the tests say.',
      body: prose([
        ['Where the data comes from', 'Every number starts with public NFL play-by-play data from the nflverse project: every snap since 2019, who got the ball, where on the field, and what it was worth. We add weekly rosters, the official injury report and each game’s scheduled starting quarterback. Sportsbook lines come from DraftKings and FanDuel.'],
        ['Touchdown picks', 'For every quarterback, running back, receiver and tight end, we estimate the chance they score a rushing or receiving touchdown. Passing touchdowns don’t count. The model looks at volume, red-zone role, how many points Vegas expects the team to score, the matchup and the player’s track record.'],
        ['Game projections', 'Each game’s projected score comes from team offense and defense efficiency from every play this season and last, weighted toward recent games, then adjusted for the starting quarterback, rest, home field, division games, weather and roof.'],
        ['How picks are graded', 'Each game and player uses the last projection we published before kickoff. Updates made after a game starts never count.'],
        ['What we don’t claim', 'A projection isn’t a guarantee, and a model that tested well can still have a bad week. Nothing here is betting advice.'],
      ]),
    };
    case '/performance': return {
      label: 'Model performance', h1: ['How the models ', 'perform'],
      lede: 'Every season below was predicted by a model trained only on earlier seasons, then graded against what happened and against the Vegas closing line. This season’s picks are graded as games finish.',
    };
    case '/receipts': return {
      label: 'Receipts', h1: ['Every pick, ', 'locked before kickoff'],
      lede: 'Each projection and touchdown pick below is the version our site received before the game started, stamped with the time it arrived. We never edit them afterward, and every run is also saved to a public GitHub branch with its own timestamp, so you can check we posted it first. Wins and losses are graded automatically from final scores.',
    };
    case '/cbb/ratings': return {
      label: 'College basketball', h1: ['College ', 'Power Ratings'],
      lede: 'Every Division I team ranked by how many points per 100 possessions better or worse it is than an average team, adjusted for opponents and home court.',
      body: cbbTable(data.cbb, 25),
    };
    case '/cbb/how-it-works': return { label: 'College basketball', h1: ['How it ', 'works'], lede: 'What goes into our college basketball lines, how we tested them, and what we can and can’t claim yet.' };
    case '/pools/bowls': return {
      label: 'College football bowl pools', h1: ['Bowl pool picks, ', 'built to win your pool.'],
      lede: 'Most people in a bowl pool pick with their heart. This sheet picks with the betting market, then adds a few upsets only where they raise your chance of finishing first. Tell us how your pool works and we’ll build the sheet.',
    };
    default: return { label: 'Probable', h1: [title.replace(/ \| Probable$/, ''), ''], lede: description };
  }
}

function playerContent(player, now) {
  const pick = player.pick;
  const rows = [
    ['Chance to score', pick ? pct(pick.probability) : '—'],
    ['Fair odds', pick ? price(pick.fairOdds) : '—'],
    ...(pick?.bookOdds ? [['Best book price', `${price(pick.bookOdds.price)} (${pick.bookOdds.book})`]] : []),
  ];
  const history = (player.history ?? []).filter(item => item.week !== player.week || !pick);
  return {
    label: `${player.season} · Week ${player.week} · Anytime touchdown`,
    h1: [`Will ${player.name} score a touchdown `, 'this week?'],
    lede: pick
      ? `${player.team} ${player.position} · ${pick.isHome ? 'vs' : 'at'} ${pick.opponent}${kickoffText(pick.kickoff) ? ` · ${kickoffText(pick.kickoff)}` : ''}. Our chance: ${pct(pick.probability)}, #${pick.rank} of ${player.boardSize} players this week.`
      : `${player.name} isn’t on this week’s touchdown board, usually because of a bye, an injury or a small role. Their earlier weeks are below.`,
    body: (pick ? `<div class="gl-card gl-table-wrap"><table class="gl-table"><tbody>${rows.map(([key, value]) => `<tr><th scope="row">${escape(key)}</th><td>${escape(value)}</td></tr>`).join('')}</tbody></table></div>` : '')
      + (history.length ? `<div class="gl-card gl-table-wrap"><table class="gl-table"><caption class="gl-table-caption">Earlier weeks on our board</caption><thead><tr><th scope="col">Week</th><th scope="col">Opponent</th><th scope="col">Our chance</th><th scope="col">Result</th></tr></thead><tbody>`
        + history.map(item => `<tr><td>${escape(item.week)}</td><td>${escape(`${item.isHome ? 'vs' : 'at'} ${item.opponent}`)}</td><td>${escape(pct(item.probability))}</td><td>${item.scored === null ? 'Not graded' : item.scored ? 'Scored' : 'No TD'}</td></tr>`).join('')
        + '</tbody></table></div>' : '')
      + `<p class="gl-sport-empty">${link('/touchdowns', 'See every anytime TD pick this week ›')}</p>`,
  };
}

function gameContent(game) {
  const away = game.matchup.away.name;
  const home = game.matchup.home.name;
  const when = kickoffText(game.kickoffTime);
  return {
    label: `${game.season} Week ${game.week}${when ? ` · ${when}` : ''}${game.venue ? ` · ${game.venue}` : ''}`,
    h1: [`${away} at ${home}`, ''],
    lede: game.finalScore ? `Final: ${game.matchup.away.abbreviation} ${game.finalScore.away}, ${game.matchup.home.abbreviation} ${game.finalScore.home}` : 'Our projected score and line next to the sportsbook’s, the matchup and the players to watch, once the data for this game is in.',
    body: `<p class="gl-sport-empty">${link('/games', 'All games this week ›')}</p>`,
  };
}

/**
 * The HTML that goes inside #root for a public page. `kind` picks the page
 * family; `data` holds whatever public API answers were available.
 */
export function prerenderBody({ path, kind = 'page', title, description, now = Date.now(), data = {}, player = null, game = null }) {
  const sport = path === '/' ? 'home' : path === '/cbb' || path.startsWith('/cbb/') ? 'cbb' : 'nfl';
  const tabs = isCbbPublic(now);
  const content = kind === 'player' && player ? playerContent(player, now)
    : kind === 'game' && game ? gameContent(game)
      : pageContent(path, { now, data, title, description });
  const groups = navGroups(sport, now);
  const nav = groups.map(([label, items]) => `<div class="gl-side-group"><p class="gl-side-label">${escape(label)}</p>${items.map(([href, text]) => link(href, text, path)).join('')}</div>`).join('');
  const brand = cls => `<a href="/" class="${cls}"><img src="/logo-icon.svg" alt="" width="28" height="28" />probable</a>`;
  const cbbHome = isCbbPicksPublic(now) ? '/cbb' : '/cbb/ratings';
  const sportTabs = tabs ? `<nav class="gl-sport-tabs" aria-label="Sport">${[['home', '/', 'Home', 'Home'], ['nfl', '/nfl', 'NFL', 'NFL'], ['cbb', cbbHome, 'College Basketball', 'College']]
    .map(([key, href, long, short]) => `<a href="${href}" data-tab="${key}"${sport === key ? ' aria-current="page"' : ''}><span class="gl-tab-long">${long}</span><span class="gl-tab-short">${short}</span></a>`).join('')}</nav>` : '';
  const [plain, accent] = content.h1;
  const allLinks = groups.flatMap(([, items]) => items);
  return `<div class="consumer-shell gl-app${tabs ? ' has-sport-tabs' : ''}" data-sport="${sport}" data-prerendered="">`
    + `<aside class="gl-sidebar">${brand('gl-brand')}<nav class="gl-side-nav" aria-label="Primary navigation">${nav}</nav></aside>`
    + '<div class="gl-main-col"><header class="gl-crumbbar">'
    + '<a class="gl-icon-button gl-menu-toggle" href="#site-links" aria-label="Site links"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/></svg></a>'
    + `${brand('gl-brand gl-brand-mobile')}<ol class="gl-crumbs" aria-label="Breadcrumb"><li><a href="/">Probable</a></li></ol>${sportTabs}</header>`
    + '<main class="gl-shell-main"><div class="gl-page"><header class="gl-hero"><div>'
    + `<p class="gl-label">${escape(content.label)}</p><h1 class="gl-title">${escape(plain)}${accent ? `<span>${escape(accent)}</span>` : ''}</h1>`
    + `<p class="gl-lede">${escape(content.lede)}</p>${content.actions ?? ''}</div></header>${content.body ?? ''}</div></main>`
    + '<footer class="gl-footer"><div class="gl-footer-inner">'
    + `<nav id="site-links" aria-label="Site links"><p><b>Explore</b>${allLinks.map(([href, text]) => link(href, text)).join(' · ')}</p></nav>`
    + '<p><b>Projections, not promises</b>Every number is a model estimate. Lines move, so check your sportsbook before betting.</p>'
    + '<p><b>Bet responsibly</b>21+ where sports betting is legal. If gambling stops being fun, call or text 1-800-GAMBLER.</p>'
    + '</div></footer></div></div>';
}
