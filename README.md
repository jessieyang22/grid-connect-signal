# grid-connect-signal

Joins two public New York datasets, Con Edison's feeder capacity map and NYSERDA's list of interconnected distributed solar projects, and asks a simple question. Which distribution feeders actually get new connections, and what do the public grid fields say about it?

It is an independent side project built as a small proxy for the problem [Ryhla](https://ryhla.ai) works on. It is not affiliated with Ryhla. It uses public data only: no paid APIs, no logins, no scraping behind a login.

## What Ryhla does

Ryhla (YC Fall 2026, San Francisco) describes itself as "the Waze of the power grid for data centers and energy projects." Its YC page says it builds models that replicate distribution-level grids and learn which projects get connected. It serves solar, battery, EV charging and small data center developers and handles interconnection end to end. The page also reports that 91% of sites its models approved were accepted by the utility in 2025 distribution-level applications, against a typical 20% to 40% for developers. That figure is the company's own and I did not test it.

Sources: [ryhla.ai](https://ryhla.ai) and [ycombinator.com/companies/ryhla](https://www.ycombinator.com/companies/ryhla).

## The problem

A developer picks a site, files an interconnection application and often waits months to learn that the feeder cannot take the project. Utilities publish capacity maps, but each uses its own layers, units and update dates. So a useful first step is to line up what the utility says about a feeder with what has actually been connected there, and to measure how far the public fields get you before any private data is used.

## What I built

A Python pipeline in `src/`.

1. **Load** (`load.py`). Two sources, both public and fetched with a generic user agent.
   - NYSERDA, [Statewide Distributed Solar Projects: Beginning 2000](https://data.ny.gov/resource/wgsj-jt5f), filtered to Con Edison. 91,465 interconnected projects with date, substation, circuit, developer and kWac.
   - Con Edison, the "EV Non Network Feeders" ArcGIS feature service (`CECONY_EVM_Feeders_Prod`, linked from the Con Edison [hosting capacity page](https://www.coned.com/en/business-partners/hosting-capacity)). Layer 0 gives summer and winter load headroom for each of 1,023 non-network feeders. Layer 3 gives substation data for 30 substations, including DG connected MW and DG queued MW.
2. **Join** (`analyze.py`). Feeders to projects on a normalized circuit ID, and projects and feeders to substation data on a normalized substation name. 714 of the 1,023 feeders have at least one NYSERDA project. 45,482 projects (310.8 MW) land on those feeders. The rest of the 91,465 are on network feeders that the Con Edison layer does not list.
3. **Reconcile** (`analyze.py`). Con Edison's substation CONNECTED MW against the sum of NYSERDA project kWac at the same substation.
4. **Model** (`model.py`). Logistic regression and a small gradient boosted model, scored by 5-fold cross validation grouped by substation so no substation is in train and test together. 95% intervals are bootstrap intervals over feeders on the pooled out-of-fold predictions.
5. **Charts** (`charts.py`).

## How to run

```bash
pip install -r requirements.txt
./run.sh                      # tests, download (about 80 MB, gitignored), tables, models, charts
python3 -m pytest -q tests    # unit tests only, no network needed
```

Outputs are in `results/`:

| File | What |
|---|---|
| `feeder_table.csv` | 1,023 feeders: headroom, voltage, substation fields, projects and kW through 2024 and in 2025 to 2026 |
| `substation_reconciliation.csv` | 30 substations: Con Edison connected and queued MW, NYSERDA MW, ratio |
| `model_cv.csv` | Every model run with AUC, interval, average precision and base rate |
| `summary.json` | The headline counts used below |
| `reconciliation.png`, `voltage_class.png` | Charts |

## Results

### 1. The two sources reconcile at substation level

Con Edison reports 858.6 MW of connected DG across 30 substations. NYSERDA's project list sums to 741.8 MW at the same 29 substations that have both figures. The median ratio of NYSERDA to Con Edison is 0.93, and 22 of 29 substations are within 25%. Jamaica is 93.4 MW against 97.0 MW. The outliers run both ways. Wainwright is 67.9 MW against 20.4 MW, and Willowbrook is 9.0 MW against 17.3 MW. Plymouth has 9.0 MW at Con Edison and no NYSERDA projects. I did not find out why. Possible reasons are different cut-off dates, non-solar DG counted by Con Edison, or substation tags that differ between the two. See `results/reconciliation.png`.

### 2. The queue is much larger than what is connected

Con Edison's substation layer shows 3,818.5 MW of queued DG against 858.6 MW connected, 4.4 times as much. The ratio of queued to connected is highest at Bensonhurst No. 1 (220.7 against 19.8 MW, 11.2x), Brownsville No. 1 (10.3x) and Bensonhurst No. 2 and Parkchester No. 2 (9.5x each). The layer does not say how much of the queue is real, duplicated or withdrawn.

### 3. New connections sit on 4 kV feeders

| Feeder class | Feeders | With a new connection in 2025 to 2026 | Total connected through Sept 2026 |
|---|---|---|---|
| 4 kV | 735 | 627 (85%) | 284.5 MW |
| 13 kV | 257 | 9 (4%) | 26.2 MW |
| 27 kV | 31 | 0 | 0 MW |

Of the 311 feeders with no connection through 2024, only 2 got their first one in 2025 to 2026. So in this data the answer to "which feeder will get a project" is mostly "one that already has projects." See `results/voltage_class.png`.

### 4. What predicts a new connection

Task A: does a feeder get at least one new connection in 2025 to 2026, all 1,023 feeders, base rate 62.2%. History is connections through 2024 on that feeder.

| Features | Model | AUC | 95% interval |
|---|---|---|---|
| Voltage only | logistic | 0.832 | 0.808 to 0.856 |
| Headroom only | gbm | 0.762 | 0.732 to 0.796 |
| Grid fields only (headroom, voltage, ratings, queue) | logistic | 0.928 | 0.912 to 0.946 |
| History only | gbm | 0.965 | 0.953 to 0.978 |
| History + grid | gbm | 0.979 | 0.971 to 0.986 |

Task B: among the 735 four-kV feeders, does a feeder land above the median kW of new connections in 2025 to 2026 (base rate 49.9%).

| Features | Model | AUC | 95% interval |
|---|---|---|---|
| Headroom only | logistic | 0.398 | 0.360 to 0.441 |
| Grid fields only, no voltage | logistic | 0.739 | 0.707 to 0.771 |
| History only | logistic | 0.880 | 0.856 to 0.902 |
| History + grid | logistic | 0.871 | 0.849 to 0.895 |

The single best real finding is in Task B. Once history is known, the Con Edison grid fields add nothing (0.871 against 0.880, intervals overlap). Without history, the grid fields alone still rank feeders at 0.74 AUC. Headroom by itself is below 0.5 in the logistic model, meaning feeders with less headroom got more new kW, which is the opposite of what a naive reading of "headroom" suggests. Across all feeders, summer headroom and total connected kW have a Spearman correlation of -0.22.

How I read the sign: the map is a 2026 snapshot of load headroom, taken after much of the DG was connected, and 4 kV substations that are loaded are also where the dense urban solar is. So this does not say headroom is unimportant. It says this particular public layer, as a single number, is a weak and confounded guide to where projects go.

## Limits

- **Load headroom, not generation hosting capacity.** The Con Edison layer is built for EV and electrification load. It is not the generation hosting capacity that a DG developer needs. I used it because it is the only free feeder-level Con Edison layer with IDs that join to project data. A real hosting capacity layer would be the right input.
- **Snapshot leakage.** Headroom and substation queue values are from 2026 and the labels are 2025 to 2026 events. The features are not point-in-time. History features are clean (through 2024).
- **Completed projects only.** NYSERDA lists interconnected projects. It has no applications, rejections or study results, so this cannot measure approval rates and says nothing about the 91% figure.
- **Non-network feeders only.** 1,023 feeders in the Con Edison layer. Network feeders (most of Manhattan and parts of Brooklyn) are not in it, and 46,000 of the 91,465 projects are on feeders that are not listed.
- **One utility, one state.** Nothing here transfers to PG&E or other utilities without redoing the join.
- **Outcomes are clustered.** Group cross validation by substation helps, but a feeder's neighbors share the same market, so the intervals are likely a little tight.
- **Name matching.** Circuit IDs and substation names are normalized by simple rules. 5 feeders have a project whose substation tag differs from the feeder's substation in the Con Edison layer. I kept the feeder's substation.
- **Not investment advice**, and not an engineering study.

## How it could plug into Ryhla

- **Feature check for the grid replica.** A public baseline like this gives a number to beat. If a distribution model does not clearly outrank history and voltage class on held-out feeders, that is worth knowing early. The grouped cross validation here is a template.
- **Cross-source reconciliation as a data-quality step.** The substation check (median 0.93, a few large gaps) is the kind of test that can flag where a utility's map and its interconnection records disagree before a site is scored.
- **Queue pressure as a feature.** Queued to connected MW by substation is a cheap, public proxy for contention and could sit next to the model's own constraints.
- **A labeled outcome set.** If Ryhla holds accepted and rejected applications, the same feeder table is the join key for training on real outcomes instead of completed projects.

## Layout

```
src/load.py        download and normalize both sources
src/analyze.py     join, reconcile, summary
src/model.py       grouped cross validation, bootstrap intervals
src/charts.py      two charts
tests/             pytest (6 tests, no network)
results/           CSVs, summary.json, PNGs
run.sh             full run
```

## Data licenses

NYSERDA data is published on data.ny.gov as open data. The Con Edison layer is a public ArcGIS feature service and I did not find a stated license for it. Raw downloads are not committed. `results/feeder_table.csv` contains derived per-feeder values from it.
