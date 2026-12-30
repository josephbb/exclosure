# 41. Publish results and their record together

**Status:** Accepted

## Context

Writing a build record could fail after earlier results had been discarded. Nono rollback covers commands inside a sandbox. The signer publishes results outside it.

## Decision

Serialize publishers with a directory lock. Prepare the new folders on the project's filesystem. Keep earlier folders until a complete read-only build record is linked into place (BLD-15). Restore the folders on a caught error. Preserve hand-edited files under a unique name in `scratch/replaced-results/`.

## Consequences

Budget space for both builds and any manual edits. Readers can observe the short interval between renames. A duplicate of a manual edit can remain in scratch after a failed record write. Interrupted recovery or power loss may require restoring the hidden staging folder. Use a single local filesystem that supports locks, hard links and renames.
