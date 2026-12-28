# 1. Approve code with signed Git tags

**Status:** Proposed

## Context

A person must approve project code before its results count as evidence. We first planned a separate approval file that listed the hash of every code file.

## Decision

An approval is a Git tag, signed with the signer's SSH key. The tag's message gives the reasons for the change.

## Consequences

- Git already identifies an exact version of every file, so we write and maintain less code.
- The same key signs data and approvals.
- An archived copy of a project needs its Git history, for example as a Git bundle. Without it, approvals cannot be checked.
- Git does not push tags by default, so `exclosure` reminds the signer.
