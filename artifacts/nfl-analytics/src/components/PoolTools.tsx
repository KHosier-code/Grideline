import { useEffect, useMemo, useState } from 'react';
import type { ConsumerGame } from '@workspace/api-client-react';
import { TeamLogo } from '@/components/TeamLogo';
import { abbr, other, type PoolGame } from '@/components/GameSim';
import { normalizeTeam } from '@/lib/team-codes';
import { contrarianOptions, expectedPoints, survivorPlan, survivorReason, type PoolPick } from '@/lib/pool-strategy';

const pct = (value: number) => `${Math.round(value * 100)}%`;
const USED_KEY = 'gridline.survivor.used';
const ENTRIES_KEY = 'gridline.survivor.entries';

function readEntries(season: number) {
  try {
    const value = Number(window.localStorage.getItem(`${ENTRIES_KEY}.${season}`));
    return Number.isInteger(value) && value > 0 ? value : null;
  } catch {
    return null;
  }
}

function readUsed(season: number) {
  try {
    const raw = window.localStorage.getItem(`${USED_KEY}.${season}`);
    const parsed: unknown = raw ? JSON.parse(raw) : [];
    return new Set(Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === 'string').map(normalizeTeam) : []);
  } catch {
    return new Set<string>();
  }
}

function writeUsed(season: number, used: Set<string>) {
  try {
    window.localStorage.setItem(`${USED_KEY}.${season}`, JSON.stringify([...used]));
  } catch {
    // Private windows can block storage; the picker still works for this visit.
  }
}

/** Contrarian options for big confidence pools. */
export function PoolStrategy({ games, points, now }: { games: PoolGame[]; points: (game: PoolGame) => number; now: number }) {
  const [big, setBig] = useState(false);
  const picks: PoolPick[] = games.map(game => ({
    gameId: game.view.game.gameId, team: abbr(game, game.pick), opponent: abbr(game, other(game.pick)),
    chance: game.wins / 100, points: points(game),
    modelDisagrees: game.modelPick !== null && game.modelPick !== game.pick && game.source !== 'gridline',
    locked: game.view.game.kickoffTime ? Date.parse(game.view.game.kickoffTime) <= now : false,
  }));
  const options = contrarianOptions(picks);
  const total = expectedPoints(picks);
  return <section className="gl-section" aria-labelledby="strategy-heading">
    <div className="gl-section-head">
      <h2 id="strategy-heading">Pool strategy</h2>
      <div className="gl-filters" role="group" aria-label="Pool size">
        <button type="button" aria-pressed={!big} onClick={() => setBig(false)}>Small pool</button>
        <button type="button" aria-pressed={big} onClick={() => setBig(true)}>Big pool (20+)</button>
      </div>
    </div>
    {!big ? <p className="gl-muted">In a small pool, the sheet above is the one to play: it scores the most points on average (about {total.toFixed(1)} this week).</p>
      : <div className="gl-card gl-strategy">
        <p>In a big pool, dozens of players send in nearly the same favorites-only sheet, so it rarely finishes first on its own. Taking an underdog in a close game or two sets you apart for the smallest cost in expected points. We don&apos;t know what your pool picks, so this is based on win chances alone. In simulated 25-person pools over 136 real weeks (2019–2026), with players who mostly back favorites, taking all three of these won 5.5% of weeks against 4.5% for favorites only. In 10-person pools they slightly hurt, so play the sheet above there.</p>
        {options.length ? <ul>{options.map(option => <li key={option.gameId}>
          <TeamLogo team={option.upset} size={22} /><b>{option.upset}</b> over {option.team}
          <span>{pct(option.upsetChance)} to win · costs {option.cost.toFixed(1)} of {total.toFixed(1)} expected points{option.modelDisagrees ? ' · our model leans this way' : ''}</span>
        </li>)}</ul> : <p className="gl-muted">No close games left this week to flip.</p>}
      </div>}
  </section>;
}

