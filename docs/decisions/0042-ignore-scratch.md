# 42. Keep trial files out of Git by default

**Status:** Accepted

## Context

The lessons use `git add .`. That stages proposed settings, notes and trial outputs that an agent can change.

## Decision

Ignore the entire top-level `scratch/` folder in the shared starter files for new projects.

## Consequences

Users can still add individual files explicitly. Existing projects keep their current Git rules and history. A clone starts without those trials, so run the analysis again to make fresh trial files.
