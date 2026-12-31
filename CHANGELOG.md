# Release notes

What changed in each version, for people who use Exclosure. To update, see [Install Exclosure](docs/how-to/install.md).

## 0.1.7 (December 31, 2026)

**Exclosure works the same as in 0.1.6.** This version only repairs its tests, so you don't have to do anything after you update.

### Fixed

- Two of our tests could fail on a slow Mac, because they depended on timing. The protections that they check were not affected.
- GitHub now tests each release once. Before, it ran every test twice on the same code.

## 0.1.6 (December 31, 2026)

**This version makes it safer to install Exclosure, update it, and add packages.**

### Security

- Releases are signed. `exclosure update` refuses one that isn't signed with a key that your version already knows, so someone who takes over our GitHub account can't use it to send you a harmful version.
- `install.sh` no longer keeps its files in the temporary folder, where a running agent could change them.
- `install.sh` installs the same versions of other packages that Exclosure was tested with, and stops if one was changed since. Before, it installed the newest ones.
- Only `exclosure new` runs code from other packages. Before, every command loaded them.
- A new Python project refuses a package that has to run its own code to be installed. Before, `exclosure new` and `uv add` ran that code on your computer, outside the sandbox. `exclosure package add` can still add such a package, and it works in builds and agents' sessions, because its code then runs in the sandbox.

### What to do after you update

- **From now on, update with `exclosure update`.** You don't need the folder that you cloned anymore. If you would rather use Homebrew, run `uv tool uninstall exclosure` first. Your projects and your key stay.
- **Protect the Python projects that you already have.** In each one's `pyproject.toml`, add the line `no-build = true` below `[tool.uv]`. This counts as a change to the code, so commit it, approve it, and build again.
- **If PyMC doesn't start** in a project that you already have, add the line `prerelease = "explicit"` below `[tool.uv]` in its `pyproject.toml`. Then run `uv lock`. Commit, approve, and build as above.

### Added

