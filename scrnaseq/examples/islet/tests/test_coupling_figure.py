"""只检验冻结结果可视化边界；不将合成表通过等同真实分析通过。"""
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pandas as pd
from PIL import Image
import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import render_coupling as rendering
from make_fixture import make_fixture


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_renamed_groups_missingness_and_signed_native_outputs(tmp_path):
    tables = tmp_path / "input with spaces"
    make_fixture(tables)
    before = {p.name: rendering.sha256(p) for p in tables.glob("*.tsv")}
    result = tmp_path / "result"
    producer = tmp_path / "scripts/render_coupling.py"
    producer.parent.mkdir()
    shutil.copyfile(SCRIPTS / "render_coupling.py", producer)
    local = _load_module("local_renderer", producer)
    receipt = local.render_evidence(tables, result, control="Ref", case="Treat",
                                    data_kind="synthetic_fixture", stem="figure")
    assert receipt["parameters"]["control"] == "Ref"
    assert receipt["statistics_recomputed"] is False
    assert receipt["data_kind"] == "synthetic_fixture"
    assert receipt["width_mm"] == 183 and receipt["height_mm"] <= 240
    assert receipt["geometry"]["minimum_font_pt"] >= 7
    assert len(receipt["outputs"]) == 10
    assert before == {p.name: rendering.sha256(p) for p in tables.glob("*.tsv")}
    data = rendering.load_tables(tables, control="Ref", case="Treat", cell_type="beta",
                                program_ids=rendering.DEFAULT_PROGRAMS, genes=rendering.DEFAULT_GENES)
    assert data["contrasts"].query("gene == 'Atg7' and variant == 'depth_supported'").delta_detection_rate.isna().all()
    with Image.open(result / "plots/figure.png") as image:
        assert image.mode == "RGB" and abs(image.width - 2161) <= 1
    assert json.loads((result / "tables/render_receipt.json").read_text())["sources"]
    assert (result / "tables/render_receipt.json").read_bytes() == (result / "plots/figure.json").read_bytes()
    for comparison in receipt["atomic_composite_geometry"].values():
        assert comparison["match"] is True
        assert comparison["composite_sha256"] == comparison["atomic_sha256"]
        assert comparison["geometry"]["axes_size_mm"]
    validator = _load_module("figure_receipt_validator", SCRIPTS.parents[3] / "find_template.py")
    row = {"entrypoint": "scripts/render_coupling.py", "preview_data_kind": "synthetic_fixture"}
    assert validator.check_receipt(tmp_path, row, result / "plots")["status"] == "COMPLETED"
    source = tables / "coupling_gene_contrasts.tsv"
    source.write_text(source.read_text() + "\n")
    with pytest.raises(ValueError, match="hash"):
        validator.check_receipt(tmp_path, row, result / "plots")


def test_reject_unlabelled_replicate_pooling_and_mixed_score_scales(tmp_path):
    make_fixture(tmp_path)
    path = tmp_path / "coupling_cells.tsv"
    cells = pd.read_csv(path, sep="\t")
    cells.loc[0, "library_id"] = "independent_library"
    cells.to_csv(path, sep="\t", index=False)
    kwargs = dict(control="Ref", case="Treat", cell_type="beta",
                  program_ids=rendering.DEFAULT_PROGRAMS, genes=rendering.DEFAULT_GENES)
    with pytest.raises(ValueError, match="不合并重复文库"):
        rendering.load_tables(tmp_path, **kwargs)
    make_fixture(tmp_path)
    path = tmp_path / "coupling_program_contrasts.tsv"
    programs = pd.read_csv(path, sep="\t")
    programs.loc[0, "score_type"] = "mean_log1p_gene_summary"
    programs.to_csv(path, sep="\t", index=False)
    with pytest.raises(ValueError, match="不能混入"):
        rendering.load_tables(tmp_path, **kwargs)


def test_absent_gene_and_unsupported_variant_are_na_not_zero(tmp_path):
    make_fixture(tmp_path)
    data = rendering.load_tables(tmp_path, control="Ref", case="Treat", cell_type="beta",
                                program_ids=rendering.DEFAULT_PROGRAMS, genes=["NotMeasured", "Atg7"])
    assert pd.isna(rendering._one(data["summary"].query("gene == 'NotMeasured'"), "mean_log1p"))
    assert pd.isna(rendering._one(data["contrasts"].query("gene == 'Atg7' and variant == 'depth_supported'"), "delta_detection_rate"))
    assert not any("pvalue" in column.lower() for table in (data["summary"], data["contrasts"], data["programs"]) for column in table.columns)


def test_actual_geometry_changes_are_detected():
    import copy
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots()
    ax.plot([0, 1], [1, 2])
    dots = ax.scatter([.2, .7], [.4, .8], s=[10, 30])
    ax.text(.5, .5, "kept label")
    fig.canvas.draw()
    original = rendering.data_geometry(ax)
    assert rendering.compare_geometry(original, copy.deepcopy(original))["match"]
    dots.set_offsets([[.2, .4], [.7, .9]])
    fig.canvas.draw()
    with pytest.raises(ValueError, match="几何不一致"):
        rendering.compare_geometry(original, rendering.data_geometry(ax))
    ax.texts[0].set_text("changed label")
    assert rendering.data_geometry(ax)["texts"] != original["texts"]
    plt.close(fig)
