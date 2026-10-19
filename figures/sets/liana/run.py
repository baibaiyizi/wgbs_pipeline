#!/usr/bin/env python3
"""离线绘图：跨切片程序 → LR 特征与细胞邻域 → 同一组织空间定位。"""
from pathlib import Path
import argparse,hashlib,json,shutil,sys
import numpy as np,pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from figurekit import setup_style,export_figure
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
ROOT=Path(__file__).resolve().parent
FACTORS=[f'Factor{i+1}' for i in range(5)]
GROUPS={'group_1':('Myogenic','#7570b3'),'group_2':('Ischemic','#d95f02'),'group_3':('Fibrotic','#1b9e77')}

def factor_matrix(ax,summary):
    raw=summary[FACTORS].to_numpy().T
    # Normalization is a declared display transform, preserving per-factor sample differences.
    denom=np.max(raw,axis=1,keepdims=True);scaled=np.divide(raw,denom,out=np.zeros_like(raw),where=denom!=0)
    im=ax.imshow(scaled,cmap='Blues',vmin=0,vmax=1,aspect='auto',interpolation='nearest')
    ax.set_yticks(range(5),[f'F{i+1}' for i in range(5)]);ax.set_xticks(range(len(summary)),summary.hca_sample_id,rotation=90)
    ax.tick_params(length=0,pad=2)
    for spine in ax.spines.values():spine.set_visible(False)
    ax.set_title('A  Programs across tissue sections',loc='left',pad=15)
    for i,g in enumerate(summary.patient_group):ax.add_patch(plt.Rectangle((i-.5,-.95),1,.3,facecolor=GROUPS[g][1],clip_on=False,linewidth=0))
    return im

def loading_panel(ax,loads):
    top=loads.sort_values('Factor1',ascending=False).head(12).iloc[::-1]
    labels=top.interaction.str.replace('^',' → ',regex=False)
    ax.hlines(np.arange(len(top)),0,top.Factor1,color='#c7d4dc',linewidth=2)
    ax.scatter(top.Factor1,np.arange(len(top)),s=15,color='#306c8e')
    ax.set_yticks(np.arange(len(top)),labels);ax.tick_params(axis='y',length=0)
    ax.set_xlabel('Factor 1 loading');ax.set_title('B  Top ligand–receptor features',loc='left',pad=7)
    ax.spines[['top','right','left']].set_visible(False);ax.set_xlim(left=0)

def colocalization(ax,interactions):
    order=sorted(set(interactions.target)|set(interactions.predictor))
    values=interactions.pivot(index='target',columns='predictor',values='importances').reindex(index=order,columns=order)
    keep=interactions.pivot(index='target',columns='predictor',values='keep').reindex(index=order,columns=order).eq(True)
    im=ax.imshow(np.ma.masked_invalid(values.to_numpy()),cmap=plt.colormaps['RdBu_r'].with_extremes(bad='#eeeeee'),vmin=-5,vmax=5,interpolation='nearest')
    for y,x in np.argwhere(keep.to_numpy(dtype=bool)):ax.text(x,y,'•',ha='center',va='center',fontsize=9)
    ax.set_xticks(range(len(order)),order,rotation=90);ax.set_yticks(range(len(order)),order);ax.tick_params(length=0,pad=2)
    ax.set_ylabel('Target',labelpad=1)
    ax.set_title('C  Spatial cell-type association',loc='left',pad=7)
    for sp in ax.spines.values():sp.set_visible(False)
    return im

def tissue(ax,spatial,key,title,vmax):
    im=ax.scatter(spatial.x,spatial.y,c=spatial[key],cmap='magma',vmin=0,vmax=vmax,s=2.4,linewidth=0,rasterized=True)
    ax.set_aspect('equal');ax.invert_yaxis();ax.set_axis_off();ax.set_title(title,loc='left',pad=5)
    return im

