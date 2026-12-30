# 45. Offer a read-only comparison with a fresh build

**Status:** Accepted

## Context

Ordinary verification checks hashes, while a reader may want to run the analysis. Running code from a shared project needs an explicit choice and a trusted signer.

## Decision

Opt in with `verify --rebuild`. Require a verified manifest, independent signer check, current approval and fresh results before executing the recorded commit. Reuse the entire nono build workflow up to publication. Compare paths and hashes exactly and report differences in the recorded environment fields (VER-6, VER-7, VER-9, CMP-1).

## Consequences

No approval prompt, signing key or project write is needed. Package installation may use the network and caches. Outputs with timestamps or nondeterministic content can differ. Environment metadata is a partial description of the original machine. Tolerances and incremental rebuilds remain future work.
