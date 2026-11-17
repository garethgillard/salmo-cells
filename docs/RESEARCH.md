# Research: how the field shares, annotates and compares single-cell and spatial data (2026-11-17)

This is the evidence behind ../PLAN.md. It updates the viewer survey of 2026-10-01
(`~/Desktop/salmobase/salmonbase_cell_viewer_plan.md`, whose tool table still holds) and adds what that survey did
not cover: cell atlases and marker records, automatic annotation, pseudobulk practice, ohnologs, and the salmon data
published so far. Versions were checked on PyPI and npm on 2026-11-17. A few points rest on general knowledge rather
than a source read on the day, and these are marked "(not re-checked)".

## 1. Viewers: what to reuse
- **Static files with client-side rendering is the scalable pattern.** Vitessce, UCSC Cell Browser and WebAtlas
  (Haniffa lab, Nature Methods 2025) all serve prebuilt files and draw in the browser, so the server does no work per
  user. CELLxGENE Annotate runs one server per dataset, its docs say web deployment is not officially supported, and
  the Explorer behind CELLxGENE Discover (`chanzuckerberg/single-cell-explorer`) has no supported self-hosting path.
  So none of them is a good public backbone. [1][2][3]
- **Vitessce** (JS 4.1.3, 2026-11-02; vitessce-python 3.9.8) reads AnnData-Zarr, SpatialData and OME-Zarr, and its
  Visium HD path is the most complete (rasterised bins, segmentation polygons, image pyramids). That is the role it
  has in the plan. [4]
- **UCSC Cell Browser** (1.2.22, 2026-10-31) is still the quickest route from a Seurat object to a static browser,
  and the West data already has an export. But that export holds only the integrated assay's 2,000 genes, as scaled
  values with negatives, so it can't serve gene search across the transcriptome.
