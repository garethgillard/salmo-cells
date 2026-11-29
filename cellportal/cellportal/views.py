"""The portal's pages. Everything is read from the data root (data.py); the explorer's per-cell values are fetched by
the browser from the datasets' cells.zarr (static/cellportal/zarr.js)."""
import datetime
import mimetypes
import re
from urllib.parse import urlencode

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe

from . import __version__, atlas_edit, data, palette, svg
from .templatetags import cells as cells_tags


def _ds(id, version=None):
    ds = data.dataset(id, version)
    if ds is None:
        raise Http404("no such dataset")
    return ds


def _label_name(name):
    return {"spaceranger_graphclust": "Space Ranger graph clusters", "author_clusters": "authors' clusters",
            "cell_type": "cell types"}.get(name, name.replace("_", " "))


UNNAMED = re.compile(r"unassigned|doublet|unknown|low quality|not annotated", re.I)  # labels that are not a cell type

NAV = [("help", "/help/"), ("help", "/share/"),  # first: Help's pages hold the others' words (/help/explore/, /help/genes/)
       ("datasets", "/datasets/"), ("datasets", "/explore/"), ("datasets", "/projects/"), ("celltypes", "/celltypes/"),
       ("markers", "/markers/"), ("genes", "/genes/")]


def _common(request):
    path = request.path if request else ""
    nav = next((name for name, part in NAV if part in path), "")
    cat = data.catalog()
    release = {k: ((cat.get(k) or [{}])[-1]).get("version") for k in ("genes", "atlas")}  # the footer's line
    return {"portal_version": __version__, "editing": atlas_edit.folder() is not None, "nav": nav, "release": release}


# The home page's examples: a gene in a dataset that shows a result at once (G, 2026-11-18: show off the explorer).
# Each is (title, what it shows, dataset, explorer query), or (title, what it shows, None, gene key) for a gene's page
# across the datasets; a dataset that is not published drops its example. A featured project's examples go in its
# block.
HD = "sections-visiumhd-2025"
EXAMPLES = [
    ("T cells in five tissues", "cd3e, the T cell receptor's signalling chain, across the datasets", None, "100136516"),
    ("Interrenal cells", "cyp11c1, the cortisol enzyme, marks them in the head kidney", "headkidney-nuclei-andresen2024",
     {"gene": "100136945"}),
    ("ISA virus", "the virus's HE gene: which head kidney cells carry it", "headkidney-isav-andresen2025",
     {"gene": "seg6", "split": "infection"}),
    ("Liver infection", "hepcidin (hamp) rises in hepatocytes after an Aeromonas challenge", "liver-aeromonas-taylor2022",
     {"gene": "100195820", "split": "treatment"}),
    ("Gill ionocytes", "NKCC1 (slc12a2) through smoltification", "gill-smolt-west2021", {"gene": "100136908", "split": "timepoint"}),
    ("NK-like cells", "perforin (prf1.3) in the spleen", "spleen-aeromonas-sun2024", {"gene": "106600810"}),
    ("The brain's cells", "neurons, radial glia and myelinating glia in a head section", HD,
     {"section": "head2", "hl": ["Neurons", "Radial glia", "Myelinating glia"]}),
    ("The heart", "cmlc1, a cardiac myosin light chain, where the heart is", HD, {"gene": "100196435"}),
    ("Cartilage", "collagen II (col2a1) in the skull's cartilages and the notochord's sheath", HD, {"gene": "100286410"}),
    ("Pigment", "pmel in the skin and around the eye", HD, {"gene": "106583277", "section": "head1"}),
    ("Around the yolk", "apolipoprotein A-I in the yolk syncytial layer", HD, {"gene": "100196111"}),
]


def _project(p, datasets):
    """A project with its published datasets."""
    return {**p, "datasets": [d for d in datasets if d.meta.get("project") == p["id"]]} if p else None


def _sections(ds):
    """A spatial dataset's sections: each one's name, cells, tissue image and the explorer opened on it."""
    explore = reverse("cellportal:explorer", args=[ds.id, ds.version])
    return [{"name": s, "cells": v["cells"], "explore": f"{explore}?section={s}",
             "thumb": ds.url + (v["image"].get("small") or v["image"]["file"]) if v.get("image") else None}
            for s, v in ((ds.manifest.get("spatial") or {}).get("sections") or {}).items()]


def _summary(ds):
    """A dataset in a sentence: its yaml's `summary`, else its description's first sentence."""
    text = ds.meta.get("summary") or (ds.meta.get("description") or "")
    return text if ds.meta.get("summary") else re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]


def project_page(request, id):
    p = _project(data.project(id), data.datasets())
    if not p:
        raise Http404("no such project")
    return render(request, "cellportal/project.html", {**_common(request), "p": p})


def home(request):
    ds = data.datasets()
    have = {d.id: d for d in ds}
    featured = [_project(p, ds) for p in data.projects() if p.get("featured")]
    for p in featured:  # its first spatial dataset's sections, as pictures that open the explorer on each
        p["lead"] = next((d for d in p["datasets"] if d.spatial), p["datasets"][0] if p["datasets"] else None)
        p["sections"] = _sections(p["lead"]) if p["lead"] and p["lead"].spatial else []
    theirs = {d.id: p for p in featured for d in p["datasets"]}
    examples = []
    for title, what, dsid, q in EXAMPLES:
        if dsid is None:
            examples.append({"title": title, "what": what, "icon": "gene", "url": reverse("cellportal:gene", args=[q])})
        elif dsid in have:
            d = have[dsid]
            e = {"title": title, "what": what, "icon": "tissue" if d.spatial else "explore",
                 "url": reverse("cellportal:explorer", args=[d.id, d.version]) + "?" + urlencode(q, doseq=True)}
            (theirs[dsid].setdefault("examples", []) if dsid in theirs else examples).append(e)
    terms = data.terms()
    groups = _groups(ds, data.projects())
    return render(request, "cellportal/home.html", {
        **_common(request), "datasets": ds, "n_cells": sum(d.manifest["counts"]["cells"] for d in ds),
        "n_terms": len(terms), "n_markers": len(data.curated_marker_table()), "examples": examples,
        "featured": featured, "groups": groups, "shelves": _pack(groups)})


