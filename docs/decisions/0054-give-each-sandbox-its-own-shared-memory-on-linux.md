# 54. Give each sandbox its own shared memory on Linux

**Status:** Accepted

## Context

On Linux, Python code that used several processes at once stopped with an error in the sandbox. Python's processes coordinate through semaphores, which Linux keeps in `/dev/shm`. We left this folder out of the sandbox, because all of a user's programs share it. Through it, an agent could read and change the memory of another analysis.

nono 0.84.0 can give a program an empty folder in place of a real one, with a mount namespace. We tried this on Ubuntu 26.04. Python could then start processes in each of its three ways, with and without a network limit. The program found no trace of other programs' memory, and what it left behind ended with it.

## Decision

On Linux, each sandbox gets an empty `/dev/shm` of its own.

- **This needs the same one-time setup** as a network limit ([record 35](0035-enforce-a-network-limit-on-linux-with-a-namespace.md)). Exclosure tries it once for each command. Without the setup, the sandbox has no `/dev/shm`, as before. `exclosure setup` then says so, and so does a run or a build that fails.
- **A snapshot leaves the folder out.** nono makes snapshots outside the sandbox, where it sees the real folder.
- **`exclosure restore` stays in a sandbox of its own.** Without one, nono's own undo deletes the files that other programs have put in `/dev/shm` since the session. We saw this in a test.

## Consequences

- Python code can use several processes on Linux, once the setup is done. We tested this with Python's own tools, and with PyMC 6.5.1, which fitted a model with two chains at once.
- The folder holds 1 MB, and nono has no setting for its size. Code that puts more into `multiprocessing.shared_memory` stops with a bus error.
- nono also gives each program a `/tmp` of its own, and hides the sockets of services such as Docker. If one of those services replaces its socket, nono ends the session, so that the program can't reach the new one.
- On macOS, nothing changes. Several processes already worked there, and a program can reach shared memory whose exact name it knows. nono has no setting for that.
