# salmo-cells: the plan

Single-cell and spatial transcriptomics for salmonids on salmobase. It has three parts:
- a portal that shows each dataset (cell types, clusters, conditions, tissue sections) and every gene across all
  datasets;
- a cell atlas that records salmon cell types, their marker genes and the evidence for them;
- an annotation tool that gives a new dataset a first set of labels from the atlas, to curate from.

Atlantic salmon comes first; rainbow trout and other salmonids follow, as in salmo-snp.

Status: the plan, with G's first answers (2026-11-17); no code yet. It is served at `/cells/` on salmobase, beside
salmo-snp's `/snp/`. Unlike salmo-snp, the main product is the public site: all the cell data is assumed public (G,
2026-11-17). The local install is for annotating large queries and for development.
It builds on the viewer survey of 2026-10-01 (`~/Desktop/salmobase/salmonbase_cell_viewer_plan.md`) and on how
salmo-snp is built, released and deployed. The evidence and sources are in [docs/RESEARCH.md](docs/RESEARCH.md);
the decisions, answered and open, are in [docs/DECISIONS.md](docs/DECISIONS.md).

Progress (2026-11-17): P1 (the builder), P2 (the portal) and P3 (the tissue view) are on main, and the prototype to
share runs at https://158-39-75-9.sslip.io/cells/, beside salmo-snp's demo on its NREC VM. P4, the atlas, is built,
with its editor: vocabulary v0, both datasets' labels mapped to it (suggested, for G to review), cell type pages,
curated and computed markers, and CAS files. What is done and what is next are in [docs/TRACKER.md](docs/TRACKER.md).

## 1. Who it is for and what they do

| Who | What they come to do | Where they start |
|---|---|---|
| Most visitors | "Where is my gene expressed: which cells, tissues and stages? Does its Ss4R copy do the same?" | A salmobase gene page, or the search box |
| Dataset users | Explore one dataset (clusters, cell types, conditions, sections, markers), make figures, download it | The catalogue |
| Groups with new data | Get suggested labels for their clusters, with evidence, before annotating by hand | "Annotate your data" (local or uploaded) |
| Curators | Record cell types, their marker genes and the evidence, and map each dataset's labels onto them | Cell type pages and the editor |
| Data providers | Send a dataset that meets a short contract and have it appear without code changes | The contract (section 4) |

## 2. Principles

1. **Static data, thin portal.** Each dataset is built once into versioned static files (Zarr, Parquet, JSON) and
   served by Apache, as salmo-snp's releases are. The browser reads a gene's values straight from the files with HTTP
   range requests. Django serves the pages, the cross-dataset summaries (DuckDB over Parquet) and annotation jobs. No
   process holds a dataset in memory, so memory stays flat whatever the traffic. This is the pattern that WebAtlas,
   Vitessce and UCSC Cell Browser use, and that CELLxGENE's per-dataset servers lack.
2. **One contract, one build command.** A dataset is a folder of files plus a `dataset.yaml`. `celldata check` says
   what is missing; `celldata build` makes the release; `celldata publish` puts it on the server. The portal reads
   `catalog.json`, so new data appears without a deploy.
3. **The gene comes first.** Daniocell and CellGuide show that the gene page and the cell type page are the front
   doors; dataset viewers sit behind them.
4. **IDs, not symbols.** Every gene keeps its own ID and annotation. One identity layer (section 5) links the
   namespaces, orthologs and Ss4R ohnologs. A symbol is a label to show, never a key.
5. **Raw counts are kept.** Pseudobulk, differential expression (DE) and annotation all need counts. A dataset
   without counts is shown, but those features are switched off for it, and the page says why.
6. **Biology decisions belong to G** (as in salmo-snp): cell type names and hierarchy, marker evidence rules,
   thresholds for ohnolog divergence and annotation confidence. Claude sets provisional values, labels them so, and
   records them in DECISIONS.md.
7. **Small and readable.** It follows salmo-snp's rules. The portal's dependencies stay at Django, DuckDB and PyYAML.
   The heavy single-cell libraries live only in the builder and the annotation engine.

## 3. Features

