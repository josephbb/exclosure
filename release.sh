#!/bin/sh
# Publish a version on GitHub: the signed code, the notes about it, the website, and the Homebrew formula.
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
key=$(git config --type=path release.key) || stop "Which key signs releases?" \
    "make one and run git config release.key PATH, as RELEASING.md describes"
[ -s "$key.pub" ] || stop "The public key $key.pub is missing." "run ssh-keygen -y -f $key > $key.pub"
tap=$(git config release.tap) || stop "Which Homebrew tap offers this release?" \
    "make one and run git config release.tap ADDRESS, as RELEASING.md describes"
quarto=$(git config release.quarto || echo quarto) # Someone may have several copies, and not all may work.
command -v "$quarto" >/dev/null || stop "Quarto builds the website, and it is not installed." \
    "install it from https://quarto.org/"
gh auth status >/dev/null 2>&1 || stop "GitHub's command-line tool is missing, or not signed in." \
    "install it from https://cli.github.com/, then run gh auth login"

for stated in "$(uv version --short)" "$(uv run --quiet exclosure --version)" \
    "$(sed -n 's/^version: //p' CITATION.cff)"; do
    [ "${stated#exclosure }" = "$version" ] || stop "The code says that it is ${stated#exclosure }, not $version." \
        "change it in pyproject.toml, src/exclosure/__init__.py and CITATION.cff, then commit them and uv.lock"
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

# 'exclosure update' accepts only the keys that came with the version that someone already has. So the last
# release has to know this key. The first signed release brings its own (SUP-6).
keys=src/exclosure/release_keys
knows=$code
[ -z "$(git ls-tree --name-only refs/remotes/github/main "$keys/" 2>/dev/null)" ] || knows=refs/remotes/github/main
git grep --quiet --fixed-strings "$(cut -d ' ' -f 1,2 "$key.pub")" "$knows" -- "$keys" ||
    stop "People could not update to this version, because their copy does not know the key $key (SUP-6)." \
        "copy $key.pub to $keys, and commit it. If you change keys, sign one more release with the old one"

# --- Build the website and test the code in a clean copy ---

# A clean copy shows whether the release works without files that only this computer has. It is not
# in the temporary folder, because agents can write there, and the tests check that they cannot
# change Exclosure itself.
work=$(mktemp -d "$HOME/.exclosure-release.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/code"
git archive "$code" | tar -xf - -C "$work/code"
git clone --quiet "$tap" "$work/tap" 2>"$work/tap.log" || {
    cat "$work/tap.log" >&2
    stop "The Homebrew tap $tap could not be downloaded." "check that it exists, as RELEASING.md describes"
}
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
echo "Testing the code. This takes about 5 minutes on a fast computer."
"$work/code/test.sh" || stop "Some tests failed." "fix them and commit"

# --- Put the website in one commit that follows the last one ---

set -- "$code:refs/heads/next"
owner=$(git config user.name)
export GIT_AUTHOR_NAME="$owner" GIT_COMMITTER_NAME="$owner" GIT_AUTHOR_EMAIL="$email" GIT_COMMITTER_EMAIL="$email"
if [ "$version" = "$final" ]; then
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

# --- Sign ---

# The tag is made in another copy, because the tags in this one may mean something else.
git clone --quiet --bare --shared . "$work/signed.git"
git --git-dir="$work/signed.git" -c gpg.format=ssh -c gpg.ssh.program=ssh-keygen \
    tag --force --local-user "$key" --message "Exclosure $version" "v$version" "$code" ||
    stop "The release was not signed (SUP-6), so nothing was published." "check the key $key and its passphrase"
git fetch --quiet --no-tags "$work/signed.git" "refs/tags/v$version:refs/releases/v$version"

# --- Publish ---

# --atomic publishes every part or none of them. check.sh has already run, so skip Git's hook.
git push --quiet --atomic --no-verify github "$@" "refs/releases/v$version:refs/tags/v$version"
if [ "$version" = "$final" ]; then
    mkdir -p "$work/tap/Formula"
    sed -e "s/RELEASE_TAG/v$version/" -e "s/RELEASE_COMMIT/$code/" "$work/code/packaging/exclosure.rb" \
        >"$work/tap/Formula/exclosure.rb"
    git -C "$work/tap" add Formula/exclosure.rb
    { git -C "$work/tap" commit --quiet --message "exclosure $version" &&
        git -C "$work/tap" push --quiet origin HEAD:refs/heads/main; } || {
        echo "Homebrew does not offer version $version yet, because the tap did not take it." >&2
        echo "  Next step: fill in packaging/exclosure.rb, and add it to $tap as Formula/exclosure.rb" >&2
    }
fi
[ "$version" = "$final" ] && early=false || early=true
gh release create "v$version" --repo "$address" --verify-tag --title "Exclosure $version" \
    --prerelease="$early" --notes-file "$work/notes.md" >/dev/null ||
    stop "Version $version is published, but its page of notes is not." \
        "add the notes from CHANGELOG.md at ${address%.git}/releases/new?tag=v$version"
echo "Published version $version. The website can take a few minutes to change."
