"""Mowgli: matching factor columns link cellular programs to motif evidence."""
from pathlib import Path
import argparse
import sys
import textwrap
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from figurekit import setup_style,export_figure
from public_data import load_tables
from prepare import DIMS


def draw_matrix(ax,data,*,kind):
    features=data.feature.drop_duplicates().tolist()
    logp=-np.log10(data.adjusted_p.where(data.adjusted_p.gt(0)))
    if not np.isfinite(logp.dropna()).all():raise ValueError("Non-finite enrichment score")
    norm=Normalize(0,float(np.ceil(logp.max())))
    for i,feature in enumerate(features):
        for j,dim in enumerate(DIMS):
            r=data[data.feature.eq(feature)&data.dimension.eq(dim)].iloc[0]
            if np.isfinite(r.adjusted_p):
                size=65
                ax.scatter(j,i,s=size,c=[-np.log10(r.adjusted_p)],cmap="YlGnBu",norm=norm,linewidths=.3,edgecolors="#29566b")
                if r.adjusted_p>=.05:ax.scatter(j,i,s=size+12,facecolors="none",edgecolors=".6",linewidths=.8)
            else:
                ax.text(j,i,"–",fontsize=7,ha="center",va="center",color=".65")
    labels=[]
    for f in features:
        label=data[data.feature.eq(f)].iloc[0]["label"] if kind=="gene" else f
        label=label.replace("Natural Killer", "NK").replace("Effector Memory", "EM").replace("Light Chain", "LC")
        labels.append("\n".join(textwrap.wrap(label,25)))
    ax.set(xticks=range(4),xticklabels=[f"F{d}" for d in DIMS],yticks=range(len(features)),yticklabels=labels,
           xlim=(-.55,3.55),ylim=(len(features)-.5,-.5))
    ax.tick_params(length=0);ax.spines[:].set_visible(False)
    for i in range(len(features)):
        if i%2==0:ax.axhspan(i-.5,i+.5,color="#f1f4f3",zorder=-2)
    ax.set_xlabel("Same latent factors")
    return plt.cm.ScalarMappable(norm=norm,cmap="YlGnBu")


def compose(tables):
    fig=plt.figure(figsize=(183/25.4,95/25.4),layout="constrained")
    gs=fig.add_gridspec(2,2,height_ratios=[12,.35],width_ratios=[1.25,1],wspace=.13,hspace=.1)
    a=fig.add_subplot(gs[0,0]);b=fig.add_subplot(gs[0,1])
    c1=draw_matrix(a,tables["gene_sets"],kind="gene");c2=draw_matrix(b,tables["motifs"],kind="motif")
    a.set_title("A  Cell-type gene sets",loc="left",fontweight="bold",pad=12)
    b.set_title("B  Accessible-peak motifs",loc="left",fontweight="bold",pad=12)
    for col,sm,label in [(0,c1,"−log10 Bonferroni P"),(1,c2,"−log10 adjusted P")]:
        cax=fig.add_subplot(gs[1,col]);cb=fig.colorbar(sm,cax=cax,orientation="horizontal");cb.set_label(label)
    fig.suptitle("Mowgli · connect gene programs and motif enrichment",x=.02,ha="left",fontweight="bold")
    fig.supxlabel("Gray ring: adjusted P ≥ 0.05 · – not reported · NK: natural killer; EM: effector memory; LC: light chain",fontsize=7)
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--prepare",action="store_true");p.add_argument("--output",type=Path,default=ROOT/"result");a=p.parse_args()
    if a.prepare:
        from prepare import prepare
        prepare()
    tables,sources,prov=load_tables(ROOT,a.output);setup_style();fig=compose(tables)
    export_figure(fig,a.output/"plots",sources=sources,producer=Path(__file__),dependencies=[ROOT/"prepare.py",ROOT.parents[1]/"scripts/public_data.py"],metadata={"question":"Do the same latent factors show coherent cell-type and motif enrichment?","panels":["A Azimuth gene sets","B peak motifs"],"data_kind":"public","analysis_status":"author_result_redraw","provenance":prov["analysis"]});plt.close(fig)

if __name__=="__main__":main()
