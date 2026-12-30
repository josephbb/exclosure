# Security

## Report a security problem

Use GitHub's [private form](https://github.com/josephbb/exclosure/security/advisories/new). Only you and the maintainers can see what you send. Don't open a public issue.

Report anything that lets an agent, or a project from someone else, do what Exclosure says it can't. For example:

- Change sealed data, or the record of an approval or a build, without a failed check.
- Read files or keys outside the project that it shouldn't reach.
- Change files on the computer of someone who only runs `exclosure verify`.

Say which version you use, what you did, and what happened. A small example helps. Never include a real key or private data.

## What happens next

- You get a first reply within 14 days.
- We tell you whether we can confirm the problem, and how we plan to fix it.
- The fix goes into a new version. The [release notes](CHANGELOG.md) describe the problem, and thank you by name if you want.

Please give us a chance to publish a fix before you describe the problem in public.

## Versions with fixes

Only the newest version gets fixes. To update, see [Install Exclosure](docs/how-to/install.md).

## Known limits

Exclosure is experimental, and some gaps are known. [Limitations](docs/explanation/limitations.md) lists them. The sandbox itself is [nono](https://github.com/nolabs-ai/nono), which has [its own way to report problems](https://github.com/nolabs-ai/nono/blob/main/SECURITY.md).
