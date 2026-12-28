# 11. Use each language's own lockfile

**Status:** Proposed

## Context

Exclosure could build only Python projects. Many scientists use R. A build must install the exact packages that the project lists, and people without Exclosure must be able to run the project too.

Two tools can do this for R. renv is common among R users and writes a lockfile, but does not install R itself. Nix can fix the version of R as well, but every collaborator would need Nix.

## Decision

Python projects use uv, and R projects use renv. A project uses one language, which `exclosure.toml` names. Each language has one file in `adapters/`, and the rest of Exclosure does not depend on the language.

If a Mac has several copies of R, Exclosure uses one that can install packages that are ready to run.

## Consequences

- R users can work on a project with tools that they know.
- renv hides packages that the lockfile does not list. Without this, code could use any package in the computer's own copy of R.
- `renv.lock` records the version of R, but does not install it. The build record says which version ran.
- R runs `.Rprofile` and the files in `renv/` when it starts, so these count as project code and need approval.
- A project cannot mix languages. An analysis that needs both must wait for a later version.