/** Survivor pool planner: the best unused team this week, with the plan for the next few weeks and, given the pool's size, how crowded each pick is. */
export function SurvivorPlanner({ season, games, future, ratings, now }: {
  season: number; games: PoolGame[]; future: ConsumerGame[]; ratings: Map<string, number>; now: number;
}) {
  const [used, setUsed] = useState<Set<string>>(() => readUsed(season));
  const [entries, setEntries] = useState<number | null>(() => readEntries(season));
  useEffect(() => { setUsed(readUsed(season)); setEntries(readEntries(season)); }, [season]);
  // Every team, including those on bye, stored as nflverse codes (LA, WAS) so used picks survive either spelling.
  const teams = useMemo(() => [...new Set([...ratings.keys(), ...games.flatMap(game => [abbr(game, 'home'), abbr(game, 'away')].map(normalizeTeam))])].sort(),
    [games, ratings]);
  const currentWeek = games[0]?.view.game.week ?? 0;
  const rivalsLeft = entries && entries > 1 ? entries - 1 : 0;
  const options = useMemo(() => survivorPlan(
    games.map(game => ({
      home: normalizeTeam(abbr(game, 'home')), away: normalizeTeam(abbr(game, 'away')), homeWin: game.homeWin,
      locked: game.view.game.kickoffTime ? Date.parse(game.view.game.kickoffTime) <= now : false,
    })),
    future.filter(game => game.week > currentWeek && game.season === season)
      .map(game => ({ week: game.week, home: normalizeTeam(game.matchup.home.abbreviation), away: normalizeTeam(game.matchup.away.abbreviation) })),
    ratings,
    used,
    { rivalsLeft, week: currentWeek },
  ), [games, future, ratings, used, now, season, currentWeek, rivalsLeft]);
  const reason = survivorReason(options, rivalsLeft);
  const shown = options.slice(0, 8);
  const toggle = (team: string) => {
    const next = new Set(used);
    team = normalizeTeam(team);
    if (next.has(team)) next.delete(team); else next.add(team);
    setUsed(next);
    writeUsed(season, next);
  };
  const changeEntries = (value: string) => {
    const parsed = Number.parseInt(value, 10);
    const next = Number.isInteger(parsed) && parsed > 0 ? Math.min(parsed, 100000) : null;
    setEntries(next);
    try {
      if (next) window.localStorage.setItem(`${ENTRIES_KEY}.${season}`, String(next));
      else window.localStorage.removeItem(`${ENTRIES_KEY}.${season}`);
    } catch {
      // Storage can be blocked; the planner still works for this visit.
    }
  };
  const best = options[0];
  return <section className="gl-section" aria-labelledby="survivor-heading">
    <div className="gl-section-head"><h2 id="survivor-heading">Survivor pool</h2><p>Tap the teams you&apos;ve already used. We save them on this device.</p></div>
    <div className="gl-survivor-used" role="group" aria-label="Teams already used">
      {teams.map(team => <button key={team} type="button" className="gl-chip-button" aria-pressed={used.has(team)} onClick={() => toggle(team)}>
        <TeamLogo team={team} size={20} />{team}
      </button>)}
    </div>
    <label className="gl-muted" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 8, margin: '0 0 12px' }}>Entries still alive in your pool, counting yours
      <input type="number" inputMode="numeric" min={1} placeholder="e.g. 40" value={entries ?? ''} onChange={event => changeEntries(event.target.value)}
        style={{ width: '6em', padding: '4px 8px', borderRadius: 6, border: '1px solid var(--border)', background: 'transparent', color: 'inherit' }} />
    </label>
    {best && <div className="gl-card gl-strategy">
      <p><TeamLogo team={best.team} size={22} /> <b>Our pick: {best.team}</b> vs {best.opponent}, wins {pct(best.chance)} of the time.
        {best.plan.length > 0 && <> Then: {best.plan.map(spot => `week ${spot.week} ${spot.team} (${pct(spot.chance)})`).join(', ')}.</>}</p>
      {reason && <p className="gl-muted">{reason}</p>}
      {!rivalsLeft && <p className="gl-muted">Add how many entries are still alive and the pick also weighs how many of them are likely on the same team.</p>}
    </div>}
    {shown.length ? <div className="gl-card gl-table-wrap">
      <table className="gl-table">
        <thead><tr><th scope="col">Team</th><th scope="col">This week</th><th scope="col">Win chance</th>{rivalsLeft > 0 && <th scope="col">Pool on it (est.)</th>}<th scope="col">Best plan after it</th></tr></thead>
        <tbody>{shown.map(option => <tr key={option.team}>
          <th scope="row"><TeamLogo team={option.team} size={20} /> {option.team}</th>
          <td>vs {option.opponent}</td>
          <td>{pct(option.chance)}</td>
          {rivalsLeft > 0 && <td>{pct(option.publicShare)}</td>}
          <td>{option.plan.length ? option.plan.map(spot => `Wk ${spot.week} ${spot.team}`).join(', ') : 'No later weeks posted'}</td>
        </tr>)}</tbody>
      </table>
    </div> : <p className="gl-muted">Every team playing this week is used or already kicked off.</p>}
    <p className="gl-note">This week&apos;s chances come from the betting line; later weeks use our power ratings plus home field, so treat them as rough. The pick weighs this week&apos;s chance most, then the best way to use your other teams in later weeks, with each week further out counting less. The pool estimate assumes most entries take the week&apos;s biggest favorites, as survivor pools usually do. In simulated pools on the 2019–2025 seasons, this won a 25-entry pool about 6.3% of the time against 4.5% for always taking the safest team. If your pool spreads its picks around instead, taking the safest team does about as well or better. <a className="gl-link" href="/methodology">How we test</a>.</p>
  </section>;
}
