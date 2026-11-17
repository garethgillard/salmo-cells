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

## Open: data (P1; provisional until answered)
| # | Question | Options | Recommendation (provisional) |
|---|---|---|---|
| 7 | Server for annotation uploads (P5) | The salmo-snp VM (2 GB); a second NREC VM of 8 to 16 GB; salmobase's server | A second NREC VM, from P5 |
| 9 | Stage vocabulary | Named life stages (embryo, eyed egg, alevin, fry, parr, smolt, post-smolt, adult) plus degree-days; Gorodilov's embryonic stages plus life stages; hours or days post-fertilisation with temperature | Named stages plus degree-days, with Gorodilov's numbers for embryos where known |
| 11 | Which Visium HD run to publish | The Ensembl Ssal_v3.1 run (gene level); the NCBI fSalSal1 run (transcript level, summed to genes by GeneID); both | Ensembl now: it is on the main assembly, and its genes join by GeneID through Ensembl's xrefs. The fSalSal1 run comes with the move to the newest assembly (#20) |
| 12 | What the cell type vocabulary is built on | A salmon vocabulary mapped to CL and ZFA; CL terms only; ZFA terms only | A salmon vocabulary mapped to CL and ZFA |
| 16 | GitHub repository visibility | Private until the prototype, then public; public from the start | Private until the prototype, as salmo-snp did |
| 17 | The Ss4R pair table | The AQUA-FAANG `SalmonTroutOrthologs.tsv` (salmo-snp's `ss4r` layer); Ensembl Compara paralogs; OrthoFinder | AQUA-FAANG's, as salmo-snp. Its Ensembl IDs are mapped to GeneIDs |
| 20 | Re-processing to one reference: which reference and pipeline, when to move the main assembly to the newest, which datasets first | Ssal_v3.1 RefSeq now, fSalSal1 later; Cell Ranger or Space Ranger, or STARsolo through nf-core/scrnaseq | Decide at P8, after the prototype |

## Open: biology rules (later; Claude sets provisional values, G decides)
| # | Question | When |
|---|---|---|
| 13 | Which public datasets to add next, and in what order (RESEARCH 8) | P6 |
| 14 | Ohnolog divergence classes: the measures (profile correlation, tau, log ratio) and their cut-offs | v1 (the pair panel in P2 shows the measures without classes) |
| 15 | Annotation confidence: when a suggestion counts as "assigned", and the minimum share of genes mapped | P5 |
| 18 | Minimum cells for a label: now 10 for markers (settings.yaml `min_cells_per_label`); pseudobulk keeps every group, with its cell count | P1 (provisional) |
| 19 | Marker evidence types and what counts as "canonical" for salmon | P4 |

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
| 26 | gill-smolt-west2021 | The paper's names for clusters 0-19 (a `labels.tsv`: cluster, name); whether T1-T4 are T1FW, T8FW, T12FW and T12SW; the licence (CC-BY 4.0?) |
| 27 | sections-visiumhd-2025 | The fish (stage, size, rearing), what the sections are (planes, fish per section), a better id and title, licence, contact; the manual annotations as Loupe CSV exports (one per section: Loupe > the annotation category > Export) |

## Open: the portal's provisional choices (P2, 2026-11-17)
| # | Question | Now (provisional) | Options | Recommendation |
|---|---|---|---|---|
| 28 | How the explorer colours a label set with more than three labels | Every cell neutral, every label's name on the plot, up to three labels coloured on click (the dataviz rule: scatter plots carry at most three colours, so identity never rests on colour alone) | as now; the field's usual many-colour palette (20+ colours, hard to tell apart and not colour-blind safe); colour by lineage once the atlas has lineages (P4) | As now, and colour by atlas lineage (at most eight) when P4 adds lineages |
| 29 | Smallest pseudobulk group plotted | 10 cells (the same as the markers' minimum, #18) | 5; 10; 20 | 10 |
| 30 | Labels per dataset on a gene page's dot plot | the 24 with the most expression, in label-set order, with all in the table view | all; 24; only labels above an expression floor | 24 until the atlas groups labels into cell types (P4) |
| 31 | A gene set's score in the explorer | the mean of its genes' log-normalised values per cell | as now; Seurat's AddModuleScore (minus control genes of matched expression); AUCell | As now for the prototype; the control-gene score when gene sets become a feature people rely on |
