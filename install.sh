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

if ! command -v uv >/dev/null 2>&1; then
    echo "Exclosure needs uv, which is not installed." >&2
    echo "  Next step: install it from https://docs.astral.sh/uv/, then run this again." >&2
    exit 1
fi

# "uv tool install" ignores uv.lock, which names the packages that Exclosure was tested with. So get those
# first, which also checks their hashes. Then install the same versions, for the same Python.
work=$(mktemp -d)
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

# Add uv's folder of commands to PATH in the shell's startup file, if it is not there.
bin=$(uv tool dir --bin)
case ":$PATH:" in
    *":$bin:"*) echo "Installed $("$bin/exclosure" --version) in $bin." ;;
    *)
        echo "Installed $("$bin/exclosure" --version) in $bin."
        if uv tool update-shell; then
            echo "Open a new terminal so that it can find the command."
        else
            echo "Could not change your shell's startup file. Add this line to it:"
            echo "  export PATH=\"$bin:\$PATH\""
        fi
        ;;
esac

for program in git nono; do
    command -v "$program" >/dev/null 2>&1 || echo "Still needed: $program (see README.md)"
done
echo "Next step: exclosure setup"