def _pack(groups, per_row=4):
    """The groups in the order that fills rows of `per_row` cards (G, 2026-11-29: "shuffle around the tissue groups so
    we fit 4 a row when possible"): the first stays first; then each row takes, in their order, the groups that fit
    what it has left; when none fits, the next one starts a new row."""
    size = lambda g: len(g["datasets"]) + len(g["upcoming"])  # noqa: E731 (the cards a group shows)
    if not groups:
        return []
    order, rest, used = [groups[0]], list(groups[1:]), size(groups[0]) % per_row
    while rest:
        room = per_row - used if used else per_row
        pick = next((g for g in rest if size(g) <= room), rest[0])
        rest.remove(pick)
        order.append(pick)
        used = (used + size(pick)) % per_row if size(pick) <= room else size(pick) % per_row
    return order


def _groups(datasets, projects):
    """The datasets in groups (G, 2026-11-29: "group datasets by tissue, the first set being embryogenesis"): a
    dataset's own `group`, else its project's (SALMOCODE: Embryogenesis), else its first tissue. The groups that
    projects name come first, featured projects' before the others, then the tissues by name. A project's upcoming
    datasets join its group, as cards to come."""
    by_id = {p["id"]: p for p in projects}
    groups = {}
    for d in datasets:
        p = by_id.get(d.meta.get("project")) or {}
        name = d.meta.get("group") or p.get("group") or ((d.meta.get("tissue") or ["other"])[0])
        name = name[:1].upper() + name[1:]
        g = groups.setdefault(name, {"name": name, "datasets": [], "upcoming": [], "project": None})
        g["datasets"].append(d)
        if p.get("group") and p["group"].lower() == name.lower():
            g["project"] = p
    for p in projects:  # a project's datasets still to come, in its group (made if none of them is out yet)
        if p.get("group") and p.get("upcoming"):
            name = p["group"][:1].upper() + p["group"][1:]
            g = groups.setdefault(name, {"name": name, "datasets": [], "upcoming": [], "project": p})
            g["upcoming"] += p["upcoming"]
    named = [p["group"].lower() for p in sorted(projects, key=lambda p: not p.get("featured")) if p.get("group")]
    rank = {n: i for i, n in enumerate(dict.fromkeys(named))}
    out = sorted(groups.values(), key=lambda g: (rank.get(g["name"].lower(), len(rank)), g["name"].lower()))
    for g in out:  # the home page's bars: cells per group
        g["cells"] = sum(d.manifest["counts"]["cells"] for d in g["datasets"])
    top = max([g["cells"] for g in out] + [1])
    for g in out:
        g["width"] = max(1.5, round(100 * g["cells"] / top, 1)) if g["cells"] else 0
    return out


_thumbs = {}


def thumb(request, id, version):
    """A dataset's first embedding as a small SVG for its card (releases do not change, so it is drawn once)."""
    ds = _ds(id, version)
    secs = (ds.manifest.get("spatial") or {}).get("sections") or {}
    first = next(iter(secs.values()), {}).get("image") or {}
    if first.get("small"):  # a spatial dataset: its first section's tissue image
        return redirect(ds.url + first["small"])
    if (ds.id, ds.version) not in _thumbs:
        emb = (ds.manifest.get("embeddings") or [None])[0]
        # as the explorer first shows it: the three largest cell types picked out
        sizes = list(ds.label_sets.get(ds.primary or "", {}).items())
        picked = sorted((i for i, (lab, n) in enumerate(sizes) if n and not UNNAMED.search(lab)),
                        key=lambda i: -sizes[i][1])[:palette.SCATTER_MAX] if len(sizes) > palette.SCATTER_MAX else []
        _thumbs[(ds.id, ds.version)] = svg.thumbnail(
            data.embedding_points(ds, emb, label_set=ds.primary if picked else None) if emb else [], picked=picked)
    resp = HttpResponse(_thumbs[(ds.id, ds.version)], content_type="image/svg+xml")
    resp["Cache-Control"] = "public, max-age=86400"
    return resp


def markers_page(request):
    """Every curated marker, by cell type: the literature's markers that the atlas keeps (CAS canonical markers)."""
    rows = data.curated_marker_table()
    groups = {}
    for r in rows:
        groups.setdefault((r["term"], r["term_name"], r["lineage_name"]), []).append(r)
    return render(request, "cellportal/markers.html", {
        **_common(request), "groups": [{"term": t, "name": n, "lineage": l, "rows": v} for (t, n, l), v in groups.items()],
        "n": len(rows), "n_genes": len({r["key"] for r in rows}), "atlas": data.atlas_manifest()})


