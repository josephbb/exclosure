# 52. Sign releases, and check them before an update

**Status:** Accepted

## Context

People got a new version with `git pull` and `./install.sh`. Someone who took over the project's GitHub account could publish a harmful version, and nobody's computer would notice. Exclosure holds people's signing keys and starts their agents, so such a version could do a lot of harm.

We first planned to have `install.sh` check a signature. But `git pull` replaces `install.sh` before it runs, so a harmful version would bring an installer without the check.

## Decision

- **`release.sh` signs the tag of each release** with an SSH key that only the maintainer has. The key has a passphrase, and it isn't the one that signs projects.
- **Each version brings the public keys** that may sign the next one, in `src/exclosure/release_keys`.
- **`exclosure update` installs the newest release** once a key from the installed version has signed it. It needs a newer number than the installed version. It keeps the download where agents can't write.
- **`release.sh` refuses a key that the last release doesn't know,** because people could not update to that version. To change keys, sign one more release with the old key, and add the new one to it.

We considered two others. GitHub's own immutable releases stop changes to a release after it is published, but someone with the account can still publish a new one. Sigstore ties a signature to an online account, often the same GitHub account, and needs another program to check it. OpenSSH is already there, because Exclosure uses it to sign projects.

## Consequences

- The first installation has no earlier version to check it with. It relies on GitHub and HTTPS.
- Version 0.1.5 and earlier have no `exclosure update`, so their users update by hand once more.
- If the maintainer loses the key or its passphrase, `exclosure update` stops working for everyone. People then have to install the next version by hand.
- If someone takes over the account, they can hide a new release, but not replace it.
- `git pull` and `./install.sh` still work, without the check.