- **Rendering libraries** for our own explorer: regl-scatterplot 1.16.0 (WebGL, lasso, built for millions of
  points), zarrita 0.7.6 (reads Zarr in the browser; Vitessce's own reader), deck.gl 9.4.1.
- **Formats**: anndata 0.13 made Zarr v3 the default, with automatic sharding, and dropped zarr-python 2; it can
  still write v2 on request. Whether the pinned Vitessce and zarrita read sharded v3 is checked in P1. [5]

## 2. Model-organism atlases: what researchers get from them
- **Daniocell** (NICHD; Sur et al., Dev Cell 2023; 489,686 cells over 62 stages of zebrafish development) is built
  around a gene or a cluster, and offers the Seurat object for download. [6]
- **Zebrahub** (CZ Biohub) is per-stage and per-embryo, with explore links that open in a cellxgene viewer, plus
  interactive figures for a gene or stage, and downloads. [7]
- **CELLxGENE Discover and CellGuide** give each cell type a page: an ontology-based definition, canonical markers
  (curated from the literature) and computational markers (computed across the corpus), and the datasets it occurs
  in. That is the model for our cell type pages. Discover's schema requires non-human, non-mouse genes to be mapped to
  human and mouse orthologs, which would merge salmon's Ss4R copies. So salmon data belongs at home, with a Discover
  copy at most. [8][9]
- **Allen Brain Cell Atlas and MapMyCells**: a hierarchical taxonomy, and a web tool that maps an uploaded `.h5ad`
  (500 MB at most; deleted after a week; not to be used for sensitive data) to it. `cell_type_mapper`, the open code
  behind it, takes any taxonomy. [10][11]
- **The common pattern**: a gene page and a cell type page as the front doors, a generic viewer behind them, and a
  download of the processed object.

## 3. Recording annotations and markers
- **The Cell Annotation Schema (CAS)** (PyPI `cell-annotation-schema` 1.1.0, 2025-03-26) is the open JSON standard
  for annotation sets. Per label it holds the label, a CL term, `marker_gene_evidence`, `canonical_marker_genes`,
  rationale, `rationale_dois`, author and annotation hierarchy, plus extensions for BICAN and CAP. [12]
- **HCA's Cell Annotation Platform (CAP)**, at celltype.info, stores CAS annotation sets. Marker evidence must be
  genes present in the dataset, kept apart from canonical markers, at most 20 per label. Many published labels leave
  the evidence fields empty, so the editor in the plan prompts for evidence. [13]
- **Ontologies**: the Cell Ontology (CL) is the shared vocabulary. The zebrafish anatomy ontology ZFA (2025-01-28,
  about 3,285 classes) imports CL's leaf cell terms and cross-references CL. No salmonid anatomy or cell ontology was
  found, so the plan maps a salmon vocabulary to CL and ZFA where defensible. UBERON covers tissues. [14]
- **Marker databases** (CellMarker 2.0, PanglaoDB) are mammal-centred (not re-checked). Their value for salmon comes
  through orthologs, with the Ss4R caveat.

## 4. Automatic annotation
- **Reference-based classifiers**: CellTypist (1.7.1, 2025-06-25; logistic regression, majority voting over
  over-clustering, custom models, a model conversion between species that keeps only strict 1:1 orthologs) [15]. Also
  SingleR, Seurat label transfer and Azimuth, and scANVI/scArches query mapping (scvi-tools 1.5.2) (not re-checked).
- **Correlation mapping**: MapMyCells' hierarchical correlation compares each cell with class, then subclass, then
  cluster means on marker genes. The Allen Institute prefers it when the query comes from a different platform than
  the reference. That fits salmon, where data are a mix of sc and sn, 10x and Visium. [10]
- **Cross-species**: a 2025 NAR benchmark of nine methods over 36 tasks found SAMap best for distant species and
  atlas-level integration, scGen best within a class, and methods that use gene sequence best at keeping biology.
  SATURN (Nature Methods 2024) uses protein language model embeddings, so it needs no 1:1 ortholog table, and it
  transferred labels from frog to zebrafish. These are the routes to zebrafish references for tissues the salmon atlas
  lacks. [16][17]
- **LLMs on marker lists**: GPTCelltype (Nature Methods 2024) agreed well with manual labels when given literature
  markers, and less well with DE markers. CASSIA (Nature Communications 2025) adds multiple agents, quality scores and
  reports. A 2025 Briefings in Bioinformatics benchmark (7 LLMs and 3 classic tools, 34 datasets) found that
  significant markers ranked by log fold change work best. None was benchmarked on fish, so the plan uses an LLM only
  to summarise evidence, as an option, never as the label. [18][19][20]
- **Foundation models** that cover zebrafish (UCE; CZI's TranscriptFormer) are worth watching for cross-species
  mapping, but not for v1 (not re-checked).

## 5. Pseudobulk, composition and DE
- Cell-level tests treat cells as replicates and inflate false discoveries. Pseudobulk per sample × cell type with
  edgeR, DESeq2 or limma is the accepted practice (Squair et al., Nature Communications 2021) (not re-checked).
  decoupler 2.3.1 builds pseudobulk matrices in Python. So the plan requires a biological sample per cell.
- Changes in composition (such as West's loss of immune cell types at smoltification) need replicate-aware tests
  (propeller, scCODA), not a chi-square over cells (not re-checked).

## 6. Spatial
- Space Ranger 4 (June 2025) segments nuclei and cells for Visium HD when given H&E, and writes `segmented_outputs/`
  beside `binned_outputs/`. spatialdata-io (0.7.2, 2026-11-13) and Seurat 5.4 read both. The local example data has
  `segmented_outputs/` only, with GeoJSON cell and nucleus polygons and Loupe files carrying manual annotations. [21]
- SpatialData 0.9.0 (2026-11-13) is the scverse container. Its rasterize-bins functions are Vitessce's documented
  route for HD bins. [4]
- For spot technologies (Visium v1/v2, as in the salmon skin and muscle papers), cell types come from deconvolution
  (cell2location, RCTD, Tangram) against a single-cell reference. The plan shows precomputed shares (not re-checked).

## 7. Ss4R ohnologs at cell-type resolution
- Taylor, Ruiz Daniels and Macqueen (GBE 2025) tested thousands of ohnolog pairs in salmon liver snRNA-seq. They
  found hundreds of differentially expressed pairs per major cell type (most in hepatocytes, fewest in immune cells),
  more when cell types were split further, and responses to infection conserved to different degrees by cell type.
  Divergence between copies depends on cell type, so a gene × cell type view of both copies is the natural display.
  The paper defines no reusable divergence classes, so ours are provisional and G's. [22]
- A goldfish retina study (Communications Biology 2022) also found ohnolog pairs diverging across retinal cell types.
  Bulk regulome work (Gillard et al., Genome Biology 2021) is the tissue-level background. [23][24]
- Mappability: 10x pipelines discard reads that map to more than one gene, so nearly identical copies lose counts.
  This is why the plan flags them (not re-checked for salmon specifically).

## 8. Salmon single-cell and spatial data published so far (candidates for the atlas)
From PubMed, searched 2026-11-17 for single-cell, single-nucleus or spatial transcriptomics in *Salmo salar*.
| Tissue | Assay | Paper | DOI |
|---|---|---|---|
| Gill, smoltification and SW transfer | snRNA-seq | West et al., Front Immunol 2021 (the local example) | 10.3389/fimmu.2021.669889 |
| Liver, *A. salmonicida* challenge | snRNA-seq | Taylor et al., Front Immunol 2022 | 10.3389/fimmu.2022.984799 |
| Liver ohnologs (same data) | snRNA-seq | Taylor et al., GBE 2025 | 10.1093/gbe/evaf076 |
| Head kidney (14,149 cells; 18,067 nuclei) | sc + snRNA-seq | Andresen et al., Fish Shellfish Immunol 2024 | 10.1016/j.fsi.2024.109357 |
| Spleen (51,119 nuclei), *A. salmonicida* | snRNA-seq | Sun et al., Fish Shellfish Immunol 2024 | 10.1016/j.fsi.2024.109358 |
| Skin, four body sites | Visium | Sveen et al., G3 2023 | 10.1093/g3journal/jkad215 |
| Skin, wound healing, stromal cells | sn + spatial | Ruiz Daniels et al., BMC Biol 2025 | 10.1186/s12915-025-02196-w |
| Skin wound atlas (29,706 nuclei, 3 timepoints, 44 clusters) | sn + spatial | Shih et al., GigaScience 2026 | 10.1093/gigascience/giag103 |
| ISA virus, endothelium | virus-inclusive snRNA-seq | Andresen et al., Fish Shellfish Immunol 2025 | 10.1016/j.fsi.2025.110914 |
| Muscle, red and melanised focal changes | Visium | Bjørgen et al., Cell Tissue Res 2023 | 10.1007/s00441-023-03850-x |
| Nuclei extraction across tissues (method) | snRNA-seq | Ruiz Daniels et al., PLoS One 2023 | 10.1371/journal.pone.0285020 |
| ASK cell line, ISAV | scRNA-seq | Gervais et al., BMC Genomics 2023 | 10.1186/s12864-023-09254-z |
Related salmonids: rainbow trout blood leukocytes (Front Immunol 2024, 10.3389/fimmu.2024.1404209), coho salmon skin
at louse attachment (Cell Tissue Res 2025), and a brown trout immune atlas (bioRxiv 2025). No salmonid single-cell
web portal was found.

**What is deposited (GEO, checked 2026-11-17 for P6).** Twelve salmonid single-cell series on GEO; for Atlantic salmon:

| GEO | Paper | What GEO has | In salmo-cells |
|---|---|---|---|
| GSE166686 | West 2021, gill | the authors' Seurat object (counts, clusters, UMAP) | `gill-smolt-west2021` |
| GSE207655 | Taylor 2022, liver | per-sample 10x matrices (Ensembl Ssal_v3.1), no clusters | `liver-aeromonas-taylor2022`: 53,263 nuclei, 12 cell types |
| GSE252828 | Sun 2024, spleen | per-sample STARsolo filtered matrices, no clusters | `spleen-aeromonas-sun2024`: 52,975 nuclei, 18 cell types |
| GSE253087 | Andresen 2024, head kidney | STARsolo raw matrices (every droplet), no clusters; HK3's matrix is damaged | `headkidney-cells-andresen2024` (HK5) and `headkidney-nuclei-andresen2024` |
| GSE292835 | Andresen 2025, head kidney, ISAV | per-fish CellBender matrices with the virus's genes | `headkidney-isav-andresen2025` |
| GSE287051 | Ruiz Daniels 2025, fin skin | raw matrices; no cell calls | not yet (DECISIONS #42) |
| GSE231945 | Ruiz Daniels 2023, nuclei protocol | matrices on ICSASG_v2 and NCBI IDs | not yet (#42) |
| GSE351857 | (2026), gill Visium, amoebic gill disease | a merged Seurat object (Harmony, SCT) and Space Ranger outputs | not yet: spots (#42) |
| GSE301701 | (2025), developing liver, embryonic temperature | Parse Biosciences matrices | not yet (#42) |

The Visium skin and muscle studies deposited reads only (SRA). The cell types of the GEO-only datasets are Claude's,
from each paper's markers (#40); the head kidney and spleen papers give an Ensembl ID for every marker they name,
which makes them exact to check.

## 9. The local example data (inspected 2026-11-17)
- `~/Desktop/salmobase/West_scRNA`: `West_et_al_snRNAseq.rds` (436 MB, Seurat), plus a Cell Browser export with
  18,844 nuclei, `orig.ident` T1, T8, T12FW and T12SW, and clusters 0 to 19 without names. The sample is in the
  barcode prefix (`T1_AW1_…`). Only 2,000 genes are in the export (integrated, scaled), named by ICSASG_v2 NCBI
  symbols or `LOC` IDs.
- `~/Desktop/spatial`: four Visium HD sections (head1, head2, body1, body2), Space Ranger 4 `segmented_outputs/`
  (about 26,000 to 27,000 cells each), each run twice:
  - Ensembl Ssal_v3.1: 69,389 gene features;
  - NCBI fSalSal1: a custom `new.gtf` of 1.2 GB, 129,239 transcript-level features named after salmon or zebrafish
    symbols, with GeneIDs in `db_xref`.

  Also: CytAssist and hires images, GeoJSON cell and nucleus polygons with graph-cluster labels, Loupe files with
  manual annotations, and four whole-section `.cloupe` files (eye, mouth, muscle and swim bladder).
- GeneID bridge: 1,521 of the 1,683 `LOC` IDs in the West export are GeneIDs in the fSalSal1 GTF (90%). Only 154 of
  the 317 named symbols match fSalSal1 symbols, so symbols must not be the join.

## Sources
1. [Self Host cellxgene (CZI docs)](https://cellxgene.cziscience.com/docs/05__Annotate%20and%20Analyze%20Your%20Data/5_2__Self%20Host%20cellxgene)
2. [chanzuckerberg/single-cell-explorer](https://github.com/chanzuckerberg/single-cell-explorer) and [cellxgene issue #2630](https://github.djj45.workers.dev/chanzuckerberg/cellxgene/issues/2630)
3. [WebAtlas pipeline, Nature Methods 2025](https://www.nature.com/articles/s41592-024-02371-x)
4. [Vitessce (Nature Methods 2024)](https://www.nature.com/articles/s41592-024-02436-x); [Vitessce and SpatialData on LaminDB](https://docs.lamin.ai/vitessce2)
5. [anndata 0.13 release post](https://scverse.org/blog/2026-anndata-013/); [anndata zarr-v3 guide](https://anndata.scverse.org/en/stable/tutorials/zarr-v3.html)
6. [Daniocell paper (PubMed 37995681)](https://pubmed.ncbi.nlm.nih.gov/37995681/); [NICHD release](https://www.nichd.nih.gov/newsroom/news/121823-atlas-zebrafish-development)
7. [Zebrahub transcriptomics](https://zebrahub.sf.czbiohub.org/transcriptomics)
8. [CELLxGENE schema 4.0.0](https://github.com/chanzuckerberg/single-cell-curation/blob/main/schema/4.0.0/schema.md)
9. [CellGuide user discussion (marker types)](https://reddit.rtrace.io/r/genetics/comments/15gebz7/cellguide_a_comprehensive_resource_for_knowledge)
10. [MapMyCells algorithms](https://brain-map.org/bkp/analyze/mapmycells/algorithms); [MapMyCells](https://brain-map.org/bkp/analyze/mapmycells)
11. [MapMyCells at the BRAIN Initiative toolmakers](https://braininitiative.org/toolmakers/resources/mapmycells); [upload requirements](https://braininitiative.org/?p=34199)
12. [cell-annotation-schema on PyPI](https://pypi.org/project/cell-annotation-schema)
13. [CAP cell annotation metadata terms](https://celltype.info/docs/cell-annotation-metadata-terms); [CAP glossary](https://celltype.info/docs/glossary)
14. [ZFA and ZFS ontologies (PMC3944782)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3944782/); [ZFA at OBO Foundry](https://obofoundry.org/ontology/zfa); [ZFA at Ontobee](https://ontobee.org/ontology/ZFA)
15. [CellTypist documentation](https://celltypist.readthedocs.io/)
16. [Cross-species integration benchmark, NAR 2025](https://academic.oup.com/nar/article/53/1/gkae1316/7945393)
17. [SATURN (PMC11310084)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11310084)
18. [GPT-4 for cell type annotation (PMC11310073)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11310073/)
19. [CASSIA on PyPI](https://pypi.org/project/cassia/); [CASSIA summary](https://www.rna-seqblog.com/cassia-a-multi-agent-large-language-model-for-automated-and-interpretable-cell-annotation/)
20. [LLM annotation benchmark, Briefings in Bioinformatics 2025](https://academic.oup.com/bib/article/26/6/bbaf677/8380197)
21. [Seurat: Visium HD with cell segmentations](https://satijalab.org/seurat/articles/visiumhd_analysis_cell_segmentations); [spatialdata-io v0.5.0](https://zenodo.org/records/17555569)
22. [Taylor et al. GBE 2025 (PMC12082034)](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12082034/)
23. [Goldfish retina ohnologs, Communications Biology 2022](https://www.nature.com/articles/s42003-022-04351-3)
24. [Gillard et al., Genome Biology 2021](https://www.doi.org/10.1186/S13059-021-02323-0)
25. PubMed (NCBI), searched 2026-11-17: the DOIs in section 8.