def dataset_page(request, id, version=None):
    ds = _ds(id, version)
    ls = request.GET.get("labels") if request.GET.get("labels") in ds.label_sets else ds.primary
    samples = list(ds.manifest["samples"])
    groups = {r["sample"]: r for r in data.sql(
        f"SELECT * FROM read_parquet({ds.table('pseudobulk_groups')}) WHERE label_set = 'all'")}
    design = [{"sample": s, "cells": ds.manifest["samples"][s], "qc": (ds.manifest.get("qc") or {}).get(s),
               "conditions": [groups.get(s, {}).get(c) for c in ds.conditions]} for s in samples]
    comp_rows = []
    terms = data.labels_to_terms(ds.id, ls) if ls else {}  # label -> (atlas term, its name, its lineage's name)
    if ls:
        comp = {(r["sample"], r["label"]): r["n_cells"] for r in data.composition(ds, ls)}
        totals = {s: ds.manifest["samples"][s] for s in samples}
        top = max([n / totals[s] for (s, _), n in comp.items() if totals.get(s)] + [0.01])
        for lab, n in ds.label_sets[ls].items():
            cells = []
            for s in samples:
                share = comp.get((s, lab), 0) / totals[s] if totals.get(s) else 0
                fill = palette.ramp(share / top) if share else palette.SURFACE
                cells.append({"share": share, "fill": fill, "ink": palette.text_on(fill), "n": comp.get((s, lab), 0),
                              "pct": f"{share * 100:.1f}%" if share else ""})
            comp_rows.append({"label": lab, "n": n, "cells": cells, "term": terms.get(lab)})
    first = request.GET.get("label") if request.GET.get("label") in ds.label_sets.get(ls or "", {}) else \
        next(iter(ds.label_sets.get(ls, {})), None) if ls else None
    explore = reverse("cellportal:explorer", args=[ds.id, ds.version])
    # the cell types, largest first, each opening the explorer with its cells picked out
    total = ds.manifest["counts"]["cells"] or 1
    sizes = sorted(((lab, n) for lab, n in ds.label_sets.get(ls, {}).items() if n),
                   key=lambda x: (bool(UNNAMED.search(x[0])), -x[1])) if ls else []  # Unassigned and Doublets last
    biggest = sizes[0][1] if sizes else 1
    celltypes = [{"label": lab, "n": n, "pct": f"{100 * n / total:.1f}%", "width": max(1.5, round(100 * n / biggest, 1)),
                  "explore": explore + "?" + urlencode(([("colour", ls)] if ls != ds.primary else []) + [("hl", lab)])}
                 for lab, n in sizes]
    unconfirmed = [k for k in ("stage", "licence", "contact", "tissue") if ds.meta.get(k) and not ds.shown(k)]
    sections = _sections(ds)
    return render(request, "cellportal/dataset.html", {
        **_common(request), "ds": ds, "label_set": ls, "label_set_name": _label_name(ls or ""),
        "label_sets": [(k, _label_name(k)) for k in ds.label_sets], "design": design, "samples": samples,
        "composition": comp_rows, "versions": data.versions(ds.id), "downloads": data.downloads(ds),
        "markers": data.markers(ds, ls, first) if first else [], "marker_label": first,
        "marker_labels": list(ds.label_sets.get(ls, {}).items()) if ls else [],
        "explore_url": explore, "sections": sections, "mapped": bool(terms), "celltypes": celltypes,
        "project": _project(ds.project, data.datasets()), "summary": _summary(ds), "unconfirmed": unconfirmed,
        "open_markers": "label" in request.GET,
        # expressed features whose IDs are not in the genes release (counted on an older annotation)
        "not_joined": sum(n for how, n in (ds.manifest.get("gene_mapping") or {}).items() if how.endswith(("_not_in_release", "_not_in_main"))),
    })


def dataset_markers(request, id, version):
    ds = _ds(id, version)
    ls = request.GET.get("labels") if request.GET.get("labels") in ds.label_sets else ds.primary
    lab = request.GET.get("label") if request.GET.get("label") in ds.label_sets.get(ls, {}) else next(iter(ds.label_sets[ls]))
    return render(request, "cellportal/_markers.html", {"ds": ds, "label_set": ls, "marker_label": lab,
                                                         "marker_labels": list(ds.label_sets[ls].items()),
                                                         "markers": data.markers(ds, ls, lab)})


def _tissue_image(ds, img):
    """A section's image for the explorer: its URLs and where it lies in the cells' coordinates."""
    if not img:
        return None
    return {"url": ds.url + img["file"], "small": ds.url + img["small"] if img.get("small") else None,
            **{k: img[k] for k in ("x", "y", "width", "height")}}


def explorer(request, id, version=None):
    ds = _ds(id, version)
    if version is None:
        return redirect(reverse("cellportal:explorer", args=[ds.id, ds.version]) + ("?" + request.GET.urlencode() if request.GET else ""))
    columns = [{"name": k, "kind": "label", "title": _label_name(k), "categories": list(v)} for k, v in ds.label_sets.items()]
    columns += [{"name": c, "kind": "condition", "title": c.replace("_", " "), "categories": v,
                 "ordinal": ds.condition_kind(c) == "ordinal"} for c, v in ds.conditions.items()]
    columns.append({"name": "sample", "kind": "sample", "title": "sample", "categories": list(ds.manifest["samples"])})
    mapped = data.labels_to_terms(ds.id, ds.primary) if ds.primary else {}
    for name, title, i in (("atlas_term", "atlas cell type", 1), ("atlas_lineage", "atlas lineage", 2)):
        if mapped:  # derived in the browser from the primary label set, through the atlas's crosswalk
            names = {lab: t[i] for lab, t in mapped.items()}
            columns.append({"name": name, "kind": "label", "title": title, "from": ds.primary, "map": names,
                            "categories": list(dict.fromkeys(names[lab] for lab in ds.label_sets[ds.primary] if lab in names))})
    secs = (ds.manifest.get("spatial") or {}).get("sections") or {}
    sections = list(secs)
    if sections:
        columns.append({"name": "section", "kind": "section", "title": "section", "categories": sections})
    facets = ds.manifest.get("embedding_facets") or {}
    embeddings = [{"name": e, "path": f"obsm/X_{e}", "short": e.upper() if len(e) <= 5 else e.replace("_", " "),
                   "title": e.upper() + (": each section has its own" if facets.get(e) else ""),
                   "facet": facets.get(e)} for e in ds.manifest["embeddings"]]
    if sections:  # the tissue first: a spatial dataset opens on it
        # micrometres per coordinate unit, so that every section is drawn at the same scale (and with a scale bar)
        um = {s: v.get("microns_per_unit") for s, v in secs.items()}
        embeddings.insert(0, {"name": "spatial", "path": "obsm/spatial", "short": "Tissue", "title": "The cells on the tissue",
                              "flip_y": True, "facet": "section", "scale": um if all(um.values()) else None})
    spatial = {s: {"um": v.get("microns_per_unit"), "image": _tissue_image(ds, v.get("image"))} for s, v in secs.items()}
    try:
        image = min(1.0, max(0.0, float(request.GET["img"]) / 100)) if "img" in request.GET else None
    except ValueError:
        image = None
    initial = {"colour": request.GET.get("colour") or "", "split": request.GET.get("split") or "",
               "embedding": request.GET.get("emb") or "",
               "highlight": [h for h in request.GET.getlist("hl") if h] if "hl" in request.GET else None,
               "beside": request.GET.get("beside") or "", "section": request.GET.get("section") or "", "image": image}
    for slot in ("gene", "gene2"):
        key = request.GET.get(slot)
        f = data.best_feature(ds, key) if key else None
        initial[slot] = f if f and f["web_index"] >= 0 else None
    config = {
        "dataset": {"id": ds.id, "version": ds.version, "title": ds.meta.get("title"), "unit": ds.unit, "units": ds.units,
                    "page": reverse("cellportal:dataset", args=[ds.id, ds.version])},
        "store": f"{ds.url}cells.zarr/", "n_obs": ds.manifest["counts"]["cells"], "primary": ds.primary,
        "columns": columns, "embeddings": embeddings, "spatial": spatial,
        "numeric": [{"name": "n_counts", "title": "UMIs per cell"}, {"name": "n_genes", "title": "genes per cell"}],
        "palette": palette.for_js(), "initial": initial,
        "icons": {n: cells_tags.icon(n) for n in ("tissue", "explore", "split")},
        "api": reverse("cellportal:api_dataset_genes", args=[ds.id, ds.version]),
        "api_markers": reverse("cellportal:api_label_markers", args=[ds.id, ds.version]),
        "gene_page": reverse("cellportal:gene", args=["KEY"]),
    }
    return render(request, "cellportal/explorer.html", {**_common(request), "ds": ds, "config": config})


