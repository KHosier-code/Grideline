import { Link } from 'wouter';
import { CountUp } from '@/components/CountUp';
import { unitsShort, weeksText } from '@/components/TrackRecord';
import { CircleCheck, Crosshair, Target, Trophy } from 'lucide-react';
import type { ReactNode } from 'react';
import {
  getGetConsumerGameProjectionsQueryKey, getGetConsumerReplayQueryKey, getGetConsumerWatchAlertsQueryKey, useGetConsumerGameProjections,
  useGetConsumerReplay, useGetConsumerTouchdowns, useGetConsumerWatchAlerts,
  type ConsumerEarlyLinePicks, type ConsumerSpreadLocks, type ConsumerTouchdownBookComparison, type ConsumerWatchList,
} from '@workspace/api-client-react';
import { TeamLogo } from '@/components/TeamLogo';
import { bookShort } from '@/lib/line-shopping';
import { lineText, vegasLineText } from '@/lib/pick-sheet';
import { ConsumerLoading } from './consumer-ui';
import { TD_TEST } from '@/lib/td-testing';

const pct = (value: number, digits = 1) => `${(value * 100).toFixed(digits)}%`;
const num = (value: unknown) => typeof value === 'number' && Number.isFinite(value) ? value : null;

function SummaryCard({ title, icon, value, caption, rows }: {
  title: string; icon: ReactNode; value: string; caption: string; rows: Array<[string, ReactNode]>;
}) {
  return <div className="gl-card gl-summary-card">
    <div className="gl-summary-top"><span>{title}</span><span className="gl-summary-icon" aria-hidden="true">{icon}</span></div>
    <b><CountUp text={value} /></b>
    <p>{caption}</p>
    <dl>{rows.map(([label, content]) => <div key={label}><dt>{label}</dt><dd>{content}</dd></div>)}</dl>
  </div>;
}

function Delta({ value, unit, betterWhenLower = false }: { value: number | null; unit: string; betterWhenLower?: boolean }) {
  if (value === null) return <>—</>;
  const good = betterWhenLower ? value < 0 : value > 0;
  return <span className={good ? 'gl-good' : 'gl-bad'}>{value > 0 ? '+' : ''}{unit === '%' ? pct(value) : value.toFixed(2)}{unit === '%' ? '' : ` ${unit}`}</span>;
}

type ReplayWeek = {
  week: number;
  touchdowns: { hits: number; picks: Array<{ name: string; position: string; team: string; opponent: string; probability: number; scored: boolean }> };
  games: Array<{ home: string; away: string; homeScore: number; awayScore: number; pick: string; pickProbability: number; vegasFavorite: string | null; correct: boolean | null; favoriteCorrect: boolean | null }>;
  winners: { wins: number; losses: number };
  favorite: { wins: number; losses: number };
};
type Replay = { season: number; generatedAt: string; weeks: ReplayWeek[] };

function Mark({ ok }: { ok: boolean | null }) {
  if (ok === null) return <span className="gl-muted">Tie</span>;
  return <span className={ok ? 'gl-good' : 'gl-bad'} aria-label={ok ? 'Correct' : 'Wrong'}>{ok ? '✓' : '✗'}</span>;
}

