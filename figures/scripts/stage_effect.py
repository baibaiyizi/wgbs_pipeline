"""跨阶段描述性效应面板；只消费冻结源表，绘入调用者的原生 Axes。"""
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

PROGRAM_COLORS = {"Maternal": "#0072B2", "Minor": "#CC79A7", "Major": "#D55E00"}
PROGRAM_MARKERS = {"Maternal":"o","Minor":"^","Major":"s"}


def effect_plane(ax, table, x, y, selected, xlabel, ylabel, limit):
    ax.scatter(table[x], table[y], s=2, c="#B8B8B8", alpha=.35,
               edgecolors="none", rasterized=True)
    for program, color in PROGRAM_COLORS.items():
        ids = selected.loc[selected.program == program, "feature_id"]
        rows = table.loc[table.feature_id.isin(ids)]
        ax.scatter(rows[x], rows[y], s=22, color=color, marker=PROGRAM_MARKERS[program],edgecolors="white", linewidths=.4, zorder=4)
    ax.plot([-limit, limit], [-limit, limit], lw=.6, color="#777777", ls="--")
    ax.axhline(0, lw=.4, color="#AAAAAA"); ax.axvline(0, lw=.4, color="#AAAAAA")
    ax.set(xlim=(-limit, limit), ylim=(-limit, limit), xlabel=xlabel, ylabel=ylabel)
    ax.set_aspect("equal", adjustable="box")


def expression_heatmap(ax, expression, selected, samples):
    genes = selected.feature_id.tolist()
    matrix = expression.pivot(index="feature_id", columns="sample_id", values="log2_tpm_plus1")
    matrix = matrix.reindex(index=genes, columns=samples.sample_id)
    cmap = LinearSegmentedColormap.from_list("stage_expression", ["#F6F6F0", "#77B7C9", "#144D69"])
    im = ax.imshow(matrix, aspect="auto", cmap=cmap, vmin=0,
                   vmax=max(float(np.nanmax(matrix)), 1), interpolation="nearest")
    ax.set_yticks(range(len(genes)), genes)
    labels = [f"{r.stage} {r.condition} {str(r.replicate).removeprefix('rep')}" for r in samples.itertuples()]
    ax.set_xticks(range(len(labels)), labels, fontsize=7,rotation=90,ha="center")
    for k in (4, 8): ax.axvline(k-.5, color="white", lw=1.5)
    for tick, program in zip(ax.get_yticklabels(), selected.program):
        tick.set_color(PROGRAM_COLORS[program])
    ax.tick_params(length=0)
    return im
