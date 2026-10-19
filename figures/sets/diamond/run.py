"""DIAMOND: individual runs, robust aggregates and the full performance profile."""
from pathlib import Path
import argparse
import sys
import numpy as np
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from figurekit import setup_style,export_figure
from public_data import load_tables


def draw_runs(ax,data):
    order=data.groupby("game").human_normalized.mean().sort_values().index.tolist()
    for y,game in enumerate(order):
        d=data[data.game.eq(game)].sort_values("run_index")
        ax.scatter(d.human_normalized,y+np.linspace(-.14,.14,5),s=11,color="#90aeb9",linewidths=0)
        ax.scatter(d.human_normalized.mean(),y,s=20,color="#17647d",zorder=3)
    ax.axvline(1,color="#b86445",ls="--",lw=.8)
    ax.set_xscale("symlog",linthresh=.03,linscale=.5)
    ax.set(yscale="linear",xticks=[0,.1,1,10],xticklabels=["0","0.1","1","10"],yticks=range(len(order)),yticklabels=order,
           ylim=(len(order)-.5,-.5),xlabel="Human-normalized score")
    ax.grid(axis="x",color=".92",lw=.4);ax.tick_params(axis="y",length=0);ax.spines[["top","right","left"]].set_visible(False)
    return order


def draw_summary(ax,data):
    for y,row in enumerate(data.itertuples()):
        ax.errorbar(row.estimate,y,xerr=[[row.estimate-row.lower],[row.upper-row.estimate]],fmt="o",ms=4,color="#17647d",lw=1.4)
    ax.axvline(1,color=".65",lw=.7,ls="--")
    ax.set(yticks=range(len(data)),yticklabels=data.metric,ylim=(len(data)-.4,-.6),xlabel="Score (95% stratified CI)")
    ax.spines[["top","right","left"]].set_visible(False);ax.tick_params(axis="y",length=0)


def draw_profile(ax,data):
    ax.fill_between(data.threshold,data.lower,data.upper,color="#c7dce2",lw=0)
    ax.plot(data.threshold,data.fraction,color="#17647d",lw=1.5)
    ax.axvline(1,color="#b86445",ls="--",lw=.8)
    ax.set(xlabel="Score threshold",ylabel="Fraction of runs ≥ threshold",xlim=(0,8),ylim=(0,1))
    ax.spines[["top","right"]].set_visible(False)


def compose(tables):
    fig=plt.figure(figsize=(183/25.4,151/25.4))
    a=fig.add_axes([.17,.11,.35,.79]);b=fig.add_axes([.70,.77,.28,.12]);c=fig.add_axes([.70,.43,.28,.22]);d=fig.add_axes([.70,.11,.28,.21])
    draw_runs(a,tables["runs"]);draw_summary(b,tables["summary"]);draw_profile(c,tables["profile"])
    base=tables["baselines"].sort_values("mean_hns")
    d.scatter(base.mean_hns,np.arange(len(base)),s=25,c=["#b86445" if x=="DIAMOND" else "#879ba4" for x in base.method])
    d.set(yticks=range(len(base)),yticklabels=base.method,xlabel="Published mean normalized score",ylim=(-.5,len(base)-.5));d.grid(axis="x",color=".92",lw=.4);d.tick_params(axis="y",length=0);d.spines[["top","right","left"]].set_visible(False)
    for ax,title in [(a,"A  All 26 games and five runs"),(b,"B  Robust aggregate"),(c,"C  Performance profile"),(d,"D  Published comparison")]:
        ax.set_title(title,loc="left",fontweight="bold",pad=9)
    fig.suptitle("DIAMOND · beyond one average benchmark score",x=.02,ha="left",fontweight="bold")
    fig.supxlabel("Human = 1 · raw normalized values retained · baseline run-level uncertainty unavailable",fontsize=7)
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--prepare",action="store_true");p.add_argument("--output",type=Path,default=ROOT/"result");a=p.parse_args()
    if a.prepare:
        from prepare import prepare
        prepare()
    tables,sources,prov=load_tables(ROOT,a.output);setup_style();fig=compose(tables)
    export_figure(fig,a.output/"plots",sources=sources,producer=Path(__file__),dependencies=[ROOT/"prepare.py",ROOT.parents[1]/"scripts/public_data.py"],metadata={"question":"How much task/run variation is hidden by the average Atari-100k score?","panels":["A individual runs","B mean and IQM","C performance profile","D published point comparisons"],"data_kind":"public","analysis_status":"author_result_reanalysis","provenance":prov["analysis"]});plt.close(fig)

if __name__=="__main__":main()
