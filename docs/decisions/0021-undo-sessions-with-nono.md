# 21. Undo sessions with nono's snapshots

**Status:** Accepted

## Context

An agent can leave the code worse than it was. Git can restore only what the user committed, and many scientists commit rarely. nono can take a snapshot of the folders that a program may change, and restore them later.

Used directly, nono's restore would damage other things. It considers every folder that the agent could change, and deletes whatever is not in the snapshot. Agents can change `scratch/`, which can be very large. They can also change their own folder, which holds their conversations about every project. We tested leaving these two out of the snapshot. The restore then deleted the conversations.

We found two more problems. nono 0.68.0 follows links as it takes a snapshot, so an agent could have a private file copied into the project. nono also refuses to start the agent if the folders hold more than 2 GB.

## Decision

`exclosure restore` uses nono's snapshots, and covers only `src/` and `tests/`.

The restore itself runs in a nono sandbox that can change only those two folders. Whatever nono decides to delete, it cannot touch anything else.

nono 0.84.0 does not follow links, and Exclosure needs that version ([record 23](0023-require-nono-0-84.md)). Before each session, Exclosure tries a snapshot in a temporary place. If that fails, the session starts without one and says so.

The snapshots are in a folder that agents cannot read or change.

## Consequences

- We wrote no code that copies or restores files. If nono changes the words that it uses to list changes, our tests fail.
- An undo also removes what the user changed after the session. The command marks those files, and asks first.
- nono keeps its records of the sessions in the same folder ([record 28](0028-show-past-sessions.md)). `nono ps` and `nono audit list` do not show them unless they are told where to look.
- `scratch/` is not covered, so an agent's notes and proposed settings stay after an undo.
