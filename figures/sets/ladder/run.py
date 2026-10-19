"""Ladder: a shared workload axis connects precision, support and speedup."""
from pathlib import Path
import argparse
import re
import sys
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import Rectangle
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "scripts"))
from figurekit import setup_style, export_figure
from public_data import load_tables
from prepare import MODELS
MODEL_NAMES = {"resnet":"ResNet", "shufflenet":"ShuffleNet", "conformer":"Conformer", "vit":"ViT", "llama2":"LLAMA2*", "bloom":"BLOOM*"}


def method_label(text):
    text = text.replace("Bitter", "Ladder").replace("_W", "-W")
    text = re.sub(r"\$_\{([^}]+)\}\$", r"\1", text)
    text = text.replace("Ladder-W", "Ladder W").replace("vLLM-W", "vLLM W")
    text = text.replace("A", " / A") if " W" in text else text
    return text


def draw_matrix(ax, frame, methods, columns):
    vals = np.full((len(methods), len(columns)), np.nan)
    status = {}
    for row in frame.itertuples():
        i, j = methods.index(row.method), columns.index((row.model, row.workload))
        vals[i, j] = np.log2(row.speedup) if row.status == "reported" else np.nan
        status[i, j] = row.status
    extent = np.ceil(np.nanmax(abs(vals)))
    cmap = plt.get_cmap("RdBu").copy()
    cmap.set_bad("#f4f4f2")
    image = ax.imshow(vals, aspect="auto", cmap=cmap, norm=TwoSlopeNorm(vmin=-extent,vcenter=0,vmax=extent))
    for i in range(len(methods)):
        for j in range(len(columns)):
            if np.isfinite(vals[i,j]):
                label = f"{2**vals[i,j]:.1f}"
                color = "white" if abs(vals[i,j]) > extent*.55 else "#193442"
            else:
                label = "×" if status.get((i,j)) == "unsupported" else "–"
                color = "#777777"
            ax.text(j,i,label,ha="center",va="center",fontsize=7,color=color)
    ax.set(yticks=range(len(methods)), yticklabels=methods, xticks=[])
    ax.tick_params(axis="y", length=0)
    offset=0
    for model in MODELS:
        count=sum(c[0]==model for c in columns)
        ax.text(offset+(count-1)/2,-1.12,MODEL_NAMES[model],ha="center",fontsize=8,clip_on=False)
        if offset:
            ax.axvline(offset-.5,color="white",lw=2)
        offset+=count
    ax.spines[:].set_visible(False)
    return image


def draw_tradeoff(ax, frame, columns):
    base, best = [], []
    for col in columns:
        d=frame[frame.model.eq(col[0]) & frame.workload.eq(col[1])]
        base.append(d[d.method.eq("Ladder")].speedup.iloc[0])
        best.append(d[d.method.str.startswith("Ladder")].speedup.max())
    x=np.arange(len(columns))
    ax.vlines(x,base,best,color="#9cb8b9",lw=2)
    ax.scatter(x,base,s=19,color="#2c647c",label="Ladder default precision",zorder=3)
    ax.scatter(x,best,s=22,color="#bd6544",label="Best reported Ladder precision",zorder=3)
    ax.axhline(1,color=".5",lw=.6,ls="--")
    ax.set(xlim=(-.5,len(columns)-.5),ylabel="Speedup",xticks=x,
           xticklabels=[w.replace("BS", "B").replace(" SEQ", "\nS") for _,w in columns])
    ax.grid(axis="y",color=".92",lw=.4)
    ax.spines[["top","right"]].set_visible(False)
    ax.legend(loc="upper left",fontsize=7,ncols=2,bbox_to_anchor=(0,-.38),borderaxespad=0)


def compose(tables):
    d=tables["measurements"].copy()
    d["method"]=d.method_source.map(method_label)
    methods=d.method.drop_duplicates().tolist()
    columns=[(m,w) for m in MODELS for w in d[d.model.eq(m)].workload.drop_duplicates()]
    fig=plt.figure(figsize=(183/25.4,153/25.4),layout="constrained")
    gs=fig.add_gridspec(3,2,height_ratios=[len(methods),4.2,.65],width_ratios=[35,1],hspace=.09,wspace=.03)
    a=fig.add_subplot(gs[0,0]); cax=fig.add_subplot(gs[0,1]); b=fig.add_subplot(gs[1,0])
    im=draw_matrix(a,d,methods,columns)
    a.set_title("A  All reported configurations",loc="left",fontweight="bold",pad=28)
    cb=fig.colorbar(im,cax=cax,ticks=[-4,-2,0,2,4])
    cb.ax.set_yticklabels(["1/16","1/4","1","4","16"])
    cb.set_label("Speedup vs Welder")
    draw_tradeoff(b,d,columns)
    b.set_title("B  Precision-dependent gain on the same workloads",loc="left",fontweight="bold",pad=8)
    note=fig.add_subplot(gs[2,:]);note.axis("off")
    note.text(0,.55,"A100 author results · × unsupported · – unreported · * single-decoder proxy",fontsize=7,va="center")
    fig.suptitle("Ladder · performance depends on workload and precision",x=.02,ha="left",fontweight="bold")
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--prepare",action="store_true");p.add_argument("--output",type=Path,default=ROOT/"result");a=p.parse_args()
    if a.prepare:
        from prepare import prepare
        prepare()
    tables,sources,prov=load_tables(ROOT,a.output);setup_style();fig=compose(tables)
    export_figure(fig,a.output/"plots",sources=sources,producer=Path(__file__),dependencies=[ROOT/"prepare.py",ROOT.parents[1]/"scripts/public_data.py"],metadata={"question":"How do workload, precision and support affect relative inference speed?","panels":["A configuration matrix","B default versus best reported precision"],"data_kind":"public","analysis_status":"author_result_redraw","provenance":prov["analysis"]})
    plt.close(fig)

if __name__=="__main__":main()
