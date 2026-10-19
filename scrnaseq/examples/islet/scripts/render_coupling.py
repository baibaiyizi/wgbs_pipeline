"""从冻结的单细胞结果表绘制紧凑胰岛证据图；不重新评分或检验。"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import Normalize
from matplotlib.text import Text
import numpy as np
import pandas as pd
from PIL import Image

DEFAULT_PROGRAMS = ["PHYS_pdh", "PHYS_katp_calcium", "PHYS_exocytosis",
                    "PHYS_beta_identity", "PHYS_autophagy"]
DEFAULT_GENES = ["Gck", "Slc2a2", "Mpc1", "Mpc2", "Pdha1", "Pcx", "Abcc8",
                 "Kcnj11", "Cacna1d", "Snap25", "Mafa", "Atg7"]
VARIANTS = ("raw", "state_standardized", "depth_supported")
VARIANT_LABELS = {"raw": "Raw", "state_standardized": "State weighted",
                  "depth_supported": "State + depth"}
VARIANT_COLORS = ("#374151", "#5F8FB3", "#CE7C8E")
FONT = "Liberation Sans"
DPI = 300


def sha256(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def apply_style():
    """复用中心库的最终尺寸、字体和线宽规范；不在导出后缩字。"""
    font_manager.findfont(FONT, fallback_to_default=False)
    matplotlib.rcParams.update({"font.family": FONT, "font.size": 8,
        "axes.titlesize": 8, "axes.labelsize": 8, "xtick.labelsize": 7,
        "ytick.labelsize": 7, "legend.fontsize": 7, "legend.frameon": False,
        "axes.linewidth": .35 * 72 / 25.4, "lines.linewidth": .35 * 72 / 25.4,
        "axes.spines.top": False, "axes.spines.right": False,
        "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": DPI,
        "figure.facecolor": "white", "axes.facecolor": "white"})


def _read(path, columns, key):
    table = pd.read_csv(path, sep="\t", dtype={"cluster": str})
    missing = set(columns) - set(table.columns)
    if missing:
        raise ValueError(f"{path.name}: 缺少列 {sorted(missing)}")
    if table.duplicated(key).any():
        raise ValueError(f"{path.name}: 非唯一行键 {key}")
    return table


def load_tables(tables_dir, *, control, case, cell_type, program_ids, genes):
    """严格读取四个表，保留缺测；不从不存在的模式复制原始效应。"""
    if control == case:
        raise ValueError("case 与 control 必须不同")
    root = Path(tables_dir)
    paths = {name: root / f"coupling_{name}.tsv" for name in
             ("program_contrasts", "gene_summary", "gene_contrasts", "cells")}
    programs = _read(paths["program_contrasts"], ["variant", "cell_type", "cluster",
        "program_id", "program_label", "case", "control", "delta_mean_score", "status"],
        ["variant", "cell_type", "cluster", "program_id", "case", "control"])
    summary = _read(paths["gene_summary"], ["variant", "cell_type", "cluster", "gene",
        "condition", "library_id", "mean_log1p", "detection_rate", "status"],
        ["variant", "cell_type", "cluster", "gene", "condition", "library_id"])
    contrasts = _read(paths["gene_contrasts"], ["variant", "cell_type", "cluster",
        "gene", "case", "control", "delta_detection_rate", "status"],
        ["variant", "cell_type", "cluster", "gene", "case", "control"])
    cells = _read(paths["cells"], ["cell_id", "condition", "library_id", "cluster"],
                  ["library_id", "cell_id"])
    if "cell_type" in cells:
        cells = cells.loc[cells.cell_type.eq(cell_type)].copy()
    if not {control, case} <= set(cells.condition):
        raise ValueError("细胞表不包含指定的两个组")
    cells = cells.loc[cells.condition.isin([control, case])].copy()
    # 这个示例展示单文库描述；多个文库不能在绘图层偷偷合并成生物重复均值。
    if cells.groupby("condition").library_id.nunique().gt(1).any():
        raise ValueError("该单文库描述图不合并重复文库；请使用上游供体级估计模板")
    def selected(frame):
        return frame.loc[frame.cell_type.eq(cell_type) & frame.cluster.eq("all")].copy()
    programs = selected(programs)
    programs = programs.loc[programs.case.eq(case) & programs.control.eq(control)]
    summary = selected(summary)
    summary = summary.loc[summary.condition.isin([control, case])]
    contrasts = selected(contrasts)
    contrasts = contrasts.loc[contrasts.case.eq(case) & contrasts.control.eq(control)]
    if programs.empty or summary.empty or contrasts.empty:
        raise ValueError("指定细胞类型、组别或cluster=all没有结果；不能静默生成空图")
    if "score_type" in programs:
        scored = programs.loc[programs.program_id.isin(program_ids), "score_type"].dropna()
        if scored.str.contains("mean_log1p").any():
            raise ValueError("程序score轴不能混入小基因集的mean_log1p表达摘要")
    if len(program_ids) > 8 or len(genes) > 14:
        raise ValueError("紧凑图最多8程序、14基因；完整结果需另画全量图")
    if not program_ids or not genes or len(set(program_ids)) != len(program_ids) or len(set(genes)) != len(genes):
        raise ValueError("程序和基因列表必须非空且无重复")
    for column in ("mean_log1p", "detection_rate"):
        summary[column] = pd.to_numeric(summary[column], errors="raise")
    if summary.detection_rate.dropna().lt(0).any() or summary.detection_rate.dropna().gt(1).any():
        raise ValueError("detection_rate 必须是0至1的比例")
    return {"programs": programs, "summary": summary, "contrasts": contrasts,
            "cells": cells, "paths": paths, "control": control, "case": case,
            "cell_type": cell_type, "program_ids": list(program_ids), "genes": list(genes)}


def _one(frame, column):
    if len(frame) > 1:
        raise ValueError("绘图单元有多行；请在上游定义估计单位")
    return float(frame.iloc[0][column]) if len(frame) else np.nan


def draw_programs(ax, data):
    source = data["programs"].loc[data["programs"].variant.eq("raw")]
    labels, values = [], []
    for program in data["program_ids"]:
        rows = source.loc[source.program_id.eq(program)]
        labels.append(str(rows.iloc[0].program_label) if len(rows) else program)
        values.append(_one(rows, "delta_mean_score"))
    y = np.arange(len(values))
    colors = ["#CE7C8E" if x >= 0 else "#5F8FB3" for x in values]
    ax.axvline(0, color="#B7BEC6", lw=.7, zorder=0)
    for i, value in enumerate(values):
        if np.isfinite(value):
            ax.plot([0, value], [i, i], color=colors[i], lw=1.1)
            ax.scatter(value, i, color=colors[i], s=26, zorder=3)
        else:
            ax.text(.02, i, "NA", transform=ax.get_yaxis_transform(), va="center", fontsize=7)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlabel(f"Score difference ({data['case']} - {data['control']})")
    ax.set_title("Functional programs", loc="left", pad=8)
    ax.margins(y=.16, x=.18)


def state_composition(data):
    table = data["cells"].groupby(["condition", "cluster"], observed=True).size().rename("n_cells").reset_index()
    table["fraction"] = table.n_cells / table.groupby("condition").n_cells.transform("sum")
    return table


def draw_states(ax, data):
    table = state_composition(data)
    states = sorted(table.cluster.unique(), key=lambda value: (not str(value).isdigit(), str(value)))
    palette = plt.get_cmap("viridis")(np.linspace(.15, .85, len(states)))
    for i, condition in enumerate((data["control"], data["case"])):
        left = 0
        for state, color in zip(states, palette):
            row = table.loc[table.condition.eq(condition) & table.cluster.eq(state)]
            width = _one(row, "fraction") if len(row) else 0
            ax.barh(i, width, left=left, height=.48, color=color, edgecolor="white", lw=.5,
                    label=f"State {state}" if i == 0 else None)
            if width > .13:
                ax.text(left + width / 2, i, f"{100 * width:.0f}%", ha="center", va="center",
                        fontsize=7, color="white" if np.mean(color[:3]) < .55 else "#111111")
            left += width
    ax.set_yticks([0, 1], [data["control"], data["case"]])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xticks([0, .5, 1], ["0", "50", "100"])
    ax.set_ylim(1.65, -.65)
    ax.set_xlabel("Captured cells (%)")
    ax.set_title("Captured states", loc="left", pad=8)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.4), ncol=min(3, len(states)),
              handlelength=1, columnspacing=.9)


def draw_genes(ax, data):
    source = data["summary"].loc[data["summary"].variant.eq("raw")]
    source = source.loc[source.gene.isin(data["genes"])]
    finite = source.mean_log1p.dropna()
    vmax = max(.01, float(finite.max())) if len(finite) else 1.
    norm, cmap = Normalize(0, vmax), plt.get_cmap("viridis")
    for y, gene in enumerate(data["genes"]):
        for x, condition in enumerate((data["control"], data["case"])):
            rows = source.loc[source.gene.eq(gene) & source.condition.eq(condition)]
            value, detected = _one(rows, "mean_log1p"), _one(rows, "detection_rate")
            if np.isfinite(value) and np.isfinite(detected):
                if detected > 0:
                    ax.scatter(x, y, s=160 * detected, color=cmap(norm(value)), linewidth=.35,
                               edgecolor="#374151", zorder=3)
                else:
                    ax.scatter(x, y, marker="+", s=12, color="#B7BEC6", linewidth=.6)
            else:
                ax.text(x, y, "NA", fontsize=7, ha="center", va="center", color="#6B7280")
    ax.set_xticks([0, 1], [data["control"], data["case"]])
    ax.set_yticks(np.arange(len(data["genes"])), data["genes"])
    ax.set_xlim(-.55, 1.55)
    ax.set_ylim(len(data["genes"]) - .4, -.6)
    ax.set_title("Expression and detection", loc="left", pad=8)
    ax.tick_params(axis="y", length=0)
    handles = [ax.scatter([], [], s=160 * p, color="#B7BEC6", edgecolor="#374151", linewidth=.35,
                          label=f"{p * 100:.0f}%") for p in (.25, .5, 1)]
    ax.legend(handles=handles, title="Detected", loc="upper left", bbox_to_anchor=(1.02, .58),
              borderaxespad=0, labelspacing=.8, title_fontsize=7)
    cax = ax.inset_axes([1.10, .70, .08, .25])
    bar = ax.figure.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cax)
    bar.set_label("Mean log1p", fontsize=7, labelpad=3)
    bar.ax.tick_params(labelsize=7, width=.6)
    return cax


def draw_sensitivity(ax, data):
    source = data["contrasts"]
    offsets = (-.20, 0, .20)
    markers = ("o", "s", "^")
    for variant, offset, color, marker in zip(VARIANTS, offsets, VARIANT_COLORS, markers):
        for y, gene in enumerate(data["genes"]):
            rows = source.loc[source.variant.eq(variant) & source.gene.eq(gene)]
            value = _one(rows, "delta_detection_rate")
            if np.isfinite(value):
                ax.scatter(100 * value, y + offset, s=20, color=color, marker=marker,
                           label=VARIANT_LABELS[variant] if y == 0 else None, zorder=3)
            else:
                ax.text(.98, y + offset, "NA", transform=ax.get_yaxis_transform(), fontsize=7,
                        ha="right", va="center", color=color)
    ax.axvline(0, color="#B7BEC6", lw=.7)
    ax.set_yticks(np.arange(len(data["genes"])), data["genes"])
    ax.set_ylim(len(data["genes"]) - .4, -.6)
    ax.set_xlabel("Detection difference (percentage points)")
    ax.set_title("State / depth sensitivity", loc="left", pad=8)
    ax.margins(x=.18)
    handles = [plt.Line2D([], [], marker=marker, linestyle="none", color=color, markersize=4,
                         label=VARIANT_LABELS[variant])
               for variant, marker, color in zip(VARIANTS, markers, VARIANT_COLORS)]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(.5, -.12), ncol=1,
              labelspacing=.3)


DRAWERS = (draw_programs, draw_states, draw_genes, draw_sensitivity)
# 每块给出物理画布比例与轴边距；独立图复用同一绘制函数和同尺寸轴。
PANELS = (("A", (0, .57, .54, .34), (.30, .20, .07, .14)),
          ("B", (.55, .57, .45, .34), (.18, .37, .08, .14)),
          ("C", (0, .10, .46, .47), (.18, .12, .31, .12)),
          ("D", (.48, .10, .52, .47), (.18, .20, .08, .12)))


def _panel(fig, rect, margins, label, drawer, data):
    x, y, width, height = rect
    left, bottom, right, top = margins
    ax = fig.add_axes([x + width * left, y + height * bottom,
                       width * (1 - left - right), height * (1 - bottom - top)])
    drawer(ax, data)
    text = fig.text(x + .018 * width, y + .94 * height, label, fontsize=10, fontweight="bold")
    text.set_gid("panel_label")
    return ax


def inspect_canvas(fig):
    fig.canvas.draw()
    renderer, bounds = fig.canvas.get_renderer(), fig.bbox
    clipped, small, sizes = [], [], []
    outside_ticks = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            low, high = sorted(axis.get_view_interval())
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                if not low - 1e-10 <= tick.get_loc() <= high + 1e-10:
                    outside_ticks.update((id(tick.label1), id(tick.label2)))
    for item in fig.findobj(match=Text):
        if id(item) in outside_ticks or not item.get_visible() or not item.get_text().strip():
            continue
        if item.axes is not None and not item.axes.get_visible():
            continue
        box = item.get_window_extent(renderer)
        if box.width <= 0 or box.height <= 0:
            continue
        sizes.append(float(item.get_fontsize()))
        if item.get_fontsize() < 7:
            small.append(item.get_text())
        if box.x0 < bounds.x0 - 2 or box.y0 < bounds.y0 - 2 or box.x1 > bounds.x1 + 2 or box.y1 > bounds.y1 + 2:
            clipped.append(item.get_text())
    if small or clipped:
        raise ValueError(f"图形文字验收未通过: small={small}, outside={clipped}")
    return {"minimum_font_pt": min(sizes), "text_outside_canvas": clipped, "small_text": small}


def data_geometry(ax):
    """实际图元数据及物理轴尺寸；绝对画布位置不参与原子图比较。"""
    def values(value):
        array = np.ma.asarray(value)
        if array.dtype.kind in "fc":
            array = np.ma.filled(array, np.nan)
            return np.round(np.nan_to_num(array, nan=9.87654321e99), 10).tolist()
        return np.asarray(array).tolist()
    return {
        "axes_size_mm": values(ax.get_window_extent().size / ax.figure.dpi * 25.4),
        "xlim": values(ax.get_xlim()), "ylim": values(ax.get_ylim()),
        "xscale": ax.get_xscale(), "yscale": ax.get_yscale(),
        "xticks": values(ax.get_xticks()), "yticks": values(ax.get_yticks()),
        "xticklabels": [item.get_text() for item in ax.get_xticklabels()],
        "yticklabels": [item.get_text() for item in ax.get_yticklabels()],
        "xlabel": ax.get_xlabel(), "ylabel": ax.get_ylabel(),
        "lines": [{"x": values(item.get_xdata()), "y": values(item.get_ydata()),
                   "linewidth": item.get_linewidth(), "color": item.get_color()}
                  for item in ax.lines],
        "collections": [{"offsets": values(item.get_offsets()),
            "sizes": values(item.get_sizes()) if hasattr(item, "get_sizes") else [],
            "values": values(item.get_array()) if item.get_array() is not None else [],
            "facecolors": values(item.get_facecolors()),
            "paths": [values(path.vertices) for path in item.get_paths()]}
            for item in ax.collections],
        "images": [{"array": values(item.get_array()), "extent": values(item.get_extent()),
                    "clim": values(item.get_clim())} for item in ax.images],
        "patches": [values(ax.transData.inverted().transform(item.get_transform().transform(item.get_path().vertices)))
                    for item in ax.patches],
        "texts": [{"text": item.get_text(), "position": values(item.get_position()),
                   "font_size_pt": item.get_fontsize()} for item in ax.texts],
        "child_axes": [data_geometry(child) for child in ax.child_axes],
    }


def compare_geometry(composite, atomic):
    """比较实际图元，签名是通过比较后的凭据，不是先验相同声明。"""
    left = json.dumps(composite, sort_keys=True).encode()
    right = json.dumps(atomic, sort_keys=True).encode()
    if left != right:
        raise ValueError("原子图与组合图的数据或物理轴几何不一致")
    return {"match": True, "composite_sha256": hashlib.sha256(left).hexdigest(),
            "atomic_sha256": hashlib.sha256(right).hexdigest(), "geometry": composite}


def _save(fig, stem):
    geometry = inspect_canvas(fig)
    fig.savefig(stem.with_suffix(".pdf"), bbox_inches=None, facecolor="white")
    fig.savefig(stem.with_suffix(".png"), dpi=DPI, bbox_inches=None, facecolor="white")
    with Image.open(stem.with_suffix(".png")) as source:
        source.convert("RGB").save(stem.with_suffix(".png"), dpi=(DPI, DPI))
    plt.close(fig)
    return geometry


def render_evidence(tables_dir, out_dir, *, control, case, cell_type="beta",
                    program_ids=DEFAULT_PROGRAMS, genes=DEFAULT_GENES, data_kind="project",
                    stem="islet_coupling"):
    """生成183×200 mm原生四面板、对应原生单图和签名；可被项目本地副本调用。"""
    apply_style()
    data = load_tables(tables_dir, control=control, case=case, cell_type=cell_type,
                       program_ids=program_ids, genes=genes)
    if not stem or Path(stem).name != stem or Path(stem).suffix:
        raise ValueError("stem必须是不含目录和扩展名的文件名")
    out = Path(out_dir).resolve()
    plots, tables = out / "plots", out / "tables"
    plots.mkdir(parents=True, exist_ok=True)
    tables.mkdir(parents=True, exist_ok=True)
    before = {str(path.resolve()): sha256(path) for path in data["paths"].values()}
    state_composition(data).to_csv(tables / "captured_state_composition.tsv", sep="\t", index=False)
    fig = plt.figure(figsize=(183 / 25.4, 200 / 25.4))
    fig.text(.04, .965, f"{cell_type.capitalize()} nutrient sensing and secretion programs", fontsize=10, fontweight="bold")
    fig.text(.04, .94, f"{case} - {control}; descriptive captured-cell summaries", fontsize=8)
    composite_axes = {}
    for (label, rect, margins), drawer in zip(PANELS, DRAWERS):
        composite_axes[label] = _panel(fig, rect, margins, label, drawer, data)
    fig.text(.04, .035, "Cell distributions and reweighting describe these libraries; no animal-level confidence intervals or P values.", fontsize=7)
    fig.text(.04, .018, "NA = unavailable or unsupported; score differences do not measure insulin release or metabolic flux.", fontsize=7)
    fig.canvas.draw()
    composite_geometry = {label: data_geometry(ax) for label, ax in composite_axes.items()}
    geometry = _save(fig, plots / stem)
    atomic, comparisons = {}, {}
    for (label, rect, margins), drawer in zip(PANELS, DRAWERS):
        atom = plt.figure(figsize=(183 * rect[2] / 25.4, 200 * rect[3] / 25.4))
        ax = _panel(atom, (0, 0, 1, 1), margins, label, drawer, data)
        atom.canvas.draw()
        comparisons[label] = compare_geometry(composite_geometry[label], data_geometry(ax))
        atomic[label] = _save(atom, plots / f"{stem}_{label}")
    after = {path: sha256(path) for path in before}
    if before != after:
        raise RuntimeError("渲染期间输入表发生变化")
    outputs = [plots / f"{name}.{suffix}" for name in [stem, *[f"{stem}_{label}" for label, _, _ in PANELS]]
               for suffix in ("pdf", "png")]
    def record(path):
        path = Path(path).resolve(strict=True)
        return {"path": os.path.relpath(path, plots), "sha256": sha256(path)}
    font_path = Path(font_manager.findfont(FONT, fallback_to_default=False))
    receipt = {"receipt_schema": "figure-set-v1", "status": "COMPLETED",
        "execution_stage": "render_frozen_tables", "data_kind": data_kind, "statistics_recomputed": False,
        "visual_review": "not_reviewed", "scientific_validation": "not_reviewed",
        "sources": [record(path) for path in data["paths"].values()], "producer": record(__file__),
        "dependencies": [], "outputs": {path.name: sha256(path) for path in sorted(outputs)},
        "width_mm": 183, "height_mm": 200, "dpi": DPI, "font": FONT,
        "font_sha256": sha256(font_path), "font_path": str(font_path),
        "geometry": geometry, "atomic_geometry": atomic,
        "atomic_composite_geometry": comparisons, "data_geometry_unchanged": True,
        "scientific_axes": 4, "auxiliary_axes": "C: color scale for mean log1p; no additional scientific panel",
        "parameters": {"control": control, "case": case, "cell_type": cell_type,
                       "program_ids": list(program_ids), "genes": list(genes), "stem": stem},
        "interpretation": "single_library_descriptive; captured_composition_not_tissue_mass; no_condition_P_values",
        "versions": {"python": platform.python_version(), "matplotlib": matplotlib.__version__, "pandas": pd.__version__}}
    payload = json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"
    (plots / f"{stem}.json").write_text(payload)
    (tables / "render_receipt.json").write_text(payload)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--control", required=True)
    parser.add_argument("--case", required=True)
    parser.add_argument("--cell-type", default="beta")
    parser.add_argument("--programs", nargs="+", default=DEFAULT_PROGRAMS)
    parser.add_argument("--genes", nargs="+", default=DEFAULT_GENES)
    parser.add_argument("--data-kind", choices=["project", "synthetic_fixture"], default="project")
    parser.add_argument("--stem", default="islet_coupling")
    args = parser.parse_args()
    receipt = render_evidence(args.tables, args.output, control=args.control, case=args.case,
        cell_type=args.cell_type, program_ids=args.programs, genes=args.genes, data_kind=args.data_kind,
        stem=args.stem)
    print(json.dumps({"status": receipt["status"], "figure_pairs": len(receipt["outputs"]) // 2}))


if __name__ == "__main__":
    main()
