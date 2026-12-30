# 23. Require nono 0.84.0, and leave more to it

**Status:** Accepted

## Context

Exclosure did some work that nono also does. It chose which of the user's variables a program receives, and it searched the list of running programs for its own sandboxes. More people review nono's code than ours.

Exclosure also worked with nono 0.68.0, which copies private files into a snapshot if an agent links to them. Each protection had to be tested on both versions, and left out where the older one lacked it.

## Decision

Exclosure needs nono 0.84.0 or later, and does not start an agent with an older version.

nono now passes on only the variables that Exclosure names, and sets the ones that Exclosure adds. `exclosure status` asks nono which sandboxes are running.

Two parts stay ours, because our tests showed that nono does not cover them:

- **The variables that nono itself receives.** Some of them change nono's checks. On macOS, an agent can also read the variables of a running program, including nono.
- **Stopping a session whose window has closed.** `nono stop` ends the session, but leaves the programs that it started.

## Consequences

- Users of an older nono must update it before they update Exclosure.
- nono's settings cannot set `PATH`. A program that needs its own search path starts through `/usr/bin/env`.
- nono does not know about agents outside a sandbox. Exclosure still finds those itself.