def draw(summary,loads,ints,spatial):
    setup_style();fig=plt.figure(figsize=(183/25.4,190/25.4))
    # Positions are fixed at final physical dimensions; plots own the content, not export.
    axa=fig.add_axes([.083,.765,.775,.147]);im=factor_matrix(axa,summary)
    ca=fig.add_axes([.885,.79,.012,.09]);cb=fig.colorbar(im,cax=ca,ticks=[0,.5,1]);cb.set_label('Within-factor fraction of max',labelpad=4)
    axb=fig.add_axes([.25,.355,.23,.29]);loading_panel(axb,loads)
    axc=fig.add_axes([.61,.395,.32,.245]);hm=colocalization(axc,ints)
    cc=fig.add_axes([.65,.348,.22,.009]);cb=fig.colorbar(hm,cax=cc,orientation='horizontal',ticks=[-5,0,5]);cb.set_label('Median linear-model t value',labelpad=1)
    fmax=float(spatial.Factor1.max())
    for i,(key,title) in enumerate([('Factor1','D  Program 1 | ACH0014'),('FN1^ITGA5_ITGB1','E  FN1 → ITGA5/ITGB1'),('SPP1^ITGA5_ITGB1','F  SPP1 → ITGA5/ITGB1')]):
        ax=fig.add_axes([.035+i*.325,.079,.28,.195]);im=tissue(ax,spatial,key,title,fmax if i==0 else 1)
        if i==0:
            cax=fig.add_axes([.075,.048,.18,.008]);cb=fig.colorbar(im,cax=cax,orientation='horizontal',ticks=[0,fmax]);cb.ax.set_xticklabels(['0',f'{fmax:.2g}']);cb.set_label('NMF score',labelpad=1)
        elif i==2:
            cax=fig.add_axes([.45,.048,.37,.008]);cb=fig.colorbar(im,cax=cax,orientation='horizontal',ticks=[0,.5,1]);cb.set_label('Spatially weighted cosine',labelpad=1)
    fig.text(.035,.975,'Spatial communication | programs, context and location',va='top',fontsize=10,weight='bold')
    handles=[Patch(facecolor=color,label=name) for name,color in GROUPS.values()]
    fig.legend(handles=handles,loc='upper right',bbox_to_anchor=(.87,.961),ncols=3,fontsize=7,handlelength=1,columnspacing=1.2)
    return fig

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path,default=ROOT/'result');args=ap.parse_args()
    data=ROOT/'data';receipt=json.loads((data/'analysis_receipt.json').read_text())
    with (ROOT/'prepare.py').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=receipt['analysis_producer_sha256']:raise ValueError('分析源码 prepare.py 已变化；须重新分析，重新绘图不能更新分析来源')
    summary=pd.read_csv(data/'factor_samples.tsv',sep='\t')
    summary['group_order']=summary.patient_group.map({'group_1':0,'group_2':1,'group_3':2});summary=summary.sort_values(['group_order','hca_sample_id']).reset_index(drop=True)
    loads=pd.read_csv(data/'lr_loadings.tsv',sep='\t');ints=pd.read_csv(data/'ct_interactions.tsv',sep='\t');spatial=pd.read_csv(data/'spatial_ACH0014.tsv',sep='\t')
    if len(summary)!=receipt['n_slides'] or summary.hca_sample_id.duplicated().any():raise ValueError('切片数量或ID不一致')
    if not np.isfinite(loads[FACTORS]).all().all():raise ValueError('NMF 载荷非有限')
    for name,expected in receipt['outputs'].items():
        path=data/name
        if path.resolve().parent!=data.resolve():raise ValueError('源表路径越界')
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:raise ValueError(f'冻结源表已变化：{name}')
    tables=args.output/'tables';tables.mkdir(parents=True,exist_ok=True)
    for p in data.glob('*'):
        if p.is_file():shutil.copy2(p,tables/p.name)
    fig=draw(summary,loads,ints,spatial)
    export_figure(fig,args.output/'plots',sources=[tables/p for p in ['factor_samples.tsv','lr_loadings.tsv','ct_interactions.tsv','spatial_ACH0014.tsv']],producer=Path(__file__),dependencies=[ROOT/'prepare.py',data/'analysis_receipt.json',data/'execution_receipt.json'],metadata={'question':'跨切片的空间 LR 程序由哪些分子特征与细胞邻域支持，并位于何处？','panels':['A factor/sample matrix','B Factor1 top12 LR loadings','C spatial cell-type t values','D-F same-slide program and two LR scores'],'data_kind':'public','analysis_status':receipt['analysis_status'],'analysis_receipt':receipt,'display_transforms':{'A':'each factor divided by its maximum slide mean','B':'top12 by descending Factor1 loading','C':'color saturation at -5/5; dots use author importance and gain_R2 thresholds'},'independent_unit':'tissue section for descriptive aggregation; donor independence not assumed','statistics_recomputed':False})
    plt.close(fig)
if __name__=='__main__':main()
