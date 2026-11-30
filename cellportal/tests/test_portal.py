import json
import re

from django.conf import settings
from django.test import override_settings

from celldata.testdata import ens
from cellportal import data


def page(client, url, status=200):
    r = client.get(url)
    assert r.status_code == status, (url, r.status_code)
    return r.content.decode() if not getattr(r, "streaming", False) else b"".join(r.streaming_content)


def config(html):
    m = re.search(r'<script id="explorer-config" type="application/json">(.*?)</script>', html, re.S)
    return json.loads(m.group(1))


def test_home_and_health(client):
    html = page(client, "/cells/")
    assert "Test export" in html and "Test sections" in html and "nuclei" in html
    assert page(client, "/cells/health/").startswith("ok: 2 dataset versions")


def test_dataset_page(client):
    html = page(client, "/cells/datasets/test-export/")
    assert "Explore the cells" in html and "pavement cell" in html and "T1FW" in html
    assert "doi:10.0000/test" in html and "download/test-export.h5ad" in html
    assert 'href="/cells/explore/test-export/1/?hl=ionocyte"' in html  # a cell type opens the explorer on its cells
    assert "sc-project" not in html  # no project, no banner
    part = page(client, "/cells/datasets/test-export/1/markers/?labels=cell_type&label=ionocyte")
    assert 'href="/cells/genes/1001/"' in part  # gene1 is the ionocytes' planted marker
    page(client, "/cells/datasets/nope/1/", 404)
    html = page(client, "/cells/datasets/test-sections/1/")  # each section opens on its tissue
    assert 'href="/cells/explore/test-sections/1/?section=body1"' in html and "Explore the tissue" in html
    assert 'src="/cells/data/datasets/test-sections/1/spatial/body1/tissue_lowres_image.png"' in html
    # its project's banner (logo, name, what is to come), its summary up front, and nothing "to confirm" on show
    assert 'src="/cells/data/projects/test-project/logo.png"' in html and "TESTPROJECT" in html and "Its main dataset" in html
    assert "Two test sections.</p>" in html and "With more about them." in html
    assert "<span>to confirm</span>" not in html and "Still to be confirmed: stage" in html


def test_gene_search(client):
    for q in ("vgll3", "VGLL3", "LOC100", "100", ens(1)):
        r = client.get("/cells/genes/", {"q": q, "go": "1"})
        assert r.status_code in (200, 302)
        assert ("/cells/genes/100/" in r.get("Location", "")) or ">vgll3<" in r.content.decode(), q
    html = page(client, "/cells/genes/?q=atp1a1a")  # a zebrafish ortholog's name, by prefix
    assert 'href="/cells/genes/1000/"' in html
    assert "No gene matches" in page(client, "/cells/genes/?q=zzzz")


def test_gene_page_with_its_copy(client):
    html = page(client, "/cells/genes/100/")
    assert 'href="/cells/genes/200/"' in html and "AORe" in html  # the Ss4R copy, LOC200
    # one small dot plot per dataset on a shared scale, their legend once, and a copy-against-copy scatter each
    assert html.count('<section class="sc-figure"') == 2 and html.count("share of cells expressing") == 1
    assert "Test export</a></h3>" in html and "Test sections" in html
    part = page(client, "/cells/genes/100/in/test-export/1/")
    assert "By timepoint" in part and "T8FW" in part and "Pseudobulk by sample" in part
    part = page(client, "/cells/genes/100/in/test-sections/1/?condition=region")
    assert "By region" in part
    page(client, f"/cells/genes/{ens(4)}/in/test-export/1/", 404)  # an Ensembl-only gene the export doesn't have
    html = page(client, f"/cells/genes/{ens(4)}/")  # ... but the sections do, on the tissue too
    assert "Test sections" in html and f'?gene={ens(4)}">' in html and "See it on the tissue" in html


def test_pseudobulk_cpm(root):
    ds = data.dataset("test-export")
    rows = data.pseudobulk(ds, "LOC100", "100", "cell_type")
    r = next(r for r in rows if r["sample"] == "T1_A1" and r["label"] == "ionocyte")
    assert r["n_cells"] == 20 and r["timepoint"] == "T1FW"
    assert abs(r["log2cpm"] - __import__("math").log2(r["count"] * 1e6 / r["total_counts"] + 1)) < 1e-9


