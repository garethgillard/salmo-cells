# salmo-cells: notes for people and their AI assistants

Single-cell and spatial transcriptomics for salmonids on salmobase: a portal for the datasets, a cell atlas of cell
types and their markers, and automatic annotation of new datasets from the atlas. Atlantic salmon first.
Owner: NMBU; maintainer Gareth Gillard (G). Licence: PolyForm Noncommercial 1.0.0 (LICENSE); contributors accept
CLA.md (CONTRIBUTING.md). CLAUDE.md imports this file. The plan is [PLAN.md](PLAN.md); what's next is
[docs/TRACKER.md](docs/TRACKER.md); the questions for G are in [docs/DECISIONS.md](docs/DECISIONS.md).

## Layout
- `celldata/`: builds the releases. `celldata genes` makes the identity layer; `check`, `build` and `publish` make
  each dataset's release. Its README's "Release format" is the contract with the portal. `celldata/datasets/<id>.yaml`
  describes each dataset (the contract of PLAN.md section 4); the input files stay on the build machine.
- `cellmap/` (P5): the annotation engine. `cellportal/` (P2): the Django portal. Neither exists yet.
- `docs/`: TRACKER, DECISIONS, RESEARCH (the research of 2026-11-17).
- `tools/check.sh`: what CI runs (pyflakes, then the tests).

## Plan (G, 2026-11-17; PLAN.md has the whole of it)
1. One repository, as salmo-snp. celldata builds releases once; they are static files in a data root that Apache
   serves (`catalog.json`, `genes/<version>/`, `datasets/<id>/<version>/`). The portal reads the catalogue, so a
   published dataset appears without a deploy.
2. Dependencies point one way: celldata -> cellmap <- cellportal. The portal stays small (Django, DuckDB, PyYAML); the
   single-cell libraries live in celldata and cellmap.
3. The public site is the main product: all the cell data is assumed public (G, 2026-11-17). The local install is for
   annotating big queries, for curators' atlas edits and for development. Where it runs: development (clone, conda),
   the NREC demo (`test.salmobase.org/cells/`, a manual deploy when G asks, as salmo-snp), then a container behind
   salmobase's Apache at `/cells/`.
4. Gene key: the NCBI GeneID, with Ssal_v3.1 as the main assembly (G, 2026-11-17). Moving to the newest assembly, and
   re-processing datasets to one reference, come later (P8).
5. New datasets: built on G's Mac or the HPC, then published (G, 2026-11-17). Atlas edits (cell types, markers,
   crosswalks) are files in this repository, changed by PR and reviewed by G. Automatic annotation runs in the local
   install, plus small uploads to the public site.

## Rules
- Never commit data files (matrices, Seurat objects, h5ad, Zarr, Parquet, images, GFF) outside
  `celldata/tests/fixture/`, and never `data/` (inputs, builds, the local data root). CI refuses them. A dataset
  comes in as its yaml.
- Keep it small: few files, little code, readable over clever. Ask G before adding a dependency.
- Versions: Python 3.12 or newer for celldata (anndata 0.13 needs it; the dev environment is 3.13). anndata stays
  below 0.14 until the browser reads Zarr v3 (0.14 stops writing v2). DuckDB 2: SQL lambdas are `lambda x: ...`.
- Changes go through pull requests. Anything touching the biology files (CODEOWNERS lists them) needs G's OK in the
  chat before it is merged.

## Biology decisions belong to G
Don't invent cell type names, hierarchies, marker evidence rules or thresholds. Ask, then record the answer here
and in docs/DECISIONS.md. Settings that are judgement calls live in `celldata/src/celldata/settings.yaml`; each
release's manifest records the settings it was built with.

Decided (G, 2026-11-17): DECISIONS.md "Answered" (#1 to #6, #8, #10).

Provisional (chosen by Claude on 2026-11-17 so the prototype works; G to confirm, DECISIONS.md #11, #17, #18 and #21 to #25):
- Normalisation log1p(counts / total × 10,000); markers by Welch's t, one label against the rest of its label set
  (pct_in ≥ 0.10, log2fc ≥ 0.25, top 200, BH within the label); no markers for labels under 10 cells.
- Ensembl ↔ NCBI bridge: Ensembl's EntrezGene xref, else ≥ 50% reciprocal span overlap on the same strand, else the
  same name with any overlap. Features of an older NCBI annotation keep their GeneID as the key even when it is gone
  from Ssal_v3.1 (`ncbi_gene_id_not_in_main`).
- The browser's store leaves out genes detected in fewer than 3 cells.
- The Visium HD sections are published from the Ensembl run; the NCBI fSalSal1 run waits (#11).

## Development
```bash
conda env create -f environment.yml && conda activate salmo-cells   # conda-forge only; celldata editable
bash tools/check.sh                                                 # what CI runs; no network, no data (~10 s)
```
The tests make their own synthetic fixtures (`celldata/tests/conftest.py`); the Seurat round trip runs only where R
has SeuratObject and hdf5r.

The real data (G's Mac, 2026-11-17). The gene sources were copied from salmo-snp's `snpdata/data/raw`, or come from
`celldata genes fetch`. The example datasets are linked into `data/submissions/` (`gill-smolt-west2021` ->
~/Desktop/salmobase/West_scRNA, `sections-visiumhd-2025` -> ~/Desktop/spatial):
```bash
celldata genes build --version salmon-2026-11-17 && celldata publish data/build/genes/salmon-2026-11-17
celldata build celldata/datasets/gill-smolt-west2021.yaml && celldata publish data/build/datasets/gill-smolt-west2021/1
celldata build celldata/datasets/sections-visiumhd-2025.yaml && celldata publish data/build/datasets/sections-visiumhd-2025/1
```
That takes about 10 s for the genes, 20 s for the gill and 45 s for the four sections. `data/published/` is then the
data root to serve or rsync.

## Publishing (from P2)
`rsync -a --delete data/published/ <server>:<data folder>/`, with Apache serving that folder at `/data/cells/`:
range requests, no on-the-fly compression of Zarr chunks, long caching (versioned paths), no directory listing.
