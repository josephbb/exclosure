# 35. Enforce a network limit on Linux with a namespace

**Status:** Accepted

## Context

[Record 10](0010-limit-network-access-by-site.md) limits network access by site, and nono enforces the limit. It worked only on macOS. OpenCode needs a local server of its own, on a port that changes, so a limit on Linux had to allow a range of local ports. That range reopened a way out: nono reads the address of each connection from the program's own memory, so a program could change the address, from a local port to an outside one, in the moment between nono's check and the connection. We confirmed this by racing the address on Ubuntu, and a connection reached an outside address (AGT-16).

nono offers a network namespace (`linux.isolate`) that gives the program a fresh network stack with only its own loopback and the nono proxy. The kernel refuses every other address, so there is no check to race. Creating the namespace needs an unprivileged user namespace, which Ubuntu 23.10 and later restrict by default.

## Decision

On Linux, a real limit (`ask`, `listed`, or `local`) runs the session in a nono network namespace, with `network` and `loopback`. OpenCode reaches its own server on the namespace's loopback, so Exclosure opens no port to the computer. Open access stays direct, without a namespace. A build blocks every address without a namespace, because it opens no port to race against.

The user installs a one-time AppArmor profile for the nono binary, so that nono may create the namespace. If nono cannot create it, it refuses to start the session, so a limit is never enforced in name only.

## Consequences

- A limit holds on Linux, and the race no longer reaches an outside address. A test tries the race and expects no escape.
- The session's loopback is its own, so a model on the computer's own localhost is out of reach from a limited session. Reach a model as a listed site through the proxy instead. On macOS, a model on this computer stays reachable under a limit.
- Turning this on is a one-time step that needs an administrator, described under Advanced in [Limitations](../explanation/limitations.md).
- With a limit, nono's proxy records the sites that a Linux session visits, as on macOS. Without a limit, it still does not.
- This supersedes the last consequence of record 10, that limits work only on macOS.
