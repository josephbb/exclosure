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

# uv builds a separate copy, so later changes to the repository do not affect it.
uv tool install --quiet --force --reinstall-package exclosure "$source"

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
