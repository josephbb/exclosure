#!/bin/sh
# Run the tests, several files at a time. Many tests wait for a sandbox, so this saves most of the time.
#
#   ./test.sh            every test
#   ./test.sh PATH ...   only the tests in these files or folders
set -eu
cd "$(dirname "$0")"
[ $# -gt 0 ] || set -- tests

# Some tests have time limits, which they can miss on a busy computer. So use a third of its processors.
at_once=$((($(getconf _NPROCESSORS_ONLN) + 2) / 3))

# Show one line for each file, or everything if a test in it failed.
run='
if shown=$(uv run --no-sync pytest -q -p no:cacheprovider "$1" 2>&1); then
    echo "$1: $(printf "%s\n" "$shown" | tail -n 1)"
else
    printf "%s\n" "$shown"
    exit 1
fi'

uv sync --quiet # Once, so that the parts do not all try to.
find "$@" -name 'test_*.py' | sort | xargs -n 1 -P "$at_once" sh -c "$run" sh
