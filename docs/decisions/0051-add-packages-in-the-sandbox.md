# 51. Add packages in the sandbox

**Status:** Accepted

## Context

An agent can suggest a harmful package, such as one whose name is almost the same as a well-known one. To add a package, people ran `uv add` or `renv::install()`. Both install it at once, with the user's own permissions. Some Python packages, every R package on Linux, and a few R packages on a Mac run their own code when they are installed. So one wrong name could give away all of the user's files, before any of Exclosure's protections apply.

Decision 50's setting `no-build = true` makes uv refuse such a package. renv has no equivalent on Linux. And someone who needs the package had to remove the setting, and then ran its code without any protection.

## Decision

`exclosure package add` changes only the list of packages. It leaves the installation to builds, runs, and agents' sessions, which do it in the sandbox.

- **It works on a copy.** nono lets the command write to a temporary folder that holds only the list and the lockfile, and to the folder where builds keep their downloads.
- **For Python, uv chooses the versions,** without running any code. If a package must run its own code to say what it needs, Exclosure asks first. Then uv tries again and may run it, in the same sandbox.
- **For R, our own script chooses them** from CRAN's list. `exclosure new` already used this script. renv's own command to add a package also installs it.
- **It takes only the lockfile back** after a package's code ran, and refuses a link in its place.
- **It shows a link to each package's page, and asks.** Pressing Return means no.

We considered copying the project into the sandbox and running `uv add` and `renv::install()` there. That would download and build every package just to choose versions, and would run code from R packages without need.

## Consequences

- Adding a package takes seconds, and runs no code from it in most cases.
- The package isn't in the user's own library afterward. Someone who works in RStudio or a notebook has to install it there, with their own permissions.
- Code from a package that the user agreed to can influence what the new lockfile says. The user sees each new name and version, and approves the lockfile before a build.
- For R, it adds only the newest version from CRAN. An older version, or a package from another site, still needs `renv::install()`.
- A project whose `pyproject.toml` names a local folder as a package can't use this command, because the copy lacks that folder.
- Nothing stops people from using `uv add` or `renv::install()`. In a new Python project, uv still refuses packages that must run their code.
