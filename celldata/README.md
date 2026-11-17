# celldata

Builds what the salmo-cells portal serves: the genes release (the identity layer that joins datasets) and one
release per dataset version. Releases are static files in a data root that Apache serves as they are. This README's
"Release format" is the contract with the portal.

## Commands
```bash
celldata genes fetch                        # the gene sources (src/celldata/genes.yaml) into data/raw/genes
celldata genes build                        # -> data/build/genes/salmon-<date>
celldata check datasets/<id>.yaml           # what the dataset holds and what is missing (input from data/submissions/<id>/)
celldata build datasets/<id>.yaml           # -> data/build/datasets/<id>/<version>
celldata publish <release folder>           # -> data/published/... and catalog.json
celldata catalog                            # rewrite data/published/catalog.json
```
`--src` points at the input files elsewhere, `--genes` at a genes release other than the newest published one, and
`--root` at another data root. Building a Seurat `.rds` needs R with SeuratObject 5 and hdf5r (`src/celldata/r/seurat_export.R`,
whose export is cached in `data/cache/<id>/`).

## A dataset's description: `datasets/<id>.yaml`
This is the contract of PLAN.md section 4, as built so far. The required fields are `id` (lower case, digits, hyphens),
`title`, `species`, `technology`, `unit` (cell, nucleus, spot, bin, segmented_cell), `tissue`, `stage`,
`reference.assembly` and `reference.annotation`, `input`, `sample`, `licence` and `contact`.

| Field | What it says |
|---|---|
| `input` | `format`: `h5ad` (`file`, `counts_layer`), `seurat_rds` (`file`, `assay`), `10x_h5` (`file`), `export_dir` (a folder as seurat_export.R writes it) or `spaceranger_segmented` (`sections`: name -> `segmented_outputs` folder) |
| `sample` | `column`, `from_barcode` (a regular expression whose first group is the sample) or `section: true`; optional `order` |
| `conditions` | name -> `column` (with optional `names` (a dict or a two-column TSV) and `order`), or `by_sample` (sample -> value); `ordinal: true` for ordered levels (timepoints, stages), which the portal colours on one hue |
| `labels` | a list of label sets: `name`, then `column` (an obs column) or `csv` (files keyed by barcode, as Loupe Browser exports a category: `Barcode,<category>`; one file, or one per section as `{section: file}`, with `column` picking the category if a file has several); optional `names` and `order`. Cells missing from the CSVs get no label, and `check` counts them. Space Ranger's graph clusters come in as `spaceranger_graphclust`, named `<section>:<cluster>` |
| `embeddings` | output name -> the input's reduction (Seurat) or obsm key (h5ad) |
| `version`, `status`, `description`, `publication`, `raw_reads` | optional; copied into the manifest |

Raw counts are required. `check` refuses non-integer values, cells without a sample, and datasets where under
`min_mapped_share` (settings.yaml) of the expressed features map to a gene key.

## Release format
A genes release, `genes/<version>/`:
| File | Columns |
|---|---|
| `genes.parquet` | key (NCBI GeneID, or the Ensembl ID for Ensembl-only genes), symbol, description, biotype, chrom (ssa01...), start, end, strand, ncbi_gene_id, ensembl_id (comma-separated), source (ncbi, ensembl), label (symbol, plus the chromosome when the symbol is shared) |
| `xref.parquet` | namespace (ncbi_gene_id, ncbi_symbol, ncbi_synonym, ensembl), id, key, how (self, symbol, synonym, ensembl_xref, overlap, name_overlap, ensembl_only) |
| `ohnologs.parquet` | key, ohnolog_key, ensembl_id, ohnolog_ensembl_id, class (AORe, LORe or empty): one row per Ss4R copy |
| `orthologs.parquet` | key, human, zebrafish (comma-separated names) |

A dataset release, `datasets/<id>/<version>/`:
| File | What it holds |
|---|---|
| `manifest.json` | metadata from the yaml; settings used; counts; samples; conditions and their levels; label sets with cell counts; embeddings; spatial sections (cells, `microns_per_unit`, and the `image`: its files and where it lies in the cells' coordinates); gene mapping; warnings; file sizes |
| `cells.zarr/` | AnnData-Zarr (format 2) for the browser. X is log-normalised float32, dense, gzip, in chunks of all cells × 10 genes, so one gene is one request. obs: sample, conditions, label sets, section, n_counts, n_genes. var: feature_name, key, symbol, label, n_cells_detected. obsm: X_umap..., spatial (full-resolution pixels). uns/outlines/<section>/: each cell's outline as `offsets` (one per cell, plus one) into `xy` (whole full-resolution pixels), with the section's `first` cell and `count` as attributes. Genes detected in fewer than 3 cells are left out |
| `var.parquet` | every feature: feature_id, feature_name, key, symbol, label, how, n_cells_detected, in_web_store |
| `stats.parquet` | label_set, label, condition ('' for all cells), level, feature_id, key, mean (log-normalised), frac (expressing), n_cells; rows with frac > 0 only |
| `pseudobulk.parquet` | label_set ('all' for whole samples), sample, label, feature_id, key, count (raw); count > 0 only |
| `pseudobulk_groups.parquet` | label_set, sample, label, n_cells, and each condition's value for the sample |
| `markers.parquet` | label_set, label, rank, feature_id, key, symbol, log2fc, pct_in, pct_out, mean_in, mean_out, t, p, padj |
| `download/<id>.h5ad` | all features: X log-normalised, layers['counts'] raw, obs, obsm |
| `spatial/<section>/` | Space Ranger's tissue_hires_image.png and tissue_lowres_image.png (the explorer draws them under the cells), scalefactors_json.json, cell_segmentations.geojson.gz |
| `SHA256SUMS` | every file, in sha256sum's format |

An atlas release, `atlas/<version>/` (`celldata atlas build`; the sources are in `atlas/`, whose README says what each
holds):
| File | What it holds |
|---|---|
| `terms.parquet` | id, name, parent, lineage, level (1 for a lineage), cl, zfa, definition, synonyms, status |
| `crosswalk.parquet` | dataset, version, label_set, label, term, match, status, markers (gene keys), rationale, source, curator, date, n_cells |
| `curated_markers.parquet` | term, key, symbol, direction, evidence, doi, note, curator, date |
| `computed_markers.parquet` | term, key, dataset, version, label_set, labels (mapped to the term), n_labels (where the gene is a marker), share, log2fc, pct_in, pct_out, best_rank, n_datasets |
| `cas/<dataset>.cas.json` | the dataset's annotation in the Cell Annotation Schema (CAS 1.1) |

The data root's `catalog.json` lists every dataset version (with `latest`), every genes release and every atlas release.