function ReplaySection({ replay }: { replay: Replay }) {
  const hits = replay.weeks.reduce((sum, week) => sum + week.touchdowns.hits, 0);
  const picks = replay.weeks.reduce((sum, week) => sum + week.touchdowns.picks.length, 0);
  const wins = replay.weeks.reduce((sum, week) => sum + week.winners.wins, 0);
  const losses = replay.weeks.reduce((sum, week) => sum + week.winners.losses, 0);
  const favWins = replay.weeks.reduce((sum, week) => sum + week.favorite.wins, 0);
  const favLosses = replay.weeks.reduce((sum, week) => sum + week.favorite.losses, 0);
  const first = replay.weeks[0]?.week; const last = replay.weeks.at(-1)?.week;
  return <section className="gl-section" aria-labelledby="replayed">
    <div className="gl-section-head"><h2 id="replayed">{replay.season} weeks {first}–{last}, replayed</h2><p>Recreated after the games, not picks we posted at the time</p></div>
    <div className="gl-replay-banner">
      <b>Replayed, not live.</b> We launched these models after week {last}. To show how they would have done, we re-ran each earlier week using a model trained only on games played before that week. Replayed TD picks only include players who ended up playing, which flatters them a little. The live record above counts only picks posted before kickoff.
    </div>
    <div className="gl-record-grid">
      <div className="gl-card gl-record-card">
        <span className="gl-label">Touchdown top 10, replayed</span>
        <b><CountUp text={`${hits}/${picks}`} /></b><p>{pct(hits / Math.max(1, picks), 0)} scored. In testing from {TD_TEST.span} the weekly top 10 scored {pct(TD_TEST.topTen.rate)}.</p>
      </div>
      <div className="gl-card gl-record-card">
        <span className="gl-label">Game winners, replayed</span>
        <b><CountUp text={`${wins}–${losses}`} /></b><p>Taking every Vegas favorite went {favWins}–{favLosses} over the same games.</p>
      </div>
    </div>
    {replay.weeks.map(week => <details key={week.week} className="gl-card gl-replay-week">
      <summary>
        <b>Week {week.week}</b>
        <span>TD top 10: <strong>{week.touchdowns.hits}/10</strong></span>
        <span>Winners: <strong>{week.winners.wins}–{week.winners.losses}</strong> <small>(favorites {week.favorite.wins}–{week.favorite.losses})</small></span>
      </summary>
      <div className="gl-replay-grid">
        <table className="gl-table">
          <caption className="gl-table-caption">Touchdown top 10</caption>
          <thead><tr><th scope="col">#</th><th scope="col">Player</th><th scope="col">Chance</th><th scope="col">Scored</th></tr></thead>
          <tbody>{week.touchdowns.picks.map((pick, index) => <tr key={pick.name + pick.team}>
            <td>{index + 1}</td>
            <td><b>{pick.name}</b> <small className="gl-muted">{pick.position} · {pick.team} vs {pick.opponent}</small></td>
            <td>{pct(pick.probability, 0)}</td><td><Mark ok={pick.scored} /></td>
          </tr>)}</tbody>
        </table>
        <table className="gl-table">
          <caption className="gl-table-caption">Game winners</caption>
          <thead><tr><th scope="col">Game</th><th scope="col">Final</th><th scope="col">Our pick</th><th scope="col">Vegas favorite</th></tr></thead>
          <tbody>{week.games.map(game => <tr key={game.away + game.home}>
            <td>{game.away} at {game.home}</td>
            <td>{game.awayScore}–{game.homeScore}</td>
            <td><span className="gl-inline-team"><TeamLogo team={game.pick} size={18} />{game.pick} <small className="gl-muted">{pct(game.pickProbability, 0)}</small> <Mark ok={game.correct} /></span></td>
            <td>{game.vegasFavorite ? <span className="gl-inline-team">{game.vegasFavorite} <Mark ok={game.favoriteCorrect} /></span> : '—'}</td>
          </tr>)}</tbody>
        </table>
      </div>
    </details>)}
  </section>;
}

type Ats = 'win' | 'loss' | 'push' | null;
const recordText = (line: { wins: number; losses: number; pushes: number }) =>
  line.wins + line.losses ? `${line.wins}-${line.losses}${line.pushes ? `-${line.pushes}` : ''}` : '—';
const coverRate = (line: { wins: number; losses: number }) => (line.wins + line.losses ? pct(line.wins / (line.wins + line.losses)) : 'No games graded yet');

function Cover({ value }: { value: Ats }) {
  if (value === null) return <span className="gl-muted">—</span>;
  if (value === 'push') return <span className="gl-muted">Push</span>;
  return <Mark ok={value === 'win'} />;
}

/** The 4+ point opener gap, tracked live and graded at three numbers. Its back-test edge came from knowing the actual starting QB (research/game-model/README.md). */
const signedLine = (line: number) => (line > 0 ? `+${line}` : line === 0 ? 'PK' : `${line}`);
/** 0.524 -> "52.4%", 0.5 -> "50%". */
const ratePct = (rate: number) => `${(rate * 100).toFixed(1).replace(/\.0$/, '')}%`;

