# Contribute to Exclosure

Reports, ideas, and changes are all welcome, in English.

## Report a problem or suggest an improvement

Open an [issue on GitHub](https://github.com/josephbb/exclosure/issues). You need a free GitHub account. Search first, because someone else may have reported the same thing.

For a problem, include:

- What you did, what you expected, and what happened instead.
- The full message, if there was one. It often names a requirement, such as `RAW-2`.
- The output of `exclosure --version`, `nono --version`, and `opencode --version`.
- Your operating system and its version.

Issues are public. Remove names, keys, and data that others shouldn't see.

If someone could use the problem to get around a protection, don't open an issue. [Report it privately](SECURITY.md) instead.

## Suggest a change

1. For anything larger than a small fix, open an issue first, so that we can agree on the approach.
2. Fork the repository, and start your work from the `next` branch. The `main` branch holds only released versions.
3. Make the change, with tests.
4. Run the checks below.
5. Open a pull request to the `next` branch. Say what the change does and why.

A maintainer reviews each pull request before merging it.

## What a change needs

- **Tests:** a change that adds or alters what Exclosure does MUST come with tests of it. A protection MUST have a test that tries to break it.
- **The project's conventions:** [AGENTS.md](AGENTS.md) describes them, for people and agents alike. They cover code, requirements, documentation, and decision records.
- **A note for users:** add a line to `CHANGELOG.md` if people would notice the change.
- **Your agreement to the licenses:** your work is shared under [the licenses of the project](README.md#license).

You can use an AI agent. Read and understand everything that it wrote before you open the pull request, and say that you used one.

## Run the checks

Install [uv](https://docs.astral.sh/uv/) and [nono](docs/how-to/install.md) first. Check the code for common mistakes and security problems:

```bash
./check.sh
```

Then run the tests:

```bash
./test.sh
```

This runs several files at a time. To run some of them, name a file, such as `./test.sh tests/workflows/test_audit.py`. A warning from Python counts as a failure. The tests in `tests/adversarial/` act as an agent and try to get around the protections.

`tests/adversarial/test_random_damage.py` damages files at random with [Hypothesis](https://hypothesis.readthedocs.io/), so each run on your computer tries different files. If one of these tests fails, it shows the smallest file that causes the problem, even if your change didn't cause it. Fix the problem, then add that file to `test_damaged_files.py`, so that every run tries it.

GitHub runs the checks and the tests again for each pull request, on macOS and Ubuntu. It has no R, so run the tests of R projects yourself if you change how those work. Every day, it also checks the released code with newer versions of Ruff and Bandit, and looks for known vulnerabilities in the packages.

To see which code the tests run, use `uv run coverage run -m pytest`, then `uv run coverage combine`, then `uv run coverage report`.

To try your changes at once, install Exclosure from your copy with `uv tool install --editable . --force`.
