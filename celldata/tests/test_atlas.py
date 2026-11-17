"""The atlas (celldata/src/celldata/atlas.py): the sources' checks, the release, and CAS out and back in."""
import json
import shutil

import duckdb
import pytest
import yaml

from celldata import atlas
from celldata.testdata import atlas_sources, data_root


@pytest.fixture(scope="module")
def root(tmp_path_factory):
    return data_root(tmp_path_factory.mktemp("atlas"))


@pytest.fixture
def sources(tmp_path):
    return atlas_sources(tmp_path / "atlas")


def q(sql):
    return duckdb.sql(sql).fetchall()


def test_release(root):
    rel = root / "atlas" / "0.1"
    m = json.loads((rel / "manifest.json").read_text())
    assert m["kind"] == "atlas" and m["datasets"] == {"test-export": "1", "test-sections": "1"}
    assert m["counts"]["terms"] == 6 and m["counts"]["mapped_labels"] == 7 and m["counts"]["reviewed"] == 1
    assert json.loads((root / "catalog.json").read_text())["atlas"] == [{"version": "0.1", "path": "atlas/0.1/"}]
    # the hierarchy: a lineage is level 1, its types level 2
    assert q(f"SELECT lineage, level FROM '{rel}/terms.parquet' WHERE id = 'ionocyte'") == [("epithelial-cell", 2)]
    assert q(f"SELECT n_cells FROM '{rel}/crosswalk.parquet' WHERE label = 'ionocyte'") == [(80,)]
    # computed markers: gene1 (1001) is planted in the ionocytes; muscle-cell gathers one cluster from each section
    assert ("1001",) in q(f"SELECT key FROM '{rel}/computed_markers.parquet' WHERE term = 'ionocyte'")
    shares = q(f"SELECT DISTINCT labels FROM '{rel}/computed_markers.parquet' WHERE term = 'muscle-cell'")
    assert shares == [(2,)]
    # uncertain mappings don't inform a term's markers
    assert q(f"SELECT count(*) FROM '{rel}/computed_markers.parquet' WHERE term = 'epithelial-cell'") == [(0,)]


def test_check_finds_errors(root, sources):
    assert atlas.check(atlas.load(sources), root)["errors"] == []
    voc = yaml.safe_load((sources / "celltypes.yaml").read_text())
    voc["terms"][0]["parent"] = "ionocyte"  # epithelial-cell -> ionocyte -> epithelial-cell: a loop
    voc["terms"].append({"id": "Bad Id", "name": "x", "parent": "nowhere", "cl": "CL:12", "status": "draft"})
    (sources / "celltypes.yaml").write_text(yaml.safe_dump(voc))
    with open(sources / "crosswalk" / "test-export.tsv", "a") as f:
        f.write("cell_type\tno such label\tno-term\tsame\tsuggested\t1001,notakey\t\t\t\t\n")
    with open(sources / "markers.tsv", "a") as f:
        f.write("t-cell\t1002\tgene2\t+\tlore\t\t\t\t\n")
    errors = "\n".join(atlas.check(atlas.load(sources), root)["errors"])
    for expected in ("parents loop", "ids are lower-case", "no term nowhere", "is not an CL id", "status must be",
                     "no such label", "no term no-term", "match must be", "notakey", "evidence must be", "needs a DOI"):
        assert expected in errors, expected


def test_cas_round_trip(root, sources):
    a = atlas.load(sources)
    cas = atlas.to_cas(a, root, "test-export")
    by_label = {x["cell_label"]: x for x in cas["annotations"]}
    assert cas["cellannotation_schema_version"] == atlas.CAS_VERSION and len(by_label) == 3
    io = by_label["ionocyte"]
    assert io["cell_ontology_term_id"] == "CL:0005006" and io["canonical_marker_genes"] == ["gene1"]
    assert io["marker_gene_evidence"] == ["gene1", "LOC100"] and io["rationale_dois"] == ["10.0000/test"]
    # a term without a CL link carries its nearest ancestor's, and its own name in author_annotation_fields
    pv = by_label["pavement cell"]
    assert pv["cell_ontology_term_id"] == "CL:0000066" and pv["author_annotation_fields"]["salmo_cells_term"] == "pavement-cell"
    rows, problems = atlas.from_cas(cas, a, root, "test-export", "CAS round trip")
    assert problems == []
    old = a["crosswalk"][a["crosswalk"]["dataset"] == "test-export"]
    cols = ["label_set", "label", "term", "match", "status", "markers"]
    assert rows[cols].sort_values("label").values.tolist() == old[cols].sort_values("label").values.tolist()


def test_cli_import_cas(root, sources, tmp_path):
    from celldata.cli import main
    cas = atlas.to_cas(atlas.load(sources), root, "test-export")
    cas["annotations"][0]["author_annotation_fields"] = {}  # an outside file: matched to a term by its CL id
    cas["annotations"][0]["cell_ontology_term_id"] = "CL:0000084"
    path = tmp_path / "in.cas.json"
    path.write_text(json.dumps(cas))
    shutil.copy(sources / "crosswalk" / "test-export.tsv", tmp_path / "before.tsv")
    main(["atlas", "import-cas", str(path), "--dataset", "test-export", "--atlas", str(sources), "--root", str(root)])
    x = atlas.load(sources)["crosswalk"]
    first = x[(x["dataset"] == "test-export") & (x["label"] == cas["annotations"][0]["cell_label"])].iloc[0]
    assert first["term"] == "t-cell" and first["match"] == "uncertain" and len(x[x["dataset"] == "test-export"]) == 3