def gene_search(request):
    q = request.GET.get("q", "").strip()
    rows = data.search_genes(q, limit=50) if q else []
    exact = [r for r in rows if r["rank"] <= 1]
    if len(exact) == 1 and (len(rows) == 1 or request.GET.get("go")):
        return redirect("cellportal:gene", key=exact[0]["key"])
    return render(request, "cellportal/genes.html", {**_common(request), "q": q, "rows": rows, "search_page": True})


MAX_ROWS = 12  # labels per dataset in the gene page's dot plot; the table view has them all
FAINT = 0.05  # a dataset whose every label has the gene in fewer cells than this is listed, not plotted


def _atlas(keys, labels):
    """The atlas dot plots over every (latest) dataset where any of `keys` is detected, one small plot per dataset on
    one shared colour scale: rows = the dataset's primary labels (the MAX_ROWS expressing the genes most, in the label
    set's order, when there are more), columns = the keys. Returns ({panels, legend}, table rows, per-dataset feature
    map, the datasets where the genes are faint)."""
    groups, cells, table, per_ds, faint = [], {}, [], [], []
    found = []
    for ds in data.datasets():
        if not ds.primary:
            continue
        feats = {k: data.best_feature(ds, k) for k in keys}
        if not any(feats.values()):
            continue
        fids = [f["feature_id"] for f in feats.values() if f]
        st = data.stats(ds, fids, [k for k in keys if feats[k]], ds.primary)
        rows = [{"label": lab, "n": n} for lab, n in ds.label_sets[ds.primary].items() if n]
        vals = [st.get((f["feature_id"], r["label"], "")) or (0, 0) for r in rows for f in feats.values() if f]
        found.append((max(v[0] for v in vals), max(v[1] for v in vals), ds, feats, st, rows))
    found.sort(key=lambda x: -x[0])  # the dataset that expresses the genes most first
    for top_mean, top_frac, ds, feats, st, rows in found:
        if top_frac < FAINT:  # detected, but in under 5% of every label: listed under the plot instead
            faint.append(ds)
        top = lambda r: max((st.get((f["feature_id"], r["label"], "")) or (0,))[0] for f in feats.values() if f)  # noqa: E731
        shown = set(sorted((r["label"] for r in rows), key=lambda lab: -top({"label": lab}))[:MAX_ROWS])
        plotted = [r for r in rows if r["label"] in shown] if top_frac >= FAINT else []
        gi = len(groups)
        hidden = len(rows) - len(plotted)
        if plotted:
            q = [("gene", k) for k in keys[:1]] + [("gene2", k) for k in keys[1:2] if feats.get(k)]
            groups.append({"name": "", "rows": plotted, "ds": ds, "label_set": _label_name(ds.primary),
                           "note": f"{hidden} more, with less expression, in the table" if hidden else "",
                           "explore": reverse("cellportal:explorer", args=[ds.id, ds.version]) + "?" + urlencode(q)})
        for r in rows:
            vals = []
            for k in keys:
                f = feats[k]
                v = st.get((f["feature_id"], r["label"], "")) if f else None
                vals.append((v[0], v[1]) if v else (0.0, 0.0) if f else None)
            table.append({"dataset": ds, "label": r["label"], "n": r["n"], "values": vals})
        for ri, r in enumerate(plotted):
            for ci, k in enumerate(keys):
                f = feats[k]
                v = st.get((f["feature_id"], r["label"], "")) if f else None
                cells[(gi, ri, ci)] = (v[0], v[1]) if v else (0.0, 0.0) if f else None
        per_ds.append({"ds": ds, "features": feats, "rows": rows, "gi": gi})
    if not per_ds:
        return None, [], [], []
    vmax = svg.nice_max(max((v[0] for v in cells.values() if v), default=0))
    for gi, g in enumerate(groups):  # one plot per dataset, side by side, all on the same scale
        g["svg"] = mark_safe(svg.dotplot([{"name": "", "rows": g["rows"]}], labels, lambda _g, r, c, gi=gi: cells.get((gi, r, c)),
                                         f"{labels[0]} in {g['ds'].meta.get('title')}", vmax=vmax, legend=False))
    plots = {"panels": groups, "legend": mark_safe(svg.dot_legend(vmax)) if groups else ""}
    return plots, table, per_ds, faint