- `exclosure package add NAME` adds a package to a Python or R project, and shows you what it would add before it does. It runs no code from the package on your computer, only in the sandbox, and there only if you agree. Use it instead of `uv add` and `renv::install()`, which install the package outside the sandbox. See [Add a package](docs/how-to/add-a-package.md).
- **Homebrew:** on a Mac, `brew install josephbb/tap/exclosure` installs Exclosure with Git, uv, and nono.
- `exclosure update` installs the newest release, once it has checked the release's signature.
- `install.sh` starts `exclosure setup` the first time, and names each missing program with the command that installs it. So `git clone` and `install.sh` are now one step. See [Install Exclosure](docs/how-to/install.md).
- **Several processes on Linux:** Python code can now use several processes at once, in sessions, runs, and builds. Ubuntu needs a one-time setup first. See [Using several processes](docs/explanation/limitations.md#using-several-processes-on-linux).
- `CITATION.cff` says how to cite Exclosure. GitHub shows it under **Cite this repository**.

### Fixed

- A new Python project gets a beta of a package only if you ask for one. Before, uv 0.14 could choose an old beta of Numba for a project from the PyMC template, and PyMC then didn't start.
- Python projects work with uv 0.14 on a Mac when another virtual environment is active in your terminal. Before, Exclosure said that the packages could not be installed.

## 0.1.5 (December 30, 2026)

**Update before you check a project from someone else.** This version fixes security problems in `exclosure verify`.

### Security

- A project from someone else could make `exclosure verify` start a program on your computer, or miss changed code. The project had to come with its `.git` folder, such as in a zip, and with Git settings that were changed on purpose. A project that you get with `git clone` can't do this. Versions 0.1.0 to 0.1.4 have this problem.
- `exclosure show` and `exclosure data list` write out hidden characters in file names and notes. Before, these could change what your terminal shows.
- Your approval now covers the SHA-256 hash of each file. Before, it relied on Git's SHA-1 hashes, which are weaker.

### What to do after you update

- **Approve each project once more.** Run `exclosure approve`, then push the new approval. Until then, `exclosure verify` reports APR-10 as `not checked`, and `--strict` fails. You don't need to build again.

### Added

- Pages that say how to [contribute](CONTRIBUTING.md) and how to [report a security problem](SECURITY.md).
- These release notes, back to the first version.
- Work between versions is public, on the `next` branch.

### Changed

- `exclosure approve` refuses links in the project code, and file names with line breaks. Before, only the build refused links.
- Damaged settings, templates, and manifests give a clear error. Before, some of them stopped Exclosure with a Python error.
- Exclosure refuses weak signing keys: DSA, and RSA with fewer than 2048 bits. The keys that Exclosure makes are not affected.

## 0.1.4 (December 30, 2026)

**Update before you check a project from someone else.** This version fixes a security problem in `exclosure verify`.

### Security

- A project from someone else could make `exclosure verify` empty a file on your computer, inside or outside the project. The project had to contain a build record that was changed on purpose. Versions 0.1.0 to 0.1.3 have this problem.

### What to do after you update

- **Check which files your code reads.** A build now sees only `src/`, `inputs/`, the settings, the package files, and sealed data. If your code reads another file, move it to `inputs/`, and approve the code again.
- **Expect to type your passphrase twice.** A build now signs its record after the analysis, as well as your approval before it.

### Added

- `exclosure verify --strict` fails if any evidence for a published result is missing.
- `exclosure verify --rebuild` runs the approved code again, and checks that it gives the same files.
- An optional folder, `inputs/`, for files that are not code or raw data, such as a table of weights. Your approval covers it.
- A page that lists what Exclosure can check.

### Changed

- New projects leave `scratch/` out of Git.
- `exclosure audit` treats a number as the same if two files write it with more or fewer digits.

### Fixed

- A removal or a build that fails partway leaves your data and your earlier results as they were.
- A damaged record gives a clear message, and stops a build before the analysis runs.
- A failed installation of an R package shows the message that explains it.

## 0.1.3 (December 30, 2026)

**This version needs nono 0.84.0 or later.** A project from an earlier version may need [new signatures](docs/how-to/sign-on-this-computer.md) before an agent can start.

### Added

- Linux support, tested on Ubuntu.
- `exclosure data download` runs an approved script that fetches data, and seals what it downloads. The script never sees your API keys.
- `exclosure restore` undoes what the last agent session changed in the code.
- `exclosure key` sets up the API keys that downloads need.
- `exclosure history` shows what earlier sessions changed, and which sites they reached.
- `exclosure network ask` has nono ask you before an agent reaches a new site.
- `exclosure setup --new-key` replaces a lost signing key.
- Limits on memory and processes, on Linux.
- Network limits on Linux, after a one-time setup.
- A template for data from an API, three more examples, step-by-step tutorials, and more guides.

### Changed

- nono holds the keys of your models, so that agents cannot read them. On Linux, this needs the same one-time setup.
- nono checks `AGENTS.md` and the sealed data before each session.
- Agents cannot use your other terminals.
- Exclosure refuses to run on a Linux version where agents could empty sealed files.
- If CRAN's usual copy fails, Exclosure tries CRAN's main site.

## 0.1.2 (December 28, 2026)

- The README and the website warn that Exclosure is experimental.

## 0.1.1 (December 28, 2026)

- The website leaves out the project standard and the threat model until their review is finished. The code did not change.

## 0.1.0 (December 28, 2026)

The first public version. It was tested only on macOS.

- **Seal raw data.** `exclosure data add` takes files, folders, zips, and Git repositories, and signs a list of their hashes.
- **Work with an agent.** `exclosure start` opens OpenCode in a sandbox, where agents cannot change sealed data. `exclosure status` shows which running agents are protected, and `exclosure network` limits which sites they reach.
- **Get results that you can trace.** `exclosure run` tries the code, `exclosure approve` signs it, and `exclosure build` makes the results from it. `exclosure verify` checks the data, the code, and the results.
- **Check someone else's work.** `exclosure audit` compares a project with its original.
- **Start from a template.** Seven come with Exclosure, for Python and R. `exclosure template` makes and shares your own.
