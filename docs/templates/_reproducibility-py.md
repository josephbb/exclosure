## Start a project

```bash
exclosure new ~/Projects/my-project --template reproducibility-py
```

## What you get

| | |
|---|--------|
| **Language** | Python |
| **Packages** | None yet. You add the ones that the project needs. |
| **Raw data** | Yes, sealed in `data/raw/` |
| **Agents can write to** | src, tests, scratch |
| **Agents can reach** | any site |
| **`src/audit/`** | Where each file came from, and what got in the way |

## What agents are told

Every project gives agents the same shared instructions. This template adds:

- Look for the versions that the authors used in `requirements.txt`, `environment.yml`, or a lockfile. If they give none, use the newest versions from the time of the paper, and say so.
- A notebook may have been run out of order. Compare its saved cell numbers with the order on the page, and report any mismatch.
