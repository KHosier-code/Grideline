import { sql } from "drizzle-orm";
import { db } from "@workspace/db";
import { logger } from "./logger";

/**
 * Player-identity history kept small. Each identity rebuild appends a full copy
 * of every player ID link, almost all of it identical to the copy before; by
 * Dec 2, 2026 that was 5.5 GB of the 6.6 GB database, and each rebuild read
 * all of it back. This keeps:
 * - every distinct player link and ID combination the site has ever seen
 *   (the newest row of each), so no history of what was linked is lost;
 * - the latest two nflverse player imports in full;
 * - Sleeper mappings from the last 21 days, and always the last three
 *   successful mapping runs.
 * Then VACUUM FULL gives the space back. Nothing references these tables.
 *
 * Each table has an append-only trigger that rejects every UPDATE and DELETE.
 * The cleanup switches that one trigger off inside its own transaction and
 * back on before committing, so the guard stays in force for everything else
 * and comes back even if the delete fails.
 */
export const IDENTITY_MAPPING_KEEP_DAYS = 21;

type Database = Pick<typeof db, "execute" | "transaction">;

export const IDENTITY_PRUNE_STATEMENTS: Array<{ table: string; trigger: string; statement: ReturnType<typeof sql> }> = [
  {
    table: "player_identity_crosswalk_revisions",
    trigger: "player_identity_crosswalk_append_only",
    statement: sql`
      DELETE FROM player_identity_crosswalk_revisions r
      USING (
        SELECT id FROM (
          SELECT id, row_number() OVER (
            PARTITION BY source_namespace, source_player_id, target_namespace, target_player_id
            ORDER BY last_verified DESC, id DESC) AS rn
          FROM player_identity_crosswalk_revisions) ranked
        WHERE rn > 1
      ) old
      WHERE r.id = old.id`,
  },
  {
    table: "nflverse_player_identities",
    trigger: "nflverse_player_identities_append_only",
    statement: sql`
      DELETE FROM nflverse_player_identities a
      WHERE a.import_id NOT IN (
          SELECT id FROM identity_source_imports WHERE source_namespace = 'nflverse' ORDER BY id DESC LIMIT 2)
        AND EXISTS (
          SELECT 1 FROM nflverse_player_identities b
          WHERE b.gsis_id = a.gsis_id
            AND b.espn_id IS NOT DISTINCT FROM a.espn_id
            AND b.pfr_id IS NOT DISTINCT FROM a.pfr_id
            AND b.pff_id IS NOT DISTINCT FROM a.pff_id
            AND b.id > a.id)`,
  },
  {
    table: "sleeper_player_crosswalk_evidence",
    trigger: "sleeper_player_crosswalk_evidence_append_only",
    statement: sql`
      DELETE FROM sleeper_player_crosswalk_evidence e
      USING (
        SELECT id FROM (
          SELECT id, row_number() OVER (
            PARTITION BY source_namespace, source_player_id, target_namespace, target_player_id, gridline_player_id
            ORDER BY last_verified_at DESC, id DESC) AS rn
          FROM sleeper_player_crosswalk_evidence) ranked
        WHERE rn > 1
      ) old
      WHERE e.id = old.id`,
  },
  {
    table: "sleeper_identity_mappings",
    trigger: "sleeper_identity_mappings_append_only",
    statement: sql`
      DELETE FROM sleeper_identity_mappings m
      WHERE NOT EXISTS (
        SELECT 1 FROM sleeper_identity_mapping_runs r
        WHERE r.mapping_run_id = m.mapping_run_id
          AND (r.started_at >= now() - make_interval(days => ${IDENTITY_MAPPING_KEEP_DAYS}::int)
            OR r.mapping_run_id IN (
              SELECT mapping_run_id FROM sleeper_identity_mapping_runs
              WHERE status = 'success' ORDER BY completed_at DESC NULLS LAST LIMIT 3)))`,
  },
];

export type IdentityPruneResult = { table: string; deleted: number; vacuumed: boolean; error?: string };

/**
 * Drizzle wraps database errors as "Failed query: <the SQL>", which says
 * nothing about why; the database's own message is on `cause`.
 */
export function describeDatabaseError(error: unknown): string {
  if (!(error instanceof Error)) return String(error).slice(0, 300);
  const cause = (error as { cause?: unknown }).cause;
  if (cause instanceof Error) {
    const code = (cause as { code?: unknown }).code;
    return `${typeof code === "string" ? `${code} ` : ""}${cause.message}`.slice(0, 300);
  }
  return error.message.slice(0, 300);
}

/** Deletes repeated identity history, then compacts each table that lost rows. */
export async function pruneIdentityHistory(database: Database = db): Promise<IdentityPruneResult[]> {
  const results: IdentityPruneResult[] = [];
  for (const { table, trigger, statement } of IDENTITY_PRUNE_STATEMENTS) {
    const result: IdentityPruneResult = { table, deleted: 0, vacuumed: false };
    try {
      result.deleted = await database.transaction(async (tx) => {
        await tx.execute(sql.raw(`ALTER TABLE ${table} DISABLE TRIGGER ${trigger}`));
        const outcome = await tx.execute(statement) as { rowCount?: number | null };
        await tx.execute(sql.raw(`ALTER TABLE ${table} ENABLE TRIGGER ${trigger}`));
        return outcome.rowCount ?? 0;
      });
      if (result.deleted > 0) {
        // VACUUM can't run inside a transaction; db.execute runs it on its own.
        await database.execute(sql.raw(`VACUUM (FULL, ANALYZE) ${table}`));
        result.vacuumed = true;
      }
    } catch (error) {
      result.error = describeDatabaseError(error);
      logger.error({ error, table }, "Identity history cleanup failed for a table");
    }
    results.push(result);
  }
  logger.info({ results }, "Identity history cleanup finished");
  return results;
}

let latest: { status: "running" | "done"; startedAt: string; completedAt: string | null; results: IdentityPruneResult[] } | null = null;

/** Starts a cleanup in the background unless one is running; for the ops route. */
export function startIdentityPrune() {
  if (latest?.status === "running") return false;
  const run = { status: "running" as "running" | "done", startedAt: new Date().toISOString(), completedAt: null as string | null, results: [] as IdentityPruneResult[] };
  latest = run;
  void pruneIdentityHistory().then((results) => { run.results = results; })
    .catch((error) => { run.results = [{ table: "all", deleted: 0, vacuumed: false, error: describeDatabaseError(error) }]; })
    .finally(() => { run.status = "done"; run.completedAt = new Date().toISOString(); });
  return true;
}

export const identityPruneStatus = () => latest;
