#!/usr/bin/env bash
# Run from a dedicated checkout of the public trial branch.
set -euo pipefail
cd "$(dirname "$0")/.."

branch=fix/reelz-feed-label
remote=https://github.com/GabrielDieterly/usa-tv-next.git
mkdir -p data
exec 9>data/trial-refresh.lock
flock -n 9
if [[ "$(git branch --show-current)" != "$branch" || -n "$(git status --porcelain)" ]]; then
    echo "Refresh needs a clean checkout of $branch" >&2
    exit 1
fi

git fetch "$remote" "refs/heads/$branch"
git merge --ff-only FETCH_HEAD

scratch=$(mktemp -d data/trial-refresh.XXXXXX)
snapshot="$scratch/snapshot"
checkout="$scratch/checkout"
cleanup() {
    if [[ -e "$checkout/.git" ]]; then
        git worktree remove --force "$checkout"
    fi
    rm -r -- "$scratch"
}
trap cleanup EXIT
uv run --locked python -m harvester.refresh --output "$snapshot"

# Copy only the generated data directories. Metadata for hidden channels is kept for the next run.
git worktree add --detach "$checkout" HEAD
cp -a -- "$snapshot/catalog/." "$checkout/catalog/"
cp -a -- "$snapshot/meta/." "$checkout/meta/"
cp -a -- "$snapshot/stream/." "$checkout/stream/"

git -C "$checkout" add -- catalog meta stream
if git -C "$checkout" diff --cached --quiet; then
    echo "No catalog changes to publish."
    exit 0
fi
git -C "$checkout" diff --cached --check
git -C "$checkout" -c user.name="USA TV Next Refresh" \
    -c user.email="usa-tv-next-refresh@users.noreply.github.com" \
    commit -m "Refresh verified trial lineup"
git -C "$checkout" -c credential.helper= -c 'credential.helper=!gh auth git-credential' \
    push "$remote" "HEAD:refs/heads/$branch"
