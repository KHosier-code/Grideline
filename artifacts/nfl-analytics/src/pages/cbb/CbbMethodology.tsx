import { Link } from 'wouter';
import { useCbbAccess } from '@/lib/sports';
import './cbb.css';

export default function CbbMethodology() {
  const { picks } = useCbbAccess();
  return <div className="gl-page cbb-prose">
    <header className="gl-hero">
      <div>
        <p className="gl-label">College basketball</p>
        <h1 className="gl-title">How it <span>works</span></h1>
        <p className="gl-lede">What goes into our college basketball lines, how we tested them, and what we can and can&apos;t claim yet.</p>
      </div>
    </header>

    <section className="gl-card">
      <h2>The ratings</h2>
      <p>Every Division I team gets three numbers from its box scores: points scored per 100 possessions, points allowed per 100 possessions, and possessions per game. They&apos;re adjusted for every opponent the team has played and for home court, with recent games counting more.</p>
      <p>Before a team has played much, its ratings lean on last season. How much depends on how much of last season&apos;s production is back, and on what transfers bring in from their old teams. A team that kept its starters keeps more of last year&apos;s rating than one that rebuilt through the portal.</p>
      <p>If a player sat out his team&apos;s last game, we assume he&apos;s still out: the team loses about 0.6 points of margin for every 10% of its season production that&apos;s missing.</p>
      <p>Our line for a game is each offense against the other&apos;s defense, times the possessions we expect, plus home court (about 3 points) unless the game is on a neutral floor.</p>
    </section>

    <section className="gl-card">
      <h2>How we tested it</h2>
      <p>We picked the model&apos;s settings on the 2020-21 to 2022-23 seasons, then tested it untouched on the next three: 17,290 games, each predicted using only games played before it.</p>
      <ul>
        <li>Our line missed the final margin by 9.0 points on average. The closing sportsbook line missed by 8.8.</li>
        <li>Against closing lines, our side won 50.4% of the time: no edge. That held in every season, conference tier and month we checked, and a search over 590 betting rules on earlier seasons found nothing that held up on later ones.</li>
        <li>Against 2025-26 opening lines (the only season we have openers for), games where we disagreed by 2–6 points won 52.0%, below break-even and within chance. The line then moved our way about 2.5 times as often as against us, so the model knows some of what sharp bettors know, just not enough to beat the price.</li>
        <li>Disagreements of 6+ points against openers won 74%, but those openers then moved about 8 points toward us on average: mostly stale or mistaken lines that books fixed fast, so we don&apos;t count on them.</li>
      </ul>
      <p>Break-even at standard −110 pricing is 52.4%, so the honest summary is: no proven edge against the spread. Totals showed no edge at all, so we show our total but don&apos;t pick them.</p>
    </section>

    {!picks && <section className="gl-card">
      <h2>Why we don&apos;t publish college picks</h2>
      <p>We tracked a daily card in private from November 2: up to 5 games a day where our line disagreed with the morning spread by 2 to 6 points, locked before tip-off and graded at that line. Through November 26 it went 43–57 against the spread (43%), well under the 52.4% needed to break even. The bigger our disagreement, the worse it did, which usually means the betting market knows something the ratings don&apos;t: injuries, lineups and early-season roster changes.</p>
      <p>That matches the testing above: no edge against closing lines. So we publish the ratings, which are a good read on how strong every team is, and not picks against the spread. The ratings will also power our bracket pool tool in March.</p>
      <p><Link href="/cbb/ratings" className="gl-link">Power ratings</Link></p>
    </section>}

    {picks && <section className="gl-card">
      <h2>Picks and the record</h2>
      <p>Each morning, the first update after 7 AM Eastern sets the day&apos;s card: up to 5 games where our line disagrees most with the current spread, between 2 and 6 points. (Bigger gaps were usually stale or mistaken lines in testing.) Those picks lock at the line shown then and are the only ones graded. Later updates can&apos;t change the card, add to it after the fact or remove a pick. Other games where we disagree show on the board as leans and are never counted.</p>
      <p>Lines and scores come from ESPN (DraftKings or ESPN BET, whichever ESPN shows). Your sportsbook&apos;s number may differ, so check it before you bet.</p>
      <p><Link href="/cbb" className="gl-link">Today&apos;s games</Link> · <Link href="/cbb/ratings" className="gl-link">Power ratings</Link></p>
    </section>}
  </div>;
}
