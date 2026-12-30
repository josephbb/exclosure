# See what past sessions did

nono keeps a record of every agent session. Use this guide to find out which sites an agent reached, or which session changed a file.

## List the sessions

In the project's folder, run:

```bash
exclosure history
```

The newest session comes first:

```text
  1  28 Dec 2026 15:20  12 min, opencode, 3 files changed, 1 site refused
  2  28 Dec 2026 14:02  35 min, opencode, 5 files changed
```

## See one session

Give its number:

```bash
exclosure history 1
```

```text
28 Dec 2026 15:20, 12 min, opencode

Changes in src/ and tests/:
  added     src/data/bill_data.py
  added     src/figures/bill_figures.py
  changed   src/main.py

Sites:
  reached  pypi.org (3)
  refused  example.org (1)
```

The number after each site counts the connections.

If you do not like what the last session changed, see [Undo what an agent changed](undo-a-session.md).

## If a record was altered

nono can tell whether a record still matches its log of the session. If it does not, the list says `ALTERED`. Do not rely on that record. Agents cannot change these files, so look for another program that did. They are in `~/.local/share/exclosure/history`.

## What it does not show

- **What the agent sent to a site,** or which commands it ran.
- **Changes in `scratch/`.**
- **Changes in old sessions.** nono keeps the files of the last 100 sessions, for all your projects together. The list of sites stays.
- **Sessions in a project that you moved or renamed.** nono finds them by the folder's earlier name.
- **Sessions from before you installed this version of Exclosure.**
- **Trial runs and builds.** `records/builds/` describes the builds.
- **Sites on Linux,** unless you limit network access.
