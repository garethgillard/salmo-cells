# salmo-cells: tracker

What's next, then what was built (ticked when built and tested). The specs are in [../PLAN.md](../PLAN.md); questions
only G can answer are in [DECISIONS.md](DECISIONS.md).

## Where things stand (2026-11-21)
- The repository is `garethgillard/salmo-cells` (public since 2026-11-30, G). `main` has P1 to P7 and the audit of 2026-11-21: SALMOCODE
  featured, the tissue-first explorer, dataset pages that fold away their detail, and the intake commands and guides.
- The local data root `data/published/` holds genes release `salmon-2026-11-17`, seven datasets (339,006 cells and
  nuclei), the SALMOCODE project and atlas release 0.3 (44 cell types, 107 mapped labels, 68 curated markers). The
  Visium HD sections are at version 2 (SALMOCODE's, 23 cell types) and the head kidney nuclei at version 2 (#48);
  their version 1 stays published beside them. The liver's release was corrected in place (its reference, in the
  manifest: the cells' data are unchanged, checked against the demo's copy).
- The NREC demo (https://158-39-75-9.sslip.io/cells/, beside salmo-snp) runs portal version 0.5.4 with this data
  root, deployed on 2026-11-21 at G's word after the audit and the design pass: ten dataset versions, about 4.3 GB of
  data (6 GB of the disk left), salmo-cells using about 100 MB of memory; salmo-snp unchanged.
- Next:
  - G and the SALMOCODE project confirm the sections' description (stage, licence, contact) and cell type names
    (DECISIONS #44), and export the manual annotations from Loupe (one CSV per section);
  - SALMOCODE's single-cell atlas of embryonic development, when it is released: `celldata init` on its object, with
    `project: salmocode` (the project's block then lists it, and `upcoming` in the project's yaml is emptied);
  - G reviews DECISIONS #40 to #48, then the atlas's mappings with the editor (`salmo-cells serve --edit`);
  - P8: count the liver's and the gill's reads again on Ssal_v3.1 (#47); the datasets left out (#42);
  - P5 (automatic annotation from the atlas).

## salmobase: the data and the image (2026-11-30; G: "Serve the datafiles on salmobase, but have a docker image as a github release, the same way as salmo-snp does it")
- [x] The portal's Docker image (`cellportal/deploy/Dockerfile`): gunicorn under `/cells/`, its own static files, the
  data root read only; the release workflow builds it for each vX.Y.Z tag and attaches it to the tag's Release, with
  `compose.salmobase.yml` and `salmobase.sh`
- [x] `compose.salmobase.yml`: the container on salmobase's network as `cells`, beside salmo-snp's `snp`
- [x] `salmobase.sh`: `image`, `publish` (the data root to salmobase's datafiles through Orion, catalog.json last; dry
  by default; tries again when Orion cuts it) and `check`
- [x] Beside salmobase's own site: a cookie name and path of our own, framed by the same site only, no content-type
  guessing
- [x] Tried on a stand-in of the server: salmobase's Apache file with the `/cells` block, the image from the compose
  file, the explorer drawing from `/datafiles/datasets/salmo-cells/data/` (docs/SALMOBASE.md "What was tried")
- [x] v0.6.3 tagged: its image is a GitHub Release (G, 2026-11-30)
- [x] The data root published in salmobase's datafiles: https://salmobase.org/datafiles/datasets/salmo-cells/data/
  (G, 2026-11-30; 4.3 GB: the genes, the atlas and ten dataset versions, each matching its SHA256SUMS on the server)
- [ ] The `/cells` block in salmobase's Apache file (a merge request G accepts; with salmo-snp's `/snp` block)
- [x] The repository public (G, 2026-11-30), so the server downloads the image from the Release itself
- [ ] Install on the test server, then the live one (docs/SALMOBASE.md "Install, once"); then a link from salmobase

## The audit (2026-11-21; G: a complete audit as research users, SALMOCODE the star, easy intake, deploy)
- [x] Walk-throughs as a gene-first biologist, a bioinformatician after the files, a spatial biologist from the
  project, a fish health scientist, a curator and a phone user. What they found:
  - the sections opened on four grey per-section UMAPs with 64 labels named `body1:1`, and on the tissue the uncoloured
    cells hid the H&E;
  - nothing said the sections were SALMOCODE's;
  - a dataset's page was one long scroll (a 64-row composition table, values "to confirm" on show);
  - a mistyped address gave Django's bare 404 page;
  - nothing told a data provider what to send, and `celldata` had no first step for a new dataset.
- [x] SALMOCODE as a project (`celldata/projects/salmocode.yaml`, published into the data root with its logo): a
  featured block on the home page with its own examples and the single-cell atlas announced as coming, a banner on
  its dataset's page, a project page.
- [x] The sections, version 2: clustered together (45 clusters) and named as 23 cell types from their markers and
  their place in the tissue (#44); the yolk syncytial layer is no longer called hepatocytes.
- [x] Explorer: the tissue first, with the H&E in view (#45); layouts as buttons, sections as pictures; three cell
  types picked out on opening; no names on the tissue; panels laid out to fit the view; the view saved as a PNG with
  its legend; the controls no longer stick over the plot on a phone.
- [x] Dataset page: banner, one sentence, a big Explore button, cell types as bars that open the explorer; markers,
  composition, samples, metadata and downloads fold away; what is still to confirm is not shown.
- [x] Intake: `celldata geo` (a GEO series into per-sample folders) and `celldata init` (a first draft of the yaml
  from an .h5ad, a Seurat object, 10x files or Space Ranger outputs); docs/ADDING-A-DATASET.md and
  docs/SHARING-YOUR-DATA.md; a "Share your data" page on the portal.
- [x] Biological checks: 60 lineage markers against every dataset's cell types (where each is most expressed). Two
  fixes: a cluster of clumps named chromaffin cells in the head kidney nuclei is now Doublets (#48); the liver was
  counted on Ensembl 104 (ICSASG_v2), not Ssal_v3.1, and 42% of its genes do not join the gene pages (#47).
- [x] The atlas pages show only certain mappings (#46). Atlas 0.3.
- [x] A 404 page with the navigation; a favicon; tests: 23 for celldata (5 new), 19 for the portal (2 new).
- [x] The design pass (G: minimal, the data first, sleek), checked at 1440, 1280, 768 and 375 px with the longest
  titles and the largest label sets:
  - one blue (buttons used Bootstrap's own), reserved for actions and data: the explorer's switches are ink;
  - a gene across the datasets is one small dot plot per dataset, side by side on one scale, instead of one long
    column; marker tables show the gene's known name, the two shares as bars, and p-values that read;
  - dataset thumbnails show what the explorer opens on (three cell types in colour);
  - the home page's four figure tiles became one line; chips, tables, cards and folds share one radius and hairline;
  - the explorer's plot fills the screen under a navigation bar that stays in reach; names on the plot stay readable
    over dense points; a split view names every cell type when it has two panels; the picked cell types head the
    legend in their colours (in a long list they were out of sight).

## P7: design (2026-11-18, overnight; G: fewer words, obvious buttons, icons, polished)
- [x] Persona walk-throughs (a newcomer from salmobase, a fish immunologist with a gene, a bioinformatician after the
  files, a student in the explorer, a curator): the home page was text without a picture or a first step; a gene page
  put datasets without the gene first; the explorer lost the clusters' names once a gene coloured it; the dataset
  page's marker menu listed label sets as raw dictionaries (a bug); the nav's search was cut off on a phone.
- [x] Icons (inline SVG) in the nav, buttons and headings; the nav marks the current page.
- [x] Home: one-line lead, a big search, "Try" examples that open the explorer on a result (interrenal cells, the ISA
  virus in endothelium, hepcidin in the challenged liver, gill ionocytes through smoltification, NK-like cells, a
  section on its tissue), figure tiles, dataset cards with a UMAP thumbnail and Explore / Details / paper buttons.
- [x] Markers page: every curated marker by cell type, its evidence as an icon, its reference.
- [x] Gene page: "where it is expressed most" first (six cell types, each opening the explorer with the gene and the
  cell type picked out); datasets ordered by expression; details folded away.
- [x] Explorer: the gene box first; names stay on the plot when a gene colours it; a picked cell type offers its best
  markers as buttons; less text (a "More options" fold, a short help line, a Copy link button).
- [x] Dataset page: a head with the thumbnail, chips and buttons (Explore, h5ad, Paper); cell types and cell type
  pages: shorter text, "See them" buttons, marker counts; the about and gene search pages trimmed.
- [x] Fixed: the marker menu; a gene restored from the URL by its feature ID when it has no key (the virus's genes).
- [x] Tests: 17 for the portal (4 new).

## P6: public datasets (2026-11-17/18, overnight)
- [x] GEO searched for salmonid single-cell series (12; RESEARCH 8 lists what each deposited). Five Atlantic salmon
  datasets built, named and published, all provisional:
  - `liver-aeromonas-taylor2022`: 53,263 nuclei, 12 cell types (hepatocytes, cholangiocytes, endothelial,
    mesenchymal, immune and blood cells);
  - `spleen-aeromonas-sun2024`: 52,975 nuclei, 18 labels (B cell states incl. IgT+ and plasma cells, T, NK-like,
    phagocytes, xcr1+ dendritic cells, granulocytes, endothelial, mesenchymal; doublet clusters marked);
  - `headkidney-cells-andresen2024` (HK5; HK3's GEO file is damaged): 6,398 cells, 14 labels;
  - `headkidney-nuclei-andresen2024`: 17,141 nuclei, 18 labels (interrenal, chromaffin, kidney epithelial cells);
  - `headkidney-isav-andresen2025`: 62,251 nuclei from 12 fish, ISAV vs control at 12 and 16 dpi, 19 labels; the
    virus's genes are features, and one endothelial cluster carries them (ISAV+ endothelium).
- [x] The builder: input format `10x_samples` (count matrices without the authors' clusters), clustered by
  `seurat_cluster.R` (Seurat 5, RPCA integration), with per-sample gene thresholds and a mitochondrial cap
  (DECISIONS #40, #41). Tests: the input's settings, and a real Seurat run where R has Seurat 5.
- [x] Cell types named by Claude from each paper's markers (their Ensembl IDs), with the evidence per cluster in the
  datasets' yamls; crosswalks to the atlas, all suggested.
- [x] Atlas 0.2: ten new terms (44), 155 mapped labels from 7 datasets, 68 curated markers: the papers' markers kept
  where the data agree (#43), each note giving the numbers, and three with experimental evidence.
- [ ] Left out, with reasons in DECISIONS #42: the fin skin (needs EmptyDrops), the flank skin (ICSASG_v2), the AGD
  Visium gill, the developing liver (Parse format). G to confirm #40 to #43, and the cell type names.

## P4: the atlas (2026-11-17)
- [x] G's answers: vocabulary from CL and ZFA drafted by Claude (#12), CAS rules for curated markers (#19), the gill
  clusters matched to the paper's names (#26a), suggested terms for the HD clusters (#35).
- [x] The gill's 20 clusters named from West et al. 2021 (Figure 1C: each name's marker and count), as the label set
  `cell_type` (dataset version 2). The evidence for each match is in the dataset's yaml; four rest on weaker evidence.
- [x] Vocabulary v0 (`celldata/atlas/celltypes.yaml`): 34 terms in 6 lineages (epithelial, endothelial, connective
  tissue, muscle, neural, hematopoietic), CL and ZFA IDs checked at EBI's OLS. Pavement, pillar and accessory cells,
  and the freshwater and seawater ionocytes, are salmonid or teleost terms without a CL match.
- [x] Crosswalks: the gill's 20 labels and the HD sections' 64 graph clusters mapped to terms, each with its markers
  in the data, a rationale and a match (exact, broader, narrower, uncertain); all suggested, none reviewed.
- [x] Curated markers: six, from the West et al. text (cd3e, flt3, csf1ra, slc12a2 twice, slc26a6l2), each with its
  DOI and evidence type.
- [x] `celldata atlas check | build | import-cas`; atlas release 0.1: terms, crosswalk, curated and computed markers,
  and each dataset's annotation as a CAS file (`cas/<dataset>.cas.json`); `catalog.json` lists atlas releases.
- [x] The portal:
  - "Cell types": the vocabulary as a tree;
  - a page per cell type: its definition, links, the labels mapped to it and below it (with their evidence and a
    link to them in the explorer), curated markers, computed markers with their Ss4R copies, and references;
  - the dataset page names each label's atlas cell type;
  - the explorer colours, names and splits violins by "atlas cell type" and "atlas lineage";
  - the nav stays in one row on a narrow screen.
- [x] Checked in the browser: haemoglobins and ferritin (fth1a) mark erythrocytes in both datasets, their Ss4R copies
  too; the head2 section coloured by atlas lineage shows the brain (neural), muscle and connective tissue.
- [x] Tests: 16 for celldata (4 for the atlas: release, checks, CAS round trip, import) and 12 for the portal.
- [x] The editor (#39): `salmo-cells serve --edit` (a local install). For one label at a time: its markers in the
  data, ticked to save as evidence; the cell types whose markers it shares; a form whose save rewrites the label's
  crosswalk row in place (CSRF-protected; off without --edit). Tried on a copy of the real atlas: for the gill's
  "Lymphatic cells" it ranks dendritic cell first (6 of its 25 markers shared), as the rationale suspected.
- [ ] AUROC for the computed markers (#36); validating the CAS files (#38); G's review.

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
