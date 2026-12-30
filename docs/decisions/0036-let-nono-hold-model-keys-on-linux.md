# 36. Let nono hold model keys on Linux

**Status:** Accepted

## Context

[Record 20](0020-let-nono-hold-model-keys.md) has nono hold a model's API key, so that the agent can use the key but not read it. It worked only on macOS. While nono holds a key, it refuses every connection that does not go through its proxy, and OpenCode needs a local server of its own on a port that changes. On Linux, nono could not allow that.

[Record 35](0035-enforce-a-network-limit-on-linux-with-a-namespace.md) has since given sessions with a network limit a namespace, where OpenCode reaches its own server. We tested whether nono can hold a key in the same namespace. On Ubuntu 26.04 with nono 0.84.0, OpenCode used a model and ran a command, with open access and with a limit. An attack read the variables and memory of a program that it started, but not those of nono, and did not find the key.

## Decision

On Linux, a session runs in a nono network namespace whenever nono holds a model's key, even with open access. With open access, nono allows every site, as on macOS ([record 26](0026-send-open-access-through-nono.md)).

Before Exclosure gives nono a key, it tries to create a namespace. If that fails, it leaves out the model and names the one-time setup. The session still starts, because the user may have another model.

A session in a namespace cannot reach a model on this computer that needs no key. Exclosure says so, and how to change it: with `"apiKey": "none"` in the OpenCode settings, nono passes on the requests.

Downloads that use a key do not need a namespace, because they need no local server.

## Consequences

- An agent on Linux can no longer read a model's key that the user keeps in OpenCode's settings or in the environment file.
- The same one-time setup serves network limits and keys.
- On Linux, a program that ignores the usual proxy settings cannot connect while nono holds a key, even with open access. Before, it could.
- A user who already has a model without a key on this computer must change its settings if another model has a key.
- An agent can still read a sign-in, and a key that the user gives it with `exclosure start auth login`.
- This supersedes the last consequence of record 20, that holding a key works only on macOS.
