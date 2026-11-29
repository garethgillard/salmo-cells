# Adding a dataset

How a dataset gets from files to the portal. Three commands do most of it; this page walks through them, then through
each kind of input. What to ask a data provider for is in [SHARING-YOUR-DATA.md](SHARING-YOUR-DATA.md).

```bash
conda activate salmo-cells            # once per shell (AGENTS.md "Development")
```

## The whole path

```bash
celldata init <file or folder> --id <id>      # 1. draft celldata/datasets/<id>.yaml from the input
#    ... finish the lines marked TODO ...       # 2. describe the study (a few minutes)
celldata check celldata/datasets/<id>.yaml     # 3. what was found, what is wrong
celldata build celldata/datasets/<id>.yaml     # 4. the release, in data/build/datasets/<id>/1
celldata publish data/build/datasets/<id>/1    # 5. into data/published: the local portal shows it
salmo-cells serve --data data/published        # 6. look at it: http://127.0.0.1:8000/cells/
```

Then commit the yaml (never the data), open a pull request, and deploy when G says so (AGENTS.md "Publishing").

**The id** is lower-case with hyphens: `tissue-topic-author-year` (`liver-aeromonas-taylor2022`). It is in every
URL, so choose it once.

## 1. Draft the description: `celldata init`

`init` looks at the input and writes the yaml with everything it could read filled in:

| Input | What `init` fills in |
|---|---|
| `.h5ad` | where the counts are (`X` or a layer), the sample column, label and condition columns, the embeddings, the kind of gene IDs |
| Seurat `.rds` | the format only (R opens it at build time): fill in the columns from `meta.data` |
| a folder of 10x samples | the samples; the cells will be clustered here |
| Space Ranger `outs` folders | the sections |
| a GEO folder from `celldata geo` | as a folder of 10x samples, plus the series' title, summary and accession |

It also links the input's folder as `data/submissions/<id>/`, where `check` and `build` look. The files stay where
they are.

## 2. Finish the yaml

Every line to finish is marked `TODO`. The fields:

| Field | What to write |
|---|---|
| `title` | Species, tissue, what was done, technology: "Atlantic salmon liver, control and Aeromonas challenge (snRNA-seq)" |
| `summary` | One sentence for the top of the dataset's page (optional; else the description's first sentence) |
| `description` | Two or three sentences: the animals, the design, how the cells were prepared, how the cell types were named |
| `technology`, `unit` | "10x Genomics Chromium 3' v3.1"; `cell`, `nucleus` or `segmented_cell` |
| `tissue`, `stage` | Lists: `[liver]`, `[parr]` |
| `reference` | The assembly and annotation the reads were counted against |
| `sample` | The column naming each fish or library (`{column: fish}`), or a pattern in the barcodes |
| `conditions` | The design's columns, each with its `order`; `ordinal: true` for timepoints and stages |
| `labels` | The label sets: `{name: cell_type, column: <column>}`; `names` renames clusters (below) |
| `primary_label_set` | The label set the portal shows first: the cell types |
| `publication`, `raw_reads`, `licence`, `contact` | The DOI and citation; the accession; the licence; who to ask |
| `project` | The id of its project (`celldata/projects/`), if it belongs to one |

Not sure of a value? Write `to confirm`: the portal leaves such values out instead of showing them.
The full reference is [celldata/README.md](../celldata/README.md).

## 3. Check

```bash
celldata check celldata/datasets/<id>.yaml
```

It prints what the dataset holds (cells, samples, conditions, labels, how many genes map) and stops on what would
make a wrong dataset:

| It says | Do |
|---|---|
| `the counts are not non-negative integers` | The object holds normalised values. Point `counts_layer` at the raw counts, or ask for them |
| `N cells have no sample` | The `sample` column or pattern misses some cells |
| `only N% of the expressed features map to a gene key` | The gene IDs are not what `reference` says; symbols alone map poorly: ask for Ensembl or NCBI IDs |
| `label set …: N cells have no label` | A warning: fine if those cells were left out of the annotation |
| `no 2-D embedding` | A warning: add `embeddings`, or the explorer has nothing to draw the cells on |
| `needs R (Rscript) with Seurat` | For `.rds` input and for clustering: install R with Seurat 5 and hdf5r |

