import test, { afterEach } from "node:test";
import assert from "node:assert/strict";
import {
  ESPN_NFL_BASE,
  MAX_WANTED,
  RELAY_MAX_AGE_MS,
  WANTED_TTL_MS,
  acceptEspnRelay,
  espnJson,
  espnRelayStatus,
  resetEspnRelay,
  wantedEspnPaths,
} from "./espn-relay";

const realFetch = globalThis.fetch;
const seen: string[] = [];
function espnAnswers(status: number, body: unknown = {}) {
  globalThis.fetch = (async (input: Parameters<typeof fetch>[0]) => {
    seen.push(String(input));
    return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
}
afterEach(() => {
  globalThis.fetch = realFetch;
  seen.length = 0;
  resetEspnRelay();
});

test("uses ESPN directly when it answers, and asks for nothing", async () => {
  espnAnswers(200, { events: [1] });
  assert.deepEqual(await espnJson("/injuries"), { body: { events: [1] }, source: "espn" });
  assert.deepEqual(seen, [`${ESPN_NFL_BASE}/injuries`]);
  assert.deepEqual(wantedEspnPaths(), []);
});

test("a refused page is asked for, and the relayed copy answers the next request", async () => {
  espnAnswers(403);
  await assert.rejects(espnJson("/injuries"), /ESPN returned HTTP 403/);
  assert.deepEqual(wantedEspnPaths(), ["/injuries"]);

  const result = acceptEspnRelay([
    { path: "/injuries", body: { injuries: ["copy"] } },
    { path: "/teams?limit=100", body: { planted: true } }, // not asked for
    { path: "/injuries", body: "not an object" },
    null,
  ]);
  assert.equal(result.accepted, 1);
  assert.deepEqual(result.ignored, ["/teams?limit=100", "/injuries", "(no path)"]);

  assert.deepEqual(await espnJson("/injuries"), { body: { injuries: ["copy"] }, source: "relay" });
  // Still asked for, so the next workflow run brings a fresh copy.
  assert.deepEqual(espnRelayStatus().wanted, ["/injuries"]);
  await assert.rejects(espnJson("/teams?limit=100"), /HTTP 403/);
});

test("an old copy isn't used", async () => {
  let clock = 1_000_000;
  const now = () => clock;
  espnAnswers(403);
  await assert.rejects(espnJson("/injuries", { now }));
  acceptEspnRelay([{ path: "/injuries", body: { old: true } }], clock);
  clock += RELAY_MAX_AGE_MS;
  assert.equal((await espnJson("/injuries", { now })).source, "relay");
  clock += 1;
  await assert.rejects(espnJson("/injuries", { now }), /HTTP 403/);
});

test("once ESPN answers again the page stops being asked for and its copy goes", async () => {
  espnAnswers(403);
  await assert.rejects(espnJson("/injuries"));
  acceptEspnRelay([{ path: "/injuries", body: { copy: true } }]);
  espnAnswers(200, { live: true });
  assert.deepEqual(await espnJson("/injuries"), { body: { live: true }, source: "espn" });
  assert.deepEqual(wantedEspnPaths(), []);
  acceptEspnRelay([]);
  assert.equal(espnRelayStatus().copies, 0);
});

test("a caller's own cancellation isn't answered from a copy; a timeout is", async () => {
  espnAnswers(403);
  await assert.rejects(espnJson("/injuries"));
  acceptEspnRelay([{ path: "/injuries", body: { copy: true } }]);
  globalThis.fetch = (async (_input: unknown, init?: RequestInit) => {
    throw init?.signal?.reason ?? new Error("aborted");
  }) as typeof fetch;
  const cancelled = new AbortController();
  cancelled.abort();
  await assert.rejects(espnJson("/injuries", { signal: cancelled.signal }));
  const timedOut = AbortSignal.timeout(0);
  await new Promise((resolve) => setTimeout(resolve, 5));
  assert.equal((await espnJson("/injuries", { signal: timedOut })).source, "relay");
});

test("the list of pages asked for is bounded and forgets old ones", async () => {
  espnAnswers(403);
  for (let i = 0; i < MAX_WANTED + 5; i += 1) await assert.rejects(espnJson(`/scoreboard?week=${i}`, { now: () => i }));
  const wanted = wantedEspnPaths(MAX_WANTED + 5);
  assert.equal(wanted.length, MAX_WANTED);
  assert.equal(wanted[0], "/scoreboard?week=5");
  // The newest was asked for at MAX_WANTED + 4; one tick older than the TTL is gone.
  assert.deepEqual(wantedEspnPaths(MAX_WANTED + 4 + WANTED_TTL_MS), [`/scoreboard?week=${MAX_WANTED + 4}`]);
});