def test_explorer_config(client):
    cfg = config(page(client, "/cells/explore/test-export/1/?gene=200&gene2=100&hl=ionocyte"))
    assert cfg["store"] == "/cells/data/datasets/test-export/1/cells.zarr/"
    assert cfg["primary"] == "cell_type" and cfg["dataset"]["units"] == "nuclei"
    cols = {c["name"]: c for c in cfg["columns"]}
    assert cols["cell_type"]["categories"] == ["pavement cell", "ionocyte", "T cell"]
    assert cols["timepoint"]["ordinal"] is True and cols["sample"]["kind"] == "sample"
    assert cfg["initial"]["gene"]["feature_id"] == "LOC200" and cfg["initial"]["highlight"] == ["ionocyte"]
    assert len(cfg["palette"]["categorical"]) == 8 and cfg["palette"]["scatter_max"] == 3
    assert config(page(client, "/cells/explore/test-export/1/"))["initial"]["highlight"] is None  # the default ones
    assert config(page(client, "/cells/explore/test-export/1/?hl="))["initial"]["highlight"] == []  # none, as asked
    assert 'role="search"' not in page(client, "/cells/explore/test-export/1/")  # its own gene box is the one there
    cfg = config(page(client, "/cells/explore/test-sections/1/?beside=umap&section=body1&img=30"))
    assert [e["name"] for e in cfg["embeddings"]] == ["spatial", "umap"]  # a spatial dataset opens on its tissue
    emb = {e["name"]: e for e in cfg["embeddings"]}
    assert emb["spatial"]["facet"] == "section" and emb["umap"]["facet"] == "section"  # Space Ranger's own UMAPs
    assert emb["spatial"]["scale"] == {"head1": 0.5, "body1": 0.5}  # micrometres per pixel: one scale for all
    img = cfg["spatial"]["body1"]["image"]
    assert img["url"] == "/cells/data/datasets/test-sections/1/spatial/body1/tissue_hires_image.png"
    assert img["small"].endswith("/spatial/body1/tissue_lowres_image.png") and img["width"] == 4.0
    assert (cfg["initial"]["beside"], cfg["initial"]["section"], cfg["initial"]["image"]) == ("umap", "body1", 0.3)
    assert cfg["primary"] == "spaceranger_graphclust" and "manual" in {c["name"] for c in cfg["columns"]}
    assert client.get("/cells/explore/test-export/").status_code == 302


def test_feature_api(client):
    got = json.loads(page(client, "/cells/api/datasets/test-export/1/features/?q=vgll3"))["features"]
    assert got[0]["feature_id"] == "LOC100" and got[0]["web_index"] >= 0
    got = json.loads(page(client, "/cells/api/datasets/test-export/1/features/?genes=vgll3%0AVGLL3%0Anotagene"))
    assert [f["feature_id"] for f in got["features"]] == ["LOC100", "LOC100"] and got["missing"] == ["notagene"]
    got = json.loads(page(client, "/cells/api/datasets/test-export/1/features/?q=mystery"))["features"]
    assert got and got[0]["key"] is None  # unmapped, but found by its own name
    assert json.loads(page(client, "/cells/api/genes/?q=vgll3"))["genes"][0]["key"] == "100"


def test_data_files(client, root):
    body = page(client, "/cells/data/datasets/test-export/1/cells.zarr/.zmetadata")
    assert b'"X/.zarray"' in body
    page(client, "/cells/data/../catalog.json", 404)
    page(client, "/cells/data/%2e%2e/%2e%2e/etc/passwd", 404)
    settings.CELLPORTAL_SERVE_DATA = False
    try:
        page(client, "/cells/data/catalog.json", 404)
    finally:
        settings.CELLPORTAL_SERVE_DATA = True


def test_beside_salmobase(client):
    """On salmobase's host (docs/SALMOBASE.md): our pages may be framed by the same site only, browsers don't guess
    content types, and the public pages set no cookie (the editor's has a name and path of our own: test_atlas_editor)."""
    r = client.get("/cells/")
    assert r["X-Frame-Options"] == "SAMEORIGIN" and r["X-Content-Type-Options"] == "nosniff" and not r.cookies


