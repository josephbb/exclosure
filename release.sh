#!/bin/sh
# Publish a release on GitHub: the code and the website, without the history of how they were made.
#
#   ./release.sh VERSION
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
email=$(git config release.email) || stop "Which email address should the release show?" \
    "run git config release.email ADDRESS. GitHub lists a private one in Settings, under Emails."
address=$(git remote get-url github 2>/dev/null) || stop "This copy does not know where to publish." \
    "run git remote add github https://github.com/josephbb/exclosure.git"
quarto=$(git config release.quarto || echo quarto) # Someone may have several copies, and not all may work.
command -v "$quarto" >/dev/null || stop "Quarto builds the website, and it is not installed." \
    "install it from https://quarto.org/"

for stated in "$(uv version --short)" "$(uv run --quiet exclosure --version)"; do
    [ "${stated#exclosure }" = "$version" ] || stop "The code says that it is ${stated#exclosure }, not $version." \
        "change the version in pyproject.toml and src/exclosure/__init__.py, then commit both and uv.lock"
done
[ "$(git branch --show-current)" = main ] || stop "Releases come from the main branch." "run git switch main"
[ -z "$(git status --porcelain)" ] || stop "Some changes are not committed." "commit them, or set them aside"

# Tags go to a place of their own, because the tags in this copy may mean something else.
git fetch --quiet --prune --no-tags github '+refs/heads/*:refs/remotes/github/*' '+refs/tags/*:refs/releases/*'
! git rev-parse --quiet --verify "refs/releases/v$version" >/dev/null ||
    stop "Version $version is already published." "choose the next version"

# --- Build the website and test the code in a clean copy ---

# A clean copy shows whether the release works without files that only this computer has. It is not
# in the temporary folder, because agents can write there, and the tests check that they cannot
# change Exclosure itself.
work=$(mktemp -d "$HOME/.exclosure-release.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/code"
git archive HEAD | tar -xf - -C "$work/code"
site="$work/code/docs/_site"

echo "Building the website."
(cd "$work/code" && "$quarto" render docs) >"$work/website.log" 2>&1 || {
    tail -n 5 "$work/website.log" >&2
    stop "The website could not be built." \
        "fix the error above and commit. To use another copy of Quarto, run git config release.quarto PATH"
}
touch "$site/.nojekyll" # Without this file, GitHub leaves out names that start with an underscore.
echo "Testing the code. This takes about five minutes."
(cd "$work/code" && uv run --quiet pytest -q) || stop "Some tests failed." "fix them and commit"

# --- Look for private details ---

server=$(git remote get-url origin 2>/dev/null | sed -E 's|^[a-z]+://||; s|^[^/@]*@||; s|[:/].*||')
for private in "$server" "$HOME" "$(git config user.email)"; do
    case "$private" in "" | github.com | "$email") continue ;; esac
    found=$(git grep -lF -e "$private" HEAD -- && true; cd "$site" && grep -rlF -e "$private" . || true)
    [ -z "$found" ] || stop "These files contain \"$private\", which looks private:
$found" "take it out and commit"
done

# --- Put each part in one commit that follows the last release ---

export GIT_AUTHOR_EMAIL="$email" GIT_COMMITTER_EMAIL="$email"
commit() {
    previous=$(published "$2")
    git commit-tree "$1" ${previous:+-p "$previous"} -m "Release $version"
}
# A separate index lets Git store the website without touching this copy's own files.
export GIT_INDEX_FILE="$work/index"
git --git-dir="$(git rev-parse --absolute-git-dir)" --work-tree="$site" -C "$site" add --all --force .
pages=$(commit "$(git write-tree)" gh-pages)
unset GIT_INDEX_FILE
code=$(commit "HEAD^{tree}" main)

# --- Ask, then publish ---

echo
echo "Release $version will be public at $address"
echo "  Shown as:  $(git show --no-patch --format='%an <%ae>' "$code")"
echo "  Code:      $(git ls-tree -r --name-only "$code" | wc -l | tr -d ' ') files"
echo "  Website:   $(git ls-tree -r --name-only "$pages" | wc -l | tr -d ' ') files. To look at it now, open $site/index.html"
echo
last=$(published main)
if [ -n "$last" ]; then
    echo "Changed since the last release:"
    git --no-pager diff --stat "$last" "$code"
    # Someone may have merged a change on GitHub. This release holds only what is in this copy.
    others=$(git log --format='  %h %an: %s' "$last" --not $(git for-each-ref --format='%(objectname)' refs/releases) |
        tr -d '\033') # Other people wrote these messages, so do not let them change the terminal.
    [ -z "$others" ] || printf '\nThese changes were made on GitHub. The release undoes any that you have not copied here:\n%s\n' "$others"
else
    echo "This is the first release, so all of these become public:"
    git ls-tree --name-only "$code" | sed 's/^/  /'
fi
echo
printf 'Publish it? (yes/no) [no]: '
read -r answer || answer=no
[ "$answer" = yes ] || { echo "Nothing was published."; exit 0; }

# --atomic publishes every part or none of them.
git push --quiet --atomic github "${code}:refs/heads/main" "${code}:refs/tags/v$version" "${pages}:refs/heads/gh-pages"
echo "Published version $version. The website can take a few minutes to change."
