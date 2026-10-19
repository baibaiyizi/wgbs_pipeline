"""CellBench: four task-specific score distributions aligned with computing cost."""
from pathlib import Path
import argparse
import sys
import numpy as np
import matplotlib.pyplot as plt
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "scripts"))
from figurekit import setup_style, export_figure
from public_data import load_tables

TASKS = [("norm", "A  Normalization", "Silhouette", (-1.04, 1.04)),
         ("cluster", "B  Clustering", "Adjusted Rand index", (-.1, 1.04)),
         ("trajectory", "C  Trajectory", "Trajectory correlation", (-1.04, 1.04)),
         ("integration", "D  Integration", "Cell-type silhouette", (-.3, 1))]


def draw_task(ax, cost_ax, points, summary, task, title, xlabel, limits):
    s = summary[summary.task.eq(task)].sort_values("method")
    methods = s.method.tolist()
    for y, method in enumerate(methods):
        d = points[points.task.eq(task) & points.method.eq(method)].sort_values("dataset")
        offsets = np.linspace(-.16, .16, len(d))
        ax.scatter(d.score, y + offsets, s=9, color="#a8bcc9", alpha=.9, linewidths=0, zorder=2)
        row = s[s.method.eq(method)].iloc[0]
        ax.plot([row.q25, row.q75], [y, y], lw=2, color="#17647d", solid_capstyle="round")
        ax.scatter(row["median"], y, s=15, color="#123848", zorder=3)
        if np.isfinite(row.median_seconds) and row.median_seconds > 0:
            cost_ax.scatter(row.median_seconds, y, s=19, color="#b56342")
    ax.set(yticks=range(len(methods)), yticklabels=[m.replace("Monocle2_", "Monocle2 ").replace("Seurat_", "Seurat ") for m in methods],
           ylim=(len(methods)-.5, -.5), xlim=limits, xlabel=xlabel)
    ax.set_title(title, loc="left", fontweight="bold", pad=9)
    ax.axvline(0, color=".8", lw=.5, zorder=0)
    ax.grid(axis="x", color=".91", lw=.4)
    ax.tick_params(axis="y", length=0)
    cost_ax.set(xscale="log", ylim=ax.get_ylim(), xlabel="Seconds")
    cost_ax.set_title("Cost", fontsize=8, pad=9)
    cost_ax.tick_params(axis="y", left=False, labelleft=False)
    vals=s.median_seconds.dropna()
    vals=vals[vals>0]
    if len(vals):
        # Leave a proportional margin in log space so endpoint markers fit
        # inside the narrow cost axis even when timings span several decades.
        lower,upper=np.log10(vals.min()),np.log10(vals.max())
        margin=max(.15,.12*(upper-lower))
        lo,hi=10**(lower-margin),10**(upper+margin)
        cost_ax.set_xlim(lo,hi)
        exponents=list(range(int(np.ceil(np.log10(lo))),int(np.floor(np.log10(hi)))+1))
        if len(exponents)>2:exponents=[exponents[0],exponents[-1]]
        cost_ax.set_xticks([10.**e for e in exponents])
        cost_ax.minorticks_off()
    cost_ax.grid(axis="x", color=".91", lw=.4)
    cost_ax.spines["left"].set_visible(False)
    if not s.median_seconds.notna().any():
        cost_ax.set_xlabel("")
        cost_ax.set_axis_off()
        cost_ax.text(.5,.5,"Not recorded\nfor this slice",ha="center",va="center",fontsize=7,transform=cost_ax.transAxes,color=".5")
    for a in (ax, cost_ax):
        a.spines[["top", "right"]].set_visible(False)
    return {"methods": methods}


def compose(tables):
    fig = plt.figure(figsize=(183/25.4, 140/25.4), layout="constrained")
    outer = fig.add_gridspec(2, 4, width_ratios=[3.2,1,3.2,1], wspace=.09, hspace=.12)
    for k, (task, title, label, limits) in enumerate(TASKS):
        row, col = k//2, (k%2)*2
        ax, cost = fig.add_subplot(outer[row,col]), fig.add_subplot(outer[row,col+1])
        draw_task(ax, cost, tables["points"], tables["summary"], task, title, label, limits)
    fig.suptitle("CellBench · performance, variability and computing cost", x=.02, ha="left", fontweight="bold")
    fig.supxlabel("Dots: datasets   |   dark mark: median and IQR   |   cost: median author timing", fontsize=7)
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", help="explicitly download pinned public source data and freeze tables")
    parser.add_argument("--output", type=Path, default=ROOT/"result")
    args = parser.parse_args()
    if args.prepare:
        from prepare import prepare
        prepare()
    tables, sources, provenance = load_tables(ROOT, args.output)
    setup_style()
    fig = compose(tables)
    export_figure(fig, args.output/"plots", sources=sources, producer=Path(__file__), dependencies=[ROOT/"prepare.py",ROOT.parents[1]/"scripts/public_data.py"], metadata={
        "question": "Which methods combine reliable task-specific performance and practical cost?",
        "panels": [x[1] for x in TASKS], "data_kind": "public", "analysis_status": "author_result_reanalysis",
        "provenance": provenance["analysis"], "independent_unit": "benchmark dataset/configuration",
        "interval": "IQR across benchmark datasets, not CI"})
    plt.close(fig)

if __name__ == "__main__":
    main()