The **Stage** column gives the phase when a feature first appears (section 7). The prototype to share is P1 to P3.

### 3.1 Catalogue and dataset pages
| Feature | Stage |
|---|---|
| Catalogue: dataset cards filterable by tissue, stage, condition, technology (sc, sn, Visium, Visium HD...), unit (cell, nucleus, spot, bin), assembly, lab and year; counts of cells and samples | P2 |
| Dataset page: summary, design (samples × conditions), QC plots (genes, UMIs and mitochondrial share per sample), cell type composition, publication, licence, how to cite, version history | P2 |
| Marker table per label (sortable, filterable, with orthologs), downloadable | P2 |
| Shareable URLs: every view's state is in the URL | P2 |

### 3.2 Dataset explorer
| Feature | Stage |
|---|---|
| Embedding (UMAP, t-SNE, any 2-D `obsm`) on WebGL for up to millions of points; colour by any metadata or gene; the same colour for a cell type in every dataset, taken from its atlas term | P2 |
| Split view: small multiples of the embedding by condition, timepoint, sample or section | P2 |
| Gene sets: paste IDs, symbols or zebrafish or human symbols; module score per cell; dot plot of the set | P2 |
| Two-gene blend (red, green, both yellow) and a gene-gene scatter; also used for ohnolog pairs | P2 |
| Lasso or label selection, then "selection vs rest" markers (fast cell-level test, marked as exploratory) | v1 |
| Plots for any label set: dot plot, stacked violin, heatmap and matrix plot, with SVG/PNG export | P2 |
| Precomputed trajectories and pseudotime (development datasets), shown as a colour and a gene-along-pseudotime plot | later |

### 3.3 Gene pages (across datasets)
| Feature | Stage |
|---|---|
| Search by any ID or symbol in any namespace, or by a zebrafish, human or mouse ortholog symbol. Ambiguous symbols (Ss4R copies, renamed genes) list every candidate with its chromosome | P2 |
| An atlas-wide dot plot: datasets × cell types (mean expression and % expressing), grouped by tissue and stage | P2 |
| Per dataset: embedding coloured by the gene, violin per cell type, and pseudobulk by sample and condition (below) | P2 |
| A panel for the Ss4R copy (3.4) and orthologs, with links to the salmobase gene page, JBrowse, salmo-snp's locus browser, Ensembl and ZFIN | P2 |
| "Specificity": the cell types where the gene is a computed marker in each dataset | v1 |

