# salmo-cells: tracker

What's next, then what was built (ticked when built and tested). The specs are in [../PLAN.md](../PLAN.md); questions
only G can answer are in [DECISIONS.md](DECISIONS.md).

## Where things stand (2026-11-17)
- The repository is `garethgillard/salmo-cells` (private). `main` has P1, P2 (PR #1), P3, the tissue view (PR #2), and
  the demo's deploy script (PRs #3 and #5).
- The prototype runs at https://158-39-75-9.sslip.io/cells/ (deployed 2026-11-17 from main at c68aec4). It sits
  beside salmo-snp's demo on its NREC VM. salmo-snp kept its routes and service and answered as fast as before the
  deploy (health in about 40 ms). salmo-cells yields to it: Nice=10, at most 600 MB (about 115 MB in use), and
  DuckDB at 256 MB and one thread. Redeploy from G's Mac with `bash cellportal/deploy/nrec.sh nrec`, and again after
  salmo-snp's own nrec.sh, which rewrites the Caddyfile.
- salmo-snp's portal process had used about two-thirds of the VM's single CPU over the 32 hours to 2026-11-17
  (21 h of CPU), with no jobs queued: worth a look in salmo-snp.
- The local data root `data/published/` holds genes release `salmon-2026-11-17` and both example datasets, version 1.
  The sections were rebuilt for P3 (outlines in `cells.zarr`, both tissue images).
- Next:
  - G and colleagues try the demo; G answers #26 to #34 where possible, and finds the Loupe file with the manual HD
    annotations (#27);
  - then the atlas (P4).

## P3: the tissue view (2026-11-17)
- [x] The H&E under each section's cells: Space Ranger's lowres image first, then the hires one (2.5 µm per pixel),
  every section at the same scale (micrometres) with a scale bar, and a slider for the image's opacity.
- [x] The cells' outlines once a 10 µm cell is 7 pixels across, filled with the cell's colour (gene, pair, gene set,
  label), instead of points. `celldata` keeps the outlines from `cell_segmentations.geojson` in
  `cells.zarr/uns/outlines/<section>/` (1.1 to 1.7 MB per section).
- [x] Two views side by side, linked: the tissue and its UMAP (or any two layouts). A selection or a hovered cell in
  one shows in the other.
- [x] One section at a time ("Sections"), as large as the view allows; section thumbnails on the dataset page open it;
  "On the tissue" on gene pages.
- [x] The Loupe annotations: `labels: [{name, csv: {section: file}}]` joins Loupe's category exports by barcode.
  Tested on synthetic exports: the eight `.cloupe` files here hold only Space Ranger's clusterings (#27).
- [x] Checked in the browser on the real sections: rho marks the retina's photoreceptor layer in head1, and the UMAP
  cluster selected beside it outlines those same cells on the tissue.
- [x] Tests: 12 for celldata and 10 for the portal (one more zarr.js check: the outlines and cells without a label).
- [ ] JPEG instead of the 10 MB PNGs (needs Pillow, #33); full-resolution images as a pyramid (#32).
- [ ] The 8 and 16 µm bins (PLAN 3.6, v1): the example data has only `segmented_outputs/`.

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
- [x] The NREC demo at https://158-39-75-9.sslip.io/cells/ (2026-11-17, with P3; `cellportal/deploy/nrec.sh`, beside
  salmo-snp's demo)
- [ ] Not done in P2, for later:
  - cell-level "selection vs rest" markers;
  - precomputed DE for declared contrasts;
  - the API's documentation;
  - a favicon.

## Next
- P4: the atlas. Cell type vocabulary v0, crosswalks of the two datasets' labels, cell type pages, curated and
  computed markers, CAS import and export, the local editor.
- Follow-ups:
  - salmo-snp's nrec.sh could keep the `import /etc/caddy/salmo-cells.caddy` line when it rewrites the Caddyfile, so a
    salmo-snp release no longer takes the demo's routes away until this repository's nrec.sh is rerun;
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
