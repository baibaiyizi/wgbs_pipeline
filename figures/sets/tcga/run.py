"""TCGA: shared patient order connects events, clinical annotation and molecular layers."""
from pathlib import Path
import argparse
import sys
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Patch
from matplotlib.colors import TwoSlopeNorm,ListedColormap
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from figurekit import setup_style,export_figure
from public_data import load_tables
COLORS={"Amplification":"#bf4c52","Deep deletion":"#3778b5","Truncating driver":"#334e66",
"Truncating passenger":"#9aa6b1","Missense driver":"#258776","Missense passenger":"#88bdab",
"Structural variant":"#9776ad","Splice":"#b39355","mRNA high":"#df9f72","mRNA low":"#8db7d0"}


def draw_events(ax,events,genes,samples):
    ax.set_facecolor("#f1f1ef")
    for (gene,sample),rows in events.groupby(["track","sample"],sort=False):
        cats=list(dict.fromkeys(rows.event_class));n=len(cats);i,j=genes.index(gene),samples.index(sample)
        for k,cat in enumerate(cats):
            ax.add_patch(Rectangle((j-.46,i-.42+k*.84/n),.92,.84/n,facecolor=COLORS[cat],edgecolor="none"))
    ax.set(yticks=range(len(genes)),yticklabels=genes,xlim=(-.5,len(samples)-.5),ylim=(len(genes)-.5,-.5),xticks=[])
    ax.tick_params(length=0);ax.spines[:].set_visible(False)


def draw_layer(ax,frame,samples,*,cmap,norm=None):
    features=frame.feature.drop_duplicates().tolist()
    matrix=frame.pivot(index="feature",columns="sample",values="value").loc[features,samples]
    im=ax.imshow(matrix,aspect="auto",cmap=cmap,norm=norm)
    labels=[x.replace(" (", "\n(") for x in features]
    ax.set(yticks=range(len(features)),yticklabels=labels,xticks=[])
    ax.tick_params(length=0);ax.spines[:].set_visible(False)
    return im


def compose(tables):
    s=tables["samples"].sort_values("position");samples=s["sample"].tolist();genes=tables["genes"].sort_values("position").gene.tolist()
    fig=plt.figure(figsize=(183/25.4,153/25.4))
    gs=fig.add_gridspec(5,2,left=.23,right=.94,top=.90,bottom=.25,width_ratios=[30,1],height_ratios=[1.4,.35,5,1.4,1.2],hspace=.32,wspace=.08)
    count=fig.add_subplot(gs[0,0]);ctype=fig.add_subplot(gs[1,0]);event=fig.add_subplot(gs[2,0]);rna=fig.add_subplot(gs[3,0]);meth=fig.add_subplot(gs[4,0])
    x=np.arange(len(samples))
    count.bar(x,s["Mutation Count"],color="#6c929e",width=.85)
    count.set(xlim=(-.5,len(samples)-.5),xticks=[],ylabel="Mutation\ncount")
    count.spines[["top","right","bottom"]].set_visible(False)
    count.set_title("Shared patients connect genomic and molecular layers",loc="left",fontweight="bold",pad=11)
    types=s["Cancer Type Detailed"].unique().tolist();typecolors=["#637b9b","#c8a86c","#ac8296"][:len(types)]
    ctype.imshow([[types.index(v) for v in s["Cancer Type Detailed"]]],aspect="auto",cmap=ListedColormap(typecolors),vmin=0,vmax=max(1,len(types)-1))
    ctype.set(xticks=[],yticks=[0],yticklabels=["Histology"]);ctype.tick_params(length=0);ctype.spines[:].set_visible(False)
    draw_events(event,tables["events"],genes,samples)
    event.set_title("A  Reported alterations",loc="left",fontweight="bold",pad=7)
    vmax=float(tables["mrna_exp"].value.abs().max())
    im=draw_layer(rna,tables["mrna_exp"],samples,cmap="RdBu_r",norm=TwoSlopeNorm(vmin=-vmax,vcenter=0,vmax=vmax))
    rna.set_title("B  mRNA Z-score",loc="left",fontweight="bold",pad=6)
    cb=fig.colorbar(im,cax=fig.add_subplot(gs[3,1]));cb.set_ticks([-4,0,4])
    im=draw_layer(meth,tables["methyl_exp"],samples,cmap="YlGnBu",norm=plt.Normalize(0,1))
    meth.set_title("C  Methylation β",loc="left",fontweight="bold",pad=6)
    cb=fig.colorbar(im,cax=fig.add_subplot(gs[4,1]));cb.set_ticks([0,.5,1])
    meth.set(xticks=x,xticklabels=[v.replace("TCGA-","") for v in samples]);meth.tick_params(axis="x",labelrotation=90,labelsize=7,pad=3)
    legend=[Patch(facecolor=c,label=k) for k,c in COLORS.items()]
    fig.legend(handles=legend,ncol=3,loc="lower center",bbox_to_anchor=(.51,.015),fontsize=7,columnspacing=1,handlelength=1.1,handletextpad=.4)
    for i,(typ,col) in enumerate(zip(types,typecolors)):
        label=typ.replace("Breast Invasive ","").replace("Carcinoma","").strip()
        fig.text(.23+i*.25,.148,"■ "+label,color=col,fontsize=7)
    fig.suptitle("TCGA breast cancer · aligned OncoPrint and molecular tracks",x=.025,ha="left",y=.985,fontweight="bold")
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--prepare",action="store_true");p.add_argument("--output",type=Path,default=ROOT/"result");a=p.parse_args()
    if a.prepare:
        from prepare import prepare
        prepare()
    tables,sources,prov=load_tables(ROOT,a.output);setup_style();fig=compose(tables)
    export_figure(fig,a.output/"plots",sources=sources,producer=Path(__file__),dependencies=[ROOT/"prepare.py",ROOT.parents[1]/"scripts/public_data.py"],metadata={"question":"How do reported alterations align with expression, methylation and clinical annotation in the same patients?","panels":["A alterations with shared annotations","B mRNA","C methylation"],"data_kind":"public","analysis_status":"author_processed_data_redraw","provenance":prov["analysis"]});plt.close(fig)

if __name__=="__main__":main()
