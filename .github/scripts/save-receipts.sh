#!/usr/bin/env bash
# Commits the payloads this run sent to the site to the `receipts` branch, as
# <season>/week-<NN>/<UTC time>-<kind>.json. The branch is append-only and its
# commits are timestamped by GitHub, so anyone can check a pick was posted
# before kickoff. Only payloads from steps that succeeded (were sent) are saved.
set -euo pipefail
stamp=$(date -u +%Y-%m-%dT%H-%M-%SZ)
files=()
[ "${TOUCHDOWNS:-}" = success ] && [ -f research/td-model/td_payload.json ] && files+=("research/td-model/td_payload.json:touchdowns")
if [ "${GAMES:-}" = success ]; then
  for file in research/game-model/games_payload_week*.json; do [ -f "$file" ] && files+=("$file:games"); done
fi
[ ${#files[@]} -gt 0 ] || { echo "Nothing was sent; no receipts to save."; exit 0; }

dir=$(mktemp -d)
if git ls-remote --exit-code --heads origin receipts >/dev/null; then
  git fetch --depth=1 origin receipts
  git worktree add --detach "$dir" FETCH_HEAD
else
  git worktree add --detach "$dir"
  git -C "$dir" checkout -q --orphan new-receipts
  git -C "$dir" rm -rfq --ignore-unmatch .
  printf '%s\n' "# Probable receipts" "" \
    "Every model run's payload exactly as it was sent to the site, saved by the Weekly picks workflow." \
    "Folders are season/week; file names are the UTC time of the run. Nothing here is ever edited." > "$dir/README.md"
fi
for entry in "${files[@]}"; do
  file=${entry%%:*}; kind=${entry##*:}
  season=$(jq -r .season "$file"); week=$(jq -r .week "$file")
  dest="$dir/$season/week-$(printf %02d "$week")"
  mkdir -p "$dest"
  cp "$file" "$dest/$stamp-$kind.json"
  echo "Saved $dest/$stamp-$kind.json"
done
git -C "$dir" add -A
git -C "$dir" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" \
  commit -qm "Receipts $stamp"
# GitHub sometimes rejects a push with a transient server error (Dec 2, 2026:
# "fatal error in commit_refs_rules"), so retry with backoff. If another run
# pushed first, replay this run's commit (new files only) on top of theirs.
ours=$(git -C "$dir" rev-parse HEAD)
for attempt in 1 2 3 4 5; do
  if git -C "$dir" push origin HEAD:refs/heads/receipts; then exit 0; fi
  [ "$attempt" -eq 5 ] && break
  sleep $((attempt * ${RECEIPTS_RETRY_SECONDS:-15}))
  if git -C "$dir" fetch --depth=1 origin receipts && [ "$(git -C "$dir" rev-parse FETCH_HEAD)" != "$(git -C "$dir" rev-parse "$ours^")" ]; then
    git -C "$dir" checkout -q --detach FETCH_HEAD
    git -C "$dir" -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" cherry-pick "$ours"
  fi
done
echo "Could not push receipts after 5 attempts" >&2
exit 1
