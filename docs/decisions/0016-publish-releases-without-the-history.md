# 16. Publish releases without the history

**Status:** Accepted

## Context

Exclosure is developed in a private repository on a computer that we run. Other people need to be able to download it, report problems, and read the website. GitHub offers all of these, but we want to keep the main copy where it is.

A mirror would copy the whole history to GitHub, including unfinished work. Anything private in an old commit would become public, even if a later commit removed it.

## Decision

GitHub gets one commit for each release, with the same files as the private version. Each one follows the last, so people can update with `git pull`. The website goes to a second branch, `gh-pages`, in the same step.

One script, `release.sh`, does all of this on our own computer. It builds the website, tests the code, looks for private details, shows what will become public, and asks before it publishes.

## Consequences

- Nothing becomes public until a person has seen the list and agreed.
- Readers of the public repository cannot see how the code changed between releases. The decision records explain the major choices.
- Contributions have to be copied to the private repository. A change that is merged on GitHub is lost at the next release, so the script lists any that it finds.
- The private repository holds the only complete history, so it needs a backup.
- The search for private details covers only a few that the script knows. A person must still look.
