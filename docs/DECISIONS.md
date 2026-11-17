# Decisions for G

The choices that shape salmo-cells, each with options and a recommendation. Answered ones are listed first; open
ones run on the recommendation, labelled provisional, until G answers. At P1 the answers move to AGENTS.md "Decided"
(as in salmo-snp).

## Answered (G, 2026-11-17)
| # | Question | Answer |
|---|---|---|
| 1 | Name and URL path | `salmo-cells`, at `/cells/` on salmobase; the repository is `~/git/salmo-cells` |
| 2 | The canonical gene key that joins datasets | NCBI GeneID for now, with **Ssal_v3.1 as the main assembly**. To revisit: datasets may be updated to the newest assembly as part of this project (PLAN 5, P8; #20) |
| 3 | The explorer | Our own lightweight explorer, plus embedded Vitessce for tissue images and cell polygons |
| 4 | Code licence | PolyForm Noncommercial 1.0.0, as salmo-snp (copyright NMBU, commercial use by permission, CLA for contributors). Each dataset keeps its own data licence |
| 5 | Who records cell types and markers | Atlas files in the repository, edited with the portal's editor in a local install and changed by PR that G reviews; the public site is read-only |
| 6 | Where automatic annotation runs | The local install, plus small uploads to the public site (≤500 MB, deleted after 7 days) |
| 8 | How a new dataset gets in | Build on the Mac or the HPC (`celldata check`, `build`), then `celldata publish`; no deploy needed |
| 10 | Unpublished or embargoed data | Public data only: all the cell data is assumed to be fine for public access, unlike salmo-snp's industry SNPs. So the public site is the main product |
| 12 | What the cell type vocabulary is built on (P4) | Claude drafts v0 from the CL and ZFA terms the datasets need (their IDs, and CL's hierarchy as lineage → type → subtype), adding the salmonid or teleost cell types the ontologies lack under a CL term. Every term is provisional until G reviews it (G, 2026-11-17) |
| 19 | What counts as a canonical (curated) marker (P4) | The Cell Annotation Schema's rules: markers found in the data are kept apart from canonical markers, and a canonical marker needs a DOI and an evidence type: salmonid in situ or IHC, teleost literature, or zebrafish or mammal knowledge by homology (marked so) (G, 2026-11-17) |
| 26a | How the West gill clusters get names (P4) | Claude matches clusters 0-19 to the paper's 20 cell types, from its markers and its Figure 1C, records how, and G confirms (G, 2026-11-17) |
| 35 | The Visium HD graph clusters in P4 | Claude suggests an atlas term for each cluster from its markers, with the evidence, marked "suggested" (not reviewed), for G to accept or change (G, 2026-11-17) |

## Open: data (P1; provisional until answered)
| # | Question | Options | Recommendation (provisional) |
|---|---|---|---|
| 7 | Server for annotation uploads (P5) | The salmo-snp VM (2 GB); a second NREC VM of 8 to 16 GB; salmobase's server | A second NREC VM, from P5 |
| 9 | Stage vocabulary | Named life stages (embryo, eyed egg, alevin, fry, parr, smolt, post-smolt, adult) plus degree-days; Gorodilov's embryonic stages plus life stages; hours or days post-fertilisation with temperature | Named stages plus degree-days, with Gorodilov's numbers for embryos where known |
| 11 | Which Visium HD run to publish | The Ensembl Ssal_v3.1 run (gene level); the NCBI fSalSal1 run (transcript level, summed to genes by GeneID); both | Ensembl now: it is on the main assembly, and its genes join by GeneID through Ensembl's xrefs. The fSalSal1 run comes with the move to the newest assembly (#20) |
| 16 | GitHub repository visibility | Private until the prototype, then public; public from the start | Private until the prototype, as salmo-snp did |
| 17 | The Ss4R pair table | The AQUA-FAANG `SalmonTroutOrthologs.tsv` (salmo-snp's `ss4r` layer); Ensembl Compara paralogs; OrthoFinder | AQUA-FAANG's, as salmo-snp. Its Ensembl IDs are mapped to GeneIDs |
| 20 | Re-processing to one reference: which reference and pipeline, when to move the main assembly to the newest, which datasets first | Ssal_v3.1 RefSeq now, fSalSal1 later; Cell Ranger or Space Ranger, or STARsolo through nf-core/scrnaseq | Decide at P8, after the prototype |

## Open: biology rules (later; Claude sets provisional values, G decides)
| # | Question | When |
|---|---|---|
| 13 | Which public datasets to add next, and in what order (RESEARCH 8) | P6 (now #42) |
| 14 | Ohnolog divergence classes: the measures (profile correlation, tau, log ratio) and their cut-offs | v1 (the pair panel in P2 shows the measures without classes) |
| 15 | Annotation confidence: when a suggestion counts as "assigned", and the minimum share of genes mapped | P5 |
| 18 | Minimum cells for a label: now 10 for markers (settings.yaml `min_cells_per_label`); pseudobulk keeps every group, with its cell count | P1 (provisional) |

## Open: the builder's provisional settings (P1, 2026-11-17; `celldata/src/celldata/settings.yaml`)
| # | Question | Now (provisional) | Options | Recommendation |
|---|---|---|---|---|
| 21 | Normalisation for the browser, stats and markers | log1p(counts / cell total × 10,000) | as now; scran pooling; SCTransform residuals (would need R at build time) | As now: the standard, comparable across datasets, and pseudobulk stays raw counts |
| 22 | Marker test | Welch's t, one label against the rest of its label set; pct_in ≥ 0.10, log2fc ≥ 0.25, top 200, BH within the label | as now; Wilcoxon (Seurat's default); AUROC | As now for the dataset pages; AUROC across datasets for the atlas's computed markers (P4) |
| 23 | Ensembl ↔ NCBI bridge without an xref | ≥ 50% reciprocal span overlap, same strand; else same name and any overlap | as now; exon overlap; no bridge without an xref | As now (it adds 10,247 of 43,192 bridged Ensembl genes); exon overlap if wrong joins show up |
| 24 | Genes left out of the browser's store | detected in < 3 cells (they stay in the tables and the h5ad) | 1; 3; 10 cells | 3 |
| 25 | Old GeneIDs absent from Ssal_v3.1 (3,987 of the West features) | kept as keys (they may join to fSalSal1 data) | as now; map them through NCBI's gene_history to their replacements; drop them | As now, plus gene_history mapping (to add) |

## Open: the example datasets (needed before they are shown to others)
| # | Dataset | What is missing |
|---|---|---|
| 26 | gill-smolt-west2021 | Whether T1-T4 are T1FW, T8FW, T12FW and T12SW; the licence (CC-BY 4.0?); and G's check of the cluster names Claude matched to the paper (#26a; celldata/datasets/gill-smolt-west2021.yaml says how each was matched) |
| 27 | sections-visiumhd-2025 | The fish (stage, size, rearing), what the sections are (planes, fish per section), a better id and title, licence, contact; the manual annotations as Loupe CSV exports (one per section: Loupe > the annotation category > Export). The eight `.cloupe` files in `~/Desktop/spatial` hold only Space Ranger's graph-based and K-means clusterings (checked 2026-11-17: none has a category of its own), so the manual annotations are in another Loupe file, or still to make. The build reads the CSVs (`labels: [{name: manual, csv: {head1: ..., ...}}]`) |

## Open: the portal's provisional choices (P2, 2026-11-17)
| # | Question | Now (provisional) | Options | Recommendation |
|---|---|---|---|---|
| 28 | How the explorer colours a label set with more than three labels | Every cell neutral, every label's name on the plot, up to three labels coloured on click (the dataviz rule: scatter plots carry at most three colours, so identity never rests on colour alone) | as now; the field's usual many-colour palette (20+ colours, hard to tell apart and not colour-blind safe); colour by lineage once the atlas has lineages (P4) | As now, and colour by atlas lineage (at most eight) when P4 adds lineages |
| 29 | Smallest pseudobulk group plotted | 10 cells (the same as the markers' minimum, #18) | 5; 10; 20 | 10 |
| 30 | Labels per dataset on a gene page's dot plot | the 12 with the most expression, in label-set order, with all in the table view; the datasets that express the gene most first, and those where it is in under 5% of every label's cells listed, not plotted (2026-11-18: seven datasets made the plot long); above the plot, the six labels that express it most | all; 24; 12; only labels above an expression floor | As now |
| 31 | A gene set's score in the explorer | the mean of its genes' log-normalised values per cell | as now; Seurat's AddModuleScore (minus control genes of matched expression); AUCell | As now for the prototype; the control-gene score when gene sets become a feature people rely on |

## Open: the tissue view's provisional choices (P3, 2026-11-17)
| # | Question | Now (provisional) | Options | Recommendation |
|---|---|---|---|---|
| 32 | Where the tissue image and the cell outlines are drawn (revisits #3) | In our own explorer: the image on a canvas under the cells, the outlines once a 10 µm cell is 7 pixels across, with the explorer's colours, selection and linked UMAP | as now; an embedded Vitessce view (#3, PLAN 6.2); both | As now. The sharpest image Space Ranger writes is the hires PNG (6,000 px across, 2.5 µm per pixel), which one canvas draws without an image pyramid, and the explorer keeps one look and one selection. Vitessce (or a tile pyramid) comes back for full-resolution images: the original microscope images (20,592 px across, 0.7 µm per pixel, kept only in the Loupe files here) or Xenium |
| 33 | The tissue images' format | Space Ranger's PNGs as they are: hires (about 10 MB per section) and lowres (about 0.1 MB, drawn first) | as now; JPEG or WebP cropped to the cells (about 1 to 2 MB per section), which needs Pillow in celldata (a new dependency: AGENTS.md says ask G) | JPEG with Pillow before the demo is shared widely: the four HD sections cost about 38 MB of PNG now |
| 34 | How the tissue looks under the cells | the H&E at 60% opacity (a slider, 0 to 100%); cells with no value (neutral) at 12% opacity over it, so the tissue shows; points hidden where outlines are drawn | as now; the image off by default; neutral cells hidden | As now |

## Open: the atlas's provisional choices (P4, 2026-11-17)
| # | Question | Now (provisional) | Options | Recommendation |
|---|---|---|---|---|
| 36 | A term's computed markers | The genes that are markers (the dataset's Welch test, #22) of at least half the labels mapped to the term in a dataset, uncertain mappings left out; ranked by the number of datasets, then the share of labels, then the fold change | as now; AUROC per term against the rest of each dataset (cell-level, PLAN 3.8); a cross-dataset meta-analysis | As now while the atlas has two datasets; AUROC at P5, when the centroids are built from the cells |
| 37 | How a label maps to a term | match: exact, broader (the label is a kind of the term), narrower (the term is a kind of the label) or uncertain; status: suggested or reviewed (only G reviews) | as now; SSSOM's skos match types; a confidence score | As now: it reads plainly, and CAS export carries it in author_annotation_fields |
| 38 | Checking the CAS export | Written to CAS 1.1's fields without the official validator (the `cell-annotation-schema` package would be a new builder dependency) | as now; add the package and validate at build time; validate by uploading to CAP | Add the package (G's OK) before the first real CAP exchange |
| 39 | What the editor does (PLAN 3.9) | Built (`salmo-cells serve --edit`, a local install only): one label at a time, its markers in the data (ticked to save as evidence) and the cell types whose markers it shares (each type's curated markers and its 25 best computed ones, ranked by how many are markers of the label); a curator's save is "reviewed" by default and rewrites the label's crosswalk row | as now; also editing the vocabulary and the curated markers in the page; a shared online editor | As now: the vocabulary and curated markers change rarely and read well as files |


## Open: the public datasets' provisional choices (P6, 2026-11-17)
| # | Question | Now (provisional) | Options | Recommendation |
|---|---|---|---|---|
| 40 | Cell types for GEO datasets deposited without the authors' clusters (liver, spleen, the three head kidney sets) | celldata clusters the counts (`10x_samples`: Seurat 5, the samples integrated by RPCA, resolution 0.8, 30 dimensions) and Claude names each cluster from the paper's markers (their Ensembl IDs): the share of the cluster's cells expressing them against the other clusters, and the cluster's most specific genes. Clusters with two lineages' markers are named Doublets, clusters without clear markers Unassigned. Every name has its evidence in the dataset's yaml; the crosswalk rows are suggested | as now; ask the authors (Roslin, NVI) for their barcode-to-cell-type tables and use those (`labels: csv`); transfer labels from a reviewed dataset (P5) | As now for the prototype; ask the authors, whose labels would replace ours as the primary label set |
| 41 | Calling cells in matrices of every droplet (head kidney) | A per-sample gene threshold near the barcode-rank curve's turn, chosen so the counts come close to the paper's, and the paper's mitochondrial cap (`clustering: min_genes, max_mito`) | as now; EmptyDrops (R DropletUtils) or CellBender (Python, GPU), both new dependencies | As now; EmptyDrops when a dataset needs it (the fins, #42) |
| 42 | Which public datasets are in | Liver (Taylor 2022), spleen (Sun 2024), head kidney cells and nuclei (Andresen 2024), head kidney with ISAV (Andresen 2025). Left out for now: the fin skin (GEO GSE287051: raw matrices whose empty droplets carry 500 to 1,000 genes, so a threshold cannot call the nuclei; the paper's per-library counts are in a supplementary table), the flank skin (GSE231945: ICSASG_v2, and a dataset has one reference), head kidney HK3 (its GEO matrix is damaged), the amoebic gill disease Visium gill (GSE351857: spots, a Seurat spatial object), the developing liver (GSE301701: Parse Biosciences format), the trout series | as now; add the fins with EmptyDrops (#41); add the Visium gill with a reader for Seurat spatial objects | As now; the Visium gill next (it brings a disease and spots), then the fins |
| 43 | Which literature markers are curated (markers.tsv) | A gene the paper names, with its Ensembl ID, as a lineage marker in an Atlantic salmon single-cell paper, or one marked by immunostaining in a salmonid or by a reporter line in zebrafish; and in our data, in every dataset with that cell type, expressed in a median of 30% or more of its cells and at least 4 times as often as in the other cells (the papers warn that some classic markers, such as cd79a and cd74, are not specific in salmon: they fail this) | as now; the papers' markers without checking them in the data; only salmonid in situ and immunostaining | As now: each marker is both published and seen in public data |
