# Download data with a script

Use this guide if your data come from a website or an API, and need a script to fetch them. The [`api-data`](../templates/api-data.qmd) template is set up for this. An agent can write the script. You approve it, and Exclosure runs it and seals what it downloads. If you can download the files yourself, see [Add and remove data](add-and-remove-data.md) instead.

## 1. Choose what to download

What you download is a scientific choice, such as which journals, years, or search terms. Write it in `config.toml`, with your reason:

```toml
[download]
journal = "1461-023X"    # Ecology Letters. We study one journal in depth.
years = [2010, 2025]     # Whole years only, and 2026 is not over.
```

## 2. Have the script written

Start the agent, and say what you need:

> Write a script in src/download/ that downloads the articles that config.toml describes from OpenAlex. Save them as you receive them, and don't clean them. Try it in scratch/.

The script must accept `--output FOLDER`, and write only to that folder. Inside it, the script should save the files in a folder named after the source, such as `openalex/`, so that you can replace them all at once later. The agent's trial copy goes to `scratch/`. It shows you what the data look like, but it is not evidence, because the agent can change it.

## 3. Read the script

Check these points:

- **It keeps everything.** The script must not drop, fill in, or correct anything. Cleaning belongs in the analysis, where you can see its effect.
- **It gets all of the data.** Many APIs send one page at a time. Compare the number of records with the total that the source reports.
- **It stops if something goes wrong.** Exclosure seals nothing if the script ends with an error. It cannot tell that a page is missing if the script carries on.

Then commit the script and the settings:

```bash
git add . && git commit -m "Add the download"
```

## 4. Set up an API key, if you need one

Some sources need a key, or allow more requests with one. Neither the agent nor its script needs to see it. nono, the sandbox program, adds the key to each request as it leaves your computer.

Tell Exclosure once which site the key is for, and how to get it:

```bash
exclosure key add openalex api.openalex.org --parameter api_key --command 'cat ~/.secrets/openalex'
```

- **The site** is the only one that receives the key.
- **`--parameter`** is for a key that goes in the address, as in `?api_key=KEY`. If the source wants the key in a header, use `--header` with the header's name, such as `--header Authorization`. The source's guide says which.
- **`--command`** prints the key, and nothing else. Exclosure keeps the command, but never the key.

Find `[download]` in the project's `exclosure.toml`. Replace the existing `key = ""` line with this:

```toml
key = "openalex"
```

Commit the change. Someone else who runs your project sets up their own key with the same name.

Choose the command for the place where you keep the key:

| Where the key is | Command |
|---|---|
| A file that holds only the key | `cat ~/.secrets/openalex` |
| The Mac's keychain | `security find-generic-password -s openalex -w` |
| 1Password | `op read op://Private/OpenAlex/key` |
| A file of `NAME=value` lines, such as from agenix | `. "/path/to/file" && echo "$OPENALEX_API_KEY"` |

## 5. Download and seal

```bash
exclosure data download src/download/download.py
```

Exclosure does the following:

1. Asks you to approve the code, if it has changed since your last approval.
2. Asks for the source and the license.
3. Runs the script in a clean copy, where agents cannot change the files.
4. Seals the files in `data/raw/`. The signed record names the script, its commit, and your approval.

To see the result, run `exclosure data list`. Commit `records/`, and push it. Git ignores `data/raw/` unless you change that, so keep a copy of the data somewhere safe. The source may not return the same data again.

## 6. Write the analysis

Ask the agent to read the files in `data/raw/`. After installing packages, `exclosure build` blocks network access for the analysis.

## Update the data

To replace a download, remove its folder first. Then download again:

```bash
exclosure data remove openalex
```

```bash
exclosure data download src/download/download.py
```

The old files move to `scratch/removed-data/`, and the signed history still lists them.

## Keep API keys safe

Code that an agent writes should never hold a key. It could save the key with your data, print it, or send it elsewhere, without anyone intending it.

**Do not:**

- Paste a key into the conversation, a script, or `config.toml`. The agent's history and Git would keep it.
- Put a key in a variable, such as with `export`. On macOS, an agent can read the variables of your other programs.
- Put a download key in the file for `exclosure setup --env-file`. That file is only for your models' keys.

**Look for these when you read a script:**

- It should not mention a key. If it asks for one, have the agent take that out.
- It should contact only the source that you chose.

**What the agent can do without the key.** Its trial has no key, because nobody has approved the script yet. Many sources allow a few requests without one. If yours refuses them all, the agent cannot try the script, so read it with more care.

If a key may have leaked, replace it on the source's site.

## Limits

- The script can reach only what an agent can. If you [limit the network](limit-network-access.md), include the source's site.
- If the files cannot be sealed, for example because you mistype your passphrase, Exclosure moves them to `scratch/unsealed-downloads/`. Run the command again to seal a download that you can trust.
