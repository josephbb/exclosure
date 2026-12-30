# 26. Send open access through nono

**Status:** Accepted

## Context

Programs on one computer take requests from each other through local sockets, without the network. If a program has open network access, nono also lets it use every local socket of the user's programs.

We tested this with nono alone, and with Exclosure. An agent could sign with the user's SSH key by asking `ssh-agent`, and run a command outside the sandbox by asking `tmux`. When nono limits the network, it refuses local sockets, except in folders that are named for them.

## Decision

On macOS, open access goes through nono as well. nono allows every site, but refuses direct connections and local sockets. Before each session, Exclosure tests that a direct connection fails.

Each sandbox gets a private folder in `/tmp` for sockets of its own. Python needs them to share data between processes, and OpenCode to run commands.

On Linux, nono has a separate setting for local sockets, and Exclosure turns it on. We have not tested it.

## Consequences

- A program that ignores the usual proxy settings cannot connect, even with open access. This includes SSH, and most programs that connect to a database. The user can run that step, and add the result with `exclosure data add`.
- nono's records name the sites that an agent visits, also with open access.
- nono refuses the address where cloud providers hand out credentials.
- An agent can still reach every server on this computer through its network port.
- With limited access, OpenCode's first command used to wait 20 seconds for a folder that it could not use. It now has one.
