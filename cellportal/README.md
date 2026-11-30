# cellportal

The salmo-cells web portal (Django; the `salmo-cells` package). It reads a data root that `celldata publish` made
(celldata/README.md, "Release format") and has no database. The pages are:
- every page: the top bar (the brand, the links, the one gene search, whose results are the Genes page; the explorer
  leaves it out for its own gene box) and a footer with the releases; salmo-snp's look, with SALMOCODE's orange as the
  accent (static/cellportal/style.css; the colours are palette.py's);
- the home page: "Try" examples that open the explorer on a result (`views.EXAMPLES`; one whose dataset is not
  published is left out), the datasets by tissue as bars, a box for each featured project (its logo; one link to its
  page, beside its name; its tissue's first section beside its single cells, or a place for them while they are to
  come, with a button under each; its own examples), and the datasets in groups (`views._groups`: by tissue, a project's
  group first), a card each with a thumbnail of its UMAP as the explorer first shows it, its
  three largest cell types in colour (drawn by the server from `cells.zarr` with the standard library,
  `/datasets/<id>/<version>/thumb.svg`; a spatial dataset shows its first section's tissue);
- each dataset's page: its project's banner, one sentence, an Explore button and the cell types as bars (each opens
  the explorer with its cells picked out); markers, composition, samples and QC, the metadata and the downloads fold
  away, and a value written `to confirm` in the dataset's yaml is not shown;
- a project's page (`/projects/<id>/`): what it is, its datasets, and the ones to come;
- the explorer;
- Help (`/help/`, `/help/<page>/`; `/about/` leads there): getting started, the explorer, genes, cell types and markers,
  the data and citing, and "Share your data" (`/share/`: what a data provider sends, docs/SHARING-YOUR-DATA.md in short),
  each with a contents box at its left as salmo-snp's Help (`views.HELP`, `_help.html`);
- gene search and gene pages: the cell types that express the gene most first, each opening the explorer, then one
  small dot plot per dataset, side by side on one colour scale (the most expressing first), with each gene's Ss4R copy
  beside it;
- the cell types (the atlas: celldata/atlas): the vocabulary as a tree, and a page per cell type with the dataset
  labels mapped to it, their evidence, and its curated and computed markers. The dataset pages and the explorer name
  each label's atlas cell type (the explorer's "atlas cell type" and "atlas lineage" columns);
- the markers: every curated marker, by cell type, with its evidence and reference.

Icons are inline SVG (`{% icon "name" %}`, templatetags/cells.py), so the pages need no icon font or file.

## Run it
```bash
salmo-cells serve --data data/published          # http://127.0.0.1:8000/cells/ (this computer only)
```
In a clone, `--data` defaults to `data/published`. The portal serves the data root's files itself at `/cells/data/`,
which is where the explorer's browser code fetches cells.zarr from.

## The atlas editor (a local install)
```bash
salmo-cells serve --edit          # in a clone: writes celldata/atlas (or --atlas FOLDER); this computer only
```
The dataset pages then offer "Edit the atlas mappings", and the cell type pages an "edit" link per label. The editor
shows one label at a time:
- its markers in the data, with a tick for each gene to save as the evidence;
- the cell types whose markers it shares: each type's curated markers and its 25 best computed markers in the atlas
  release, with the share of the label's cells that express each one;
- a form for the cell type, the match, the status (a curator's save is "reviewed" unless changed), the rationale, the
  source and the curator.

Saving rewrites the label's row of `celldata/atlas/crosswalk/<dataset>.tsv` in place. Commit it and open a pull
request for G to review, then rebuild the atlas (`celldata atlas build`) to see it on the cell type pages. Without
`--edit` there is no editor, and forms are protected against other sites (CSRF) in any case.

## What runs where
- **The server** (Django) renders the pages and their SVG charts (`svg.py`) from the release tables. It reads them
  with DuckDB (`data.py`); every table is sorted by gene key, so a gene page reads a small part of each. It never
  loads a matrix.
- **The browser** runs the explorer (`static/cellportal/explorer.js`):
  - regl-scatterplot draws the cells on WebGL, in one view or two side by side (say the tissue and its UMAP),
    linked: a selection or a hovered cell in one shows in the other;
  - `zarr.js` reads the cell metadata, the embeddings and one gene's column (one 10-gene gzip chunk) straight from
    the release's `cells.zarr`;
  - on the tissue, a 2-D canvas under the WebGL one draws each section's H&E image, moved with the camera, every
    section at the same scale (micrometres) with a scale bar. Once a 10 µm cell is 7 pixels across, it draws the
    cells' outlines (`uns/outlines/<section>/`, loaded per section) in the cells' colours, instead of points;
  - the server answers only gene look-ups (`/cells/api/datasets/<id>/<version>/features/`) and a label's best
    markers (`.../markers/?labels=&label=`), which the explorer offers as buttons once a label is picked;
  - a gene colours the cells with the primary label set's names kept on the plot (on a UMAP: not on the tissue,
    where a cell type is spread out);
  - a spatial dataset opens on its tissue, where cells are drawn only if they are coloured (a picked cell type, or
    cells expressing the gene), so the H&E stays in view; the layouts are buttons above the plot (with "Side by side"
    for two, linked) and the sections are pictures to pick; several panels are laid out to fit the view's shape;
  - a dataset opens with its three largest cell types picked out (`hl=` in the URL, with nothing after it, opens it
    with none);
  - "Image" saves the view as a PNG: the tissue, the cells, the names and a line saying what the colours mean.

  The explorer's URL keeps its view: `emb` (layout), `beside` (the second view), `section`, `colour`, `split`,
  `gene`, `gene2`, `hl` (highlighted labels) and `img` (the image's opacity, in percent). In the browser's console,
  `window.explorer` has its state and views.
- **Colours** (`palette.py`) are the dataviz method's validated palette:
  - at most three categorical colours on a scatter, so a label set with more labels is drawn neutral, with names on
    the plot and up to three labels coloured on request;
  - one-hue blue for expression;
  - ordinal steps for ordered conditions (`ordinal: true` in the dataset's yaml).

  Every chart has a hover title and a table twin.

## Settings (environment variables)
| Variable | Default | What |
|---|---|---|
| `CELLPORTAL_DATA_ROOT` | `../data/published` | The data root the server reads |
| `CELLPORTAL_DATA_URL` | `/cells/data/` | Where the browser fetches the data root's files |
| `CELLPORTAL_SERVE_DATA` | `1` | Whether the portal serves the data root itself (set `0` when Apache does) |
| `CELLPORTAL_SERVE_STATIC` | `0` | Whether the portal serves its collected static files itself (the container: `1`) |
| `CELLPORTAL_DUCKDB_MEMORY`, `CELLPORTAL_DUCKDB_THREADS` | DuckDB's | Limits for each query, on a small shared server (the demo: `256MB`, `2`) |
| `DJANGO_DEBUG`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_STATIC_URL`, `DJANGO_STATIC_ROOT` | | As in salmo-snp |
| `GUNICORN_WORKERS` | `2` | The container's gunicorn workers, of four threads each |

## The NREC demo
The demo runs on salmo-snp's NREC VM, beside the SNP portal, on the same sites:
`https://158-39-75-9.sslip.io/cells/`. From a Mac with the data root built, and the VM as `nrec` in `~/.ssh/config`:
```bash
bash cellportal/deploy/nrec.sh nrec
```
It sends main's code (`git archive`, so the VM needs no key to the private repository) and `data/published` to
`/srv/salmo-cells`. It then runs the portal with gunicorn on 127.0.0.1:8091 (systemd unit `salmo-cells`) and adds the
`/cells/` routes to Caddy. The SNP portal keeps the VM's resources first (2 GB and one CPU): salmo-cells runs at a lower
CPU priority, is restarted by systemd above 600 MB, and gives DuckDB 256 MB and one thread:
- the routes are in `/etc/caddy/salmo-cells.caddy`, imported into each site that salmo-snp's `nrec.sh` wrote;
- the Caddyfile is checked before Caddy reloads, and the previous one is put back if the check fails;
- salmo-snp's `nrec.sh` rewrites the Caddyfile, so rerun this script after it.

The same command sends new code or a new data root. Settings for the demo, as for salmobase: `CELLPORTAL_SERVE_DATA=0`
(Caddy serves the data root), `CELLPORTAL_DUCKDB_MEMORY` and `CELLPORTAL_DUCKDB_THREADS`.

## On salmobase: a Docker image
The portal goes to salmobase as a Docker image, a GitHub Release as salmo-snp's, and its data to salmobase's datafiles
(G, 2026-11-30). [docs/SALMOBASE.md](../docs/SALMOBASE.md) says how:
- `deploy/Dockerfile`: gunicorn under `/cells/`, its static files too; the data root is mounted read only at `/data`;
- `deploy/compose.salmobase.yml`: the container beside salmobase's own, on its network as `cells`;
- `deploy/salmobase.sh`: `image` builds the image as one file (the release workflow does it for each vX.Y.Z tag and
  attaches it to the Release), `publish` sends the data root to salmobase's datafiles, and `check` looks at a running
  portal.

salmobase's Apache serves the data root to the browser as its other datafiles (byte ranges, no compression on the fly:
the chunks are gzip already), so the portal runs with `CELLPORTAL_SERVE_DATA=0` and
`CELLPORTAL_DATA_URL=/datafiles/datasets/salmo-cells/data/`. One block in salmobase's Apache file sends the rest of
`/cells/` to the container. The public pages set no cookie, and the editor's has a name of its own and the path
`/cells/`, so salmobase's `csrftoken` is never touched. The pages may be framed by the same site only.

The same image runs on any computer with Docker, the portal serving a data root itself (`deploy/Dockerfile` says how).

## The vendored JavaScript
`static/cellportal/vendor/` holds Bootstrap and htmx (the same files as salmo-snp) and one bundle,
regl-scatterplot-1.16.0, built by `js/`:
```bash
cd cellportal/js && npm ci && npm run build
```
`vendor/README.txt` lists versions, licences and checksums.

## Tests
`python -m pytest -q` here. The tests build a data root from celldata's synthetic test data. One test runs zarr.js in
Node against a celldata store and compares it with anndata (skipped without Node).
