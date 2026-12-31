# Check whether someone else's results reproduce

An agent runs the code that came with a paper, corrects what stops it, and reports what got in the way. Exclosure keeps the original sealed, and shows you how the working version differs from it.

## Before you start

You will run a stranger's code. The sandbox keeps it from your other files, your keys, and the original. It can still read this project, and any sign-in that the agent uses, such as one with a ChatGPT account. With internet access, it could send them somewhere. If you do not trust the authors, [limit the network](limit-network-access.md) first.

## 1. Create a project

For code in R:

```bash
exclosure new ~/Projects/check-paper --template reproducibility-r
```

For code in Python, including notebooks:

```bash
exclosure new ~/Projects/check-paper --template reproducibility-py
```

If the authors used both, choose the language of the results that matter most to you. The agent reports the files that it cannot run.

Exclosure asks how far agents may restructure the code:

| Setting | What agents may do |
|---|---|
| `"whole"` | Turn each original script into one file, and change only what stops it running |
| `"reorganize"` | Do the same first, then split and merge files |

Choose `"whole"` unless you plan to build on the code. Its changes are much easier to check. You can edit `restructure` in `exclosure.toml` later.

## 2. Seal the original

```bash
cd ~/Projects/check-paper
```

```bash
exclosure data add ADDRESS
```

The address can be a Git repository, such as `https://github.com/someone/paper-code`. The signed record then says which commit you received. If the paper names a version, add `--version` and a tag, a branch, or a full commit ID.

You can also give a zip or a folder.

Read any notes that Exclosure prints. They name links that it replaced or left out, and large files that are missing.

## 3. Start the agent

```bash
exclosure start NAME
```

Ask it to check the original. Tell it what matters most to you, such as one table or figure. If it needs a package, it asks you to [add it](add-a-package.md). Older versions often [have to run their own code](add-a-package.md#if-a-package-has-to-run-its-own-code) to be installed. In an R project, they [need another command](add-a-package.md#add-an-older-version-of-an-r-package).

## 4. Read what got in the way

The agent keeps a list of problems in `src/audit/stumbling-blocks.md`, with each error, what it changed, and whether that could affect a result.

## 5. Compare with the original

```bash
exclosure audit
```

This shows:

- Each file in `src/`, and whether it is identical to its original, changed, or has none.
- The original scripts that nobody used.
- Each result paired with an original in `src/audit/origins.toml`.

For CSV files, check that the rows and columns appear in the same order. Exclosure compares cells by position, including the header. If the number of rows or the widest row differs, it reports the dimensions. Otherwise, it counts differing cells, including any missing from a shorter row. It treats `1.50` and `1.5` as the same number, and also two decimals that differ only in digits that computers don't usually store. Whole numbers must match exactly. Check codes such as `001` yourself if leading zeros matter.

For a notebook, the audit compares only the code. It ignores saved output and text.

To read the changes in one file, line by line:

```bash
exclosure audit src/FILE
```

The agent says which file came from which original, and Exclosure checks this against the sealed files. Read every file marked *no stated original*, because nothing else vouches for it.

## 6. Build the results

Commit the work, then run:

```bash
exclosure build
```

```bash
exclosure audit
```

Check for results labeled `tried in scratch/, not built`. If a result is missing, the audit can still show a trial file. Check that every result you plan to report came from the build. Whether the results are close enough is for you to judge.
