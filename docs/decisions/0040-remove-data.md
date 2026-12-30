# 40. Stage removal before publishing a manifest

**Status:** Accepted

## Context

An unwritable destination can leave a signed manifest that omits a file still in raw data. Nono snapshots cover agent sessions. This operation belongs to the signer.

## Decision

Prepare the new signed manifest in a hidden folder inside `records/manifests/`. Add it to the history, and then move the data to `scratch/` in one step. If anything fails, take the manifest out again and leave the data where they were (RAW-19).

## Consequences

A removal copies no data, so it needs no extra space. The project has to be on one filesystem. Wait for one data change to finish before starting another. This handles errors, but not a loss of power. After one, run `exclosure verify`. The data are either in `data/raw/` or in `scratch/removed-data/`.
