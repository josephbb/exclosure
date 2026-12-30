# Limit memory and processes

A mistake in an agent's code can fill the memory, or start thousands of processes. On a shared server, that also stops other people's work. Use this guide to limit how much a project can use.

**These limits work only on Linux.** We have tested them on Ubuntu 26.04. On a Mac, Exclosure says that they do not apply, and continues.

## Set the limits

Edit `[limits]` in the project's `exclosure.toml`:

```toml
[limits]
memory = "16G"
processes = 500
```

| Setting | What it means | No limit |
|---|---|---|
| `memory` | The most memory that everything together can use: a whole number, then `K`, `M`, `G`, or `T` | `""` |
| `processes` | The most processes that can run at once. Each thread counts too | `0` |

The limits apply to agents, `exclosure run`, `exclosure build`, and `exclosure data download`, from the next one that you start. If a session or a run uses too much memory, Linux stops all of it, including the agent. If it has too many processes, it continues, but cannot start more.

A project from an earlier version has no `[limits]`. You can add the lines at the end of the file.

## Choose the numbers

- Leave room for the packages that you use. Numerical packages start a thread for each processor core, and each thread counts as a process.
- If something stops with exit code 137, it probably used too much memory.

To set the same limits in every new project, [add them to a template](share-a-template.md#limit-memory-and-processes).

## Prepare the computer

nono needs version 2 of a Linux feature named cgroups, and a systemd user session. Most current distributions have both. Exclosure starts the program through systemd, so the limits also work when you log in over SSH. Without cgroups or systemd, nono refuses to start the program, so a limit is never ignored.
