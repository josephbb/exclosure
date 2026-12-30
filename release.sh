#!/bin/sh
# Publish a version on GitHub: the code, the notes about it, and the website.
#
#   ./release.sh 0.2.0       a version for everyone
#   ./release.sh 0.2.0rc1    an early version, which leaves the website and the main branch alone
#
# Nothing leaves this computer until you answer yes. RELEASING.md says how to set this up.
set -eu
cd "$(dirname "$0")"

stop() {
    printf '%s\n  Next step: %s\n' "$1" "$2" >&2
    exit 1
}

# Print the commit of a branch on GitHub, or nothing if it has no such branch yet.
published() { git rev-parse --quiet --verify "refs/remotes/github/$1" || true; }

# --- Check that this version is ready ---

version=${1:-}
[ -n "$version" ] || stop "Which version is this?" "add it, such as ./release.sh 0.1.0"
final=${version%%[a-z]*} # An early version, such as 0.2.0rc1, uses the notes of the one it leads to.
email=$(git config release.email) || stop "Which email address should the release show?" \
    "run git config release.email ADDRESS. GitHub lists a private one in Settings, under Emails."
address=$(git remote get-url github 2>/dev/null) || stop "This copy does not know where to publish." \
    "run git remote add github https://github.com/josephbb/exclosure.git"
quarto=$(git config release.quarto || echo quarto) # Someone may have several copies, and not all may work.
command -v "$quarto" >/dev/null || stop "Quarto builds the website, and it is not installed." \
    "install it from https://quarto.org/"
gh auth status >/dev/null 2>&1 || stop "GitHub's command-line tool is missing, or not signed in." \
    "install it from https://cli.github.com/, then run gh auth login"

for stated in "$(uv version --short)" "$(uv run --quiet exclosure --version)"; do
    [ "${stated#exclosure }" = "$version" ] || stop "The code says that it is ${stated#exclosure }, not $version." \
        "change the version in pyproject.toml and src/exclosure/__init__.py, then commit both and uv.lock"
done
[ "$(git branch --show-current)" = next ] || stop "Releases come from the next branch." "run git switch next"
[ -z "$(git status --porcelain)" ] || stop "Some changes are not committed." "commit them, or set them aside"
code=$(git rev-parse HEAD) # A commit that someone makes during the tests is not part of the release.

# Tags go to a place of their own, because the tags in this copy may mean something else.
git fetch --quiet --prune --no-tags github '+refs/heads/*:refs/remotes/github/*' '+refs/tags/*:refs/releases/*'
! git rev-parse --quiet --verify "refs/releases/v$version" >/dev/null ||
    stop "Version $version is already published." "choose the next version"
for branch in main next; do
    [ -z "$(published $branch)" ] || git merge-base --is-ancestor "$(published $branch)" "$code" ||
        stop "The $branch branch on GitHub has changes that this copy does not have." \
            "run git pull github $branch, and read what changed"
done

# --- Build the website and test the code in a clean copy ---

# A clean copy shows whether the release works without files that only this computer has. It is not
# in the temporary folder, because agents can write there, and the tests check that they cannot
# change Exclosure itself.
work=$(mktemp -d "$HOME/.exclosure-release.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/code"
git archive "$code" | tar -xf - -C "$work/code"
site="$work/code/docs/_site"

awk -v version="$final" '/^## / { found = ($2 == version); next } found' CHANGELOG.md >"$work/notes.md"
grep -q '[^[:space:]]' "$work/notes.md" || stop "CHANGELOG.md does not say what is new in $final." \
    "add a section with the heading ## $final, and commit it"

echo "Looking for mistakes and private details."
./check.sh
echo "Building the website."
(cd "$work/code" && "$quarto" render docs) >"$work/website.log" 2>&1 || {
    tail -n 5 "$work/website.log" >&2
    stop "The website could not be built." \
        "fix the error above and commit. To use another copy of Quarto, run git config release.quarto PATH"
}
touch "$site/.nojekyll" # Without this file, GitHub leaves out names that start with an underscore.
./check.sh "$site"
echo "Testing the code. This can take half an hour."
(cd "$work/code" && uv run --quiet pytest -q) || stop "Some tests failed." "fix them and commit"

# --- Put the website in one commit that follows the last one ---

set -- "$code:refs/heads/next" "$code:refs/tags/v$version"
if [ "$version" = "$final" ]; then
    export GIT_AUTHOR_EMAIL="$email" GIT_COMMITTER_EMAIL="$email"
    # A separate index lets Git store the website without touching this copy's own files.
    export GIT_INDEX_FILE="$work/index"
    git --git-dir="$(git rev-parse --absolute-git-dir)" --work-tree="$site" -C "$site" add --all --force .
    files=$(git write-tree)
    unset GIT_INDEX_FILE
    last=$(published gh-pages)
    pages=$(git commit-tree "$files" ${last:+-p "$last"} -m "Release $version")
    set -- "$@" "$code:refs/heads/main" "$pages:refs/heads/gh-pages"
fi

# --- Ask, then publish ---

echo
echo "Release $version will be public at $address"
[ "$version" = "$final" ] && echo "  For:       everyone. To look at the website now, open $site/index.html" ||
    echo "  For:       people who want to try it early. The website and the main branch stay as they are."
echo "  Files:     $(git ls-tree -r --name-only "$code" | wc -l | tr -d ' ')"
echo
echo "New commits:"
git log --format='  %h %an <%ae>: %s' "$code" $(git for-each-ref --format='^%(objectname)' refs/remotes/github) |
    tr -d '\033' # Other people may have written these messages, so do not let them change the terminal.
last=$(published main)
[ -z "$last" ] || { printf '\nChanged since the last release:\n' && git --no-pager diff --stat "$last" "$code"; }
printf '\nNotes:\n'
cat "$work/notes.md"
echo
printf 'Publish it? (yes/no) [no]: '
read -r answer || answer=no
[ "$answer" = yes ] || { echo "Nothing was published."; exit 0; }

# --atomic publishes every part or none of them. check.sh has already run, so skip Git's hook.
git push --quiet --atomic --no-verify github "$@"
[ "$version" = "$final" ] && early=false || early=true
gh release create "v$version" --repo "$address" --verify-tag --title "Exclosure $version" \
    --prerelease="$early" --notes-file "$work/notes.md" >/dev/null ||
    stop "Version $version is published, but its page of notes is not." \
        "add the notes from CHANGELOG.md at ${address%.git}/releases/new?tag=v$version"
echo "Published version $version. The website can take a few minutes to change."
