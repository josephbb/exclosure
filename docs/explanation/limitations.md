# Limitations

Exclosure's protections are not the same on every computer, and no limit rules out every way that data can leak. This page lists what differs between macOS and Linux, and what to know before you rely on a limit. Exclosure has been tested on macOS and Ubuntu 26.04.

## What differs between operating systems

| Protection | macOS | Linux |
|---|---|---|
| Limit network access (AGT-16) | Yes | Yes, after a one-time setup. See [Advanced](#advanced). |
| Hide a model's API key from the agent (KEY-5) | Yes | Yes, after the same one-time setup |
| Use several processes at once, as PyMC does | Yes | Yes, after the same one-time setup. See [Using several processes](#using-several-processes-on-linux). |
| Control who may open your files (`chmod`) | Yes | No. The agent can change this, even outside the project. |
| Limit memory and processes (LIM-1) | No | Yes |
| Record the sites a session reached | Yes | Yes, with a limit |
| Close your other terminals (AGT-27) | Yes | Yes |

On both systems, the installer can reach any site while a build installs packages. The approved analysis then runs without network access (BLD-4).

## No limit rules out every leak

A network limit makes a leak less likely. It does not make one impossible.

- A hosted model receives everything that its agent reads. A listed site can receive data too.
- All of a user's agents share one folder of settings. An agent with open access could send out what a limited agent left there. To close this gap, limit the computer, not only one project.
- On macOS, a program can look up any internet address, even under a limit, and the name it looks up can carry a little information out.

Do not use this version with data that must stay private.

## Advanced

### Isolating network access [Linux]{.osflag .linux}

On Linux, a network limit (`ask`, `listed`, or `local`) runs the session in its own network namespace. The namespace has only its own loopback and the nono proxy, so the kernel refuses every other address. This closes a gap that a shared network stack would leave open: a program could otherwise change a connection's address in the moment between nono's check and the connection itself, and slip out. For the reasoning, see [decision 35](../decisions/0035-enforce-a-network-limit-on-linux-with-a-namespace.md).

A session also runs in a namespace, even with open access, while nono holds a model's API key. See [decision 36](../decisions/0036-let-nono-hold-model-keys-on-linux.md). It can still reach any site, but only through nono. A program that ignores the usual proxy settings cannot connect, as on macOS. This includes SSH, and most programs that connect to a database.

The namespace needs an unprivileged user namespace. Ubuntu 23.10 and later restrict this by default. Until an administrator allows it once, a limit fails, Exclosure leaves out each model that needs a key, and code can't [use several processes](#using-several-processes-on-linux). nono refuses to start a session when it cannot create the namespace, so a limit is never enforced in name only (AGT-5).

To allow it:

1. Check whether your computer restricts user namespaces:

   ```bash
   cat /proc/sys/kernel/apparmor_restrict_unprivileged_userns
   ```

   If this prints `1`, do the rest. If the file is missing or prints `0`, you need no setup.

2. Create an AppArmor profile that lets the nono binary create a user namespace:

   ```bash
   NONO=$(command -v nono)
   sudo tee /etc/apparmor.d/nono >/dev/null <<EOF
   abi <abi/4.0>,
   include <tunables/global>
   profile nono $NONO flags=(unconfined) {
     userns,
     include if exists <local/nono>
   }
   EOF
   sudo apparmor_parser -r /etc/apparmor.d/nono
   ```

This is the profile that nono documents. It lets any local user obtain an unprivileged user namespace through nono, which is the same trade that Ubuntu makes for its own bubblewrap profile.

A model on this computer's own `localhost` is out of reach from an isolated session, because the session has its own loopback. To use such a model, add `"apiKey": "none"` next to its address in your OpenCode settings. nono then passes on the agent's requests to it. On macOS, a model on this computer stays reachable without this.

### Using several processes on Linux

Python's processes share memory to work together. Linux keeps this memory in one folder, `/dev/shm`, for all of your programs. After the [one-time setup](#advanced), each session, run, and build gets an empty folder of its own there, so it can't reach the memory of your other programs (AGT-29). For the reasoning, see [decision 54](../decisions/0054-give-each-sandbox-its-own-shared-memory-on-linux.md).

- **Without the setup,** the sandbox has no such folder. Python code that uses several processes stops with `PermissionError`.
- **The folder holds only 1 MB.** That is enough for most code, including Python's `ProcessPoolExecutor`. Code that puts a larger array in `multiprocessing.shared_memory` stops with a bus error. Use `multiprocessing.RawArray` instead, or save the array to a file.
- **A session can end early.** nono also hides the sockets of services such as Docker. If one of those services replaces its socket, for example during an update, nono ends the session, and Exclosure tells you. Your files stay, and you can start again.