def _top_labels(table, key, n=6):
    """The labels that express the gene most, across datasets (mean log-normalised value, in 10% of cells or more),
    each with a link to it in the explorer; Doublets and Unassigned are left out."""
    rows = [r for r in table if r["values"][0] and r["values"][0][1] >= 0.10 and not UNNAMED.search(r["label"])]
    rows.sort(key=lambda r: -r["values"][0][0])
    out = []
    for r in rows[:n]:
        ds = r["dataset"]
        q = urlencode([("gene", key), ("hl", r["label"])])
        out.append({"label": r["label"], "ds": ds, "pct": round(100 * r["values"][0][1]), "mean": r["values"][0][0],
                    "explore": reverse("cellportal:explorer", args=[ds.id, ds.version]) + "?" + q})
    return out


def gene_page(request, key):
    g = data.gene(key)
    copies = (g or {}).get("ohnologs", [])
    keys = [key] + [c["key"] for c in copies]
    name = (g or {}).get("display")
    if not name:  # a feature without a gene key (a virus's gene, say): its name in the first dataset that has it
        f = next((f for f in (data.best_feature(d, key) for d in data.datasets()) if f), None)
        name = f"{f['feature_name']} ({key})" if f and f["feature_name"] and f["feature_name"] != key else key
    labels = [name] + [c["display"] for c in copies]
    plot, table, per_ds, faint = _atlas(keys, labels)
    pairs = []
    if copies and per_ds:
        for p in per_ds:
            fa, fb = p["features"][keys[0]], p["features"][keys[1]]
            if not (fa and fb):
                continue
            st = data.stats(p["ds"], [fa["feature_id"], fb["feature_id"]], keys[:2], p["ds"].primary)
            pts = [{"label": r["label"], "n": r["n"],
                    "x": (st.get((fa["feature_id"], r["label"], "")) or (0, 0, 0))[0],
                    "y": (st.get((fb["feature_id"], r["label"], "")) or (0, 0, 0))[0]} for r in p["rows"]]
            pairs.append({"ds": p["ds"], "svg": mark_safe(svg.pair_scatter(pts, labels[0], labels[1],
                                                                       f"{labels[0]} against {labels[1]}"))})
    sections = []
    for p in per_ds:
        if not p["features"][key]:
            continue
        explore = reverse("cellportal:explorer", args=[p["ds"].id, p["ds"].version]) + f"?gene={key}" \
            + (f"&gene2={keys[1]}" if len(keys) > 1 and p["features"].get(keys[1]) else "")
        on_tissue = bool((p["ds"].manifest.get("spatial") or {}).get("sections"))
        sections.append({"ds": p["ds"], "feature": p["features"][key], "explore": explore, "on_tissue": on_tissue,
                         "url": reverse("cellportal:gene_dataset", args=[key, p["ds"].id, p["ds"].version])})
    return render(request, "cellportal/gene.html", {
        **_common(request), "key": key, "g": g, "copies": copies, "labels": labels, "atlas": plot, "table": table,
        "pairs": pairs, "sections": sections, "missing": not per_ds, "faint": faint, "top": _top_labels(table, key)})


def gene_dataset(request, key, id, version):
    """One dataset's panel on a gene page: the gene (and its Ss4R copy) by label x condition level, and pseudobulk by
    sample."""
    ds = _ds(id, version)
    ls = request.GET.get("labels") if request.GET.get("labels") in ds.label_sets else ds.primary
    cond = request.GET.get("condition") if request.GET.get("condition") in ds.conditions else next(iter(ds.conditions), "")
    g = data.gene(key)
    copies = (g or {}).get("ohnologs", [])[:1]
    keys = [key] + [c["key"] for c in copies]
    names = [(g or {}).get("display") or key] + [c["display"] for c in copies]
    feats = [(k, n, data.best_feature(ds, k)) for k, n in zip(keys, names)]
    feats = [(k, n, f) for k, n, f in feats if f]
    if not feats:
        raise Http404("not detected in this dataset")
    levels = ds.conditions.get(cond, []) if cond else []
    by_cond = None
    if levels:
        st = data.stats(ds, [f["feature_id"] for _, _, f in feats], [k for k, _, _ in feats], ls, cond)
        counts = {(lab, lev): n for lab, lev, n in data.label_counts(ds, ls, cond)}
        labs = [lab for lab in ds.label_sets[ls] if any(counts.get((lab, lev)) for lev in levels)]
        groups = [{"name": n, "rows": [{"label": lab, "n": sum(counts.get((lab, lev), 0) for lev in levels)} for lab in labs]}
                  for _, n, _ in feats]

        def cell(gi, ri, ci):
            f = feats[gi][2]
            v = st.get((f["feature_id"], labs[ri], levels[ci]))
            if not counts.get((labs[ri], levels[ci])):
                return None
            return (v[0], v[1]) if v else (0.0, 0.0)
        by_cond = mark_safe(svg.dotplot(groups, levels, cell, f"{names[0]} by {cond}"))
    k0, n0, f0 = feats[0]
    pb = data.pseudobulk(ds, f0["feature_id"], k0, ls)
    rows = []
    for lab in ds.label_sets[ls]:
        pts = [{"sample": r["sample"], "level": str(r.get(cond)) if cond else "", "value": r["log2cpm"] or 0.0,
                "n_cells": r["n_cells"]} for r in pb if r["label"] == lab and r["n_cells"] >= _min_cells()]
        if pts:
            rows.append({"label": lab, "points": pts})
    lev = levels if levels else [""]
    colours = palette.levels(len(lev), ds.condition_kind(cond) == "ordinal") if cond else [palette.CATEGORICAL[0]]
    strip = mark_safe(svg.strip(rows, lev, colours, "log2cpm", f"{n0} pseudobulk by sample")) if rows else None
    return render(request, "cellportal/_gene_dataset.html", {
        "ds": ds, "key": key, "label_set": ls, "condition": cond, "by_cond": by_cond, "strip": strip,
        "label_sets": [(k, _label_name(k)) for k in ds.label_sets], "conditions": list(ds.conditions),
        "names": names, "feature": f0, "pb_rows": rows,
        "url": reverse("cellportal:gene_dataset", args=[key, ds.id, ds.version])})