/** Early-line spread picks (testing): 4+ points off Monday morning's line, graded at that line. */
function EarlyLineSection({ early }: { early: ConsumerEarlyLinePicks }) {
  const picks = [...early.games].reverse();
  const clvGames = early.beatClose + early.lostClose + early.sameClose;
  const date = (iso: string) => new Date(iso).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  const posted = (iso: string) => new Date(iso).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' });
  return <section className="gl-section" id="early-line" aria-labelledby="early-line-head">
    <div className="gl-section-head"><h2 id="early-line-head">Early-line picks <span className="gl-pill small">Testing</span></h2>
      <p>Posted Monday morning when our number is {early.gap}+ points off the line, graded at that line</p></div>
    {early.stopped && <p className="gl-note gl-paused"><b>Stopped.</b> The first {early.stopAfter} picks won under {ratePct(early.stopRate)}, so we stopped making new ones, as the rule says.</p>}
    <div className="gl-record-grid">
      <div className="gl-card gl-record-card"><span className="gl-label">Record at the posted line</span><b>{recordText(early.record)}</b><p>{coverRate(early.record)}. Break-even at -110 is 52.4%.</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">Beat the closing line</span><b>{clvGames ? `${early.beatClose}/${clvGames}` : '—'}</b><p>How often the line moved toward our pick after we posted. The fastest honest sign of an edge, and still too few picks to judge.</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">In testing</span><b>Unproven</b><p>4+ point gaps went 62% in 2023–24 and 70% in 2025 at the opening line, but the rule came out of a search of thousands of filters, the test knew who actually started at quarterback, and it went 1–7 in 2026 through week 3. Treat it as a lead we are checking, not an expected win rate.</p></div>
    </div>
    <p className="gl-note">The rule, set before the first pick: our first projection after Monday 8 AM ET, compared with the DraftKings or FanDuel line captured closest to it. A pick needs a gap of {early.gap}+ points, and it&apos;s graded at that number, not the opener or the close. If the first {early.stopAfter} graded picks win under {ratePct(early.stopRate)}, we stop. Expect one to three a week.</p>
    <p className="gl-note">Two changes on December 3, 2026, both stricter, made before the {early.stopAfter}th graded pick. The stop line went from 50% to 52.4%, break-even at −110: we found that the back-test this rule came from knew who actually started at quarterback, and without that it broke even, so we expect these picks to break even at best. And from December 7, a pick is graded at the latest line captured at or before it posted (or the first one after, if there was none), so a line seen after posting can&apos;t set it. Earlier picks keep the rule they were posted under.</p>
    {picks.length > 0 ? <div className="gl-card gl-table-wrap">
      <table className="gl-table gl-watch-table">
        <thead><tr><th scope="col">Game</th><th scope="col">Pick<small>posted</small></th><th scope="col">Ours</th><th scope="col">Now<small>or the close</small></th><th scope="col">Result</th></tr></thead>
        <tbody>{picks.map(pick => {
          const team = pick.side === 'home' ? pick.homeTeam : pick.awayTeam;
          return <tr key={pick.gameId}>
            <td>{pick.awayTeam} at {pick.homeTeam} <small className="gl-muted">{date(pick.kickoff)}</small></td>
            <td><span className="gl-inline-team"><TeamLogo team={team} size={18} /><b>{team} {signedLine(pick.line)}</b></span>
              <small className="gl-muted"> {bookShort(pick.sportsbook)} · {posted(pick.postedAt)}</small></td>
            <td>{lineText(pick.gridlineMargin, pick.homeTeam, pick.awayTeam)}</td>
            <td>{signedLine(pick.currentLine)} {pick.clv ? <small className={pick.clv > 0 ? 'gl-good' : 'gl-bad'}>{pick.clv > 0 ? '+' : ''}{pick.clv}</small> : null}</td>
            <td>{pick.result ? <Cover value={pick.result as Ats} /> : <span className="gl-muted">{pick.started ? 'Live' : 'Upcoming'}</span>}</td>
          </tr>;
        })}</tbody>
      </table>
    </div> : <div className="gl-empty"><strong>The first early-line picks post Monday, October 19, around 9 AM ET.</strong>Only games where our number is {early.gap}+ points off the line qualify, so some weeks there may be none.</div>}
  </section>;
}

