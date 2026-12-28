# 2. Report effects and leave code changes to Git

**Status:** Proposed

## Context

Git and many other tools already show code changes well. They do not show what a change did to the data or the results.

## Decision

`exclosure effect` compares data and results before and after a change. It does not display code. We build the report on an existing tool for comparing tables.

## Consequences

- People keep their own way of reviewing code.
- Reviewers can see altered cells, which row counts miss.
- Matching cells requires a column that identifies each row. Other tables get summaries only.
- Producing the report means running the code, which may be slow.
