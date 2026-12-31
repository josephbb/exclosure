# 50. Install the packages that were tested

**Status:** Accepted

## Context

Exclosure uses one package, copier, to create projects. Copier brings about 20 more. Any of them could one day contain harmful code, for example if someone takes over a maintainer's account. Such a version is often noticed and removed within days.

`uv.lock` names the exact versions that Exclosure was tested with, and the hash of each file. But `install.sh` ran `uv tool install`, which ignores that file and takes the newest versions. Each command also loaded all of the packages, even one that signs or checks a project.

## Decision

- **`install.sh` installs what `uv.lock` names.** It first gets those packages with `uv sync`, which stops if a hash differs. Then it gives the versions to `uv tool install`. This includes hatchling, the tool that builds Exclosure.
- **Only `exclosure new` loads copier.** Every other command uses only Python's standard library.
- **`uv.lock` takes no version from the last week.** The setting `exclude-newer` in `pyproject.toml` leaves them out.
- **GitHub looks for known vulnerabilities every day**, with `uv audit`, in the packages of the released version.

We considered exact versions in `pyproject.toml` instead. They would also protect someone who runs `uv tool install` directly, but they carry no hashes, and repeat what `uv.lock` says.

## Consequences

- People get a fix to one of these packages only with a new version of Exclosure. The daily check says when one is needed.
- A fix that is less than a week old needs an exception. `RELEASING.md` says how to add one.
- `uv tool install` without `install.sh` still takes the newest versions.
- `uv audit` is experimental, so a new version of uv may change it. If the command is gone, the daily check fails, and we notice.
- This doesn't cover the programs that people install themselves: Git, uv, nono, OpenCode, and R.
