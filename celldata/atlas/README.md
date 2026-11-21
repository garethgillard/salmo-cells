# The atlas sources

The cell atlas is curated here, as files, and changed by pull request; G reviews them (CODEOWNERS). `celldata atlas
build` turns them into an atlas release that the portal shows (cell type pages, the datasets' labels named by atlas
term). The plan is PLAN.md 3.8 and 3.9; the decisions behind it are DECISIONS #12, #19, #26a, #35 and #36 to #39.

| File | What it holds |
|---|---|
| `celltypes.yaml` | The vocabulary: each term's id (a stable slug), name, parent (lineage → type → subtype), CL and ZFA links where they are the same cell type, a short definition, synonyms and status |
| `crosswalk/<dataset>.tsv` | Each dataset's labels mapped to terms: one row per label, with the match, the status, the markers found in the data, the rationale, the source, the curator and the date |
| `markers.tsv` | Curated (canonical) markers: gene key, direction, evidence type and DOI, per term |

**The crosswalk's columns.**
- `match`: how the term stands to the label:
  - `exact`: the term is what the label means;
  - `broader`: the label is a kind of the term (the authors' "Epithelial cells (1)" → epithelial cell);
  - `narrower`: the term is a kind of the label ("Vascular cells (4)" → endothelial cell);
  - `uncertain`: the evidence is weak or the label is unresolved. These labels don't count towards the term's computed markers.
- `status`: `suggested` (by Claude or a tool, not yet reviewed) or `reviewed` (G).
- `markers`: gene keys (NCBI GeneID, or the Ensembl ID for an Ensembl-only gene), comma-separated. They must be in the dataset; `check` says when one isn't. They are CAS's `marker_gene_evidence`.

**Curated markers.** They follow CAS's rules (DECISIONS #19): each needs a DOI and one of these evidence types:
- `salmonid_in_situ`;
- `salmonid_ihc`;
- `teleost_literature`;
- `zebrafish_homology`;
- `mammal_homology`.

**Version 0** (2026-11-17) was drafted by Claude:
- **Vocabulary:** 34 terms in 6 lineages, from CL and ZFA.
- **Gill:** the West et al. gill clusters named from the paper.
- **HD:** the Visium HD graph clusters given suggested terms from their markers.
- **Curated markers:** six, from the West et al. text.
- **Status:** every term is provisional and every mapping is suggested until G reviews them.

**Version 0, extended** (2026-11-18, with the five public datasets of P6):
- **Vocabulary:** ten more terms for the liver, spleen and head kidney (44 in all).
- **Crosswalks:** the liver, spleen and three head kidney datasets, whose clusters Claude named from each paper's
  markers (DECISIONS #40).
- **Curated markers:** 62 more (68 in all): the markers the head kidney and spleen papers name with their Ensembl IDs,
  kept where the public datasets agree (#43), and three with experimental evidence.

**Version 0.3** (2026-11-21, the audit):
- **The Visium HD sections:** version 2's 23 cell types replace the per-section clusters; 17 are mapped, and five
  without a fitting term stay unmapped (pigment cells, meningeal cells, the yolk syncytial layer, the muscle-tendon
  junction, elastin-rich connective tissue). The clusters once mapped to hepatocyte are the yolk syncytial layer.
- **Head kidney nuclei:** the cluster named chromaffin cells was clumps (DECISIONS #48); its row is gone.
- **What the portal shows:** only certain mappings; `uncertain` rows stay here for the curators (DECISIONS #46).

## Editing
The crosswalks can be edited by hand, or label by label with the portal's editor:
```bash
salmo-cells serve --edit
```
For each label it shows the label's markers and the cell types whose markers it shares, and it writes the label's row
(cellportal/README.md "The atlas editor"). The vocabulary and the curated markers are edited by hand. Every change goes
through a pull request that G reviews.

## Commands
```bash
celldata atlas check                                   # the sources against the published datasets (data/published)
celldata atlas build --version 0.2                     # an atlas release in data/build/atlas/0.2
celldata publish data/build/atlas/0.2                  # into the data root; catalog.json lists it
celldata atlas import-cas annotations.cas.json --dataset <id>   # a CAS file (from CAP, say) into crosswalk/<id>.tsv
```
A release holds terms, crosswalk, curated and computed markers (Parquet), and `cas/<dataset>.cas.json`, each
dataset's annotation in the Cell Annotation Schema (CAS 1.1). Terms without a CL link carry their nearest ancestor's
CL term there, and their own id in `author_annotation_fields`.
