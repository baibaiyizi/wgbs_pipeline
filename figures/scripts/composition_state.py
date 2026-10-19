"""同一原生画布上的配对组成、组成效应、类型内状态与供者表达。"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Patch
from figurekit import setup_style, export_figure
from figurekit import sha256

TYPE_COLORS=["#80A5C7","#D799B1","#B8C494","#D9B879","#9ABEB8","#AD9EC4","#BFA895","#B2B5BA","#DD9D91","#9BB1D0","#C3B7C9"]
HATCHES=["","//","..","xx","\\\\","++","oo","--","**","||","OO"]
SHORT={"CD14+ Monocytes":"CD14 mono","FCGR3A+ Monocytes":"FCGR3A mono","CD4 T cells":"CD4 T","CD8 T cells":"CD8 T","B cells":"B","NK cells":"NK","Dendritic cells":"DC","Megakaryocytes":"Megakaryo","Plasmacytoid dendritic cells":"pDC"}

def short(name):
    return SHORT.get(name,name.replace(" cells","").replace(" Monocytes"," mono").replace("Dendritic","DC"))

def condition_label(value,capitalized=False):
    labels={"ctrl":"Control","stim":"Stimulated"} if capitalized else {"ctrl":"control","stim":"stimulated"}
    return labels.get(value,value)

def label(ax,value):
    ax.text(-.15,1.08,value,transform=ax.transAxes,fontweight="bold",fontsize=10,va="bottom")

def draw_composition(ax,props,meta,types,cfg):
    samples=[]
    for subj in sorted(meta.subject_id.unique()):
        for cond in [cfg["control"],cfg["case"]]: samples.append(meta.loc[(meta.subject_id==subj)&(meta.condition==cond),"sample_id"].iloc[0])
    matrix=props.pivot(index="sample_id",columns="cell_type",values="proportion").loc[samples,types]
    positions=np.arange(len(samples))+.25*np.repeat(np.arange(len(samples)//2),2)
    bottom=np.zeros(len(samples)); handles=[]
    for i,ct in enumerate(types):
        color=TYPE_COLORS[i%len(TYPE_COLORS)]; hatch=HATCHES[i%len(HATCHES)]
        ax.bar(positions,matrix[ct],bottom=bottom,width=.82,color=color,edgecolor="#555555",linewidth=.25,hatch=hatch)
        bottom+=matrix[ct].to_numpy(); handles.append(Patch(facecolor=color,edgecolor="#555555",hatch=hatch,label=short(ct),linewidth=.25))
    ax.set_xticks(positions.reshape(-1,2).mean(axis=1),sorted(meta.subject_id.unique()),rotation=45,ha="right")
    ax.set_ylim(0,1); ax.set_ylabel("Captured cell fraction")
    ax.set_xlabel(f'Donor ({condition_label(cfg["control"])}, {condition_label(cfg["case"])})')
    ax.set_yticks([0,.25,.5,.75,1]); ax.set_xlim(positions[0]-.7,positions[-1]+.7)
    return handles

def draw_effect(ax,comp,types,cfg):
    frame=comp.set_index("cell_type").loc[types]
    for i,(_,row) in enumerate(frame.iterrows()):
        ax.plot([row.ci_low,row.ci_high],[i,i],color="#50585F",lw=.8)
        ax.plot(row.effect,i,"o",ms=4,mfc="#303E4A" if row.padj<cfg["alpha"] else "white",mec="#303E4A",mew=.8)
    ax.axvline(0,color="#8C9094",lw=.6,ls=(0,(3,3)))
    ax.set_yticks(range(len(types)),[short(t) for t in types]); ax.invert_yaxis()
    ax.set_xlabel(f'{condition_label(cfg["case"],True)} − {condition_label(cfg["control"])}\n(arcsine √fraction)')
    ax.set_ylim(len(types)-.5,-.5)

def draw_state(ax,frame,status,types,cfg):
    genes=cfg["display_genes"]
    mat=frame.pivot(index="gene_id",columns="cell_type",values="log2FoldChange").reindex(index=genes,columns=types)
    padj=frame.pivot(index="gene_id",columns="cell_type",values="padj_global").reindex(index=genes,columns=types)
    finite=mat.to_numpy()[np.isfinite(mat.to_numpy())]
    bound=max(1,float(np.ceil(np.max(np.abs(finite))))) if len(finite) else 1
    cmap=LinearSegmentedColormap.from_list("state_effect",["#477EA8","#FCFCFC","#BC617C"]); cmap.set_bad("#D4D4D4")
    image=ax.imshow(mat.to_numpy(),aspect="auto",cmap=cmap,norm=TwoSlopeNorm(vmin=-bound,vcenter=0,vmax=bound),interpolation="none")
    n=status.set_index("cell_type").n_pairs
    ax.set_xticks(range(len(types)),[f"{short(ct)}\n"+(f"n={int(n[ct])}" if n.get(ct,0)>0 else "not fit") for ct in types],rotation=55,ha="right")
    ax.set_yticks(range(len(genes)),genes)
    # Signed numbers retain effect direction in grayscale; the separate dot only marks FDR.
    for i,j in np.argwhere(np.isfinite(mat.to_numpy())):
        ax.text(j,i,f"{mat.iloc[i,j]:+.1f}",ha="center",va="center",fontsize=7,color="#1B252E")
    for i,j in np.argwhere(padj.to_numpy()<cfg["alpha"]): ax.plot(j+.34,i-.31,".",color="#1B252E",ms=2.5)
    ax.tick_params(length=0)
    for s in ax.spines.values(): s.set_visible(False)
    return image

def draw_pair(ax,normalized,cfg):
    sel=cfg["display_pair"]
    sub=normalized.loc[(normalized.gene_id==sel["gene"])&(normalized.cell_type==sel["cell_type"])]
    if sub.empty: raise ValueError("selected display pair is not available; change display configuration explicitly")
    wide=sub.pivot(index="subject_id",columns="condition",values="normalized_count")[[cfg["control"],cfg["case"]]]
    if wide.isna().any().any(): raise ValueError("display pair has incomplete donor observations")
    for _,row in wide.iterrows():
        vals=np.log2(row.to_numpy()+1)
        ax.plot([0,1],vals,color="#A7ACB0",lw=.65,zorder=1)
        ax.scatter([0,1],vals,c=["#608DB6","#C57995"],s=14,edgecolors="white",linewidths=.3,zorder=2)
    ax.set_xticks([0,1],[condition_label(cfg["control"],True),condition_label(cfg["case"],True)]); ax.set_xlim(-.25,1.25)
    ax.set_ylabel("log2(normalized count + 1)")
    ax.set_title(f'{sel["gene"]} · {short(sel["cell_type"])}',loc="left",pad=9)

def render(output,cfg):
    output=Path(output); tables=output/"tables"
    paths=[tables/name for name in ["composition_proportions.tsv","sample_metadata.tsv","composition_effects.tsv","display_state_effects.tsv","state_status.tsv","display_normalized_counts.tsv"]]
    props,meta,comp,state,status,normed=[pd.read_csv(p,sep="\t",dtype={"sample_id":str,"subject_id":str}) for p in paths]
    # Full cell-type universe and a fixed gene list; layout never selects positive results.
    types=sorted(props.cell_type.unique())
    setup_style()
    plt.rcParams["hatch.linewidth"] = .35
    fig=plt.figure(figsize=(183/25.4,183/25.4))
    # Coordinates are frozen at final physical size; no raster/panel media are inputs.
    axes=[fig.add_axes(r) for r in [[.085,.615,.455,.305],[.735,.615,.235,.305],[.085,.19,.455,.285],[.735,.19,.235,.285]]]
    handles=draw_composition(axes[0],props,meta,types,cfg)
    draw_effect(axes[1],comp,types,cfg)
    im=draw_state(axes[2],state,status,types,cfg)
    draw_pair(axes[3],normed,cfg)
    for ax,letter in zip(axes,"ABCD"):label(ax,letter)
    fig.legend(handles=handles,loc="upper center",bbox_to_anchor=(.49,.545),ncol=min(4,len(types)),handlelength=1.3,columnspacing=1.2,labelspacing=.45)
    cax=fig.add_axes([.085,.055,.18,.013])
    cb=fig.colorbar(im,cax=cax,orientation="horizontal"); cb.ax.tick_params(labelsize=7,length=2,pad=2)
    cb.set_label("Log2 fold change",fontsize=8,labelpad=2)
    metadata={"data_kind":"public","composition_method":"source_data_shared_canvas","actual_panel_count":4,"input_media_files":[],"data_geometry_unchanged":True,"statistical_unit":"donor","n_pairs":int(meta.subject_id.nunique()),"direction":f'{cfg["case"]} - {cfg["control"]}',"composition_effect_scale":"asin_sqrt_proportion","composition_interval":"moderated 95% CI","state_effect_scale":"log2 fold change","display_gene_policy":cfg["display_gene_policy"],"layout_rationale":"one two-row canvas connects paired captured composition and effect estimates to a shared gene-type response matrix and actual paired donor expression","panel_labels":["A","B","C","D"],"panel_axes_bounds":[list(ax.get_position().bounds) for ax in axes]}
    rec=export_figure(fig,output/"plots/composition_state",sources=paths,producer=__file__,metadata=metadata)
    plt.close(fig)
    return rec


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--result",required=True,type=Path,help="completed composition_state analysis directory")
    result=parser.parse_args().result.resolve()
    analysis=json.loads((result/"analysis_receipt.json").read_text())
    if analysis["status"]!="COMPLETED":raise ValueError("analysis incomplete")
    import importlib.util
    validator_path=Path(analysis["analysis_root"])/"run.py"
    if sha256(validator_path)!=analysis["analysis_code_sha256"]["run.py"]:
        raise ValueError("STALE_CODE: analysis validator changed")
    spec=importlib.util.spec_from_file_location("composition_state_analysis",validator_path)
    validator=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(validator)
    validator.plot(result,Path(__file__).resolve().parent)
