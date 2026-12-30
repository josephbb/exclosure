#!/bin/sh
# Look for common mistakes, security problems, and private details. This changes nothing.
#
#   ./check.sh           the code, and the commits that GitHub does not have yet
#   ./check.sh COMMIT    the same, up to this commit instead of the current one
#   ./check.sh FOLDER    only private details, in the files of another folder
set -eu
cd "$(dirname "$0")"

stop() {
    printf '%s\n  Next step: %s\n' "$1" "$2" >&2
    exit 1
}

# Print what must not become public, one item on each line: the private server's name, the home
# folder, and each email address except the one that releases show.
private_details() {
    public=$(git config release.email || true)
    git remote get-url origin 2>/dev/null | sed -E 's|^[a-z]+://||; s|^[^/@]*@||; s|[:/].*||' | grep -vx github.com || true
    echo "$HOME"
    [ -z "$public" ] || git config --get-all user.email | grep -vxF -e "$public" || true
}

list=$(mktemp)
trap 'rm -f "$list"' EXIT
private_details | grep . >"$list"

target=${1:-HEAD}
if [ -d "$target" ]; then
    found=$(cd "$target" && grep -rlF -f "$list" . || true)
    [ -z "$found" ] || stop "These files contain something that looks private ($(paste -s -d ' ' "$list")):
$found" "take it out and commit"
    exit 0
fi

uv run --quiet ruff check --quiet || stop "Ruff found mistakes." "fix them, or say in the code why they are safe"
uv run --quiet bandit --quiet --configfile pyproject.toml --recursive src ||
    stop "Bandit found possible security problems." "fix them, or say in the code why they are safe"

found=$(git grep -lF -f "$list" "$target" -- || true)
[ -z "$found" ] || stop "These files contain something that looks private ($(paste -s -d ' ' "$list")):
$found" "take it out and commit"

# Each commit becomes public, so a later one cannot take a detail back.
for commit in $(git rev-list --reverse "$target" $(git for-each-ref --format='^%(objectname)' refs/remotes/github)); do
    ! git show -m --text --format='%an %ae %cn %ce %B' "$commit" | grep -F -f "$list" >/dev/null ||
        stop "Commit $commit is not public yet, and contains something that looks private ($(paste -s -d ' ' "$list"))." \
            "make the commit again without it"
done
