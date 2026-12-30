# 30. Refuse a Linux where agents can empty files

**Status:** Accepted

## Context

On Linux, nono relies on Landlock, which is part of the kernel. Before Linux 6.2, Landlock [cannot stop a program from emptying a file](https://docs.kernel.org/userspace-api/landlock.html#file-truncation-abi-3) that the program may only read. An agent could then destroy the sealed data, although it could not edit them. nono starts anyway, because its other protections work.

The version number does not settle this, because some distributions add newer abilities to an older kernel.

## Decision

On Linux, Exclosure asks nono what the kernel can do, with `nono setup --check-only`. If the kernel cannot protect files from being emptied, Exclosure starts nothing in the sandbox. `exclosure setup` says so too.

## Consequences

- Agents and builds cannot run on Debian 12, or on Ubuntu 22.04 with its original kernel.
- Commands that do not need the sandbox still work there, such as `exclosure verify`.
- Exclosure depends on the words in nono's report. If nono changes them, Exclosure refuses to start until we update it.
- We have tested this only with a stand-in for nono. It still needs a test on Linux.
