## Start a project

```bash
exclosure new ~/Projects/my-project --template reproducibility-r
```

## What you get

| | |
|---|--------|
| **Language** | R |
| **Packages** | None yet. You add the ones that the project needs. |
| **Raw data** | Yes, sealed in `data/raw/` |
| **Agents can write to** | src, tests, scratch |
| **Agents can reach** | any site |
| **`src/audit/`** | Where each file came from, and what got in the way |

## What agents are told

Every project gives agents the same shared instructions. This template adds:

- Look for the versions that the authors used in `renv.lock`, `DESCRIPTION`, or the output of `sessionInfo()`.
- Older versions of R drew random numbers and read text columns differently. If the results differ, check whether the authors used a version before 3.6 or 4.0, and report it.