def _min_cells():
    """Pseudobulk groups with fewer cells are not plotted (settings.CELLPORTAL_PSEUDOBULK_MIN_CELLS; PROVISIONAL,
    DECISIONS #18: the same 10 as celldata's min_cells_per_label)."""
    return int(getattr(settings, "CELLPORTAL_PSEUDOBULK_MIN_CELLS", 10))


def api_genes(request):
    rows = data.search_genes(request.GET.get("q", ""), limit=int(request.GET.get("limit", 15)))
    return JsonResponse({"genes": [{k: r[k] for k in ("key", "label", "symbol", "description", "chrom", "human",
                                                      "zebrafish", "datasets")} for r in rows]})


def api_label_markers(request, id, version):
    """A label's best markers, as explorer features (to colour by with one click): ?labels=<label set>&label=<label>."""
    ds = _ds(id, version)
    ls = request.GET.get("labels") if request.GET.get("labels") in ds.label_sets else ds.primary
    label = request.GET.get("label", "")
    keep = ("feature_id", "key", "label", "display", "symbol", "n_cells_detected", "web_index")
    rows = data.markers(ds, ls, label, limit=20) if ls and label in ds.label_sets.get(ls, {}) else []
    feats = {f["feature_id"]: f for f in data.features(ds, [r["key"] or r["feature_id"] for r in rows])}
    out = [{k: feats[r["feature_id"]][k] for k in keep} for r in rows
           if r["feature_id"] in feats and feats[r["feature_id"]]["web_index"] >= 0][:6]
    return JsonResponse({"label": label, "features": out})


def api_dataset_genes(request, id, version):
    """The dataset's features for a query (q) or for a list (genes: newline- or comma-separated): what the explorer
    needs to fetch a gene's column (web_index)."""
    ds = _ds(id, version)
    keep = ("feature_id", "key", "label", "display", "symbol", "n_cells_detected", "web_index")
    if request.GET.get("genes"):
        out, missing = [], []
        for tok in [t.strip() for t in request.GET["genes"].replace(",", "\n").splitlines() if t.strip()][:50]:
            found = data.find_features(ds, tok, limit=1)
            (out.append({k: found[0][k] for k in keep}) if found else missing.append(tok))
        return JsonResponse({"features": out, "missing": missing})
    found = data.find_features(ds, request.GET.get("q", ""), limit=int(request.GET.get("limit", 12)))
    return JsonResponse({"features": [{k: f[k] for k in keep} for f in found]})


def data_file(request, path):
    """The data root's files, for a local install (on salmobase, Apache serves them)."""
    if not settings.CELLPORTAL_SERVE_DATA:
        raise Http404()
    base = data.root().resolve()
    p = (base / path).resolve()
    if base not in p.parents or not p.is_file():
        raise Http404()
    ctype = "application/octet-stream" if "cells.zarr" in path and not p.name.startswith(".") else (
        mimetypes.guess_type(p.name)[0] or "application/octet-stream")
    if p.name.startswith(".z"):
        ctype = "application/json"
    resp = FileResponse(open(p, "rb"), content_type=ctype)
    resp["Cache-Control"] = "public, max-age=3600"
    return resp


def not_found(request, exception=None):
    """The 404 page, with the portal's navigation (cellsite/urls.py: handler404)."""
    return render(request, "cellportal/404.html", _common(request), status=404)


# Help (G, 2026-11-29: "comprehensive but clear and simple", indexed as salmo-snp's Help): every page has the contents
# box at its left, listing the pages and, under the open one, its sections. (page, title, url name, [(anchor, section)])
HELP = [
    ("start", "Getting started", "help", [("quick-start", "Quick start"), ("words", "Words used"), ("colours", "Colour key")]),
    ("explore", "Exploring a dataset", "help_page", [("plot", "The plot"), ("colour", "Colour by"), ("pick", "Pick cell types"),
                                                    ("gene", "A gene"), ("split", "Split by a condition"),
                                                    ("tissue", "Tissue sections"), ("select", "Select cells"),
                                                    ("more", "More options"), ("keep", "Share and save")]),
    ("genes", "Genes", "help_page", [("search", "Finding a gene"), ("page", "The gene page"), ("copies", "Ss4R copies"),
                                     ("ids", "Gene IDs")]),
    ("atlas", "Cell types and markers", "help_page", [("vocabulary", "The vocabulary"), ("mappings", "Mappings"),
                                                     ("computed", "Markers in the data"), ("curated", "Curated markers"),
                                                     ("change", "Suggest a change")]),
    ("data", "Data and citing", "help_page", [("build", "How a dataset is built"), ("downloads", "Downloads"),
                                             ("releases", "Releases"), ("cite", "How to cite")]),
    ("share", "Share your data", "share", [("send", "What to send"), ("next", "What happens next")]),
]


