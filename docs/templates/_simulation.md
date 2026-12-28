## Start a project

```bash
exclosure new ~/Projects/my-project --template simulation
```

## What you get

| | |
|---|--------|
| **Language** | Python |
| **Packages** | `matplotlib`, `numpy`, `pandas`, `scipy`, `seaborn` |
| **Raw data** | None |
| **Agents can write to** | src, tests, scratch |
| **Agents can reach** | any site |
| **`src/models/`** | Define the models to simulate |
| **`src/simulation/`** | Run the simulations |
| **`src/figures/`** | Draw the figures |

## What agents are told

Every project gives agents the same shared instructions. This template adds:

- Read the random seed from the settings, and use it in every simulation.
- Show how much the results change between seeds, and how many runs each result comes from.
- Check a simulation against a case whose answer you can work out by hand.
