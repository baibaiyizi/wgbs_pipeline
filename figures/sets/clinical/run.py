"""Clinical forest plot, aligned subgroup contrast and aggregation sensitivity."""
from pathlib import Path
import argparse
import sys
import numpy as np
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from figurekit import setup_style,export_figure
from public_data import load_tables


def draw_forest(ax,table,order,*,color,labels=True,zero=False):
    d=table.set_index("study").loc[order]
    y=np.arange(len(d))
    ax.errorbar(d.estimate*100,y,xerr=np.array([d.estimate-d.lower,d.upper-d.estimate])*100,fmt="o",ms=3.4,lw=.9,color=color,capsize=0)
    for i,v in enumerate(d.estimate):
        if not np.isfinite(v):ax.text(0,i,"Not estimable",fontsize=7,ha="center",va="center",color=".5")
    ax.set(yticks=y,yticklabels=order if labels else [],ylim=(len(order)-.5,-.5))
    if zero:ax.axvline(0,color=".5",lw=.6,ls="--")
    ax.grid(axis="x",color=".91",lw=.4)
    ax.tick_params(axis="y",length=0)
    ax.spines[["top","right","left"]].set_visible(False)


def compose(tables):
    main=tables["acceptance"];order=main.study.tolist()
    fig=plt.figure(figsize=(183/25.4,142/25.4),layout="constrained")
    gs=fig.add_gridspec(2,2,height_ratios=[4,1.25],width_ratios=[1.15,1],hspace=.13,wspace=.12)
    a=fig.add_subplot(gs[0,0]);b=fig.add_subplot(gs[0,1]);c=fig.add_subplot(gs[1,:])
    draw_forest(a,main,order,color="#236982")
    a.set(xlim=(0,100),xlabel="Acceptance (%)")
    a.set_title("A  Acceptance by study",loc="left",fontweight="bold",pad=12)
    for y,n in enumerate(main.set_index("study").loc[order,"n"]):
        a.text(1.03,y,f"{n:,}",fontsize=7,ha="left",va="center",color=".4",transform=a.get_yaxis_transform())
    a.text(1.03,-.8,"n",fontsize=7,ha="left",color=".4",transform=a.get_yaxis_transform())
    draw_forest(b,tables["gender_difference"],order,color="#b76446",labels=False,zero=True)
    b.set_xlabel("Male − female (percentage points)")
    b.set_title("B  Unadjusted subgroup contrast",loc="left",fontweight="bold",pad=12)
    s=tables["sensitivity"]
    for y,key in enumerate(["Equal study","Equal country"]):
        d=s[s.variant.eq(key)].iloc[0]
        c.errorbar(d.estimate*100,y,xerr=np.array([[d.estimate-d.lower],[d.upper-d.estimate]])*100,fmt="o",ms=4,lw=1.1,color="#236982")
    loo=s[s.variant.eq("Leave one study out")]
    c.scatter(loo.estimate*100,np.full(len(loo),2)+np.linspace(-.13,.13,len(loo)),s=17,color="#b76446",alpha=.9)
    c.set(yticks=[0,1,2],yticklabels=["Equal study","Equal country","Leave one study out"],ylim=(2.5,-.5),xlabel="Pooled LMIC acceptance (%)")
    c.set_title("C  Sensitivity to the unit of aggregation",loc="left",fontweight="bold",pad=9)
    c.spines[["top","right","left"]].set_visible(False);c.tick_params(axis="y",length=0);c.grid(axis="x",color=".91",lw=.4)
    fig.suptitle("Vaccine acceptance · estimates, subgroup contrast and sensitivity",x=.02,ha="left",fontweight="bold")
    fig.supxlabel("Lines: 95% cluster-robust CI   |   pooled estimates use 13 LMIC studies",fontsize=7)
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--prepare",action="store_true");p.add_argument("--output",type=Path,default=ROOT/"result");a=p.parse_args()
    if a.prepare:
        from prepare import prepare
        prepare()
    tables,sources,prov=load_tables(ROOT,a.output);setup_style();fig=compose(tables)
    export_figure(fig,a.output/"plots",sources=sources,producer=Path(__file__),dependencies=[ROOT/"prepare.py",ROOT.parents[1]/"scripts/public_data.py"],metadata={"question":"How do acceptance estimates vary across public survey studies, gender and aggregation choices?","panels":["A weighted study estimates","B unadjusted male-female risk difference","C aggregation sensitivity"],"data_kind":"public","analysis_status":"public_data_analysis_rerun","provenance":prov["analysis"]})
    plt.close(fig)

if __name__=="__main__":main()