def test_container_serves_its_static_files(client, tmp_path):
    """The Docker image (deploy/Dockerfile) serves the static files it collected, under /cells/static/: behind
    salmobase's Apache, which can't see them. Elsewhere it doesn't (runserver or a web server does)."""
    import importlib
    from django.urls import clear_url_caches
    from cellsite import urls
    (tmp_path / "cellportal").mkdir()
    (tmp_path / "cellportal" / "style.css").write_text("/* collected */")
    try:
        for serve, status in ((True, 200), (False, 404)):
            with override_settings(DEBUG=False, CELLPORTAL_SERVE_STATIC=serve, STATIC_ROOT=str(tmp_path)):
                importlib.reload(urls)
                clear_url_caches()
                body = page(client, "/cells/static/cellportal/style.css", status)
                assert status == 404 or body == b"/* collected */"
    finally:
        importlib.reload(urls)
        clear_url_caches()


def test_cell_types(client):
    html = page(client, "/cells/celltypes/")
    assert 'href="/cells/celltypes/ionocyte/"' in html and "CL:0005006" in html
    assert html.index("epithelial cell") < html.index("ionocyte") < html.index("hematopoietic cell")  # the tree's order
    html = page(client, "/cells/celltypes/ionocyte/")
    assert "chloride cell" in html and "ZFA:0005323" in html and "Test export" in html
    assert 'href="/cells/genes/1001/"' in html and "doi:10.0000/test" in html  # evidence, curated marker, reference
    assert "suggested" in html and "teleost literature" in html
    assert "?colour=cell_type&amp;hl=ionocyte" in html  # the label, highlighted in the explorer
    html = page(client, "/cells/celltypes/epithelial-cell/")  # a lineage gathers the labels of the terms below it
    assert "pavement cell" in html and "ionocyte" in html
    assert "head1:2" not in html  # an uncertain mapping is the curators' note: the pages don't show it
    html = page(client, "/cells/celltypes/muscle-cell/")  # a section's cluster opens on its section's tissue
    assert "head1:1" in html and "section=head1" in html
    page(client, "/cells/celltypes/nope/", 404)
    assert 'href="/cells/celltypes/t-cell/"' in page(client, "/cells/datasets/test-export/1/")  # the composition table


def test_explorer_atlas_columns(client):
    cfg = config(page(client, "/cells/explore/test-export/1/"))
    cols = {c["name"]: c for c in cfg["columns"]}
    assert cols["atlas_term"]["from"] == "cell_type" and cols["atlas_term"]["map"]["ionocyte"] == "ionocyte"
    assert cols["atlas_lineage"]["categories"] == ["epithelial cell", "hematopoietic cell"]


def test_atlas_editor(client, root, tmp_path, monkeypatch):
    from celldata.testdata import atlas_sources
    page(client, "/cells/edit/test-export/1/", 404)  # off unless the portal runs with --edit
    assert "Edit the atlas mappings" not in page(client, "/cells/datasets/test-export/1/")
    atlas = atlas_sources(tmp_path / "atlas")
    monkeypatch.setattr(settings, "CELLPORTAL_ATLAS_DIR", str(atlas))
    assert "Edit the atlas mappings" in page(client, "/cells/datasets/test-export/1/")
    html = page(client, "/cells/edit/test-export/1/?labels=cell_type&label=ionocyte")
    assert 'data-pick value="ionocyte"' in html  # the ionocytes' planted gene1 is a computed marker of ionocyte
    assert 'name="markers" value="1001"' in html and "Now: <strong>ionocyte</strong>" in html
    url = "/cells/edit/test-export/1/?labels=cell_type&label=ionocyte"
    csrf = client.get(url).cookies["cellportal_csrftoken"]  # its own name and path: salmobase's csrftoken is not ours
    assert csrf["path"] == "/cells/"
    form = {"term": "t-cell", "match": "uncertain", "status": "reviewed", "markers": ["1001", "notakey"],
            "rationale": "a test\twith a tab", "source": "here", "curator": "Tester"}
    r = client.post(url, form)
    assert r.status_code == 302 and "saved=ionocyte" in r["Location"] and r.cookies["curator"].value == "Tester"
    text = (atlas / "crosswalk" / "test-export.tsv").read_text()
    assert text.startswith("# the test export's labels")  # the header comment is kept
    row = next(x for x in text.splitlines() if x.startswith("cell_type\tionocyte\t")).split("\t")
    assert row[2:6] == ["t-cell", "uncertain", "reviewed", "1001"] and row[6] == "a test with a tab" and row[8] == "Tester"
    assert text.count("\n") == 5  # the comment, the header and the three rows: replaced in place, not added
    r = client.post(url, {**form, "rationale": ""})  # refused: no rationale, and the file is unchanged
    assert r.status_code == 200 and "say why" in r.content.decode()
    assert (atlas / "crosswalk" / "test-export.tsv").read_text() == text
    from django.test import Client
    assert Client(enforce_csrf_checks=True).post(url, form).status_code == 403  # a form from another site


