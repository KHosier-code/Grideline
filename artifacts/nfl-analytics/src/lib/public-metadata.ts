import { useEffect } from 'react';
import { useLocation } from 'wouter';
import { isBowlsPublic, isCbbPicksPublic, isCbbPublic } from '@/lib/sports';

// Keep in sync with metadata.mjs (server-rendered tags for the same pages).
const pages: Record<string, [string, string]> = {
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
const cbbPages: Record<string, [string, string]> = {
  '/cbb': ['College Basketball Picks Today: Every D-I Game vs the Line | Probable', 'Our projected line for every Division I game today and tomorrow next to the sportsbook spread, with a pick wherever we disagree by 2+ points.'],
  '/cbb/ratings': ['College Basketball Power Ratings: Every D-I Team | Probable', 'Every Division I team ranked by points per 100 possessions better than average, with offense, defense, tempo, Four Factors and strength of schedule.'],
  '/cbb/record': ['College Basketball Picks Record | Probable', 'Every college basketball spread pick, saved before tip-off and graded at the line posted, tracked in public since November 2.'],
  '/cbb/how-it-works': ['How Our College Basketball Model Works | Probable', 'How Probable rates every Division I team, projects each game and decides when to make a college basketball spread pick.'],
};
// The home page covers both sports once college basketball is public.
const bothSportsHome: [string, string] = ['Probable | NFL and College Basketball Picks Priced Against the Books', 'Today\'s best NFL and college basketball picks next to the sportsbook line, each sport with its own model and its own public record.'];

const bowlsPages: Record<string, [string, string]> = {
  '/pools/bowls': ['Bowl Pool Picks 2026: A Sheet Built to Win Your Pool | Probable', 'Free bowl pool picks for confidence and straight-up pools, built from the betting market and how ESPN Bowl Mania players pick, with the upsets that raise your chance of finishing first.'],
};
const cbbRatingsPages: Record<string, [string, string]> = { '/cbb/ratings': cbbPages['/cbb/ratings'], '/cbb/how-it-works': cbbPages['/cbb/how-it-works'] };
const ratingsHome: [string, string] = ['Probable | NFL Picks and College Basketball Power Ratings', 'Free NFL touchdown picks and game projections priced against the books, plus power ratings for every Division I college basketball team.'];
const sportsPages = () => !isCbbPublic() ? pages
  : isCbbPicksPublic() ? { ...pages, '/': bothSportsHome, ...cbbPages }
  : { ...pages, '/': ratingsHome, ...cbbRatingsPages };
const publicPages = () => ({ ...sportsPages(), ...(isBowlsPublic() ? bowlsPages : {}) });

const setMeta = (selector: string, attribute: string, value: string) => {
  let element = document.head.querySelector<HTMLMetaElement>(selector);
  if (!element) {
    element = document.createElement('meta');
    const [key, name] = attribute === 'name' ? ['name', selector.match(/name="([^"]+)"/)?.[1]] : ['property', selector.match(/property="([^"]+)"/)?.[1]];
    if (name) element.setAttribute(key, name);
    document.head.appendChild(element);
  }
  element.setAttribute('content', value);
};

// App routes that exist but stay out of search; any other unknown address is a 404 (as in metadata.mjs).
const appRoutes = new Set(['/share', '/my-picks', '/saved-games', '/props', '/parlays', '/weekly-picks',
  '/cbb', '/cbb/record', '/cbb/ratings', '/cbb/how-it-works', '/pools/bowls', '/sign-in', '/sign-up', '/admin']);
const isAppRoute = (path: string) => appRoutes.has(path) || /^\/(admin|sign-in|sign-up)(\/|$)/.test(path) || /^\/(games|td)\/[^/]+$/.test(path);

export function setPublicMetadata(path: string, title: string, description: string, index = true) {
  const base = import.meta.env.BASE_URL.replace(/\/$/, '');
  const canonical = `${window.location.origin}${base}${path}`;
  // Home, This week and TD Picks preview this week's picks card, as the server sends them.
  const nflWeek = Math.floor((Date.now() - Date.UTC(2020, 0, 7, 12)) / (7 * 86_400_000));
  const image = path === '/' || path === '/nfl' || path === '/touchdowns'
    ? `${window.location.origin}/api/share/td-card.png?v=${nflWeek}`
    : `${window.location.origin}${base}/probable-share.png`;
  document.title = title;
  setMeta('meta[name="description"]', 'name', description);
  setMeta('meta[name="robots"]', 'name', index ? 'index, follow' : 'noindex, nofollow');
  for (const [name, content] of Object.entries({
    'og:title': title, 'og:description': description, 'og:image': image,
    'twitter:title': title, 'twitter:description': description, 'twitter:image': image,
  })) setMeta(`meta[${name.startsWith('og:') ? 'property' : 'name'}="${name}"]`, name.startsWith('og:') ? 'property' : 'name', content);
  let link = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (!index) link?.remove();
  else {
    if (!link) { link = document.createElement('link'); link.rel = 'canonical'; document.head.appendChild(link); }
    link.href = canonical;
  }
  if (index) setMeta('meta[property="og:url"]', 'property', canonical);
  else document.head.querySelector('meta[property="og:url"]')?.remove();
}

let firstPath: string | null = null;

export function useRouteMetadata() {
  const [location] = useLocation();
  useEffect(() => {
    const path = location.split('?')[0].replace(/\/$/, '') || '/';
    // The server's structured data describes the page it served; drop it once the visitor moves on.
    firstPath ??= path;
    if (path !== firstPath) document.head.querySelectorAll('script[type="application/ld+json"]').forEach(node => node.remove());
    const page = publicPages()[path];
    // Player pages set their own title and description once their data loads.
    if (path.startsWith('/td/')) return;
    if (page) setPublicMetadata(path, page[0], page[1]);
    else if (path === '/share') setPublicMetadata(path, 'Share This Week | Probable', 'This week\'s TD picks card, post and email.', false);
    else if (isAppRoute(path)) setPublicMetadata(path, 'Probable | Private or unavailable page', 'This page is not included in public search results.', false);
    else setPublicMetadata(path, 'Page not found | Probable', 'This page doesn’t exist. Try this week’s picks, the game lines or the record.', false);
  }, [location]);
}