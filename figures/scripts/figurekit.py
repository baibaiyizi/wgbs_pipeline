"""完整 Figure 的样式与导出；绘制、统计和布局由调用者明确完成。"""
from __future__ import annotations

import hashlib
import json
import os
import platform
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
from matplotlib.text import Text
from PIL import Image

from figure_style import apply_style, save_figure, FONT, DPI


def setup_style():
    """在创建画布前设置默认字级；不修改已经存在的 artist。"""
    apply_style()
    matplotlib.rcParams.update({"axes.titlesize": 9, "legend.frameon": False,
        "figure.titlesize": 10, "figure.constrained_layout.w_pad": .035,
        "figure.constrained_layout.h_pad": .035})


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inspect_canvas(fig, minimum_font_pt=7):
    """检查最终画布的可见文字；不以缩小字号或 tight 裁切修复布局。"""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    bounds = fig.bbox
    clipped, small = [], []
    sizes = []
    outside_ticks = set()
    for ax in fig.axes:
        for axis in (ax.xaxis, ax.yaxis):
            low, high = sorted(axis.get_view_interval())
            tolerance = max(1, abs(low), abs(high)) * 1e-10
            for tick in axis.get_major_ticks() + axis.get_minor_ticks():
                if not low - tolerance <= tick.get_loc() <= high + tolerance:
                    outside_ticks.update((id(tick.label1), id(tick.label2)))
    for item in fig.findobj(match=Text):
        if id(item) in outside_ticks or not item.get_visible() or not item.get_text().strip():
            continue
        if item.axes is not None and (not item.axes.get_visible() or not item.axes.axison):
            # axis('off') 中的手写文字依然显示；只跳过关闭坐标轴的刻度。
            if item not in item.axes.texts and item not in (item.axes.title, item.axes._left_title, item.axes._right_title):
                continue
        box = item.get_window_extent(renderer)
        if box.width <= 0 or box.height <= 0:
            continue
        size = float(item.get_fontsize())
        sizes.append(size)
        if size < minimum_font_pt - .01:
            small.append({"text": item.get_text(), "pt": size})
        if box.x0 < bounds.x0 - 2 or box.y0 < bounds.y0 - 2 or box.x1 > bounds.x1 + 2 or box.y1 > bounds.y1 + 2:
            clipped.append(item.get_text())
    return {"minimum_visible_font_pt": min(sizes) if sizes else None,
            "small_text": small, "text_outside_canvas": clipped}


def export_figure(fig, out_dir, *, sources, producer, metadata, dependencies=()):
    """导出固定物理尺寸的 PDF/PNG 和可核验回执；sources 为实际绘图小表。"""
    out = Path(out_dir).resolve()
    producer = Path(producer).resolve(strict=True)
    paths = [Path(p).resolve(strict=True) for p in sources]
    if not paths:
        raise ValueError("Figure 必须记录实际绘图源表")
    width, height = (float(v * 25.4) for v in fig.get_size_inches())
    if not all(0 < v < 1000 for v in (width, height)):
        raise ValueError("画布尺寸无效")
    geometry = inspect_canvas(fig)
    if geometry["small_text"] or geometry["text_outside_canvas"]:
        raise ValueError("请先修正最终尺寸布局：" + json.dumps(geometry, ensure_ascii=False))
    out.mkdir(parents=True, exist_ok=True)
    files = save_figure(fig, out / "figure.pdf")
    font_path = Path(font_manager.findfont(FONT, fallback_to_default=False))
    def record(path):
        path = Path(path).resolve(strict=True)
        return {"path": os.path.relpath(path, out), "sha256": sha256(path)}
    here = Path(__file__).resolve().parent
    receipt = {
        "receipt_schema": "figure-set-v1", "status": "COMPLETED",
        "execution_stage": "render_frozen_tables", "statistics_recomputed": False,
        "data_kind": metadata.get("data_kind", "public"),
        "visual_check": "not_reviewed", "scientific_validation": "not_reviewed",
        "producer": record(producer), "sources": [record(p) for p in paths],
        "dependencies": [record(p) for p in dict.fromkeys((Path(__file__), here / "figure_style.py", here.parent / "config/figure_style.json", *map(Path, dependencies)))],
        "outputs": {Path(v).name: sha256(v) for v in files.values()},
        "width_mm": width, "height_mm": height, "dpi": DPI,
        "font": FONT, "font_sha256": sha256(font_path), "font_path": str(font_path),
        "parameters": metadata, "geometry": geometry,
        "versions": {"python": platform.python_version(), "matplotlib": matplotlib.__version__},
    }
    (out / "figure.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    return receipt