def test_home_examples_and_thumbnails(client, monkeypatch):
    from cellportal import views
    monkeypatch.setattr(views, "EXAMPLES", [("Ionocytes", "gene1 marks them", "test-export", {"gene": "1001"}),
                                            ("Unpublished", "dropped", "no-such-dataset", {"gene": "1"}),
                                            ("On the tissue", "its project's example", "test-sections", {"gene": ens(4)}),
                                            ("vgll3", "a gene's page", None, "100")])
    html = page(client, "/cells/")
    assert 'href="/cells/explore/test-export/1/?gene=1001"' in html and "Unpublished" not in html
    # the featured project's box (G, 2026-11-30): its label above it; its logo, one link to its page (About, beside its
    # name), its tissue beside a place for its single cells while they are to come, a button under each, its example
    block = html[html.index('class="sc-featured"'):html.index('sc-datasets-head')]
    assert block.index("Featured project") < block.index('class="sc-feature"')
    assert "TESTPROJECT" in block and "/data/projects/test-project/logo.png" in block and "Its main dataset" in block
    assert block.count('href="/cells/projects/test-project/"') == 1 and "About the project" in block
    assert f"/cells/explore/test-sections/1/?gene={ens(4)}" in block and "Explore the tissue</a>" in block
    assert 'src="/cells/datasets/test-sections/1/thumb.svg?v=' in block  # its first section's tissue
    assert 'aria-disabled="true"' in block and "Explore the single cells" in block
    # the datasets in groups: the featured project's group first (its upcoming dataset as a card in it), then by tissue
    groups = html[html.index('class="sc-groups"'):]
    assert groups.index('id="g-development"') < groups.index("Test sections</a></h3>") < groups.index("Its main dataset") \
        < groups.index('id="g-gill"') < groups.index("Test export</a></h3>")
    assert 'href="#g-development"' in html and 'href="#g-gill"' in html  # the by-tissue bars lead to them
    assert 'href="/cells/genes/100/"' in html
    # one place to search for genes: the top bar's box, on every page but the explorer (G, 2026-11-29)
    assert html.count('role="search"') == 1 and 'name="q"' in html
    assert 'src="/cells/datasets/test-export/1/thumb.svg?v=' in html and "curated markers" in html
    r = client.get("/cells/datasets/test-export/1/thumb.svg")
    assert r.status_code == 200 and r["Content-Type"] == "image/svg+xml"
    assert r.content.decode().count("h0") == 240  # one dot per cell (under 2,500 cells: every one)
    assert r.content.decode().count("<path") == 1  # three cell types or fewer: nothing to pick out, one colour
    r = client.get("/cells/datasets/test-sections/1/thumb.svg")  # a spatial dataset: its first section's tissue
    assert r.status_code == 302 and r["Location"].endswith("/spatial/head1/tissue_lowres_image.png")


def test_markers_page_and_label_markers(client):
    html = page(client, "/cells/markers/")
    assert 'id="ionocyte"' in html and 'href="/cells/genes/1001/"' in html and "https://doi.org/10.0000/test" in html
    j = json.loads(page(client, "/cells/api/datasets/test-export/1/markers/?labels=cell_type&label=ionocyte"))
    assert j["features"][0]["key"] == "1001" and j["features"][0]["web_index"] >= 0  # gene1, the planted marker
    assert json.loads(page(client, "/cells/api/datasets/test-export/1/markers/?labels=cell_type&label=nope"))["features"] == []
    part = page(client, "/cells/datasets/test-export/1/markers/?labels=cell_type&label=ionocyte")
    assert 'value="pavement cell"' in part and "{'" not in part  # the menu lists the labels, not the label sets


