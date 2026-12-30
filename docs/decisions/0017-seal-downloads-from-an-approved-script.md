# 17. Seal downloads from an approved script

**Status:** Accepted

## Context

Some raw data come from a website or an API, and only a script can fetch them. An agent can write that script. The data have to be sealed before an analysis uses them, because the source can change and the same script may return something else next month.

Nothing covered the step between the script and the seal. A build has no network access. `exclosure run` has it, but it runs code that nobody has approved and writes to `scratch/`, where an agent can change the files before the user seals them.

We considered letting a build use the network. A build must give the same results each time, and a download may not.

## Decision

`exclosure data download SCRIPT` runs a script from the approved project code, in a clean copy that agents cannot reach, and seals what it writes in `data/raw/`. The signed manifest names the script, its commit, and its approval.

The script has the same network limit as an agent in the project. It does not receive API keys. [Decision 18](0018-let-nono-add-api-keys.md) covers sources that need one. It writes to the folder that `--output` names, as the main script does.

## Consequences

- A reader can trace each downloaded file to the code that fetched it, and to the person who approved that code.
- The analysis reads only sealed files, so it does not depend on the source staying the same.
- To replace a download, the user removes the old files first. The earlier manifests still list them.
- A script can still alter the data while it fetches them. A person must read it.
- Builds and downloads share the code that prepares a clean copy, so that both get the same protection.
