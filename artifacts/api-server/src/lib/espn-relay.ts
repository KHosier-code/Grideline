import { logger } from "./logger";

/**
 * ESPN's CDN has refused requests from the site's server address since
 * Dec 3, 2026 (HTTP 403 from Akamai), while GitHub's runners still get the same
 * request through. So every server-side ESPN request goes through espnJson():
 * it asks ESPN directly first, and if that fails it uses a recent copy of the
 * same page that a GitHub workflow fetched and posted to /api/espn/relay
 * (.github/scripts/espn-relay.sh). Every page the server couldn't fetch is
 * remembered, so the next workflow run knows what to fetch. Once ESPN answers
 * the server again, its pages stop being asked for.
 *
 * Copies live in memory: the server runs as one replica, and after a restart the
 * next workflow run fills them again.
 */
export const ESPN_NFL_BASE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl";
/** A copy older than this isn't used: workflows post a fresh one right before they need it. */
export const RELAY_MAX_AGE_MS = 6 * 60 * 60_000;
/** A page not asked for in this long drops off the list. */
export const WANTED_TTL_MS = 3 * 24 * 60 * 60_000;
export const MAX_WANTED = 100;

const copies = new Map<string, { body: unknown; receivedAt: number }>();
const wanted = new Map<string, number>();
let lastRelayAt: number | null = null;

function want(path: string, now: number) {
  wanted.delete(path);
  wanted.set(path, now);
  for (const [oldest] of wanted) {
    if (wanted.size <= MAX_WANTED) break;
    wanted.delete(oldest);
  }
}

/**
 * GETs an ESPN NFL path (e.g. "/injuries") as JSON: from ESPN when it answers,
 * otherwise from a relayed copy. Throws ESPN's own error when neither is there.
 */
export async function espnJson(
  path: string,
  options: { signal?: AbortSignal; headers?: Record<string, string>; now?: () => number } = {},
): Promise<{ body: unknown; source: "espn" | "relay" }> {
  const now = options.now ?? Date.now;
  try {
    const response = await fetch(`${ESPN_NFL_BASE}${path}`, {
      headers: { Accept: "application/json", ...options.headers },
      signal: options.signal,
    });
    if (!response.ok) throw new Error(`ESPN returned HTTP ${response.status}`);
    const body = await response.json();
    wanted.delete(path);
    return { body, source: "espn" };
  } catch (error) {
    // A caller's own cancellation isn't ESPN refusing; don't answer it from a copy.
    if (options.signal?.aborted && !(options.signal.reason instanceof DOMException && options.signal.reason.name === "TimeoutError")) throw error;
    want(path, now());
    const copy = copies.get(path);
    if (copy && now() - copy.receivedAt <= RELAY_MAX_AGE_MS) {
      logger.info({ path, ageSeconds: Math.round((now() - copy.receivedAt) / 1000) }, "ESPN unavailable; using the relayed copy");
      return { body: copy.body, source: "relay" };
    }
    throw error;
  }
}

/** Paths the server couldn't fetch recently, for the relay workflow to fetch. */
export function wantedEspnPaths(now = Date.now()) {
  for (const [path, at] of wanted) if (now - at > WANTED_TTL_MS) wanted.delete(path);
  return [...wanted.keys()];
}

/** Stores pages a workflow fetched. Only pages the server asked for are kept. */
export function acceptEspnRelay(entries: unknown, now = Date.now()) {
  const list = Array.isArray(entries) ? entries : [];
  let accepted = 0;
  const ignored: string[] = [];
  const open = new Set(wantedEspnPaths(now));
  for (const entry of list) {
    const { path, body } = (entry ?? {}) as { path?: unknown; body?: unknown };
    if (typeof path === "string" && open.has(path) && body !== null && typeof body === "object") {
      copies.set(path, { body, receivedAt: now });
      accepted += 1;
    } else {
      ignored.push(typeof path === "string" ? path.slice(0, 200) : "(no path)");
    }
  }
  for (const [path] of copies) if (!open.has(path)) copies.delete(path);
  if (accepted) lastRelayAt = now;
  return { accepted, ignored };
}

export function espnRelayStatus(now = Date.now()) {
  return {
    wanted: wantedEspnPaths(now),
    copies: copies.size,
    lastRelayAt: lastRelayAt === null ? null : new Date(lastRelayAt).toISOString(),
  };
}

/** For tests. */
export function resetEspnRelay() {
  copies.clear();
  wanted.clear();
  lastRelayAt = null;
}
