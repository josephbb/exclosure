# 48. Work in public on GitHub

**Status:** Accepted

## Context

[Decision 16](0016-publish-releases-without-the-history.md) kept daily work in a private repository, and gave GitHub one commit for each release. So nobody else could review a change before its release, and a change that was merged on GitHub was lost at the next one. The [OpenSSF Best Practices badge](https://www.bestpractices.dev/en/criteria/0) requires public versions between releases, for the first reason.

The private history still holds unfinished work and addresses that should stay private.

## Decision

GitHub has the main copy from version 0.1.4 on. Its history starts with the releases, and continues with each new commit. The earlier history stays private.

- **`next`** has the daily work, in public. Pull requests go there.
- **`main`** has only released versions, because people install Exclosure from it.
- **A version for everyone,** such as 0.2.0, moves `main` forward, updates the website, and gets a page of notes on GitHub.
- **An early version,** such as 0.2.0rc1, gets a tag and a page of notes that is marked as a pre-release. `main` and the website stay as they are.

`check.sh` looks for private details in the files and in each commit that is not public yet. Git runs it before each push, once the hook is set up. It also runs Ruff, which finds common mistakes, and Bandit, which finds security problems.

We considered publishing a snapshot of the private work from time to time. That would keep two histories, and would still lose what others merge on GitHub.

## Consequences

- This supersedes decision 16, except that `release.sh` still does the publishing and asks first.
- Mistakes become public as soon as they are pushed. Taking a commit back does not remove copies that others already have.
- A fix for a security problem must stay off `next` until its release is ready, because the commit would describe the problem.
- The search for private details covers only a few that the script knows. A person must still look.
- Contributors keep the credit for their commits.
- The private repository is an archive. Nothing from it may be merged into `next`, and `check.sh` stops a push that tries.
