# 7. Build in a clean copy

**Status:** Proposed

## Context

Results should come from code that a person approved, not from whatever happens to be in the folder. Agents can write to `src/` at any time, including during a build, and they keep their own copies of Python packages.

## Decision

`exclosure build` copies the approved code to a folder that agents cannot reach. It installs the packages in `uv.lock` there, apart from the agents' packages. It then runs `src/main.py` without network access. If the code succeeds, the new outputs replace the old ones, and Exclosure records what made them.

Outputs that the last build made are replaced. Any other file is moved to `scratch/replaced-results/` and never deleted.

## Consequences

- A failed build leaves the earlier results in place.
- Code that depends on `scratch/`, or on a file that is not committed, fails in a build.
- Every build runs everything. Skipping unchanged steps needs declared steps, which come later.
- Code cannot download anything during a build. Data must be sealed first.
- Only Python projects that use uv can be built for now.
