# 28. Show what past sessions did

**Status:** Accepted

## Context

After a session, a user may want to know which sites the agent reached, or which session changed a file. nono notes this for every sandbox, and can tell whether its notes were changed. Exclosure kept these records in a separate folder for each project, and had no command to show them.

## Decision

`exclosure history` lists the sessions in a project, from nono's records. With a number, it shows one session: the sites that it reached or was refused, and the files that it changed in `src/` and `tests/`.

nono checks each record first. If a record does not match nono's log, Exclosure says so, and does not show which sites and files it names.

All projects share one folder for records and snapshots. Agents cannot read or change it.

## Consequences

- We wrote no code that records anything. If nono changes the form of its records, our tests fail.
- A record does not say what the agent sent to a site, or which commands it ran.
- nono keeps every record, but only the last 100 snapshots, for all projects together. The list of changed files comes from the snapshots.
- With open access on Linux, nono does not see which sites an agent visits. Exclosure says so.
