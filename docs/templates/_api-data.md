## Start a project

```bash
exclosure new ~/Projects/my-project --template api-data
```

## What you get

| | |
|---|--------|
| **Language** | Python |
| **Packages** | `matplotlib`, `pandas`, `requests` |
| **Raw data** | Yes, sealed in `data/raw/` |
| **Agents can write to** | src, tests, scratch |
| **Agents can reach** | any site |
| **`src/download/`** | Download the data |
| **`src/data/`** | Read and clean the data |
| **`src/figures/`** | Draw the figures |

## What you decide

A new project starts with these settings in `config.toml`. A download or a build stops until you replace each `DECIDE` with your reason.

```toml
[download]
# Change these to suit your source. For example, use journal instead of select.
source = ""         # DECIDE: which website or API the data come from.
select = ""         # DECIDE: what to get from it, such as a journal, a place, or search terms.
dates = ["", ""]    # DECIDE: the first and last date.
```

## What agents are told

Every project gives agents the same shared instructions. This template adds:

- Work in two steps. First write the script that downloads the data. Write the analysis once the user has sealed what it downloaded.
- What to download is a scientific choice, such as the source, search terms, and dates. The script reads these choices from `[download]` in `config.toml`. If any say `DECIDE`, ask the user, and suggest lines for them to copy.
- Before you write the script, read the source's own guide. Tell the user about its limits, its terms of use, and how it asks to be cited.
- Many sources send one page at a time. Get every page, and compare the number of records with the total that the source reports.
- Wait between requests as the source asks. If it refuses a request because there were too many, wait and try again a few times, then stop.
- When you report a trial, say how many records came back, which fields are often empty, and anything that the source says about how complete its data are.
