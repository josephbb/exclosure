# 49. Sign the hash of each approved file

**Status:** Accepted

## Context

[Decision 1](0001-approve-code-with-signed-git-tags.md) made an approval a signed Git tag, and left it to Git to identify each file. That has two weaknesses:

- **Git uses SHA-1.** The signature covers the ID of a commit, which is a SHA-1 hash. Someone can make two files that share one. Git detects the known ways to do this, but the [OpenSSF Best Practices badge](https://www.bestpractices.dev/en/criteria/0) and current standards ask for a stronger hash.
- **Git believes the project's own `.git` folder.** `exclosure verify` asked Git which files had changed. Settings in that folder can tell Git to skip a file or to swap one commit for another, so changed code could pass. They can also name programs that Git starts, so checking a project could run its author's program. `git clone` leaves these settings behind. A copied folder or a zip can include them.

Git can store a project with SHA-256 instead, but GitHub does not accept such a repository. Nono can sign files too (`nono trust`), but a reader would need nono to check them, and VER-1 asks for a check without a sandbox.

## Decision

An approval stays a signed Git tag. Below the reason, its message now lists each project code file with its SHA-256 hash (APR-8). The lines have the format of `shasum -a 256`, so a person can check them without Exclosure.

- **`exclosure verify`** reads each file and compares it with the signed list. It uses Git only to read the approval and to find new files, and turns off the settings that start a program or swap a commit (VER-13).
- **A build, a download, and a rebuild** compare the files with the list before any of them runs (APR-9).
- **A build record** lists the same hashes, so its signature also covers the code that ran.

An approval without the list still passes APR-3, but `verify` reports APR-10 as not checked, and `--strict` fails. A build asks the signer to approve the code again.

## Consequences

- This replaces the part of decision 1 that relies on Git to identify each file.
- A forged SHA-1 hash no longer lets other code pass as approved.
- Everyone approves each project once more. The results need no new build.
- `verify` compares the exact bytes. If Git converts a file as it commits it, such as its line endings, the file in the folder differs from the approved one, and `verify` says so.
- The list does not say whether a file may be run as a program. The commit still does.
- A file that Git ignores does not count as new. A clean copy leaves it out.
- Commands that change a project, such as `exclosure approve`, still ask Git which files are not committed. They are for the user's own projects.
