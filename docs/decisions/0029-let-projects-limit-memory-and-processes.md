# 29. Let projects limit memory and processes

**Status:** Accepted

## Context

A mistake in an agent's code can fill the memory or start thousands of processes. On a shared server, this stops other people's work too. On Linux, nono can limit both, with a feature of the kernel. macOS has nothing like it.

## Decision

A project sets its limits in `exclosure.toml`, under `[limits]`. They apply to agents, and to all code that Exclosure runs in the project. A template can set them for new projects. The default is no limit.

On a Mac, Exclosure says that the limits do not apply, and continues. If it cannot read a limit, it stops.

## Consequences

- If a session uses too much memory, Linux stops all of it, including the agent. If it starts too many processes, it cannot start more.
- nono refuses to start if the kernel cannot apply a limit.
- A limit belongs to the project, so a smaller computer may need a lower one.
- We have tested only that Exclosure gives nono the right limits. Whether they hold still needs a test on Linux.
