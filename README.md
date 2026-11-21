# salmo-cells

Single-cell and spatial transcriptomics for salmonids, for salmobase. It is planned in three parts:
- a portal to explore each dataset and every gene across datasets, Ss4R copies side by side;
- a cell atlas that records salmon cell types, their marker genes and the evidence;
- automatic annotation of new datasets from the atlas.

Atlantic salmon comes first.

**Status (2026-11-21):** the builder (`celldata`), the portal (`cellportal`) and a first atlas are built, and the
demo runs at https://158-39-75-9.sslip.io/cells/ with seven Atlantic salmon datasets:
- SALMOCODE's Visium HD tissue sections, featured, with every cell on its H&E image;
- six single-cell datasets from the literature (gill, liver, spleen and three of the head kidney);
- an explorer for the cells on their UMAP or on the tissue, side by side and linked;
- gene pages comparing each gene with its Ss4R copy across datasets;
- the atlas's cell types and curated markers (provisional).

Automatic annotation comes next. The plan is [PLAN.md](PLAN.md), and progress is in
[docs/TRACKER.md](docs/TRACKER.md).

## The repository
| Folder | What it does |
|---|---|
| [`celldata/`](celldata) | Builds the releases the portal serves: the genes release and one release per dataset version (`celldata check`, `build`, `publish`) |
| [`cellportal/`](cellportal) | The web portal (Django; `salmo-cells serve`), served at `/cells/` on salmobase |
| `cellmap/` (P5) | Automatic annotation from the atlas |

For developers and their AI assistants: [AGENTS.md](AGENTS.md), with the plan, the rules and how to run the checks.

## Adding a dataset
- **You have data to share:** [docs/SHARING-YOUR-DATA.md](docs/SHARING-YOUR-DATA.md) says what to send: one file per
  dataset (an `.h5ad`, a Seurat `.rds`, or Cell Ranger or Space Ranger outputs) and a few lines about the study.
- **You are adding it:** [docs/ADDING-A-DATASET.md](docs/ADDING-A-DATASET.md) walks from the files to the portal
  (`celldata geo`, `init`, `check`, `build`, `publish`). [celldata/README.md](celldata/README.md) is the reference
  for a dataset's description, and [PLAN.md](PLAN.md) section 4 explains why it asks what it asks.

## Licence
Copyright Norwegian University of Life Sciences (NMBU); author and maintainer Gareth Gillard.
[PolyForm Noncommercial 1.0.0](LICENSE) for the code: free for research, teaching and other noncommercial use;
commercial use needs NMBU's permission. Each dataset keeps its own licence (its manifest says which).
Contributions are welcome by pull request ([CONTRIBUTING.md](CONTRIBUTING.md); contributors accept the
[CLA](CLA.md)).
