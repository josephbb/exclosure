# 44. Make strict verification opt-in

**Status:** Accepted

## Context

During an analysis, a project without results can be perfectly valid. A reviewer needs an exit status that also reflects missing evidence.

## Decision

Require successful data, identity, approval, output and freshness checks with `verify --strict` (VER-11). Report incomplete checks by ID. Continue to fail on any actual mismatch. Accept an independently supplied public key or the current signer's own matching key.

## Consequences

Existing commands keep their exit codes. The reader cannot check whether the author kept a separate backup. Reproduction requires an explicit choice to execute code. Both remain separately reported. Strict verification rejects unsigned build records when signature checks report them as unchecked.
