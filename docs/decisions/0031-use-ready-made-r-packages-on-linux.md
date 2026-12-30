# 31. Use ready-made R packages on Linux

**Status:** Accepted

## Context

CRAN has packages that are ready to run for macOS and Windows, but not for Linux. There, R must build each one. This is slow, and some packages need libraries that only an administrator can install. In the sandbox, it failed for every package with compiled code, because nono does not share the compiler's own files. R did not start either on Ubuntu, which keeps R's settings in `/etc/R`.

## Decision

On Linux, Exclosure installs R packages from [Posit's copy of CRAN](https://packagemanager.posit.co), which has them ready to run for most distributions. `renv.lock` still names CRAN, so a project works the same on a Mac.

The sandbox can also read `/etc/R`, `/usr/include`, and `/usr/libexec`. nono has no group for these. They hold settings and tools that every user of the computer can read.

## Consequences

- On Ubuntu 26.04, 61 packages installed in 16 seconds.
- Builds on Linux trust Posit's copies of the packages.
- If a package is not ready to run, R builds it. This can still need a library from an administrator.