/** One spread pick per game, locked Saturday noon ET at the best number, graded at that number. */
function SpreadLocksSection({ locks }: { locks: ConsumerSpreadLocks }) {
  const picks = locks.games.filter(lock => lock.locked && lock.tier && lock.side && lock.line !== null).reverse();
  const clvGames = locks.beatClose + locks.lostClose + locks.sameClose;
  const date = (iso: string) => new Date(iso).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  return <section className="gl-section" id="spread-picks" aria-labelledby="spread-picks-head">
    <div className="gl-section-head"><h2 id="spread-picks-head">Spread picks</h2><p>Locked Saturday noon ET at the best DraftKings or FanDuel number, graded at that number</p></div>
    {locks.pausedFrom && <p className="gl-note gl-paused"><b>Paused after week 5.</b> Our first week of locked spread picks went 1–7, and a five-season test showed our gap to the closing line doesn&apos;t predict covers. So we stopped posting spread picks instead of asking you to trust them. They come back only if a rule beats the closing line in a published backtest at prices you could bet.{picks.length > 0 ? ' Every pick we made stays below.' : <> The sportsbook lines those picks were locked at did not survive our October database move, so we can&apos;t rebuild the table here. The projections they came from are in the <a href="https://github.com/KHosier-code/Grideline/tree/receipts/2026/week-05" className="gl-link" target="_blank" rel="noreferrer">public week 5 receipts</a>.</>}</p>}
    <div className="gl-record-grid">
      <div className="gl-card gl-record-card"><span className="gl-label">Plays · {locks.playThreshold}+ pts off Vegas</span><b>{recordText(locks.plays)}</b><p>{coverRate(locks.plays)}. Break-even at -110 is 52.4%.</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">Leans · {locks.leanThreshold}–{locks.playThreshold} pts</span><b>{recordText(locks.leans)}</b><p>{coverRate(locks.leans)}. In testing, small gaps hit about 51–53%: close to a coin flip.</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">Beat the closing line</span><b>{clvGames ? `${locks.beatClose}/${clvGames}` : '—'}</b><p>How often the line moved our way after we locked. The earliest sign of a real edge.</p></div>
    </div>
    {picks.length > 0 ? <div className="gl-card gl-table-wrap">
      <table className="gl-table gl-watch-table">
        <thead><tr><th scope="col">Game</th><th scope="col">Pick</th><th scope="col">Ours</th><th scope="col">Close<small>same book</small></th><th scope="col">Result</th></tr></thead>
        <tbody>{picks.map(lock => {
          const team = lock.side === 'home' ? lock.homeTeam : lock.awayTeam;
          return <tr key={lock.gameId}>
            <td>{lock.awayTeam} at {lock.homeTeam} <small className="gl-muted">{date(lock.kickoff)}</small></td>
            <td><span className="gl-inline-team"><TeamLogo team={team} size={18} /><b>{team} {signedLine(lock.line!)}</b></span>
              <small className="gl-muted"> {lock.tier === 'play' ? 'Play' : 'Lean'} · {lock.sportsbook ? bookShort(lock.sportsbook) : ''}</small></td>
            <td>{lineText(lock.gridlineMargin, lock.homeTeam, lock.awayTeam)}</td>
            <td>{lock.closeLine !== null ? <>{signedLine(lock.closeLine)} {lock.clv ? <small className={lock.clv > 0 ? 'gl-good' : 'gl-bad'}>{lock.clv > 0 ? '+' : ''}{lock.clv}</small> : null}</> : <span className="gl-muted">—</span>}</td>
            <td><Cover value={lock.result as Ats} /></td>
          </tr>;
        })}</tbody>
      </table>
    </div> : locks.pausedFrom ? null : <div className="gl-empty"><strong>The first spread picks lock Saturday at noon ET.</strong>Every game gets one: a play when our number is {locks.playThreshold}+ points off the best line, a lean at {locks.leanThreshold}+, no pick when we&apos;re closer than that. Once locked, a pick never changes.</div>}
  </section>;
}

