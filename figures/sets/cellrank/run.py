#!/usr/bin/env python3
"""读取冻结小表，离线绘制造血身份—伪时间—四条命运概率。"""
from pathlib import Path
import argparse,hashlib,json,shutil,sys
import numpy as np,pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'))
from figurekit import setup_style,export_figure
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
ROOT=Path(__file__).resolve().parent
TYPES=['HSC','MK/E prog','Proerythroblast','Erythroblast','Normoblast','G/M prog','CD14+ Mono','cDC2','pDC']
COLORS=['#3b4992','#008b8b','#f2b447','#e67e22','#b24745','#83a95c','#0085a8','#9b6b9e','#663f77']
TERMINAL=['pDC','cDC2','CD14+ Mono','Normoblast']

def embedding(ax,df,values,*,categorical=False,title=''):
    order=np.arange(len(df)) if categorical else np.argsort(values,kind='stable')
    kw={'c':np.asarray(values)[order]}
    if not categorical:kw.update(cmap='viridis',vmin=0,vmax=1)
    artist=ax.scatter(df.umap_1.to_numpy()[order],df.umap_2.to_numpy()[order],s=.5,linewidths=0,rasterized=True,**kw)
    ax.set_aspect('equal');ax.set_xticks([]);ax.set_yticks([])
    for spine in ax.spines.values():spine.set_visible(False)
    ax.set_title(title,loc='left',pad=4)
    return artist

