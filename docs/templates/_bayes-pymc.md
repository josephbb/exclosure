## Start a project

```bash
exclosure new ~/Projects/my-project --template bayes-pymc
```

## What you get

| | |
|---|--------|
| **Language** | Python |
| **Packages** | `arviz`, `matplotlib`, `numpy`, `pandas`, `pymc`, `scipy`, `seaborn` |
| **Raw data** | Yes, sealed in `data/raw/` |
| **Agents can write to** | src, tests, scratch |
| **Agents can reach** | any site |
| **`src/data/`** | Read and clean the data |
| **`src/models/`** | Define and fit the models |
| **`src/simulation/`** | Simulate data to check the models |
| **`src/figures/`** | Draw the figures |

## What agents are told

Every project gives agents the same shared instructions. This template adds:

- Before you fit a model, draw data from its priors. Show the user what the priors imply.
- For every fit, report divergences, R-hat, and effective sample sizes, even when they look fine.
- After a fit, plot data drawn from the model beside the real data. The user judges whether the model fits.
- Use the priors and the likelihood that the user chose. If the user changes one, compare the results with those from before.
