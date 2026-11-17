"""The portal's pages. Everything is read from the data root (data.py); the explorer's per-cell values are fetched by
the browser from the datasets' cells.zarr (static/cellportal/zarr.js)."""
import mimetypes
import re
from urllib.parse import urlencode

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.safestring import mark_safe

from . import __version__, data, palette, svg


def _ds(id, version=None):
    ds = data.dataset(id, version)
    if ds is None:
        raise Http404("no such dataset")
    return ds


def _label_name(name):
    return {"spaceranger_graphclust": "Space Ranger graph clusters", "author_clusters": "authors' clusters",
            "cell_type": "cell types"}.get(name, name.replace("_", " "))


def _common(request):
    return {"portal_version": __version__}


def home(request):
    ds = data.datasets()
    return render(request, "cellportal/home.html", {
        **_common(request), "datasets": ds, "n_cells": sum(d.manifest["counts"]["cells"] for d in ds),
        "genes": (data.catalog().get("genes") or [{}])[-1].get("version")})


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
    first = next(iter(ds.label_sets.get(ls, {})), None) if ls else None
    explore = reverse("cellportal:explorer", args=[ds.id, ds.version])
    beside = f"&beside={ds.manifest['embeddings'][0]}" if ds.manifest["embeddings"] else ""
    sections = [{"name": s, "cells": v["cells"], "explore": f"{explore}?emb=spatial&section={s}{beside}",
                 "thumb": ds.url + (v["image"].get("small") or v["image"]["file"]) if v.get("image") else None}
                for s, v in ((ds.manifest.get("spatial") or {}).get("sections") or {}).items()]
    return render(request, "cellportal/dataset.html", {
        **_common(request), "ds": ds, "label_set": ls, "label_set_name": _label_name(ls or ""),
        "label_sets": [(k, _label_name(k)) for k in ds.label_sets], "design": design, "samples": samples,
        "composition": comp_rows, "versions": data.versions(ds.id), "downloads": data.downloads(ds),
        "markers": data.markers(ds, ls, first) if first else [], "marker_label": first,
        "explore_url": explore, "sections": sections, "mapped": bool(terms),
    })


