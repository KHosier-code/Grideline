// Needs a development Postgres with the schema from lib/db/migrations, including
// the append-only triggers (DATABASE_URL), seeded with repeated identity rows;
// not part of CI. Runs the cleanup and checks what's left, and that every
// append-only guard is back on afterwards.
import test from "node:test";
import assert from "node:assert/strict";
import { sql } from "drizzle-orm";
import { db, pool } from "@workspace/db";
import { IDENTITY_PRUNE_STATEMENTS, pruneIdentityHistory } from "./identity-prune";

const count = async (table: string) => Number(((await db.execute(sql.raw(`select count(*)::int as n from ${table}`))).rows[0] as { n: number }).n);

test("identity cleanup keeps every distinct link and ID pair, drops repeats", async () => {
  const results = await pruneIdentityHistory();
  assert.deepEqual(results.map((r) => [r.table, r.deleted, r.vacuumed, r.error ?? null]), [
    ["player_identity_crosswalk_revisions", 2, true, null],
    ["nflverse_player_identities", 1, true, null],
    ["sleeper_player_crosswalk_evidence", 1, true, null],
    ["sleeper_identity_mappings", 3, true, null],
  ]);
  assert.equal(await count("player_identity_crosswalk_revisions"), 2);
  assert.equal(await count("nflverse_player_identities"), 5);
  // The ESPN id that later changed is still there.
  assert.equal((await db.execute(sql`select count(*)::int as n from nflverse_player_identities where espn_id = 'OLD-ESPN'`)).rows[0].n, 1);
  // The newest verification of the repeated link is the one kept.
  assert.equal((await db.execute(sql`select evidence_fingerprint as f from player_identity_crosswalk_revisions where source_player_id = 's1'`)).rows[0].f, "fp1");
  assert.equal((await db.execute(sql`select evidence_fingerprint as f from sleeper_player_crosswalk_evidence`)).rows[0].f, "e2");
  assert.deepEqual((await db.execute(sql`select mapping_run_id as r from sleeper_identity_mappings order by 1`)).rows.map((row) => row.r), ["run1", "run40", "run41"]);
  // A second run finds nothing more to do.
  assert.deepEqual((await pruneIdentityHistory()).map((r) => r.deleted), [0, 0, 0, 0]);
  // The tables are append-only again: every guard is on and still refuses a delete.
  for (const { table, guard } of IDENTITY_PRUNE_STATEMENTS) {
    const state = await db.execute(sql`select tgenabled::text as s from pg_trigger where tgrelid = to_regclass(${table}) and tgname = ${guard}`);
    assert.deepEqual(state.rows, [{ s: "O" }], guard);
    await assert.rejects(db.execute(sql.raw(`delete from ${table}`)), (error: Error) => /append-only/.test(String((error.cause as Error | undefined)?.message ?? error.message)));
  }
  await pool.end();
});
