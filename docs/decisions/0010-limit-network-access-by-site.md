# 10. Limit network access by site

**Status:** Proposed

## Context

An agent needs the network for a hosted model and for packages. The same access lets it send data anywhere. Some users have a model on their own computer and need no other site.

## Decision

Agents have one of three kinds of access: any site, only listed sites, or only this computer. The user sets it for the computer, and a project or template can only tighten it. The default is any site, so that Exclosure works with a hosted model without more setup. nono enforces the limit, and Exclosure tests it before each session.

Code started with `exclosure run` has the same limit, because an agent may have written it. Exclosure installs the project's packages before a limited session, so that the agent can run code without reaching a package site.

## Consequences

- A user of a local model can keep an agent off the internet with one command.
- "Only this computer" allows every local server, not only the model's. OpenCode needs a local server of its own, on a port that changes.
- A listed site can still receive data, and a hosted model always does.
- Limits work only on macOS for now. On Linux, nono cannot allow all local ports, so Exclosure refuses to start with a limit.
