# 24. Have nono check the sealed data as well

**Status:** Accepted

## Context

Exclosure signs a manifest of the sealed data with the user's SSH key, and checks it before and after each session. A reader can make the same check years later, with ordinary tools. But only our own code makes it before an agent starts, and that code could have a mistake.

nono can also sign files and check them. Its signatures need its own kind of key, and cover at most 1,000 files at once.

## Decision

The signed manifest stays, because it is for readers. nono's signature is a second check, for this computer only. It uses the same key as `AGENTS.md` ([record 22](0022-sign-agents-instructions.md)).

Exclosure signs the data for nono each time that the user seals or removes files. Before each session, nono checks that `data/raw/` holds exactly those files. If a file was changed, added, or deleted, the agent does not start.

If there are more than 1,000 files, nono cannot check them. Exclosure then warns the user, and relies on its own check.

The signature is in `data/`. In the project's main folder, it would make nono refuse every use there that lacks our key, including the user's own.

## Consequences

- A mistake in one check does not hide a change from the other.
- There are two signatures to keep up to date. Someone who clones a project, or receives newly sealed data, runs `exclosure sign` once. It signs only data that match the signed manifest.
- nono does not notice a new file whose name ends in `.bundle`. Our own check does.
- `exclosure verify` does not use nono's signature, because a reader does not have the key.
