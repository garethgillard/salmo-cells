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
- `cellportal/`: the Django portal (the `salmo-cells` package). It reads a data root, renders the catalogue,
  dataset, gene and explorer pages, and runs no database. Its README says what runs on the server and what in the
  browser. `salmo-cells serve` runs it locally. `cellportal/deploy/` has the NREC demo's script and the Docker image
  for salmobase (`Dockerfile`, `compose.salmobase.yml`, `salmobase.sh`).
- `celldata/atlas/`: the atlas sources (the vocabulary, each dataset's crosswalk of labels to terms, curated
  markers), changed by PR and reviewed by G (CODEOWNERS); `celldata atlas build` makes an atlas release. Its README
  says what each file holds.
- `celldata/projects/<id>.yaml`: a project that several datasets belong to (SALMOCODE), with its logo's source; its
  logo itself is in `data/projects/<id>/` (no images in git).
- `cellmap/` (P5): the annotation engine. It does not exist yet.
- `docs/`: TRACKER, DECISIONS, RESEARCH (the research of 2026-11-17), SALMOBASE (the portal on salmobase: publishing
  the data, the image's Release, installing, updating), and the two guides:
  [ADDING-A-DATASET.md](docs/ADDING-A-DATASET.md) (from the files to the portal: `celldata geo`, `init`, `check`,
  `build`, `publish`) and [SHARING-YOUR-DATA.md](docs/SHARING-YOUR-DATA.md) (what a data provider sends; the portal's
  "Share your data" page says the same).
- `tools/check.sh`: what CI runs (pyflakes, then the tests).

## Plan (G, 2026-11-17; PLAN.md has the whole of it)
1. One repository, as salmo-snp, public since 2026-11-30 (G; DECISIONS #16). celldata builds releases once; they are static files in a data root that Apache
   serves (`catalog.json`, `genes/<version>/`, `datasets/<id>/<version>/`). The portal reads the catalogue, so a
   published dataset appears without a deploy.
2. Dependencies point one way: celldata -> cellmap <- cellportal. The portal stays small (Django, DuckDB, PyYAML); the
   single-cell libraries live in celldata and cellmap.
3. The public site is the main product: all the cell data is assumed public (G, 2026-11-17). The local install is for
   annotating big queries, for curators' atlas edits and for development. Where it runs: development (clone, conda),
   the NREC demo (`https://158-39-75-9.sslip.io/cells/` on salmo-snp's VM, deployed from G's Mac when G asks), then
   salmobase (G, 2026-11-30): the data root in its datafiles, and the portal as a Docker image, a GitHub Release as
   salmo-snp's, run behind salmobase's Apache at `/cells/` (docs/SALMOBASE.md).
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
- Versions: Python 3.12 or newer for celldata (anndata 0.13 needs it; the dev environment is 3.13); the portal
  needs 3.11 or newer and Django 5.2 LTS. anndata stays below 0.14 until the browser reads Zarr v3 (0.14 stops
  writing v2). DuckDB 2: SQL lambdas are `lambda x: ...`.
- The portal's dependencies are Django, DuckDB and PyYAML only. Its JavaScript is vendored (no CDN):
  - Bootstrap and htmx are salmo-snp's files;
  - regl-scatterplot is bundled by `cellportal/js` (`npm ci && npm run build`).
- Charts follow the dataviz method (palette.py):
  - categorical colours in the fixed order, at most three at once on a scatter;
  - one-hue blue for magnitude;
  - ordinal steps for ordered conditions;
  - a legend, hover titles and a table twin for every chart.
- Changes go through pull requests. Anything touching the biology files (CODEOWNERS lists them) needs G's OK in the
  chat before it is merged.

## Biology decisions belong to G
Don't invent cell type names, hierarchies, marker evidence rules or thresholds. Ask, then record the answer here
and in docs/DECISIONS.md. Settings that are judgement calls live in `celldata/src/celldata/settings.yaml`; each
release's manifest records the settings it was built with.

Decided (G, 2026-11-17): DECISIONS.md "Answered" (#1 to #6, #8, #10, #12, #19, #26a, #35). For the atlas (P4): the
vocabulary is drafted by Claude from CL and ZFA and stays provisional until G reviews it; canonical markers follow CAS
(a DOI and an evidence type each); Claude's mappings of clusters to terms are marked "suggested" until G reviews them.

Provisional (chosen by Claude on 2026-11-17 so the prototype works; G to confirm, DECISIONS.md #11, #17, #18, #21 to #25
and #28 to #34):
- Normalisation log1p(counts / total × 10,000); markers by Welch's t, one label against the rest of its label set
  (pct_in ≥ 0.10, log2fc ≥ 0.25, top 200, BH within the label); no markers for labels under 10 cells.
- Ensembl ↔ NCBI bridge: Ensembl's EntrezGene xref, else ≥ 50% reciprocal span overlap on the same strand, else the
  same name with any overlap. Features of an older NCBI annotation keep their GeneID as the key even when it is gone
  from Ssal_v3.1 (`ncbi_gene_id_not_in_main`).
- The browser's store leaves out genes detected in fewer than 3 cells.
- The Visium HD sections are published from the Ensembl run; the NCBI fSalSal1 run waits (#11). They are SALMOCODE's
  (G, 2026-11-21), clustered together and named as 23 cell types by Claude from markers and place (#44), until the
  project's Loupe annotations come.
- The portal's look (G, 2026-11-29, DECISIONS #49 to #51): salmo-snp's design (style.css says how), with SALMOCODE's
  orange as the accent; one gene search, in the top bar; the home page's datasets grouped by tissue, embryogenesis
  first. The old design is on the branch `backup/design-0.5.4`.
- The portal (2026-11-17, DECISIONS #28 to #31; 2026-11-21, #45 and #46):
  - the explorer colours at most three labels at once and names every label on a UMAP (not on the tissue);
  - a dataset opens with its three largest cell types picked out, a spatial one on its tissue;
  - the pages show only certain atlas mappings (`uncertain` ones stay in the crosswalk and the editor);
  - pseudobulk groups under 10 cells are not plotted;
  - a gene page shows each dataset's 24 labels with the most expression (the table view has all);
  - a gene set's score is the mean of its genes' log-normalised values.
- The tissue view (2026-11-17, DECISIONS #32 to #34): the explorer draws the H&E and the cells' outlines itself
  (not Vitessce); the images are Space Ranger's PNGs as they are (JPEG would need Pillow: ask G); the H&E at 60%
  opacity, cells drawn only where they are coloured (#45), outlines instead of points once a 10 µm cell is 7 pixels
  across.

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
celldata build celldata/datasets/gill-smolt-west2021.yaml && celldata publish data/build/datasets/gill-smolt-west2021/2
celldata build celldata/datasets/sections-visiumhd-2025.yaml && celldata publish data/build/datasets/sections-visiumhd-2025/2
celldata publish celldata/projects/salmocode.yaml    # its logo: data/projects/salmocode/ (the yaml says where from)
celldata atlas check && celldata atlas build --version 0.3 && celldata publish data/build/atlas/0.3
```
A new dataset starts with `celldata init <file or folder> --id <id>` (docs/ADDING-A-DATASET.md).
The public datasets of P6 (2026-11-18) come from GEO: each series' files are downloaded into `data/raw/geo/<GSE>/`
and linked as `data/submissions/<id>/` (the yaml's comment names the series and the files); they build the same way
(`celldata build celldata/datasets/<id>.yaml`), clustering in R first (Seurat 5; a few minutes, cached under
`data/cache/<id>/clustering`). Editing `seurat_cluster.R` while it runs breaks the run (Rscript reads it as it goes).
The gill is at version 2 (the paper's cluster names), the sections at version 2 (clustered together, cell types) and
the head kidney nuclei at version 2 (a cluster of clumps renamed, #48); their version 1 stays published beside them.
A release that is on the demo is not changed in place when its cells' labels change (browsers keep the data files for
a week): it gets a new version. That takes about 10 s for the genes, 20 s for the gill, 2 minutes for the
four sections (their clustering in R, about 11 minutes, is cached) and a few seconds for the atlas. `data/published/` is then the
data root to serve or rsync. The portal on it:
```bash
salmo-cells serve --data data/published --port 8010    # http://127.0.0.1:8010/cells/
salmo-cells serve --data data/published --edit         # with the atlas editor: writes celldata/atlas here
```
To try the editor without touching the real sources, give it a copy: `--atlas /some/copy/of/celldata/atlas`.
Showing a change: start it in the background and open it in the Claude app's browser pane (`preview_start` with
the URL). The pane's launch.json lookup used the session's first folder on 2026-11-17, so a URL was used. `serve` does
not reload code: restart it after changing Python. A hidden pane pauses the page's animation frames, so the explorer
(regl-scatterplot) seems to hang there until a screenshot or the pane is shown; `window.explorer` in the console has
the explorer's state and views.

## Publishing
salmobase (G, 2026-11-30; docs/SALMOBASE.md), only when G says:
- `MODE=dry|run bash cellportal/deploy/salmobase.sh publish` sends `data/published` to salmobase's datafiles
  (`datasets/salmo-cells/data/`), through Orion; it is live there at once;
- a vX.Y.Z tag on main (the portal's version) makes the release workflow build the portal's Docker image and attach it
  to the tag's GitHub Release;
- the server loads the image and runs it beside salmobase's own containers.

The NREC demo, beside salmo-snp's on its VM:
`bash cellportal/deploy/nrec.sh nrec` sends main's code and `data/published` (cellportal/README.md "The NREC demo").
Deploy only when G asks (G asked on 2026-11-17 for the first prototype). The demo shares the VM with salmo-snp's,
which must keep running unchanged (G, 2026-11-17: deploy there only together with it): salmo-snp keeps its routes and
service and gets the CPU and memory first. Rerun the script after salmo-snp's own nrec.sh, which rewrites the
Caddyfile.