def test_gene_page_leads_with_its_cell_types(client):
    html = page(client, "/cells/genes/1001/")
    assert "Where it is expressed most" in html and "?gene=1001&amp;hl=ionocyte" in html
    html = page(client, "/cells/celltypes/ionocyte/")  # "see them": one explorer link per dataset
    assert html.count("sc-try-chip") == 1


def test_unmapped_feature_by_id(root):
    ds = data.dataset("test-export")
    f = data.best_feature(ds, "mystery")  # no gene key: found by its feature ID (a virus's genes are such features)
    assert f["feature_id"] == "mystery" and f["key"] is None
    st = data.stats(ds, ["mystery"], ["mystery"], "cell_type")  # and its expression, though it has no key
    assert st and all(k[0] == "mystery" for k in st)


def test_project_page_and_not_found(client):
    html = page(client, "/cells/projects/test-project/")
    assert "A project to test with" in html and "Test sections" in html and "https://example.org/project" in html
    assert "Its main dataset" in html and "coming" in html
    page(client, "/cells/projects/nope/", 404)
    with override_settings(DEBUG=False):  # as served: the 404 page keeps the navigation
        html = page(client, "/cells/no/such/page/", 404)
    assert "Nothing here" in html and 'href="/cells/celltypes/"' in html


def test_share_your_data(client):
    html = page(client, "/cells/share/")
    assert "Raw counts" in html and ".h5ad" in html and "Space Ranger" in html
    assert 'class="sc-help-nav"' in html and 'href="#send"' in html  # a Help page, in its contents box
    assert 'href="/cells/share/"' in page(client, "/cells/help/") and 'href="/cells/share/"' in page(client, "/cells/")


def test_help_pages(client):
    # Help (G, 2026-11-29: as salmo-snp's): every page lists the others, and the open one's sections
    pages = {"/cells/help/": "Getting started", "/cells/help/explore/": "Exploring a dataset", "/cells/help/genes/": "Genes",
             "/cells/help/atlas/": "Cell types and markers", "/cells/help/data/": "Data and citing"}
    for url, title in pages.items():
        html = page(client, url)
        assert f"<h1>{title}</h1>" in html and html.count('aria-current="page"') == 2  # the page, and Help in the top bar
        assert all(f'href="{u}"' in html for u in pages) and 'href="/cells/share/"' in html
    html = page(client, "/cells/help/")
    assert 'href="#words"' in html and 'href="#gene"' not in html  # its own sections only
    assert html.count('class="sc-sw"') == 5  # the colour key: three cell types and the rest, not detected
    data = page(client, "/cells/help/data/")
    assert 'id="cite"' in data and 'id="releases"' in data and "test-export" in data
    assert 'href="/cells/help/data/#cite"' in data  # the footer's How to cite
    page(client, "/cells/help/nothing/", 404)
    r = client.get("/cells/about/")  # the old About page
    assert r.status_code == 301 and r["Location"] == "/cells/help/"


def test_shelves_fill_rows_of_four():
    from cellportal.views import _pack
    group = lambda name, n, soon=0: {"name": name, "datasets": [None] * n, "upcoming": [None] * soon}  # noqa: E731
    groups = [group("Embryogenesis", 1, 1), group("Gill", 1), group("Head kidney", 3), group("Liver", 1), group("Spleen", 1)]
    assert [g["name"] for g in _pack(groups)] == ["Embryogenesis", "Gill", "Liver", "Head kidney", "Spleen"]
    assert _pack([]) == []


def test_page_colours_pass_contrast():
    from cellportal import palette as P
    # text: the orange of buttons and links, muted text, the footer's (on grey-50) and hovered rows' (grey-100)
    for fg, bg in [(P.ACCENT_STRONG, P.WHITE), (P.LINK, P.WHITE), (P.MUTED, P.WHITE), (P.ACCENT_STRONG, P.GREY[50]),
                   (P.INK_2, P.GREY[100]), (P.INK, P.GREY[100])]:
        assert P.contrast(fg, bg) >= 4.5, (fg, bg)
    assert P.contrast(P.ACCENT, P.WHITE) >= 3  # marks: the focus ring, the current page's underline, link underlines
    assert P.text_on(P.ACCENT_STRONG) == "#ffffff" and P.text_on(P.WHITE) == P.INK
