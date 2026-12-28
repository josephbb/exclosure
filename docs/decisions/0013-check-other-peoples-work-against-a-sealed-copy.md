# 13. Check other people's work against a sealed copy

**Status:** Proposed

## Context

Scientists want to know whether the code and data that came with a paper reproduce its results. Such code rarely runs as received. Someone must change it, and an agent can do that quickly. The question is then what the agent changed, and whether that affects the results.

## Decision

The whole original is sealed in `data/raw/`, like any other data. The agent works on a copy, and puts the working version in `src/`.

The agent lists where each file came from in `src/audit/origins.toml`. `exclosure audit` treats that list as a claim. It compares each file with the sealed original, and shows every file and script that the list does not account for.

`restructure` in `exclosure.toml` says how far the agent may go. By default, each script stays whole, so that every change is a short difference. A user can allow the agent to split and merge files once the code runs.

There is one template for each language, `reproducibility-r` and `reproducibility-py`. They share their steps, and differ in how to find packages and run scripts.

The audit reports facts. It does not say whether a paper is reproducible.

## Consequences

- An agent cannot hide a change by leaving it out of the list.
- If files are split or merged, the audit can only count lines that are new or missing. A person must read more to see what changed.
- The authors' values stay in their code instead of `config.toml`, because moving them would make every script look changed.
- The audit compares CSV files cell by cell. A person must compare figures and other formats.
- The stranger's code runs with the agent's access. The sandbox protects everything else.