def _help(request, page, extra=None):
    """A Help page in the contents layout (_help.html)."""
    contents = [{"title": title, "current": key == page, "sections": sections if key == page else [],
                 "url": reverse(f"cellportal:{name}", args=[key] if name == "help_page" else [])}
                for key, title, name, sections in HELP]
    title = next(t for k, t, _, _ in HELP if k == page)
    key = {"categorical": palette.CATEGORICAL[:palette.SCATTER_MAX], "neutral": palette.NEUTRAL,
           "ramp": [palette.ramp(t) for t in (0.05, 0.35, 0.65, 1.0)], "ordinal": palette.ORDINAL[4]}
    return render(request, f"cellportal/help_{page}.html" if page != "share" else "cellportal/share.html",
                  {**_common(request), "contents": contents, "help_title": title, "key": key, **(extra or {})})


def help_page(request, page="start"):
    if page not in {k for k, *_ in HELP} or page == "share":
        raise Http404("no such help page")
    return _help(request, page, {"catalog": data.catalog()} if page == "data" else None)


def share(request):
    """What a data provider sends (docs/SHARING-YOUR-DATA.md, in short), as a Help page."""
    return _help(request, "share")


def about(request):
    """The About page became Help (2026-11-29)."""
    return redirect("cellportal:help", permanent=True)


def health(request):
    cat = data.catalog()
    ok = bool(cat["datasets"]) and data.genes_dir() is not None
    return HttpResponse(f"{'ok' if ok else 'no data'}: {len(cat['datasets'])} dataset versions, "
                        f"genes {(cat.get('genes') or [{}])[-1].get('version')}\n",
                        status=200 if ok else 503, content_type="text/plain")


# The atlas: cell types (P4) -----------------------------------------------------------------------------------------

OLS = "https://www.ebi.ac.uk/ols4/ontologies/{onto}/classes?obo_id={id}"


def _term_links(t):
    return [{"id": t[k], "url": OLS.format(onto=k, id=t[k])} for k in ("cl", "zfa") if t.get(k)]


def celltypes(request):
    """The vocabulary as a tree: lineage, type, subtype, with each term's labels and cells (its own and below it)."""
    rows = data.terms()
    tree = []
    n_markers = {}
    for m in data.curated_marker_table():
        n_markers[m["term"]] = n_markers.get(m["term"], 0) + 1

    def walk(t, depth):
        tree.append({**rows[t], "depth": depth, "links": _term_links(rows[t]), "n_markers": n_markers.get(t, 0)})
        for c in rows[t]["children"]:
            walk(c, depth + 1)
    for t, r in rows.items():
        if not r["parent"]:
            walk(t, 0)
    return render(request, "cellportal/celltypes.html", {**_common(request), "tree": tree, "atlas": data.atlas_manifest()})


def celltype(request, term):
    """A cell type's page: its place in the vocabulary, the dataset labels mapped to it (and to the terms below it)
    with their evidence, its curated and computed markers, and the references."""
    rows = data.terms()
    if term not in rows:
        raise Http404("no such cell type")
    t = rows[term]
    chain, p = [], t
    while p:
        chain.insert(0, p)
        p = rows.get(p["parent"]) if p["parent"] else None
    ids = data.below(term, rows)
    labels = data.term_labels(ids)
    for r in labels:
        ds = data.dataset(r["dataset"], r["version"])
        r["title"] = ds.meta.get("title") if ds else r["dataset"]
        r["term_name"] = rows[r["term"]]["name"]
        r["units"] = ds.units if ds else "cells"
        q = {"colour": r["label_set"], "hl": r["label"]}
        if ds and (ds.manifest.get("spatial") or {}).get("sections") and ":" in r["label"]:
            q["section"] = r["label"].split(":")[0]  # a section's own cluster: on its section's tissue
        r["explore"] = reverse("cellportal:explorer", args=[r["dataset"], r["version"]]) + "?" + urlencode(q)
        r["page"] = reverse("cellportal:dataset", args=[r["dataset"], r["version"]])
    see = {}  # one explorer link per dataset, its labels of this type picked out (the largest three)
    for r in sorted(labels, key=lambda r: -r["n_cells"]):
        see.setdefault((r["dataset"], r["version"], r["label_set"]), {"title": r["title"], "labels": [], "n": 0})
        g = see[(r["dataset"], r["version"], r["label_set"])]
        g["labels"].append(r["label"])
        g["n"] += r["n_cells"]
    see_them = []
    for (dsid, v, ls), g in see.items():
        if ":" in g["labels"][0]:  # spatial graph clusters: the label's own link opens its section
            continue
        q = [("colour", ls)] + [("hl", lab) for lab in g["labels"][:3]]
        see_them.append({"title": g["title"], "n": g["n"],
                         "url": reverse("cellportal:explorer", args=[dsid, v]) + "?" + urlencode(q)})
    curated = data.curated_markers(ids)
    dois = sorted({d for r in labels for d in re.findall(r"10\.\d{4,9}/[^\s);,]+", r["source"] + " " + r["rationale"])}
                  | {r["doi"] for r in curated})
    return render(request, "cellportal/celltype.html", {
        **_common(request), "t": t, "chain": chain, "links": _term_links(t),
        "children": [rows[c] for c in t["children"]], "labels": labels, "curated": curated, "see_them": see_them,
        "computed": data.computed_markers(term), "dois": dois, "atlas": data.atlas_manifest(),
        "synonyms": [s for s in (t["synonyms"] or "").split(", ") if s]})


# The atlas editor (local install only: salmo-cells serve --edit) ---------------------------------------------------