function WatchListSection({ watch, topic }: { watch: ConsumerWatchList; topic: string | null }) {
  const moved = watch.movedToward + watch.movedAway;
  const date = (iso: string) => new Date(iso).toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
  return <section className="gl-section" id="watch-list" aria-labelledby="watch-list-head">
    <div className="gl-section-head"><h2 id="watch-list-head">Watch list</h2><p>Games where our line is {watch.threshold}+ points off the opening line</p></div>
    <div className="gl-replay-banner">
      <b>Tracked, not a pick.</b> Our first back-test had our side of these games covering the opening line 58.8% of the time (2021 through
      week 3 of 2026), but that test knew who actually started at quarterback, which the opener couldn&apos;t. Rerun with only the starter known
      on Monday, the same rule went 157-157 (50%) at the opener over 2021-2026. So we list them as they happen and grade each one at three
      numbers: the opener, the line when our projection went up (the one you could actually bet), and the close.
    </div>
    <div className="gl-record-grid gl-four">
      <div className="gl-card gl-record-card"><span className="gl-label">At the opener</span><b>{recordText(watch.atsOpen)}</b><p>{coverRate(watch.atsOpen)}</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">When we posted</span><b>{recordText(watch.atsPublished)}</b><p>{coverRate(watch.atsPublished)}. The honest record: the line you could bet when the game joined the list.</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">At the close</span><b>{recordText(watch.atsClose)}</b><p>{coverRate(watch.atsClose)}. Break-even at -110 is 52.4%.</p></div>
      <div className="gl-card gl-record-card"><span className="gl-label">Line moved our way</span><b>{moved ? `${watch.movedToward}/${moved}` : '—'}</b><p>Of {watch.flagged} {watch.flagged === 1 ? 'game' : 'games'} flagged, how often the line moved toward our side between the opener and kickoff. Most of that move happens before we post, so read the &quot;When we posted&quot; record instead.</p></div>
    </div>
    {watch.games.length > 0 ? <div className="gl-card gl-table-wrap">
      <table className="gl-table gl-watch-table">
        <thead><tr>
          <th scope="col">Game</th><th scope="col">Ours</th><th scope="col">Our side</th><th scope="col">Opener</th>
          <th scope="col">Posted<small>line when we flagged it</small></th><th scope="col">Now<small>or the close</small></th>
          <th scope="col">Moved<small>toward us</small></th><th scope="col">Covered<small>open · posted · close</small></th>
        </tr></thead>
        <tbody>{watch.games.map(game => {
          const side = game.side === 'home' ? game.homeTeam : game.awayTeam;
          return <tr key={game.gameId}>
            <td>{game.awayTeam} at {game.homeTeam} <small className="gl-muted">{date(game.kickoff)}</small></td>
            <td><b>{lineText(game.gridlineMargin, game.homeTeam, game.awayTeam)}</b></td>
            <td><span className="gl-inline-team"><TeamLogo team={side} size={18} />{side}</span></td>
            <td>{vegasLineText(game.openLine, game.homeTeam, game.awayTeam)} <small className="gl-muted">{bookShort(game.sportsbook)}</small></td>
            <td>{vegasLineText(game.publishedLine, game.homeTeam, game.awayTeam)}</td>
            <td>{vegasLineText(game.currentLine, game.homeTeam, game.awayTeam)}</td>
            <td><span className={game.movedToward > 0 ? 'gl-good' : game.movedToward < 0 ? 'gl-bad' : 'gl-muted'}>{game.movedToward > 0 ? '+' : ''}{game.movedToward}</span></td>
            <td>{game.started ? <><Cover value={game.atsOpen} /> · <Cover value={game.atsPublished} /> · <Cover value={game.atsClose} /></> : <span className="gl-muted">Upcoming</span>}</td>
          </tr>;
        })}</tbody>
      </table>
    </div> : <div className="gl-empty"><strong>No games on the list yet this season.</strong>Games join once the opening line and our projection are both in.</div>}
    <p className="gl-note">
      Get an alert when a game joins the list or its line moves a point or more:{' '}
      {topic && <>install the free <a href="https://ntfy.sh" target="_blank" rel="noreferrer">ntfy</a> app and subscribe to <a href={`https://ntfy.sh/${topic}`} target="_blank" rel="noreferrer"><b>{topic}</b></a>, or </>}
      add the <a href="/api/feeds/watch-list.xml">watch-list RSS feed</a> to any feed reader. Games usually join on Monday evening, once Sunday&apos;s results are in and next week&apos;s projections post.
    </p>
  </section>;
}

function BookComparisonCard({ comparison }: { comparison: ConsumerTouchdownBookComparison | undefined }) {
  const ready = comparison && comparison.players > 0 && comparison.modelBrier !== null && comparison.bookBrier !== null;
  return <div className="gl-card gl-record-card">
    <span className="gl-label">Touchdown model vs the books</span>
    {ready ? <>
      <b>{comparison.modelBrier! < comparison.bookBrier! ? 'Ahead' : comparison.modelBrier! > comparison.bookBrier! ? 'Behind' : 'Even'}</b>
      <p>On {comparison.players} graded players with a DraftKings or FanDuel price ({comparison.weeks} {comparison.weeks === 1 ? 'week' : 'weeks'}),
        we gave them {pct(comparison.modelAverage ?? 0, 0)} on average, the books&apos; prices (with their roughly {Math.round(comparison.hold * 100)}% cut removed)
        implied {pct(comparison.bookAverage ?? 0, 0)}, and {pct(comparison.scored / comparison.players, 0)} scored.
        Prediction error, lower is better: ours {comparison.modelBrier!.toFixed(3)}, the books {comparison.bookBrier!.toFixed(3)}.</p>
    </> : <><b>—</b><p>Appears once a week with saved DraftKings or FanDuel touchdown prices has been graded.</p></>}
  </div>;
}