### 3.4 Ss4R ohnologs
The salmonid whole-genome duplication (Ss4R) left thousands of retained pairs. Showing them side by side is what a
salmon atlas can offer that no generic viewer does.
| Feature | Stage |
|---|---|
| Pair panel on every gene page: the two copies' dot plots side by side over the same cell types, plus a scatter of the copies' mean expression per cell type | P2 |
| Pair blend on the embedding and on tissue sections (copy A red, copy B green, both yellow) | P2 |
| Per pair and dataset: correlation of the copies' cell-type profiles, each copy's specificity (tau), log ratio per cell type, and a provisional class (G decides the rules, DECISIONS #14): conserved, one copy dominant, partitioned between cell types, or one copy silent | v1 |
| Atlas-wide pair table, sortable by divergence and filterable by tissue or cell type; downloadable | v1 |
| A mappability flag: Ss4R copies are ~85-90% identical in places, and 10x discards reads that map to both, so a "silent" copy may only be unmappable. Pairs with long identical stretches are flagged | v1 |

### 3.5 Pseudobulk, composition and differential expression
| Feature | Stage |
|---|---|
| Pseudobulk counts per sample × cell type (and × cluster), with cell counts, built at release time | P1 |
| Gene plot: logCPM per cell type, split by condition, with one dot per biological replicate. This is the plot `scRNA.R` was asking for: timepoints × clusters | P2 |
| Composition: the share of each cell type per sample, by condition, with replicate dots; a replicate-aware test (propeller-style) where a design is given | v1 |
| Precomputed DE for the contrasts declared in `dataset.yaml` (pseudobulk edgeR/DESeq2; cell-level tests are not used for DE claims), browsable per cell type, with volcano plots | v1 |
| Pseudobulk matrices and the design table as downloads, ready for DESeq2 or edgeR | P2 |
| Comparison with bulk tissue RNA-seq on salmobase (AQUA-FAANG, Bgee); deconvolution of an uploaded bulk dataset with the atlas | later |

### 3.6 Spatial (Visium HD first, then Visium, Xenium and others)
| Feature | Stage |
|---|---|
| Segmented cells (Space Ranger 4) as points on the section; colour by gene, cell type or cluster; linked to the embedding (select in one, highlight in the other) | P3 |
| Tissue image (H&E) under the cells, with the cells' outlines when zoomed in, in the explorer (DECISIONS #32); full-resolution images as an image pyramid (Vitessce or tiles) when a dataset has them | P3; pyramids v1 |
| 8 and 16 µm bins as an alternative layer (2 µm bins only as downloads) | v1 |
| Cell types on tissue: from the authors' labels (e.g. a Loupe export) or from label transfer (3.9) | P3 |
| Spot datasets (Visium v1/v2): spot colour by gene, plus deconvolved cell type shares as pies or bars | v1 |
| "Where is this cell type": every section where an atlas term occurs, on its cell type page | v1 |
| Precomputed neighbourhood enrichment and spatial domains (squidpy) | later |

### 3.7 Development (embryonic and larval stages)
| Feature | Stage |
|---|---|
| A salmon stage vocabulary (DECISIONS #9) on every dataset and cell, so stages sort and compare across datasets | P1 |
| A gene across stages: pseudobulk per stage × cell type, as a line or heatmap | v1 |
| Whole-fry Visium HD sections (like the head and body sections) used as a spatial reference to place cell types from tissue datasets | v1 |
| A lineage tree per developmental dataset (as Daniocell does), from provided or computed trajectories | later |

### 3.8 The atlas: cell types and their markers
The atlas is a curated vocabulary, not one integrated matrix. Each dataset keeps its own labels and maps them to atlas
terms, so an atlas term gathers cells from many datasets.
| Feature | Stage |
|---|---|
| Cell type vocabulary: lineage → type → subtype (e.g. immune → myeloid → macrophage → melanomacrophage), with definitions, synonyms and links to Cell Ontology (CL) and ZFA terms where defensible | P4 |
| Crosswalk per dataset: author label → atlas term, with a confidence (exact, broader, narrower, uncertain) | P4 |
| Cell type page (as CELLxGENE's CellGuide): definition, place in the hierarchy, the datasets and tissues it occurs in (with cell counts), spatial examples, **curated markers**, **computed markers**, Ss4R notes, references | P4 |
| Curated markers: gene, direction (+/−), evidence type (this dataset, in situ or IHC, literature, zebrafish or mammal knowledge), DOI, curator, date. They follow CAS's distinction between markers found in the data and canonical markers from knowledge | P4 |
| Computed markers: atlas-wide specificity per term (AUROC, fold change, % in vs out, consistency across datasets), recomputed at each atlas release | P4 |
| Consistent colours and names for atlas terms across the whole portal | P2 (from the provisional vocabulary) |

### 3.9 Recording annotations
| Feature | Stage |
|---|---|
| Annotation sets per dataset, versioned, in the Cell Annotation Schema (CAS) JSON format: label, atlas term, marker evidence, rationale, DOIs, author or ORCID. They can be imported to and exported from CAP (HCA's Cell Annotation Platform) | P4 |
| Import from Seurat or Scanpy metadata, Loupe Browser's exported cluster CSV, or a cluster → label table | P1 (the build reads them) |
| An editor in the portal: pick a cluster, see its top markers and the atlas suggestions, choose a term, tick the markers used, write the rationale | P4 |
| Where edits go (G, 2026-11-17): atlas files in the repository, changed by pull request and reviewed by G. Edits are made with the editor in a local install, and the public site stays read-only. A public "suggest" form can come later if outside curators appear | P4 |

### 3.10 Automatic annotation (a head start)
Input: a query dataset (h5ad, Seurat `.rds` or 10x h5), with the authors' clusters if they have them.

| Step | What it does | Stage |
|---|---|---|
| Recognise the genes | Match `var_names` against every known namespace and report the share mapped; refuse below a set share | P5 |
| Correlation to centroids | Correlate each cell, and each cluster's mean, with atlas centroids on marker genes, hierarchically (lineage, then type, then subtype). This is MapMyCells' method: robust across platforms (sc vs sn), needs no training and can be explained | P5 |
| Classifier | Logistic regression per atlas level (CellTypist-style), trained at atlas release, with a cluster majority vote | P5 |
| Evidence | Per cluster: top suggestions with scores, the atlas markers it expresses and lacks, and agreement between methods. "Unassigned" when no term fits (possibly new) | P5 |
| Output | Labels and scores per cell and per cluster as CSV, with snippets to add them in Seurat or Scanpy; a CAS file prefilled for curation; the query's UMAP coloured by suggestion | P5 |
| Validation | Leave-one-dataset-out benchmark on the salmon datasets (e.g. sc vs sn, healthy vs infected), shown per cell type on the page, so users know where to trust it | P5 |
| Further methods | scANVI/scArches mapping to an integrated reference (heavier, offline); zebrafish references through orthologs for tissues the salmon atlas lacks (SAMap, SATURN); an optional LLM summary of the marker evidence | later |

Where it runs (G, 2026-11-17): in the local install for any size, and on the public site for small uploads (≤500 MB,
deleted after 7 days, as MapMyCells does). Uploads need a server with more RAM than salmo-snp's VM (DECISIONS #7).

### 3.11 Downloads, programmatic access and citation
| Feature | Stage |
|---|---|
| Per dataset: `.h5ad` (counts, normalised data, labels, embeddings), the original files where licensed, the pseudobulk matrices, markers and annotations (CAS JSON and TSV), with SHA256SUMS | P2 |
| A read-only JSON API: datasets, a gene's summary across datasets, markers, cell types | v1 |
| Citation per dataset version (publication DOI, plus a Zenodo DOI for our processed release), BibTeX and RIS | v1 |

### 3.12 Links with salmobase and salmo-snp
- A "Single-cell" tab or button on salmobase gene pages, opening the gene page here (P7).
- From the gene page here to salmo-snp's locus browser, to see regulatory SNPs near a cell-type-specific gene, and
  back again from salmo-snp's gene card (v1).

## 4. Dataset contract (the minimum we ask for)

### 4.1 What a submission is
A folder named after the dataset, holding `dataset.yaml` plus the data files. It can sit anywhere the build can read:
your Mac, the HPC or the server.

```
submissions/gill-smolt-west2021/
  dataset.yaml
  West_et_al_snRNAseq.rds          # or .h5ad, or a Cell Ranger / Space Ranger outs folder
  labels.tsv                       # optional: cluster -> cell type, if not in the object
  markers_used.tsv                 # optional: label -> marker genes used to annotate it
```

### 4.2 Required, recommended, optional
| | Item | Why |
|---|---|---|
| **Required** | Raw counts (integers) for every cell, nucleus, spot or bin, all genes | Pseudobulk, DE and annotation; normalised-only data gets a reduced view (P2 explorer only) |
| **Required** | Gene IDs, plus the assembly and annotation they come from (e.g. Ssal_v3.1 + Ensembl 115) | Joins the dataset to the identity layer |
| **Required** | A biological sample per cell (fish or replicate ID) | Pseudobulk and replicate-aware statistics |
| **Required** | `dataset.yaml`: title, contact, species, tissue, stage, technology, unit, licence, publication or "unpublished" | The catalogue and citation |
| Recommended | Cell type labels or clusters with names, and the markers used to name them | The annotation set and the atlas crosswalk |
| Recommended | Condition columns (timepoint, treatment, sex...) and the contrasts of interest | Split views and precomputed DE |
| Recommended | The authors' 2-D embedding (UMAP) | The authors' picture; otherwise we compute one and say so |
| Spatial | Space Ranger outs (`segmented_outputs/` and/or `binned_outputs/`) with images, or coordinates, image and scale factors | Sections |
| Optional | QC columns, doublet calls, pseudotime, RNA velocity, deconvolution results | Extra layers |

### 4.3 Formats the build reads
| Format | Notes |
|---|---|
| `.h5ad` (preferred) | Counts in `X` or `layers["counts"]`; the build says which it found |
| Seurat `.rds` (v3 to v5) | Converted with anndataR in R. Needs `JoinLayers()`. Counts come from the RNA assay: integrated or SCT assays are not counts. The West Cell Browser export holds only the 2,000 integrated genes as scaled values, so the `.rds` is needed |
| Cell Ranger and Space Ranger outs | Read directly (`filtered_feature_bc_matrix.h5`, `segmented_outputs/`). Space Ranger 4's graph-based clusters come along as one label set |
| Loupe Browser | `.cloupe` can't be read. Export the cluster or annotation categories as CSV from Loupe (one per section), and the build joins them by barcode. This is how the manual HD annotations get in |
| Cell Browser exports, MTX + TSV | Read if they carry counts |

### 4.4 `dataset.yaml`
```yaml
id: gill-smolt-west2021               # stable slug; versions go under it
title: Atlantic salmon gill through smoltification and seawater transfer
species: Salmo salar
technology: 10x Chromium 3' v3        # controlled list
unit: nucleus                         # cell | nucleus | spot | bin | segmented_cell
tissue: [gill]                        # vocabulary, mapped to UBERON
stage: [parr, smolt]                  # salmon stage vocabulary (DECISIONS #9)
reference: {assembly: ICSASG_v2, annotation: NCBI RefSeq 100, gene_ids: symbol_or_LOC}
counts: {file: West_et_al_snRNAseq.rds, assay: RNA, layer: counts}
sample: {from_barcode: '^(T\d+_AW\d+)_'}   # or a column name
conditions:
  timepoint: {column: orig.ident, order: [T1, T8, T12FW, T12SW]}
labels:
  - {name: author_clusters, column: seurat_clusters, names: labels.tsv}
contrasts: [{factor: timepoint, a: T12SW, b: T12FW, within: cell_type}]
publication: {doi: 10.3389/fimmu.2021.669889}
raw_reads: ...                        # ENA/GEO accession, for re-processing to one reference (section 5)
licence: CC-BY-4.0                    # to confirm with the authors; every dataset is public
contact: ...
```

### 4.5 From a submission to the portal
As built (2026-11-21), the steps and their commands are in [docs/ADDING-A-DATASET.md](docs/ADDING-A-DATASET.md):
`celldata init` drafts the description from the input (and `celldata geo` fetches a GEO series first), then `check`,
`build` and `publish`. What a provider sends is in [docs/SHARING-YOUR-DATA.md](docs/SHARING-YOUR-DATA.md). The plan
was:
1. `celldata check submissions/<id>` reports what it found: cells, genes, samples, whether counts are integers, the
   gene namespace it detected and the share it can map, the labels, and what is missing.
2. `celldata build submissions/<id> --out datasets/` makes the release (below). This takes minutes to an hour and
   needs about 3 to 5 times the matrix's size in RAM.
3. `celldata publish datasets/<id>/<version> --to <server data folder>` rsyncs it with checksums and updates
   `catalog.json`.
4. The portal rereads `catalog.json` (cached for a minute), and the dataset is live. A new version of a dataset keeps
   the old one reachable at its own URL.

This is how datasets get in (G, 2026-11-17): built on G's Mac or the HPC, then published. A drop folder on the
server, built by a timer, can be added for small datasets once the contract is stable.

### 4.6 What a published dataset looks like
```
<data root>/                                  # salmobase: https://salmobase.org/datafiles/datasets/salmo-cells/data/
  catalog.json                                # every dataset and version, with its catalogue fields
  genes/<genes release>/                      # the identity layer (section 5)
  atlas/<atlas release>/                      # vocabulary, curated markers, centroids, classifier models
  datasets/<id>/<version>/
    manifest.json  SHA256SUMS  README.md
    cells.zarr/          # AnnData-Zarr for the browser: X = log-normalised float32, stored by gene (one gene, one chunk);
                         # obs (labels, conditions, sample, QC); obsm (umap, spatial); no raw counts here
    stats.parquet        # gene × label (× condition): mean, % expressing, n cells (drives dot plots and gene pages)
    pseudobulk.parquet   # gene × sample × label: summed counts, n cells
    markers.parquet      # label: gene, log fold change, AUROC, % in, % out, adjusted p
    de.parquet           # the declared contrasts, pseudobulk
    annotation/*.cas.json
    spatial/<section>/   # the tissue images, scale factors, segmentation; image pyramids later (DECISIONS #32)
    download/            # <id>.h5ad (counts + normalised + labels), pseudobulk matrices, original files if licensed
```

## 5. Genes: one identity layer

The example data already uses three namespaces:
| Dataset | Namespace | Features |
|---|---|---|
| West 2021 gill snRNA-seq | ICSASG_v2, NCBI RefSeq: `LOC106602671` and symbols | Genes |
| Visium HD, Ensembl run | Ssal_v3.1, Ensembl: `ENSSSAG00000004313` (69,389 features) | Genes |
| Visium HD, NCBI run | fSalSal1 (`NC_138xxx`), NCBI RefSeq through a custom GTF: `salmon-<symbol>__<transcript>`, `zebra-<zebrafish symbol>__<XM_…>` (129,239 features) | Transcripts |

The key (G, 2026-11-17): the **NCBI GeneID**, with **Ssal_v3.1 as the main assembly**. A gene's symbol,
description and location come from the NCBI RefSeq annotation of Ssal_v3.1. G will come back to this: moving the
main assembly to the newest one (fSalSal1) and re-processing datasets to it are part of this project (below).

The `genes` release holds:
- one row per gene per namespace: ID, symbol, description, biotype, location, NCBI GeneID (the key) and Ensembl ID.
  Ensembl genes with no GeneID keep their Ensembl ID as their key and are marked so;
- the bridges between namespaces. NCBI GeneIDs carry over between NCBI annotations: 1,521 of the 1,683 `LOC` genes in
  the West export are GeneIDs in the fSalSal1 GTF (90%, checked 2026-11-17). Ensembl ↔ NCBI on Ssal_v3.1 uses
  Ensembl's xrefs and exon overlap. Anything left is matched by aligning transcripts (salmo-snp postponed the same
  for fSalSal1);
- orthologs: zebrafish, human and mouse (Ensembl Compara and NCBI), plus rainbow trout;
- Ss4R ohnolog pairs from the AQUA-FAANG `SalmonTroutOrthologs.tsv`, the table salmo-snp's `ss4r` layer already
  uses, with the AORe/LORe class.

Rules:
- Transcript-level features (the NCBI HD run) are summed to genes by GeneID. Reads that Space Ranger discarded as
  multi-mapping between isoforms are lost, so these counts run low for multi-isoform genes. The contract recommends
  gene-level references for new runs (DECISIONS #11).
- Labels read `symbol (chromosome)` where a symbol is shared, e.g. `vgll3 (ssa25)`, so Ss4R copies are told apart
  at a glance.

**Re-processing to one reference (P8).** Mapping IDs between annotations joins datasets, but it can't undo
differences in how each one was counted: reference, gene models, multi-mapping rules. Where raw reads are public
(`raw_reads` in `dataset.yaml`), a pipeline re-counts them against one reference, for example nf-core/scrnaseq or
Cell Ranger for sc and sn data, and Space Ranger for spatial data. That reference is Ssal_v3.1 RefSeq now, and the
newest assembly once G moves to it. The authors' labels carry over by barcode. A re-processed dataset is a new
version of the same dataset, so both stay reachable. The reference, the pipeline and the order are DECISIONS #20.

## 6. Architecture

### 6.1 Repository (the same shape as salmo-snp)
| Folder | What it does | Dependencies |
|---|---|---|
| `celldata/` | `check`, `build` and `publish` for datasets; builds the genes and atlas releases; the atlas source files (`atlas/celltypes.yaml`, `markers.tsv`, `crosswalk/*.tsv`), which CODEOWNERS give to G | anndata, scanpy, zarr, numpy, scipy, duckdb, pyyaml; spatialdata-io for spatial data; R (Seurat + anndataR) only to convert `.rds` |
| `cellmap/` | Annotates a query from an atlas release; trains the atlas models; runs the benchmark. Installs on its own for pipelines (as snpscore does) | numpy, scipy, anndata, scikit-learn |
| `cellportal/` | The Django site: catalogue, dataset, gene and cell type pages, explorer, editor, annotation jobs, API (the `salmo-cells` package) | Django 5.2 LTS, duckdb, pyyaml; cellmap for jobs |
| `docs/` | PLAN (this file, later split into ROADMAP), RESEARCH, DECISIONS, TRACKER | |
| `tools/` | `check.sh` (what CI runs), data fetch, cloud setup | |

Dependencies point one way: celldata → cellmap ← cellportal.

### 6.2 In the browser
- Pages are rendered by the server: Django templates, htmx and Bootstrap 5 (salmobase's), as in salmo-snp. Every
  script is served with the package, with no CDN.
- **Explorer** (G, 2026-11-17): our own lightweight explorer. regl-scatterplot (WebGL, millions of points, lasso)
  draws embeddings and section centroids. zarrita reads a gene's chunk from `cells.zarr` on Apache. Vega-Lite draws
  dot plots, violins, bars and heatmaps, which export as SVG.
- **Tissue images** (P3, DECISIONS #32): the explorer draws each section's H&E on a canvas under the cells and the
  cells' outlines once they are large enough to see, with its own colours, selection and linked UMAP. Space
  Ranger's hires image (2.5 µm per pixel) needs no pyramid. A vendored Vitessce 4 build stays the plan for
  full-resolution images (the original microscope images, Xenium), which do.
- Why not Vitessce or Cell Browser alone: the gene-first, ohnolog, pseudobulk and atlas views are custom in any case,
  and one explorer keeps every dataset looking the same.

### 6.3 On the server
- Django reads the catalogue and the Parquet summaries with DuckDB, which is how the cross-dataset gene page stays
  fast. It never loads a whole matrix.
- Annotation jobs run cellmap in a worker process (as salmo-snp's jobs do), with size limits on a server.
- Apache serves `<data root>` directly: range requests, no on-the-fly gzip for Zarr, immutable caching (paths are
  versioned), no directory listing, and robots.txt keeping crawlers out of the chunk trees.

### 6.4 Where it runs (as salmo-snp, but the public site comes first)
- **Development**: clone, a conda-forge environment, editable installs, tests on small fixtures cut from the example
  data (data files only under `tests/fixture/`).
- **NREC demo**: `https://158-39-75-9.sslip.io/cells/`, beside salmo-snp's demo on its VM, updated from G's Mac by
  `cellportal/deploy/nrec.sh` when G asks (code and data root together). The salmo-snp VM has 2 GB of RAM: enough for the site, not for annotation uploads, which need
  a second, larger VM (DECISIONS #7).
- **salmobase (live)**: a container with a tagged version behind salmobase's Apache at `/cells/`, linked from
  salmobase, with the data folder served by Apache. G, 2026-11-30: the data root is published in salmobase's
  datafiles, and the image is a GitHub Release of each tag, as salmo-snp's (docs/SALMOBASE.md).
- **Local install**: `pip install`, `salmo-cells download <dataset|atlas>`, `salmo-cells serve`. It is for
  annotating queries too big to upload, for curators using the atlas editor, and for development.
- GitHub: branches and PRs, CI on every PR, G reviews the biology files (the atlas files included), and a merge
  deploys nothing.
- Licence (G, 2026-11-17): PolyForm Noncommercial 1.0.0, copyright NMBU, and contributors accept a CLA, all as in
  salmo-snp. Each dataset keeps its own data licence (CC-BY 4.0 by default).

### 6.5 Versions to start from (checked 2026-11-17)
Python 3.12 or 3.13 (scanpy 1.13 needs 3.13 or newer; the portal and cellmap stay at 3.11 or newer).
- Builder libraries: anndata 0.13.4 (writes Zarr v3 by default), zarr 3.4.2, scanpy 1.13.0, spatialdata 0.9.0,
  spatialdata-io 0.7.2, decoupler 2.3.1 and cell-annotation-schema 1.1.0.
- The portal: Django 5.2 LTS (6.1.3 is current).
- In the browser: Vitessce JS 4.1.3, regl-scatterplot 1.16.0 and zarrita 0.7.6.
- P1 writes Zarr v2, with gzip chunks of 10 genes, and pins anndata below 0.14 (which stops writing v2). P2 checks
  whether Vitessce 4 and zarrita read sharded Zarr v3, and lifts the pin if they do.

## 7. Phases

| Phase | What | Done when |
|---|---|---|
| **P0** | This plan, the research and G's answers to DECISIONS | G has answered the questions marked "now" |
| **P1 Builder** | The repository skeleton (salmo-snp's layout, CI, licence); genes release v0 (namespaces above, GeneID and Ensembl bridges, Ss4R pairs, zebrafish and human orthologs); `celldata check`, `build` and `publish` for h5ad, Seurat `.rds` and Space Ranger 4 segmented outputs; West gill and the four HD sections built; fixtures and tests | `celldata build` makes valid releases of both example datasets, and the tests pass in CI |
| **P2 Portal MVP** | Catalogue, dataset page, explorer (embedding, split, gene sets, blend), gene page (atlas dot plot, pseudobulk by condition, Ss4R pair panel), downloads, `salmo-cells serve`, NREC demo | A colleague can open the demo, find a gene and compare its Ss4R copies across gill cell types and timepoints |
| **P3 Spatial** | HD sections: centroids, the image and the outlines in the explorer (DECISIONS #32), the Loupe annotations, gene and pair on tissue, linked to UMAP | **The prototype to share** |
| **P4 Atlas** | Vocabulary v0, crosswalks, cell type pages, curated and computed markers, CAS import and export, the editor | Each label in the two datasets maps to an atlas term with evidence |
| **P5 Annotation** | cellmap correlation and classifier, cluster vote, evidence, benchmark; CLI and the page | One salmon dataset annotated from the others, with the benchmark on the page |
| **P6 More data** | The public salmon datasets (docs/RESEARCH.md 8), embryo stages, trout, ohnolog divergence tables, cross-species | |
| **P7 salmobase** | The container behind salmobase's Apache, the salmobase gene page tab, Zenodo DOIs | |
| **P8 One reference** | Re-processing pipeline from public raw reads; moving the main assembly to the newest one when G decides (section 5) | Two datasets re-counted against one reference, with their labels carried over |

## 8. Risks and how to meet them
| Risk | Mitigation |
|---|---|
| Gene IDs that don't join across datasets | The identity layer first (P1), the share mapped shown on every dataset page, nothing joined by symbol |
| Submissions without counts, or with integrated or SCT data only | `celldata check` refuses or reduces the view, and says why; the contract asks for counts |
| Ss4R copies unmappable rather than silent | The mappability flag (3.4); classes are provisional and G decides them |
| Format drift (Zarr v3, OME-NGFF, Seurat v5) | Pinned builder versions; every release is checked by reading it back; Vitessce is vendored and pinned |
| Large HD datasets in the browser | Segmented cells and 8/16 µm bins only; 2 µm as downloads; image pyramids |
| Annotation jobs on a small VM | Local install for big queries; size limits and a queue on the server (DECISIONS #7) |
| Labels that disagree between labs | Crosswalk with confidence; the atlas keeps the authors' labels beside the term |
| Over-trust in automatic labels | Evidence and the benchmark shown with every suggestion; "unassigned" is a valid answer |
| Data licences | Every dataset is public (G, 2026-11-17); `licence` is required in `dataset.yaml`, and is checked with the authors before a dataset is published |
| Annotations made against different assemblies | Joined through GeneIDs now; re-processed to one reference over time (P8) |
| Upkeep | Static data; small portal dependencies; the builder pinned in an environment file; salmo-snp's CI and deploy pattern reused |