## 4 to 6. Build, publish, look

`build` takes a minute or two (clustering in R, when needed, a few more; it is cached under `data/cache/<id>/`).
`publish` copies the release into `data/published/` and rewrites the catalogue; the portal shows it at once.

Look at it as its users will:
- the dataset's page: the numbers, the cell types, the samples;
- the explorer: do known genes light up the right cells? (`cd3e` in T cells, `hbb` in erythrocytes, a tissue's own
  markers);
- a gene page: does the dataset sit sensibly beside the others?

Changed the yaml? Build and publish again: the same version is replaced. Once a dataset is public, raise `version`
instead, so the old one stays reachable.

## By kind of input

### An object from a collaborator (`.h5ad` or Seurat `.rds`)
The easy case. `init`, fill in the study, `check`, `build`. Their labels and UMAP come through as they are.
- Seurat: `input: {format: seurat_rds, file: x.rds, assay: RNA}`; `embeddings: {umap: umap}` names the reduction.
- Clusters with numbers, names in the paper? Rename them in the yaml:
  ```yaml
  labels:
    - name: cell_type
      column: seurat_clusters
      names: {0: Hepatocytes, 1: Endothelial cells, 2: T cells}   # or a two-column TSV beside the data
      order: [Hepatocytes, Endothelial cells, T cells]
  ```

### A public dataset from GEO
```bash
celldata geo GSE252828                               # its files into data/raw/geo/GSE252828/, one folder per 10x sample
celldata init data/raw/geo/GSE252828 --id spleen-aeromonas-sun2024
```
Most series hold count matrices and nothing else: no clusters, no cell types. Then `init` writes
`input.format: 10x_samples`, and the build clusters the cells (Seurat 5, the samples integrated).
- **Which droplets are cells?** If the matrices are raw (hundreds of thousands of barcodes), set
  `clustering: {min_genes: N}` so the cell count comes near the paper's; `max_mito` caps the mitochondrial share.
- **Name the clusters** from the paper's marker genes: for each cluster, the share of its cells expressing each
  marker against the other clusters (the portal's marker tables show this after a first build). Write the names in
  `labels: names:` with the evidence as a comment on each line, as the existing yamls do. Clusters with two lineages'
  markers are `Doublets`; clusters without clear markers are `Unassigned`. Mark the dataset `status: provisional`.
- If the authors can send their barcode → cell type table, use it instead: `labels: - {name: cell_type, csv: file.csv}`.

### Visium HD sections (Space Ranger)
```bash
celldata init /path/to/run --id sections-something-2026     # finds every <section>/segmented_outputs
```
- Each section is a sample; its H&E image and cell outlines come along.
- Manual annotations: export each Loupe category as CSV, one per section, and add
  `labels: - {name: manual, csv: {head1: loupe/head1.csv, body1: loupe/body1.csv}}`.
- Space Ranger clusters each section on its own. `input.clustering: {min_genes: 20}` clusters the sections together
  instead (one set of clusters, one UMAP), to name as above.

## Projects
A project groups datasets and gives them a banner: its logo, what it asks, what is still to come.
```bash
# celldata/projects/<id>.yaml describes it; its logo goes in data/projects/<id>/ (images are not committed)
celldata publish celldata/projects/salmocode.yaml
```
A dataset joins with `project: <id>` in its yaml. `featured: true` puts the project on the home page. The home page groups the
datasets by their first `tissue`; a project's `group` (SALMOCODE's is Embryogenesis), or a dataset's own `group`, puts
them under that name instead.

## The atlas (optional, later)
A dataset is complete without it. To join its cell types to the atlas's vocabulary, add
`celldata/atlas/crosswalk/<id>.tsv` (by hand or with `salmo-cells serve --edit`), then `celldata atlas check`,
`celldata atlas build --version <next>` and publish it ([celldata/atlas/README.md](../celldata/atlas/README.md)).
Map only what is certain; leave the rest unmapped.

## Before it goes public
- [ ] `celldata check` is clean, or its warnings are understood
- [ ] Cell counts are near the paper's
- [ ] Three known marker genes light up the cell types they should
- [ ] The description says how the cell types were named, and `status: provisional` is set if they are ours
- [ ] Licence and contact are right (ask the authors)
- [ ] The yaml is committed; no data file is
