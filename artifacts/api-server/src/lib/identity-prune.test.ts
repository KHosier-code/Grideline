// The cleanup lifts each table's append-only trigger by name, so the names it
// uses have to match the triggers the migrations create. A renamed guard, or a
// second one added to a pruned table, would make every cleanup delete fail again.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { IDENTITY_PRUNE_STATEMENTS } from "./identity-prune";

// Same depth from src/lib and from the bundled dist/lib.
const migrations = new URL("../../../../lib/db/migrations/", import.meta.url);

test("each pruned table's delete guard is the one trigger the migrations put on it", () => {
  const guards = new Map<string, string[]>();
  for (const file of readdirSync(migrations).filter((name) => name.endsWith(".sql"))) {
    const text = readFileSync(new URL(file, migrations), "utf8");
    for (const match of text.matchAll(/CREATE\s+TRIGGER\s+"?(\w+)"?\s+BEFORE\s+(?:UPDATE\s+OR\s+)?DELETE\s+ON\s+"?(\w+)"?/gi)) {
      guards.set(match[2], [...(guards.get(match[2]) ?? []), match[1]]);
    }
  }
  assert.ok(guards.size > 0, "no delete triggers found; is the migrations path right?");
  for (const { table, guard } of IDENTITY_PRUNE_STATEMENTS) {
    assert.deepEqual(guards.get(table), [guard], table);
  }
});
