"""独立队列 RNA—蛋白效应比较。无个体配对、回归检验或推算区间。"""
import numpy as np

SUPPORT_COLORS = {"both": "#0072B2", "rna_only": "#E69F00", "protein_only": "#CC79A7",
                  "neither": "#C3C3C3", "not_tested": "#6D6D6D"}
SUPPORT_MARKERS = {"both":"o","rna_only":"^","protein_only":"s","neither":".","not_tested":"x"}


def coverage_flow(ax, coverage):
    ax.set(xlim=(0, 1), ylim=(0, 1)); ax.set_xticks([]); ax.set_yticks([]); ax.axis("off")
    for x, modality, label in ((.24, "rna", "RNA"), (.76, "protein", "Protein")):
        counts = coverage.set_index("modality").loc[modality]
        for y, key, caption in ((.86, "total", "source rows"), (.55, "unique_eligible", "eligible")):
            ax.text(x, y, f"{label}\n{int(counts[key]):,}\n{caption}", ha="center", va="center", fontsize=7,
                    bbox=dict(boxstyle="round,pad=.45", fc="#F0F4F6", ec="#B9C8CF", lw=.6))
        ax.annotate("", xy=(x,.67), xytext=(x,.76), arrowprops=dict(arrowstyle="->", lw=.7, color="#666666"))
        ax.annotate("", xy=(.5,.24), xytext=(x,.43), arrowprops=dict(arrowstyle="->", lw=.7, color="#666666"))
    n = int(coverage.iloc[0].common)
    ax.text(.5,.16,f"{n:,} comparable\nsymbols",ha="center",va="center",fontsize=8,
            bbox=dict(boxstyle="round,pad=.5",fc="#E0EEF4",ec="#7D9EAC",lw=.7))


def effect_plane(ax, common):
    x_limit=max(float(common.rna_effect.abs().max())*1.08,1)
    y_limit=max(float(common.protein_effect.abs().max())*1.08,1)
    for label, color in SUPPORT_COLORS.items():
        rows = common[common.support_class == label]
        if len(rows):
            marker=SUPPORT_MARKERS[label]
            styling={"linewidths":.45} if marker=="x" else {"edgecolors":"none"}
            ax.scatter(rows.rna_effect, rows.protein_effect, s=10, c=color, alpha=.65,marker=marker,
                       rasterized=True,label=label.replace("_", " "),**styling)
    ax.axhline(0,color="#AAAAAA",lw=.5); ax.axvline(0,color="#AAAAAA",lw=.5)
    line_limit=min(x_limit,y_limit)
    ax.plot([-line_limit,line_limit],[-line_limit,line_limit],ls="--",color="#777777",lw=.6)
    ax.set(xlim=(-x_limit,x_limit),ylim=(-y_limit,y_limit),xlabel="RNA log2 fold change",ylabel="Protein log2 fold change")


def display_effects(ax, selected):
    y = np.arange(len(selected))
    for k, row in enumerate(selected.itertuples()):
        ax.plot([row.rna_effect,row.protein_effect],[k,k],color="#B0B0B0",lw=.7,zorder=1)
    ax.scatter(selected.rna_effect,y,s=19,c="#0072B2",label="RNA",zorder=3)
    ax.scatter(selected.protein_effect,y,s=23,c="#D55E00",marker="s",label="Protein",zorder=3)
    ax.axvline(0,color="#AAAAAA",lw=.5)
    ax.set_yticks(y, selected.gene_symbol); ax.invert_yaxis()
    ax.set_xlabel("log2 fold change")
    ax.tick_params(axis="y",length=0)