def dataset_markers(request, id, version):
    ds = _ds(id, version)
    ls = request.GET.get("labels") if request.GET.get("labels") in ds.label_sets else ds.primary
    lab = request.GET.get("label") if request.GET.get("label") in ds.label_sets.get(ls, {}) else next(iter(ds.label_sets[ls]))
    return render(request, "cellportal/_markers.html", {"ds": ds, "label_set": ls, "marker_label": lab,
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
    embeddings = [{"name": e, "path": f"obsm/X_{e}", "title": e.upper() + (" (each section its own)" if facets.get(e) else ""),
                   "facet": facets.get(e)} for e in ds.manifest["embeddings"]]
    if sections:
        # micrometres per coordinate unit, so that every section is drawn at the same scale (and with a scale bar)
        um = {s: v.get("microns_per_unit") for s, v in secs.items()}
        embeddings.append({"name": "spatial", "path": "obsm/spatial", "title": "on the tissue", "flip_y": True,
                           "facet": "section", "scale": um if all(um.values()) else None})
    spatial = {s: {"um": v.get("microns_per_unit"), "image": _tissue_image(ds, v.get("image"))} for s, v in secs.items()}
    try:
        image = min(1.0, max(0.0, float(request.GET["img"]) / 100)) if "img" in request.GET else None
    except ValueError:
        image = None
    initial = {"colour": request.GET.get("colour") or "", "split": request.GET.get("split") or "",
               "embedding": request.GET.get("emb") or "", "highlight": request.GET.getlist("hl"),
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
        "api": reverse("cellportal:api_dataset_genes", args=[ds.id, ds.version]),
        "gene_page": reverse("cellportal:gene", args=["KEY"]),
    }
    return render(request, "cellportal/explorer.html", {**_common(request), "ds": ds, "config": config})


def gene_search(request):
    q = request.GET.get("q", "").strip()
    rows = data.search_genes(q, limit=50) if q else []
    exact = [r for r in rows if r["rank"] <= 1]
    if len(exact) == 1 and (len(rows) == 1 or request.GET.get("go")):
        return redirect("cellportal:gene", key=exact[0]["key"])
    return render(request, "cellportal/genes.html", {**_common(request), "q": q, "rows": rows})


MAX_ROWS = 24  # labels per dataset in the gene page's dot plot; the table view has them all


def _atlas(keys, labels):
    """The atlas dot plot over every (latest) dataset where any of `keys` is detected: rows = the dataset's primary
    labels (the MAX_ROWS expressing the genes most, in the label set's order, when there are more), columns = the
    keys. Returns (svg, table rows, per-dataset feature map)."""
    groups, cells, table, per_ds = [], {}, [], []
    for ds in data.datasets():
        if not ds.primary:
            continue
        feats = {k: data.best_feature(ds, k) for k in keys}
        if not any(feats.values()):
            continue
        fids = [f["feature_id"] for f in feats.values() if f]
        st = data.stats(ds, fids, [k for k in keys if feats[k]], ds.primary)
        rows = [{"label": lab, "n": n} for lab, n in ds.label_sets[ds.primary].items() if n]
        top = lambda r: max((st.get((f["feature_id"], r["label"], "")) or (0,))[0] for f in feats.values() if f)  # noqa: E731
        shown = set(sorted((r["label"] for r in rows), key=lambda lab: -top({"label": lab}))[:MAX_ROWS])
        plotted = [r for r in rows if r["label"] in shown]
        gi = len(groups)
        hidden = len(rows) - len(plotted)
        groups.append({"name": f"{ds.meta.get('title')} · {_label_name(ds.primary)}", "rows": plotted,
                       "note": f"{hidden} more labels, with less expression, are in the table" if hidden else ""})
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
    if not groups:
        return None, [], []
    plot = svg.dotplot(groups, labels, lambda g, r, c: cells.get((g, r, c)), "Expression across datasets")
    return mark_safe(plot), table, per_ds


def gene_page(request, key):
    g = data.gene(key)
    copies = (g or {}).get("ohnologs", [])
    keys = [key] + [c["key"] for c in copies]
    labels = [(g or {}).get("display") or key] + [c["display"] for c in copies]
    plot, table, per_ds = _atlas(keys, labels)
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
        on_tissue = (explore + "&emb=spatial" + (f"&beside={p['ds'].manifest['embeddings'][0]}" if p["ds"].manifest["embeddings"] else "")
                     if (p["ds"].manifest.get("spatial") or {}).get("sections") else None)
        sections.append({"ds": p["ds"], "feature": p["features"][key], "explore": explore, "on_tissue": on_tissue,
                         "url": reverse("cellportal:gene_dataset", args=[key, p["ds"].id, p["ds"].version])})
    return render(request, "cellportal/gene.html", {
        **_common(request), "key": key, "g": g, "copies": copies, "labels": labels, "atlas": plot, "table": table,
        "pairs": pairs, "sections": sections, "missing": not per_ds})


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


def about(request):
    return render(request, "cellportal/about.html", {**_common(request), "catalog": data.catalog()})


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

    def walk(t, depth):
        tree.append({**rows[t], "depth": depth, "links": _term_links(rows[t])})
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
            q |= {"emb": "spatial", "section": r["label"].split(":")[0]}
            if ds.manifest["embeddings"]:
                q["beside"] = ds.manifest["embeddings"][0]
        r["explore"] = reverse("cellportal:explorer", args=[r["dataset"], r["version"]]) + "?" + urlencode(q)
        r["page"] = reverse("cellportal:dataset", args=[r["dataset"], r["version"]])
    curated = data.curated_markers(ids)
    dois = sorted({d for r in labels for d in re.findall(r"10\.\d{4,9}/[^\s);,]+", r["source"] + " " + r["rationale"])}
                  | {r["doi"] for r in curated})
    return render(request, "cellportal/celltype.html", {
        **_common(request), "t": t, "chain": chain, "links": _term_links(t),
        "children": [rows[c] for c in t["children"]], "labels": labels, "curated": curated,
        "computed": data.computed_markers(term), "dois": dois, "atlas": data.atlas_manifest(),
        "synonyms": [s for s in (t["synonyms"] or "").split(", ") if s]})
