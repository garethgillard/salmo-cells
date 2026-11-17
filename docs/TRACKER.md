# salmo-cells: tracker

What's next, then what was built (ticked when built and tested). The specs are in [../PLAN.md](../PLAN.md); questions
only G can answer are in [DECISIONS.md](DECISIONS.md).

## Where things stand (2026-11-17)
- The repository is `garethgillard/salmo-cells` (private) and `main` has P1. P2, the portal, is on branch
  `p2-portal`: built, tested and run locally on the two example datasets. It is not merged and not deployed.
- The local data root `data/published/` holds genes release `salmon-2026-11-17` and both example datasets, version 1.
  The builder changes of P2 are in it (web_index, sorted tables, library sizes, QC, gzip everywhere, ordinal and
  per-section flags).
- Next:
  - G looks at the portal locally (`salmo-cells serve --data data/published`) and answers #26 to #31 where possible;
  - then the NREC demo (when G asks), the H&E image under the tissue view (P3), and the atlas (P4).

## P2: the portal (2026-11-17)
- [x] `cellportal/`: Django 5.2, DuckDB, PyYAML; no database; reads a data root and serves its files locally; `salmo-cells serve`
- [x] Catalogue (home) and dataset pages:
  - metadata and citation;
  - samples with conditions and QC percentiles;
  - composition (each sample's share per label, a heat table);
  - markers per label (htmx), with descriptions and zebrafish/human orthologs;
  - downloads with SHA256SUMS.
- [x] Explorer:
  - regl-scatterplot (WebGL), with a Zarr reader of our own (`zarr.js`, checked against anndata in Node);
  - layouts: UMAP, Space Ranger's per-section UMAPs as panels, and cells on the tissue (sections as panels);
  - colour by label set (names on the plot, up to three labels coloured), condition (ordinal ramp), sample, QC, gene,
    two genes (four classes) or gene set;
  - split into panels by any condition or sample;
  - lasso selection with its composition, hover details, violins per label, and the view kept in the URL.
- [x] Gene search:
  - by GeneID, LOC ID, Ensembl ID, symbol, synonym, a zebrafish or human ortholog's name, prefix or description;
  - `LOC` names are shown with their zebrafish ortholog, e.g. `LOC100136391 (atp1b1b)`.
- [x] Gene page:
  - IDs, orthologs and the Ss4R copy;
  - a dot plot of the gene and its copy across every dataset's cell types (24 rows per dataset, a table view with all);
  - copy-against-copy scatter per dataset;
  - per dataset: labels × condition levels for both copies, and pseudobulk log2(CPM+1) by sample with a table view.
- [x] Checked in the browser on the real data, for example:
  - the atp1b1b copies peak in the gill ionocyte clusters 3 and 18 at every timepoint;
  - myl1 marks the trunk muscle, a col1a1a copy the skin and connective tissue, and mbpa the brain and spinal cord.
- [x] Tests: 9 for the portal and 12 for celldata (`bash tools/check.sh`). CI now installs both packages and Node.
- [ ] The NREC demo at `test.salmobase.org/cells/` (deploy scripts as salmo-snp's; only when G asks)
- [ ] Not done in P2, for later:
  - cell-level "selection vs rest" markers;
  - precomputed DE for declared contrasts;
  - the API's documentation;
  - a favicon.

## Next
- P3: the H&E/CytAssist image under the sections (Vitessce or an image layer), the cell polygons, the manual Loupe
  annotations (#27), and the 8/16 µm bins.
- P4: the atlas. Cell type vocabulary v0, crosswalks of the two datasets' labels, cell type pages, curated and
  computed markers, CAS import and export, the local editor.
- Follow-ups:
  - NCBI gene_history for old GeneIDs (#25);
  - gene tables cached in memory if search gets slow (about 130 ms per search now);
  - the `h5ad` and `10x_h5` inputs tried on real files.

## P1: the builder (2026-11-17, on main)
- [x] Repository skeleton as salmo-snp: LICENSE (PolyForm Noncommercial), CLA.md and its workflow, CONTRIBUTING,
  CODEOWNERS (the biology files), AGENTS.md, CI (`tests.yml`), `environment.yml` (conda-forge, Python 3.13)
- [x] Genes release v0 (`celldata genes build`):
  - 91,538 keys: 65,341 NCBI genes and 26,197 Ensembl-only genes;
  - 43,192 Ensembl genes bridged to a GeneID: 32,945 by xref, 9,979 by overlap and 268 by name;
  - 180,757 Ss4R copy rows (27,287 genes with exactly one copy) and orthologues for 36,450 keys.
- [x] `celldata check`, `build`, `publish` and `catalog`; inputs h5ad, Seurat `.rds` (R export), Cell Ranger h5,
  export folders, and Space Ranger 4 segmented outputs
- [x] `gill-smolt-west2021`: 18,844 nuclei, 8 samples, 4 timepoints, 20 author clusters
- [x] `sections-visiumhd-2025`: 128,134 segmented cells, 4 sections, 64 Space Ranger clusters
- [ ] West: cluster names, timepoint names, licence (#26). HD: the Loupe CSV exports and the fish's details (#27)
