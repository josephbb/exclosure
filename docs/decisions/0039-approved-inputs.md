# 39. Give a build only reviewed inputs

**Status:** Accepted

## Context

An analysis can read a weights table outside the paths that approval covers. Changing the table then changes the result without another review. A nono profile controls access to a directory. Git decides which version belongs there.

## Decision

Use the same list of project code for approval, verification, builds and approved downloads (BLD-14). Include the optional `inputs/` folder. Read regular files from the chosen commit. Link the sealed data folders as before. This narrows the clean copy in [decision 7](0007-build-in-a-clean-copy.md).

## Consequences

Move existing lookup tables into `inputs/` and update their paths. Commit and approve the changes. Keep observations in sealed data. Replace links and submodules in project code with ordinary files. Notes and manuscripts can still change independently.
