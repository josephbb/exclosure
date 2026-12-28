# 9. Lock only sealed files by default

**Status:** Proposed

## Context

Exclosure made every protected file read-only at the start of a session, including settings and the manuscript. This guarded against agents that run without a sandbox. It also got in the way of the people who edit those files every day. Agents that Exclosure starts cannot change the files in either case, because the sandbox stops them.

## Decision

By default, a session makes only sealed data and records read-only. Nobody edits these by hand, and a spreadsheet program can change them on save. A project can set `high_security = true` in `exclosure.toml` to lock its settings, instructions, and manuscript too. A template can turn this on for new projects.

## Consequences

- People can edit their own files without unlocking them.
- By default, an agent without a sandbox can change the settings or the manuscript. `exclosure verify` finds changed settings after an approval, but does not find changes to the manuscript. Git shows both.
- A template can only add this protection. It cannot remove any.