def draw(df,means,trend):
    setup_style();fig=plt.figure(figsize=(183/25.4,147/25.4))
    gs=fig.add_gridspec(4,4,height_ratios=[1,.17,.68,.09],left=.035,right=.985,top=.905,bottom=.065,wspace=.16,hspace=.28)
    palette=dict(zip(TYPES,COLORS))
    axa=fig.add_subplot(gs[0,:2]);embedding(axa,df,df.cell_type.map(palette),categorical=True,title='A  Cell identities')
    axb=fig.add_subplot(gs[0,2:]);pt=embedding(axb,df,df.dpt,title='B  Diffusion pseudotime')
    # Both coordinate panels preserve the same aspect and extent; descriptive legends get their own row.
    legend=fig.add_subplot(gs[1,:3]);legend.axis('off')
    handles=[Line2D([],[],marker='o',linestyle='',markersize=3,color=c,label=t) for t,c in palette.items()]
    legend.legend(handles=handles,ncols=3,loc='center',columnspacing=1.1,handletextpad=.4,fontsize=7)
    cax=fig.add_subplot(gs[1,3]);pos=cax.get_position();cax.set_position([pos.x0,pos.y0+.016,pos.width,pos.height*.33])
    cb=fig.colorbar(pt,cax=cax,orientation='horizontal',ticks=[0,.5,1]);cb.set_label('Pseudotime',labelpad=2);cb.ax.xaxis.set_label_position('top')
    for i,name in enumerate(TERMINAL):
        ax=fig.add_subplot(gs[2,i]);image=embedding(ax,df,df['fate_'+name],title=f'{chr(67+i)}  {name}')
    cbax=fig.add_subplot(gs[3,1:3]);pos=cbax.get_position();cbax.set_position([pos.x0,pos.y0,pos.width,pos.height*.5])
    cb=fig.colorbar(image,cax=cbax,orientation='horizontal',ticks=[0,.5,1]);cb.set_label('Fate probability',labelpad=1)
    fig.text(.035,.977,f'Hematopoiesis | {len(df):,} cells | shared cell coordinates',ha='left',va='top',fontsize=10,weight='bold')
    # Keep the six original coordinate panels at their designed physical sizes.
    # Add summaries on the same native canvas, without raster panel assembly.
    fig.canvas.draw()
    positions=[(ax,ax.get_position().frozen()) for ax in fig.axes]
    texts=[(txt,txt.get_position()) for txt in fig.texts]
    ratio=147/220;offset=73/220
    fig.set_size_inches(183/25.4,220/25.4)
    for ax,pos in positions:ax.set_position([pos.x0,offset+ratio*pos.y0,pos.width,ratio*pos.height])
    for txt,(x,y) in texts:txt.set_position((x,offset+ratio*y))
    axg=fig.add_axes([.19,.077,.275,.213])
    axg.imshow(means[['fate_'+n for n in TERMINAL]].to_numpy(),vmin=0,vmax=1,cmap='viridis',aspect='auto',interpolation='nearest')
    axg.set_yticks(range(len(means)),means.index);axg.set_xticks(range(4),TERMINAL,rotation=40,ha='right')
    axg.tick_params(length=0,pad=2);axg.set_title('G  Mean fate by cell type',loc='left',pad=6)
    for spine in axg.spines.values():spine.set_visible(False)
    axh=fig.add_axes([.60,.077,.36,.213])
    for name in TERMINAL:axh.plot(trend.dpt_center,trend['fate_'+name],color=palette[name],linewidth=1.2)
    axh.set(xlim=(0,1),ylim=(0,1),xlabel='Pseudotime (20 fixed bins)',ylabel='Mean fate probability')
    axh.set_xticks([0,.5,1]);axh.set_yticks([0,.5,1]);axh.spines[['top','right']].set_visible(False)
    axh.set_title('H  Binned fate trend',loc='left',pad=6)
    fig.text(.60,.014,'Descriptive means; colours follow cell-type legend',fontsize=7)
    return fig

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--output',type=Path,default=ROOT/'result');args=ap.parse_args()
    data=ROOT/'data';source=data/'cells.tsv.gz';receipt=json.loads((data/'analysis_receipt.json').read_text())
    with (ROOT/'prepare.py').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=receipt['analysis_producer_sha256']:raise ValueError('分析源码 prepare.py 已变化；须重新分析，重新绘图不能更新分析来源')
    summary=json.loads((data/'summary_receipt.json').read_text())
    with (ROOT/'summarize.py').open('rb') as stream:
        if hashlib.file_digest(stream,'sha256').hexdigest()!=summary['summary_producer_sha256']:raise ValueError('汇总源码 summarize.py 已变化；须重新汇总')
    df=pd.read_csv(source,sep='\t')
    if len(df)!=receipt['n_cells'] or df.cell_id.duplicated().any():raise ValueError('细胞数或独立标识不一致')
    for name in TERMINAL:
        if not df['fate_'+name].between(-1e-7,1+1e-7).all():raise ValueError('非法命运概率')
    if not np.allclose(df[['fate_'+n for n in TERMINAL]].sum(axis=1),1,atol=1e-5):raise ValueError('命运概率行和异常')
    for name,expected in receipt['outputs'].items():
        path=data/name
        if path.resolve().parent!=data.resolve():raise ValueError('源表路径越界')
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:raise ValueError(f'冻结源表已变化：{name}')
    if summary['input_cell_sha256']!=receipt['outputs']['cells.tsv.gz']:raise ValueError('汇总与逐细胞输入不匹配')
    for name,expected in summary['outputs'].items():
        with (data/name).open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=expected:raise ValueError('汇总表已变化')
    tables=args.output/'tables';tables.mkdir(parents=True,exist_ok=True)
    for p in data.glob('*'):
        if p.is_file():shutil.copy2(p,tables/p.name)
    means=pd.read_csv(data/'mean_fates.tsv',sep='\t',index_col='cell_type')
    trend=pd.read_csv(data/'dpt_binned_fates.tsv',sep='\t')
    fig=draw(df,means,trend)
    export_figure(fig,args.output/'plots',sources=[tables/name for name in ['cells.tsv.gz','mean_fates.tsv','dpt_binned_fates.tsv']],producer=Path(__file__),dependencies=[ROOT/'prepare.py',ROOT/'summarize.py',data/'analysis_receipt.json',data/'summary_receipt.json',data/'execution_receipt.json'],metadata={'question':'从已知 HSC 起点观察细胞状态排序及各终末态的吸收概率','panels':['A cell identity','B diffusion pseudotime','C-F terminal fate probabilities','G cell-type mean fate','H descriptive mean fate across 20 DPT bins'],'data_kind':'public','analysis_status':receipt['analysis_status'],'analysis_receipt':receipt,'summary_receipt':summary,'independent_unit':'cell for state mapping; cells are not donor replicates','all_cells_displayed':True,'statistics_recomputed':False})
    plt.close(fig)
if __name__=='__main__':main()
