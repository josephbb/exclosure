#!/bin/sh
# Install the exclosure command for this user, or update it.
#
# From a copy of the repository:   ./install.sh
# From another place:              ./install.sh ADDRESS_OR_WHEEL
#
# This needs no administrator rights. To undo it: uv tool uninstall exclosure
set -eu

folder=$(cd "$(dirname "$0")" && pwd)
source=${1:-$folder}

# --- Look for the programs that Exclosure uses ---

missing=""
for program in git uv nono; do
    command -v "$program" >/dev/null 2>&1 || missing="$missing $program"
done

# Print the commands that install what is missing, as README.md gives them.
show_missing() {
    echo "Still needed:$missing. To install:"
    if command -v brew >/dev/null 2>&1; then
        echo "  brew install$missing"
        return
    fi
    for program in $missing; do
        case $program in
            git) echo "  sudo apt install git   (or your own system's way to install Git)" ;;
            uv) echo "  curl -LsSf https://astral.sh/uv/install.sh | sh" ;;
            nono) echo "  curl -fsSL https://nono.sh/install.sh | sh" ;;
        esac
    done
}

case $missing in
    *uv*)
        echo "Nothing was installed, because Exclosure needs uv." >&2
        show_missing >&2
        echo "  Next step: do that, open a new terminal, then run this again." >&2
        exit 1
        ;;
esac

# --- Install the versions that were tested ---

# "uv tool install" ignores uv.lock, which names the packages that Exclosure was tested with. So get those
# first, which also checks their hashes. Then install the same versions, for the same Python.
# This is not in the temporary folder, because agents can write there.
work=$(mktemp -d "$HOME/.exclosure-install.XXXXXX")
trap 'rm -rf "$work"' EXIT
if ! UV_PROJECT_ENVIRONMENT="$work/packages" \
    uv sync --project "$folder" --quiet --frozen --no-dev --group build --no-install-project; then
    echo "Nothing was installed, because uv could not get the packages that Exclosure needs (SUP-2)." >&2
    echo "  Next step: if the message above says 'Hash mismatch', a package was changed after we tested it." >&2
    echo "  Do not install it another way. Tell us, as SECURITY.md describes." >&2
    echo "  Otherwise, update uv, check your internet connection, and try again." >&2
    exit 1
fi
uv export --project "$folder" --quiet --frozen --no-dev --group build --no-emit-project \
    --output-file "$work/versions.txt"

# uv builds a separate copy, so later changes to the repository do not affect it.
uv tool install --quiet --force --reinstall-package exclosure --python "$work/packages/bin/python" \
    --constraints "$work/versions.txt" --build-constraints "$work/versions.txt" "$source"
rm -rf "$work" # The setup below can take a while, and it does not need this.

bin=$(uv tool dir --bin)
echo "Installed $("$bin/exclosure" --version) in $bin."

# Add uv's folder of commands to PATH in the shell's startup file, if it is not there.
case ":$PATH:" in
    *":$bin:"*) ;;
    *)
        if uv tool update-shell; then
            echo "Open a new terminal so that it can find the command."
        else
            echo "Could not change your shell's startup file. Add this line to it:"
            echo "  export PATH=\"$bin:\$PATH\""
        fi
        ;;
esac

# --- Say what comes next ---

if [ -n "$missing" ]; then # Someone who only checks projects does not need nono, so this is no error.
    show_missing
    echo "Next step: do that, open a new terminal, then run: exclosure setup"
elif [ -f "$HOME/.config/exclosure/config.toml" ]; then
    echo "What to do after an update: https://github.com/josephbb/exclosure/blob/main/CHANGELOG.md"
elif [ -t 0 ] && [ -t 1 ]; then
    echo "Now Exclosure sets up this computer. To do it later, press Control+C, then run: exclosure setup"
    echo
    "$bin/exclosure" setup || true # It says itself what is not ready.
else
    echo "Next step: exclosure setup"
fi
