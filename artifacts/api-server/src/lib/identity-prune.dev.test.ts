// Needs a development Postgres with the schema (DATABASE_URL); not part of CI.
// Empties the identity tables, installs the same append-only triggers as
// production (from the migration files), seeds repeated identity rows, runs the
// cleanup, and checks what's left. Run it from inside the repository.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { sql } from "drizzle-orm";
import { db, pool } from "@workspace/db";
import { pruneIdentityHistory } from "./identity-prune";

const count = async (table: string) => Number(((await db.execute(sql.raw(`select count(*)::int as n from ${table}`))).rows[0] as { n: number }).n);

function migration(name: string) {
  for (let dir = process.cwd(); ; dir = path.dirname(dir)) {
    const file = path.join(dir, "lib/db/migrations", name);
    if (existsSync(file)) return readFileSync(file, "utf8");
    if (path.dirname(dir) === dir) throw new Error(`Can't find migration ${name}; run this from inside the repository`);
  }
}

async function seed() {
  // TRUNCATE doesn't fire the append-only DELETE triggers.
  await db.execute(sql`TRUNCATE nflverse_player_identities, player_identity_crosswalk_revisions,
    sleeper_player_crosswalk_evidence, sleeper_identity_mappings, sleeper_identity_mapping_runs`);
  for (const name of ["0023_sleeper_identity_mapping.sql", "0024_sleeper_crosswalk_evidence.sql", "0024_verified_player_identity.sql"]) {
    await db.execute(sql.raw(migration(name)));
  }
  await db.execute(sql.raw(`
    -- three nflverse imports, newer than any real one; the oldest has an ESPN id that later changed
    INSERT INTO identity_source_imports (id, source_namespace, source_url, source_content_hash, parser_version, canonical_rows_hash, row_count, imported_at)
      OVERRIDING SYSTEM VALUE VALUES (2000000001,'nflverse','u','prune-test-1','v','c',2,now()-interval '20 days'),
        (2000000002,'nflverse','u','prune-test-2','v','c',2,now()-interval '10 days'),(2000000003,'nflverse','u','prune-test-3','v','c',2,now())
      ON CONFLICT DO NOTHING;
    INSERT INTO nflverse_player_identities (import_id, gsis_id, display_name, espn_id, pfr_id, row_fingerprint) VALUES
      (2000000001,'00-A','A','111','PA','f'),(2000000001,'00-B','B','OLD-ESPN','PB','f'),
      (2000000002,'00-A','A','111','PA','f'),(2000000002,'00-B','B','222','PB','f'),
      (2000000003,'00-A','A','111','PA','f'),(2000000003,'00-B','B','222','PB','f');
    -- crosswalk: the same link verified three times, plus a second distinct link
    INSERT INTO player_identity_crosswalk_revisions (revision, gridline_player_id, source_namespace, source_player_id, target_namespace, target_player_id, evidence_method, evidence_confidence, first_observed, last_verified, evidence_fingerprint)
      SELECT 1,'00-A','sleeper','s1','gsis_id','00-A','m','high',now()-interval '30 days', now()-make_interval(days=>d), 'fp'||d FROM generate_series(1,3) d;
    INSERT INTO player_identity_crosswalk_revisions (revision, gridline_player_id, source_namespace, source_player_id, target_namespace, target_player_id, evidence_method, evidence_confidence, first_observed, last_verified, evidence_fingerprint)
      VALUES (1,'00-B','sleeper','s2','gsis_id','00-B','m','high',now(),now(),'fpB');
    -- evidence: two repeats of one link
    INSERT INTO sleeper_player_crosswalk_evidence (gridline_player_id, source_namespace, source_player_id, target_namespace, target_player_id, evidence_method, evidence_confidence, first_observed_at, last_verified_at, evidence_fingerprint)
      VALUES ('00-A','sleeper','s1','gsis_id','00-A','m',1,now(),now()-interval '2 days','e1'),('00-A','sleeper','s1','gsis_id','00-A','m',1,now(),now(),'e2');
    -- mapping runs: 5 old successful runs (40-44 days ago) and one recent
    INSERT INTO sleeper_identity_mapping_runs (mapping_run_id, source_snapshot_id, source_captured_at, mapping_version, status, started_at, completed_at)
      SELECT 'run'||d, 'snap', now(), 'v', 'success', now()-make_interval(days=>d), now()-make_interval(days=>d) FROM unnest(ARRAY[40,41,42,43,44,1]) d;
    INSERT INTO sleeper_identity_mappings (mapping_run_id, source_snapshot_id, sleeper_player_id, source_hash, mapping_status, mapping_method, mapping_confidence, original_position, position_compatibility, evidence_summary, depth_relevant)
      SELECT 'run'||d, 'snap', 'p', 'h', 'mapped', 'm', 1, 'RB', 'ok', 'e', true FROM unnest(ARRAY[40,41,42,43,44,1]) d;`));
}

test("identity cleanup keeps every distinct link and ID pair, drops repeats, and leaves the append-only guard on", async () => {
  await seed();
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

  // Every append-only trigger is switched back on, and still rejects deletes.
  const triggers = await db.execute(sql`
    select c.relname as t, tg.tgenabled as enabled from pg_trigger tg join pg_class c on c.oid = tg.tgrelid
    where tg.tgname like '%append_only' and c.relname in ('player_identity_crosswalk_revisions',
      'nflverse_player_identities', 'sleeper_player_crosswalk_evidence', 'sleeper_identity_mappings') order by 1`);
  assert.deepEqual(triggers.rows.map((row) => [row.t, row.enabled]), [
    ["nflverse_player_identities", "O"],
    ["player_identity_crosswalk_revisions", "O"],
    ["sleeper_identity_mappings", "O"],
    ["sleeper_player_crosswalk_evidence", "O"],
  ]);
  await assert.rejects(db.execute(sql`delete from sleeper_identity_mappings`), (error: Error & { cause?: Error }) =>
    /append-only/.test(error.cause?.message ?? error.message));

  // A second run finds nothing more to do.
  assert.deepEqual((await pruneIdentityHistory()).map((r) => r.deleted), [0, 0, 0, 0]);
  await pool.end();
});
