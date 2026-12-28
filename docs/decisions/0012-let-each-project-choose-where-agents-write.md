# 12. Let each project choose where agents write

**Status:** Proposed

## Context

Agents could write to `src/`, `tests/`, and `scratch/` in every project. Some projects need less. In a review of finished work, for example, an agent should read the code and not change it. Templates can come from strangers, so they must not be able to open anything else.

## Decision

`agents_can_write` in `exclosure.toml` lists the folders that agents can write to. It can hold only `src`, `tests`, and `scratch`. A template can set it for new projects.

- A project that does not say gets `scratch/` alone.
- An empty list means that agents can write nothing in the project.
- Any other list must include `scratch`, where agents keep notes and output.

The templates that come with Exclosure list all three folders, so that agents write code where it will stay ([record 8](0008-write-code-where-it-will-stay.md)).

## Consequences

- The sandbox applies the list, so it does not depend on the agent following instructions.
- Projects from before this decision have no list, so their agents can write only to `scratch/` until the user adds one.
- `AGENTS.md` describes the access that the project started with. If the user changes the list later, they must change that text too.
- With an empty list, agents can still run code. They keep packages in their own folder outside the project, and can use temporary folders.
