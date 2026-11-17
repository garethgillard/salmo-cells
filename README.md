# salmo-cells

Single-cell and spatial transcriptomics for salmonids, for salmobase. It is planned in three parts:
- a portal to explore each dataset and every gene across datasets, Ss4R copies side by side;
- a cell atlas that records salmon cell types, their marker genes and the evidence;
- automatic annotation of new datasets from the atlas.

Atlantic salmon comes first.

**Status (2026-11-17):** the builder (`celldata`) and a first portal (`cellportal`) are built, and the prototype runs
at https://158-39-75-9.sslip.io/cells/:
- the catalogue and the dataset pages;
- an explorer for the cells on their UMAP or on the tissue image, side by side and linked;
- gene pages comparing each gene with its Ss4R copy across datasets.

The atlas and the automatic annotation come next. The plan is [PLAN.md](PLAN.md), and progress is in
[docs/TRACKER.md](docs/TRACKER.md).

## The repository
| Folder | What it does |
|---|---|
| [`celldata/`](celldata) | Builds the releases the portal serves: the genes release and one release per dataset version (`celldata check`, `build`, `publish`) |
| [`cellportal/`](cellportal) | The web portal (Django; `salmo-cells serve`), served at `/cells/` on salmobase |
| `cellmap/` (P5) | Automatic annotation from the atlas |

For developers and their AI assistants: [AGENTS.md](AGENTS.md), with the plan, the rules and how to run the checks.

## Adding a dataset
Send the raw counts (h5ad, a Seurat `.rds`, or Cell Ranger or Space Ranger outputs), a sample for every cell, and a
short description. [celldata/README.md](celldata/README.md) lists what the description holds, and
[PLAN.md](PLAN.md) section 4 explains why.

## Licence
Copyright Norwegian University of Life Sciences (NMBU); author and maintainer Gareth Gillard.
[PolyForm Noncommercial 1.0.0](LICENSE) for the code: free for research, teaching and other noncommercial use;
commercial use needs NMBU's permission. Each dataset keeps its own licence (its manifest says which).
Contributions are welcome by pull request ([CONTRIBUTING.md](CONTRIBUTING.md); contributors accept the
[CLA](CLA.md)).