export default function ConsumerPerformance() {
  const replayQuery = useGetConsumerReplay({ query: { queryKey: getGetConsumerReplayQueryKey(), staleTime: 5 * 60_000 } });
  const replay = replayQuery.data?.status === 'available' ? replayQuery.data.report as unknown as Replay : null;
  const touchdowns = useGetConsumerTouchdowns();
  const games = useGetConsumerGameProjections(undefined, { query: { queryKey: getGetConsumerGameProjectionsQueryKey() } });
  const alerts = useGetConsumerWatchAlerts(undefined, { query: { queryKey: getGetConsumerWatchAlertsQueryKey(), staleTime: 10 * 60_000 } });
  const td = touchdowns.data;
  const game = games.data;
  const e = game?.evaluation ?? {};
  const seasons = (e.seasons ?? []).filter(row => num(row.games) !== null);
  const winners = num(e.winnersModel);
  const favorite = num(e.winnersFavorite);
  const ats = num(e.atsRating);
  const miss = num(e.marginMissRating);
  const missLine = num(e.marginMissLine);
  const tdRecord = td?.record;
  const seasonWinners = game?.record;
  const decided = seasonWinners ? seasonWinners.wins + seasonWinners.losses : 0;
  const seasonFavorite = game?.favoriteRecord;
  const favoriteDecided = seasonFavorite ? seasonFavorite.wins + seasonFavorite.losses : 0;
  const clv = game?.lineValue;
  const moved = clv ? clv.movedToward + clv.movedAway : 0;
  const record = (line: { wins: number; losses: number; pushes: number }) =>
    line.wins + line.losses ? `${line.wins}-${line.losses}${line.pushes ? `-${line.pushes}` : ''} (${pct(line.wins / (line.wins + line.losses))})` : '—';

  return <div className="gl-page">
    <header className="gl-hero">
      <div>
        <p className="gl-label">Model performance</p>
        <h1 className="gl-title">How the models <span>perform</span></h1>
        <p className="gl-lede">Every season below was predicted by a model trained only on earlier seasons, then graded against what happened and against the Vegas closing line. This season&apos;s picks are graded as games finish.</p>
      </div>
    </header>

    {(games.isLoading || touchdowns.isLoading) && <ConsumerLoading label="Loading performance…" />}

    <div className="gl-summary-grid">
      <SummaryCard title="Touchdown picks" icon={<Trophy />} value={pct(TD_TEST.topTen.rate)}
        caption={`Each week's top 10 who scored in testing, ${TD_TEST.short}`}
        rows={[[`Break-even at about ${TD_TEST.topTenTypicalPrice}`, pct(TD_TEST.topTenBreakEven)],
          ['This season, top 10 at book prices', tdRecord && tdRecord.priced.picks > 0 ? `${unitsShort(tdRecord.priced.units)} on ${tdRecord.priced.picks} picks` : 'After the first priced week'],['This season, top 5', tdRecord && tdRecord.weeksGraded > 0 ? `${tdRecord.topFive.hits}/${tdRecord.topFive.picks}` : 'After the first graded week'],
          ['This season, top 10', tdRecord && tdRecord.weeksGraded > 0 ? `${tdRecord.topTenHits}/${tdRecord.topTenPicks}` : 'After the first graded week'],
          ['Value 5 (longer odds)', td?.valueRecord && td.valueRecord.picks > 0 ? `${td.valueRecord.hits}/${td.valueRecord.picks}, ${unitsShort(td.valueRecord.units)}` : 'After the first graded pick'],
          ['Ranking accuracy (AUC)', td?.evaluation.auc != null ? td.evaluation.auc.toFixed(3) : '—']]} />
      <SummaryCard title="Against the spread" icon={<Target />} value={ats !== null ? pct(ats) : '—'}
        caption="Taking our side of the Vegas closing line"
        rows={[['Break-even at -110', '52.4%'], ['Spread picks on the site', 'Off until we beat the line']]} />
      <SummaryCard title="Prediction error" icon={<Crosshair />} value={miss !== null ? miss.toFixed(2) : '—'}
        caption="Average miss on the final margin, in points"
        rows={[['Vegas closing line', missLine !== null ? missLine.toFixed(2) : '—'],
          ['Difference', <Delta key="m" value={miss !== null && missLine !== null ? miss - missLine : null} unit="pts" betterWhenLower />]]} />
      <SummaryCard title="Straight-up winners" icon={<CircleCheck />} value={winners !== null ? pct(winners) : '—'}
        caption={`For pick'em pools, ${typeof e.testedOn === 'string' ? '2021–2025' : 'in testing'}`}
        rows={[
          ['Always taking the Vegas favorite', favorite !== null ? pct(favorite) : '—'],
          ['Difference', <Delta key="d" value={winners !== null && favorite !== null ? winners - favorite : null} unit="%" />],
        ]} />
    </div>

    <section className="gl-section" aria-labelledby="this-season">
      <div className="gl-section-head"><h2 id="this-season">This season, live</h2><p>Picks posted before kickoff, graded as games finish{tdRecord && tdRecord.weeksGraded > 0 ? ` · ${weeksText(tdRecord.weeksGraded)} graded so far, so expect big swings` : ''}</p></div>
      <div className="gl-record-grid gl-four">
        <div className="gl-card gl-record-card">
          <span className="gl-label">TD picks, profit at book prices</span>
          {tdRecord && tdRecord.priced.picks > 0 ? <><b className={tdRecord.priced.units >= 0 ? 'gl-good' : 'gl-bad'}><CountUp text={unitsShort(tdRecord.priced.units)} /></b>
            <p>1 unit on each top-10 pick at the best DraftKings or FanDuel anytime-TD price we captured before kickoff. {tdRecord.priced.hits} of {tdRecord.priced.picks} priced picks scored.</p></>
            : <><b>—</b><p>Starts with the first graded week that has captured sportsbook prices.</p></>}
        </div>
        <div className="gl-card gl-record-card">
          <span className="gl-label">TD top 5 / top 10 that scored</span>
          {tdRecord && tdRecord.weeksGraded > 0 ? <><b><CountUp text={`${tdRecord.topFive.hits}/${tdRecord.topFive.picks}`} /></b>
            <p>Top 5: our probabilities expected {tdRecord.topFive.expectedHits.toFixed(1)}{tdRecord.topFive.priced.picks > 0 ? `, ${unitsShort(tdRecord.topFive.priced.units)} at book prices` : ''}.
              Top 10: {tdRecord.topTenHits}/{tdRecord.topTenPicks} ({tdRecord.expectedHits.toFixed(1)} expected). In testing from {TD_TEST.span} the top 5 scored {pct(TD_TEST.topFive.rate)} and the top 10 {pct(TD_TEST.topTen.rate)}. A few hits above or below the expected count is ordinary luck at this sample size; profit at book prices is the number that matters.</p></>
            : <><b>—</b><p>The first graded week appears after this week&apos;s games.</p></>}
        </div>
        <div className="gl-card gl-record-card">
          <span className="gl-label">Line moves from the opener</span>
          {clv && clv.leans > 0 ? <>
            <b>{moved ? <CountUp text={`${clv.movedToward}/${moved}`} /> : '—'}</b>
            <p>Times the line moved toward our number after we disagreed with the opener by {clv.threshold}+ points
              ({clv.leans} {clv.leans === 1 ? 'game' : 'games'}, {clv.unchanged} unchanged{clv.averageMove !== null ? `, average ${clv.averageMove > 0 ? '+' : ''}${clv.averageMove.toFixed(2)} pts` : ''}).
              Against the spread: {record(clv.atsOpen)} at the opener, {record(clv.atsClose)} at the close; 52.4% breaks even at -110.
              This counts from the opening line, days before we post, and our number knows things the opener didn&apos;t, such as who starts at quarterback, so it flatters us. Counted from when we actually posted: {game?.early && game.early.beatClose + game.early.lostClose + game.early.sameClose > 0
                ? `${game.early.beatClose} of ${game.early.beatClose + game.early.lostClose + game.early.sameClose} early-line picks` : 'no graded picks yet'}.</p>
          </> : <><b>—</b><p>Appears once we have an opening and closing line for games where we disagreed with the opener.</p></>}
        </div>
        <div className="gl-card gl-record-card">
          <span className="gl-label">Straight-up winners (pools)</span>
          {decided > 0 ? <><b><CountUp text={`${seasonWinners!.wins}–${seasonWinners!.losses}`} /></b><p>Useful for pick&apos;em pools, not betting: favorites can cost -300 or more.{favoriteDecided > 0
            ? ` The Vegas favorite went ${seasonFavorite!.wins}–${seasonFavorite!.losses} on the same games.` : ''}</p></>
            : <><b>—</b><p>The first graded games appear after this week&apos;s games.</p></>}
        </div>
      </div>
      <BookComparisonCard comparison={td?.bookComparison} />
      {(tdRecord?.weeks?.length ?? 0) > 0 && <div className="gl-card gl-table-wrap">
        <table className="gl-table">
          <thead><tr><th scope="col">Week</th><th scope="col">TD top 10 scored</th><th scope="col">Expected</th><th scope="col">TD profit at book prices</th><th scope="col">Straight-up winners</th></tr></thead>
          <tbody>{tdRecord!.weeks.map(week => {
            const games = game?.weeks.find(item => item.week === week.week);
            return <tr key={week.week}><td>Week {week.week}</td><td>{week.hits} of {week.picks}</td><td>{week.expectedHits.toFixed(1)}</td>
              <td className={week.pricedPicks ? (week.units >= 0 ? 'gl-good' : 'gl-bad') : ''}>{week.pricedPicks ? `${unitsShort(week.units)} (${week.pricedPicks} priced)` : 'No prices captured'}</td>
              <td>{games ? `${games.wins}-${games.losses}` : '—'}</td></tr>;
          })}</tbody>
        </table>
      </div>}
    </section>


    <section className="gl-section" aria-labelledby="season-detail">
      <div className="gl-section-head"><h2 id="season-detail">Season detail</h2><p>Game model, each season predicted before it was played</p></div>
      {seasons.length > 0 ? <div className="gl-card gl-table-wrap">
        <table className="gl-table gl-season-table">
          <thead><tr>
            <th scope="col">Season</th><th scope="col">Games</th><th scope="col">Winners</th><th scope="col">vs favorite</th>
            <th scope="col">Margin miss</th><th scope="col">vs Vegas</th><th scope="col">ATS vs close</th><th scope="col">Total miss</th><th scope="col">vs Vegas</th>
          </tr></thead>
          <tbody>{seasons.map(row => {
            const w = num(row.winners_model); const f = num(row.winners_favorite);
            const m = num(row.mae_rating); const ml = num(row.mae_line);
            const tm = num(row.total_miss_rating); const tl = num(row.total_miss_line);
            const aw = num(row.ats_wins) ?? 0; const al = num(row.ats_losses) ?? 0;
            return <tr key={String(row.season)}>
              <th scope="row">{String(row.season)}{(num(row.games) ?? 0) < 200 ? ' (so far)' : ''}</th>
              <td>{String(row.games)}</td>
              <td>{w !== null ? pct(w) : '—'}</td>
              <td><Delta value={w !== null && f !== null ? w - f : null} unit="%" /></td>
              <td>{m !== null ? m.toFixed(2) : '—'}</td>
              <td><Delta value={m !== null && ml !== null ? m - ml : null} unit="pts" betterWhenLower /></td>
              <td>{aw + al ? `${aw}-${al} (${pct(aw / (aw + al))})` : '—'}</td>
              <td>{tm !== null ? tm.toFixed(2) : '—'}</td>
              <td><Delta value={tm !== null && tl !== null ? tm - tl : null} unit="pts" betterWhenLower /></td>
            </tr>;
          })}</tbody>
        </table>
      </div> : <div className="gl-empty"><strong>Season results appear after the next model run.</strong></div>}
    </section>


    <p className="gl-note">Every pick counted here was locked in before kickoff. <Link href="/receipts" className="gl-link">See the receipts</Link>, with the time each one was posted.</p>

    {game?.early && <EarlyLineSection early={game.early} />}

    {game?.locks && <SpreadLocksSection locks={game.locks} />}

    {game?.watch && <WatchListSection watch={game.watch} topic={alerts.data?.ntfyTopic ?? null} />}

    {replay && replay.weeks.length > 0 && <ReplaySection replay={replay} />}

    <p className="gl-note">Against the opening line instead of the close, the same game model went about 53–54% when it disagreed by more than a point (2021–2025), which beats break-even but isn&apos;t yet enough evidence to call it an edge. The test used the quarterback who actually started, which wasn&apos;t known when the line opened, so the real number is lower. We now track lines live from the moment each pick is posted: if the line keeps moving toward our number after that, it is the earliest honest sign of an edge, well before a win-loss record can show one. <Link href="/methodology" className="gl-link">How we test</Link>.</p>
  </div>;
}
