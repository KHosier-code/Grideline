import { createHash, timingSafeEqual } from "node:crypto";
import type { Request } from "express";

/** True when the request carries the GitHub workflows' shared token (GRIDLINE_INGEST_TOKEN). */
export function ingestAuthorized(req: Request) {
  const expected = process.env.GRIDLINE_INGEST_TOKEN ?? process.env.TD_PICKS_INGEST_TOKEN;
  const header = req.get("authorization");
  const provided = header?.startsWith("Bearer ") ? header.slice(7) : "";
  if (!expected || expected.length < 24 || !provided) return false;
  const digest = (value: string) => createHash("sha256").update(value).digest();
  return timingSafeEqual(digest(provided), digest(expected));
}
