# salmo-cells: tracker

What's next, then what was built (ticked when built and tested). The specs are in [../PLAN.md](../PLAN.md); questions
only G can answer are in [DECISIONS.md](DECISIONS.md).

## Where things stand (2026-11-17)
- Phase: P1 (the builder) is built on branch `p1-builder` of a new local repository at `~/git/salmo-cells`. Nothing is
  committed yet and there is no GitHub repository (#16: private until the prototype).
- The local data root `data/published/` holds genes release `salmon-2026-11-17` and both example datasets, version 1.
- Next: P2, the portal MVP (below), once G has looked at P1 and answered #26 and #27 where possible.

## P1: the builder (2026-11-17)
- [x] Repository skeleton as salmo-snp: LICENSE (PolyForm Noncommercial), CLA.md and its workflow, CONTRIBUTING,
  CODEOWNERS (the biology files), AGENTS.md, CI (`tests.yml`: no data files, pyflakes, tests), `environment.yml`
  (conda-forge, Python 3.13)
- [x] Genes release v0 (`celldata genes build`), from the NCBI RefSeq Ssal_v3.1 GFF (RS_2025_05), the Ensembl 116 GFF3
  and its EntrezGene xrefs, the AQUA-FAANG Ss4R table and the Ensembl 116 orthologues:
  - 91,538 keys: 65,341 NCBI genes and 26,197 Ensembl-only genes;
  - 43,192 Ensembl genes bridged to a GeneID: 32,945 by xref, 9,979 by overlap and 268 by name;
  - 180,757 Ss4R copy rows (27,287 genes with exactly one copy), and orthologues for 36,450 keys.
- [x] `celldata check`, `build`, `publish` and `catalog`; inputs h5ad, Seurat `.rds` (R export, cached),
  Cell Ranger h5, export folders, and Space Ranger 4 segmented outputs (one or more sections)
- [x] Release: the browser's AnnData-Zarr (dense by gene, gzip, Zarr v2), stats, pseudobulk and groups, markers,
  var, the h5ad download, spatial files, manifest, SHA256SUMS; `catalog.json`
- [x] `gill-smolt-west2021`, built in 20 s:
  - 18,844 nuclei, 8 samples, 4 timepoints, 20 author clusters;
  - 34,514 features, 93.7% of the expressed ones mapped;
  - the markers fit gill biology: ionocytes 3 and 18, keratinocytes 6, collagen and cartilage 9, 16 and 17, immune
    2, 12, 13 and 14, endothelium 19.
- [x] `sections-visiumhd-2025`, built in 45 s: 128,134 segmented cells in 4 sections, 64 Space Ranger graph clusters,
  centroids from the cell polygons, and Space Ranger's per-section UMAPs.
- [x] Tests: 12 on synthetic fixtures made at test time, including the Seurat round trip where R has SeuratObject
  (`bash tools/check.sh`, about 10 s)
- [ ] The GitHub repository (private) and CI's first run (the workflow has not run yet)
- [ ] NCBI gene_history: map old GeneIDs to their replacements (DECISIONS #25)
- [ ] West: cluster names, timepoint names, licence (#26). HD: the Loupe CSV exports and the fish's details (#27)
- [ ] Not yet tried on real files: the `h5ad` and `10x_h5` inputs (tested only on fixtures)

## Next: P2, the portal MVP (PLAN 3.1 to 3.5, 6.2, 6.4)
- [ ] `cellportal/` (Django 5.2, DuckDB, PyYAML), reading a data root (`catalog.json`), served under `/cells/`;
  `salmo-cells serve` for local use
- [ ] Catalogue and dataset pages: design, QC, composition, the marker table (labels shown with description and
  zebrafish/human orthologs, since many symbols are `LOC` IDs)
- [ ] Explorer: regl-scatterplot plus zarrita reading `cells.zarr` from the data root; colour by metadata or gene;
  split by condition; gene sets; two-gene blend. First check that zarrita reads the gzip Zarr v2 store, and whether
  it reads sharded v3
- [ ] Gene page: search by ID, symbol or ortholog; the atlas dot plot from `stats.parquet` across datasets; pseudobulk
  by sample and condition; the Ss4R pair panel (both copies side by side)
- [ ] The NREC demo at `test.salmobase.org/cells/` (a deploy workflow as salmo-snp's, when G asks)
- [ ] P3 then: the sections on tissue (centroids, the image and polygons in Vitessce)
