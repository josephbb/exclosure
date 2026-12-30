# Changes

What changed in each version, for people who use Exclosure. To update, see [Install Exclosure](docs/how-to/install.md).

## 0.1.5

### Added

- Pages that say how to [contribute](CONTRIBUTING.md) and how to [report a security problem](SECURITY.md).
- These change notes.
- Work between versions is public, on the `next` branch.

## 0.1.4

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

## 0.1.3

**This version needs nono 0.84.0 or later.** A project from an earlier version may need [new signatures](docs/how-to/sign-on-this-computer.md) before an agent can start.

### Added

- `exclosure data download` runs an approved script that fetches data, and seals what it downloads. The script never sees your API keys.
- `exclosure restore` undoes what the last agent session changed in the code.
- `exclosure history` shows what earlier sessions changed, and which sites they reached.
- `exclosure network ask` has nono ask you before an agent reaches a new site.
- `exclosure setup --new-key` replaces a lost signing key.
- Limits on memory and processes, on Linux.
- Network limits on Linux, after a one-time setup.
- A template for data from an API, more tutorials, and guides.

### Changed

- nono holds the keys of your models, so that agents cannot read them. On Linux, this needs the same one-time setup.
- nono checks `AGENTS.md` and the sealed data before each session.
- Agents cannot use your other terminals.
- Exclosure refuses to run on a Linux version where agents could empty sealed files.
- If CRAN's usual copy fails, Exclosure tries CRAN's main site.

## 0.1.2

- The README and the website warn that Exclosure is experimental.

## 0.1.1

- The website leaves out the project standard and the threat model until their review is finished. The code did not change.

## 0.1.0

- The first public version.
