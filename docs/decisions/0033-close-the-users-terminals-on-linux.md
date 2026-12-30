# 33. Close the user's terminals on Linux

**Status:** Accepted

## Context

[Decision 27](0027-close-the-users-other-terminals.md) closed the user's other terminals on macOS, and left Linux open. On Ubuntu 26.04, a program in nono's sandbox read what was typed in another terminal. A program that a session left running also read its own terminal after the session ended. It could catch a password for `sudo` in this way.

On Linux, nono's rules can only allow. Two of its groups allow `/dev/pts`, the folder that holds every terminal, among the basic files that programs need. nono can also hide a folder, but Ubuntu refuses this unless an administrator allows it for nono.

## Decision

Exclosure leaves out these two groups. It asks nono what they contain, and allows the same paths, with two exceptions. If it cannot read nono's answer, it does not start the program.

The first exception is the terminals: `/dev/pts`, `/dev/stdin`, `/dev/stdout`, and `/dev/stderr`. nono gives each session a terminal of its own, but takes the last three as names for the user's.

The second is `/tmp`, because nono takes a snapshot of every folder that a profile lets a program write to. Undoing a session could then change files of other programs. nono can leave a folder out of its snapshots only by a part of its path, which would also leave out a project's own `src/tmp`.

## Consequences

- An agent cannot open the user's terminals, during a session or after it. It receives only what the user types into the session itself.
- A program still uses the terminal of its session, because it receives it already open. If a command runs directly in that terminal, it cannot open `/dev/stdout` or `/dev/stderr` by name. It can use `>&1` and `>&2` instead. OpenCode's commands are not affected.
- Exclosure keeps no copy of nono's list, so it follows nono's updates.
- On Ubuntu 26.04, we compared 82 paths with and without the change. Only the exceptions differed.
- Each session has its own temporary folder, so few programs need `/tmp`. One that insists on it stops with an error. Before, it could create files there, but not read them.
- A program on Linux cannot open terminals of its own. nono already prevented this.
