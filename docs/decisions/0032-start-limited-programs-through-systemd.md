# 32. Start limited programs through systemd

**Status:** Accepted

## Context

nono can limit memory and processes only in a part of the system that systemd manages for the user. A login over SSH is outside it, so nono refused every limit there. People reach most servers over SSH.

## Decision

If a project has limits, Exclosure starts nono with `systemd-run --user --scope`. This moves the program into the right part of the system, and keeps it in the same terminal. Without limits, nothing changes. nono still sets the limits.

## Consequences

- Limits work the same over SSH as at the computer itself.
- Without systemd, nono refuses to start the program, as before, so a limit is never ignored.