def _candidates(ds, label_set, label, atlas, vocab, mine):
    """Atlas terms ranked by how many of their markers are markers of this label: each term's curated markers (+) and
    its 25 best computed markers in the atlas release. Each comes with the label's share expressing every one."""
    term_keys = {}
    for r in atlas_edit.curated(atlas):
        if r["direction"] == "+":
            term_keys.setdefault(r["term"], {})[r["key"]] = "curated"
    if data.atlas_dir() is not None:
        for r in data.sql(f"""SELECT term, key FROM (SELECT term, key, row_number() OVER (PARTITION BY term
                               ORDER BY max(n_datasets) DESC, max(share) DESC, max(log2fc) DESC) AS rk
                               FROM read_parquet({data._a('computed_markers')}) GROUP BY term, key) WHERE rk <= 25"""):
            term_keys.setdefault(r["term"], {}).setdefault(r["key"], "computed")
    keys = sorted({k for ks in term_keys.values() for k in ks})
    frac = {r["key"]: r["frac"] for r in data.sql(f"""SELECT key, max(frac) AS frac FROM read_parquet({ds.table('stats')})
              WHERE key IN (SELECT unnest($keys)) AND label_set = $ls AND label = $lab AND condition = '' GROUP BY key""",
              {"keys": keys, "ls": label_set, "lab": label})} if keys else {}
    names = data.gene_labels(keys)
    out = []
    for term, ks in term_keys.items():
        if term not in vocab:
            continue
        shared = [k for k in ks if k in mine]
        if not shared:
            continue
        genes = sorted(({"key": k, "display": names.get(k, k), "how": h, "marker": k in mine, "frac": frac.get(k, 0)}
                        for k, h in ks.items()), key=lambda g: (not g["marker"], -g["frac"]))
        out.append({"term": term, "name": vocab[term]["name"], "lineage": vocab[term]["lineage_name"],
                    "shared": len(shared), "of": len(ks), "genes": genes[:12],
                    "mean": sum(g["frac"] for g in genes) / len(genes)})
    return sorted(out, key=lambda c: (-c["shared"], -c["mean"]))[:8]


def edit(request, id, version):
    """The atlas editor: one label of a dataset at a time, with its markers in the data and the atlas terms whose
    markers it shares; the form writes the label's row of the crosswalk (celldata/atlas/crosswalk/<id>.tsv), which is
    then committed and reviewed by pull request."""
    atlas = atlas_edit.folder()
    if atlas is None:
        raise Http404("the atlas editor runs in a local install: salmo-cells serve --edit")
    ds = _ds(id, version)
    ls = request.GET.get("labels") if request.GET.get("labels") in ds.label_sets else ds.primary
    labels = list(ds.label_sets[ls])
    label = request.GET.get("label") if request.GET.get("label") in labels else labels[0]
    vocab = atlas_edit.vocabulary(atlas)
    rows = {(r["label_set"], r["label"]): r for r in atlas_edit.crosswalk(atlas, ds.id)}
    here = reverse("cellportal:edit", args=[ds.id, ds.version])
    errors, posted = [], None
    if request.method == "POST":
        f = request.POST
        keys = [k for k in f.getlist("markers") if k]
        known = {x["key"] for x in data.features(ds, keys)}
        posted = {"label_set": ls, "label": label, "term": f.get("term", ""), "match": f.get("match", ""),
                  "status": f.get("status", ""), "markers": ",".join(k for k in keys if k in known),
                  "rationale": f.get("rationale", "").strip(), "source": f.get("source", "").strip(),
                  "curator": f.get("curator", "").strip(), "date": datetime.date.today().isoformat()}
        errors = [msg for bad, msg in (
            (posted["term"] not in vocab, "choose a cell type"), (posted["match"] not in atlas_edit.MATCH, "choose a match"),
            (posted["status"] not in atlas_edit.STATUS, "choose a status"), (not posted["curator"], "give your name"),
            (not posted["rationale"], "say why: the rationale")) if bad]
        if not errors:
            atlas_edit.save(atlas, ds.id, posted)
            nxt = labels[(labels.index(label) + 1) % len(labels)] if "next" in f else label
            resp = redirect(here + "?" + urlencode({"labels": ls, "label": nxt, "saved": label}))
            resp.set_cookie("curator", posted["curator"], max_age=365 * 24 * 3600, samesite="Strict")
            return resp
    current = posted or rows.get((ls, label)) or {}
    marks = data.markers(ds, ls, label, limit=200)
    mine = {m["key"] for m in marks if m["key"]}
    ticked = set((current.get("markers") or "").split(",")) - {""}
    shown = []
    for m in marks[:30]:
        if m["key"]:
            shown.append({**m, "display": data.display(m["symbol"] or m["feature_id"], m["zebrafish"], m["human"]),
                          "ticked": m["key"] in ticked})
    extra = sorted(ticked - {m["key"] for m in shown})
    names = data.gene_labels(extra)
    shown += [{"key": k, "display": names.get(k, k), "ticked": True, "rank": None} for k in extra]
    candidates = _candidates(ds, ls, label, atlas, vocab, mine)
    groups = {}
    for t in vocab.values():
        groups.setdefault(t["lineage_name"], []).append(t)
    status = {lab: rows.get((ls, lab)) for lab in labels}
    nav = [{"label": lab, "n": ds.label_sets[ls][lab], "row": status[lab],
            "term": vocab.get((status[lab] or {}).get("term"), {}).get("name"),
            "url": here + "?" + urlencode({"labels": ls, "label": lab})} for lab in labels]
    return render(request, "cellportal/edit.html", {
        **_common(request), "ds": ds, "label_set": ls, "label_set_name": _label_name(ls), "label": label,
        "label_sets": [(k, _label_name(k), here + "?" + urlencode({"labels": k})) for k in ds.label_sets],
        "nav": nav, "current": current, "current_name": vocab.get(current.get("term"), {}).get("name"),
        "vocab_groups": groups, "candidates": candidates, "markers": shown,
        "errors": errors, "saved": request.GET.get("saved"), "path": atlas / "crosswalk" / f"{ds.id}.tsv",
        "curator": current.get("curator") if posted else request.COOKIES.get("curator", ""),
        "matches": atlas_edit.MATCH, "statuses": atlas_edit.STATUS, "n_cells": ds.label_sets[ls][label],
        "default_term": current.get("term") or (candidates[0]["term"] if candidates else ""),
        "default_match": current.get("match") or "exact",
        "default_status": (posted or {}).get("status") or "reviewed"})  # a curator saving a row reviews it
