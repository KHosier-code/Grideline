#!/usr/bin/env bash
# ESPN refuses the site's server address (HTTP 403 since Dec 3, 2026) but still
# answers GitHub's runners. This asks the site which ESPN pages it couldn't
# fetch, fetches them here, and posts them to it (api-server lib/espn-relay.ts).
#
# Usage: espn-relay.sh   (needs GRIDLINE_INGEST_URL and GRIDLINE_INGEST_TOKEN)
# Never fails the job by itself: the step that follows reports the real outcome.
set -uo pipefail

ESPN="${ESPN_NFL_BASE:-https://site.api.espn.com/apis/site/v2/sports/football/nfl}"
relay="${GRIDLINE_INGEST_URL%/}/api/espn/relay"
auth="Authorization: Bearer $GRIDLINE_INGEST_TOKEN"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if ! curl -sS -f -m 30 -H "$auth" "$relay" -o "$work/status.json"; then
  echo "ESPN relay: the site didn't say which pages it needs"; exit 0
fi
mapfile -t paths < <(jq -r '.wanted[]? // empty' "$work/status.json")
if [ "${#paths[@]}" -eq 0 ]; then
  echo "ESPN relay: the site needs nothing from ESPN"; exit 0
fi

fetched=0
for i in "${!paths[@]}"; do
  path="${paths[$i]}"
  # A plain client name: ESPN's CDN refuses browser-like ones from servers.
  if curl -sS -f -m 30 -A "gridline-espn-relay" -H "Accept: application/json" "$ESPN$path" -o "$work/$i.json" \
    && jq -e 'type == "object"' "$work/$i.json" > /dev/null 2>&1; then
    jq -n --arg path "$path" --slurpfile body "$work/$i.json" '{path: $path, body: $body[0]}' > "$work/$i.entry"
    fetched=$((fetched + 1))
  else
    echo "ESPN relay: couldn't fetch $path"
  fi
done
[ "$fetched" -gt 0 ] || { echo "ESPN relay: fetched none of ${#paths[@]} pages"; exit 0; }

jq -s '{responses: .}' "$work"/*.entry > "$work/payload.json"
if curl -sS -f -m 120 -X POST -H "$auth" -H "Content-Type: application/json" \
  --data-binary @"$work/payload.json" "$relay" -o "$work/result.json"; then
  echo "ESPN relay: fetched $fetched of ${#paths[@]} pages; site: $(jq -c . "$work/result.json")"
else
  echo "ESPN relay: the site didn't take the pages"
fi
exit 0
