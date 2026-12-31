# 53. Offer Exclosure in a Homebrew tap

**Status:** Accepted

## Context

On a Mac, installing Exclosure took six commands: two for other programs, three to download and install Exclosure, and one to set it up. Most people who work this way already use Homebrew. Its main collection takes only well-known programs, but anyone can offer a collection of their own, called a tap.

## Decision

`brew install josephbb/tap/exclosure` installs Exclosure with Git, uv, and nono.

- **The formula runs `uv sync`,** which installs what `uv.lock` names and checks each hash, as `install.sh` does. The usual formula lists each package again and builds it from its source. That would repeat what `uv.lock` says, and need a compiler for Rust.
- **The formula is in this repository,** as `packaging/exclosure.rb`, so that the tests cover it. `release.sh` fills in the version and its commit, then copies it to the tap.
- **Homebrew does the updates.** `exclosure update` says so in a copy that Homebrew installed.
- **OpenCode stays a separate name in the same command.** Homebrew asks people to trust each tap, so our formula can't bring in a program from someone else's.

## Consequences

- An early version, such as 0.2.0rc1, does not go to the tap.
- Homebrew does not check our signature. The formula names the exact commit of the release, so a changed tag is refused. But someone who takes over the GitHub account could change the formula too.
- We have not tested the formula on Linux.
- The formula names a version of Python, which has to change every year or two.
