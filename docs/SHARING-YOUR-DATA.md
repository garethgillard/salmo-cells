# Sharing your data with salmo-cells

For researchers who want their single-cell or spatial dataset on the portal. One page: what to send, and what happens
to it. (The portal has the same page: About → Share your data.)

## The short version
Send **one file per dataset**, with your cell types and your UMAP inside, and a few lines about the study.

| You have | Send |
|---|---|
| A Scanpy / AnnData object | the `.h5ad` |
| A Seurat object | the `.rds` |
| Only Cell Ranger output | each sample's `filtered_feature_bc_matrix.h5`, plus a table of barcode → cell type |
| Visium HD or Visium | each section's Space Ranger `outs` folder, plus your Loupe annotations as CSV |
| Data already on GEO | the accession (GSE…). If the series has no annotated object, send that too |

## What the file must hold

| | What | In an `.h5ad` | In a Seurat object |
|---|---|---|---|
| **Required** | Raw counts: integers, all genes, all cells | `X` or `layers["counts"]` | the RNA assay's counts (after `JoinLayers()`) |
| **Required** | Gene IDs: Ensembl (`ENSSSAG…`) or NCBI (GeneID or `LOC…`) | `var_names` | row names |
| **Required** | The sample (fish or library) of each cell | an `obs` column | a `meta.data` column |
| Recommended | Your cell type names | an `obs` column | `meta.data` or the identities |
| Recommended | The design: timepoint, treatment, sex… | `obs` columns | `meta.data` columns |
| Recommended | Your UMAP | `obsm["X_umap"]` | the `umap` reduction |

With the three required items the dataset can be built. With the recommended ones it looks like your paper: your
cell types, your picture. Without them we cluster the cells ourselves and name the clusters from your markers, and
those names stay provisional.

## A few lines about the study
An email is enough. We write the dataset's description from it.

- Title, tissue, life stage
- Technology and chemistry (10x 3′ v3.1, say), and whether it is cells or nuclei
- The genome assembly and annotation the reads were counted against (Ssal_v3.1 with Ensembl 106, say)
- What the samples are: which fish, which condition
- The paper's DOI, or "unpublished"
- Where the raw reads are (GEO, SRA or ENA accession), if they are deposited
- The licence (CC BY 4.0 is usual) and a contact
- Optional, and valuable: the marker genes you used to name each cell type

## Spatial data
- **Visium HD:** each section's `outs` folder. We read `segmented_outputs/` (the cell segmentation, with its
  `spatial/` images) and show every cell on the H&E.
- **Your annotations:** export each category from Loupe Browser as CSV (`Barcode,<category>`), one file per section.
  A `.cloupe` file cannot be read.

## What does not work on its own
- Normalised, scaled, SCT or integrated values without the counts
- An object cut down to the variable genes (2,000, say)
- Gene symbols alone: IDs always map, symbols only where they name one gene
- `.cloupe` files

## What happens next
1. We check the files and tell you what was found: cells, genes, samples, labels, and anything missing.
2. We build the dataset and show it to you before anyone else sees it.
3. You confirm the names, the description and the licence. Then it goes public, with your citation on its page.

Every dataset on the portal is public and downloadable (an `.h5ad` with counts, labels and embeddings). A new version
can replace it later; the old one stays reachable.

Questions: the maintainer, Gareth Gillard (NMBU).
