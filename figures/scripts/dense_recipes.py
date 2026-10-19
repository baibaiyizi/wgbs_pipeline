#!/usr/bin/env python3
"""高级证据图：仅渲染完整、已冻结的统计来源表。"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, textwrap
from pathlib import Path
os.environ.setdefault('MPLCONFIGDIR', str(Path(__file__).resolve().parents[1] / '.cache/matplotlib'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
import numpy as np
import pandas as pd
from figure_style import PROFILE, COLORS, DIVERGING, save_figure, apply_style
from render import require, checked_numeric


def draw_program_matrix(data, ax):
    require(data,['context','collection','pathway','NES','padj_context_collection'],['context','collection','pathway'])
    checked_numeric(data,['NES','padj_context_collection'])
    qvalues=data.padj_context_collection.dropna()
    if not qvalues.between(0,1).all():raise ValueError('调整P值必须在[0,1]；缺测保留为NaN')
    cmap=LinearSegmentedColormap.from_list('effect',DIVERGING);cmap.set_bad(PROFILE['scales']['missing_color'])
    contexts=[c for c in PROFILE['palettes']['context'] if c in set(data.context)]
    if set(contexts)!=set(data.context):raise ValueError('context必须在项目profile登记')
    order=list(data[['collection','pathway']].drop_duplicates().itertuples(index=False,name=None))
    matrix=data.pivot(index=['collection','pathway'],columns='context',values='NES').reindex(index=order,columns=contexts)
    if len(matrix)>40:raise ValueError('超过40行时请先生成有记录的问题子集或拆页；不默默删行')
    q=data.pivot(index=['collection','pathway'],columns='context',values='padj_context_collection').reindex(index=matrix.index,columns=contexts)
    artist=ax.imshow(matrix,cmap=cmap,norm=TwoSlopeNorm(0,*PROFILE['scales']['nes']),aspect='auto')
    row,col=np.where(q.to_numpy()<.05);ax.scatter(col,row,s=18,facecolors='none',edgecolors='#374151',linewidths=.65)
    labels=[textwrap.fill(str(p).replace('_',' '),40) for _,p in order]
    ax.set_yticks(range(len(matrix)),labels);ax.set_xticks(range(len(contexts)),contexts,rotation=35,ha='right')
    collections=list(dict.fromkeys(c for c,_ in order))
    for collection in collections:
        positions=[i for i,(c,_) in enumerate(order) if c==collection]
        if positions != list(range(min(positions),max(positions)+1)):
            raise ValueError('集合行必须在冻结顺序中连续')
        bottom,top=min(positions)-.5,max(positions)+.5
        ax.axhline(bottom,color='white',linewidth=1.5)
        ax.text(1.02,(min(positions)+max(positions))/2,str(collection),transform=ax.get_yaxis_transform(),rotation=90,va='center',ha='left',fontsize=7)
    return artist


def plot_program_evidence_matrix(data):
    apply_style()
    rows=len(data[['collection','pathway']].drop_duplicates())
    height=max(85,min(240,42+4.8*rows))
    fig,ax=plt.subplots(figsize=(183/25.4,height/25.4),layout='constrained')
    artist=draw_program_matrix(data,ax)
    cb=fig.colorbar(artist,ax=ax,label='NES',shrink=.5,pad=.12,ticks=[-3,0,3]);cb.ax.set_yticklabels(['≤−3','0','≥3'])
    ax.set_title('Program evidence · circles: BH < 0.05')
    return fig


def draw_calibration(null, test, ax):
    """绘制一个冻结的置换问题；不创建画布、不重新计算经验 P。"""
    require(null,['permutation','test','count'],['permutation','test'])
    row = test
    colors={'Open-Up':COLORS['PFOS'],'Closed-Down':COLORS['WT'],'Concordant':PROFILE['palettes']['accent']['purple']}
    if row.test not in colors:raise ValueError(f'未登记置换问题: {row.test}')
    values=pd.to_numeric(null.loc[null.test.eq(row.test),'count'],errors='raise')
    if not np.isfinite(values).all() or not values.ge(0).all() or not (values%1==0).all():raise ValueError('零分布须为非负整数计数')
    if not np.isfinite(row.B) or row.B<=0 or row.B!=int(row.B) or len(values)!=int(row.B):raise ValueError('null行数与冻结B不符')
    if not 0<=row.empirical_p<=1:raise ValueError('经验P必须在[0,1]')
    if not np.isfinite(row.observed) or row.observed<0:raise ValueError('观测计数无效')
    ax.hist(values,bins=np.arange(values.min(),values.max()+2)-.5,color=colors[row.test],alpha=.75,label='Stratified-label null',rwidth=.9)
    from matplotlib.ticker import MaxNLocator
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    observed=ax.axvline(row.observed,color='#374151',linestyle='--',linewidth=1,label='Observed')
    ax.set_title(f'{row.test}\nempirical P={row.empirical_p:.3g}')
    return {'observed':observed,'null_values':values.to_numpy(copy=True)}


def plot_background_calibration(null,tests):
    require(tests,['test','observed','empirical_p','B','seed'],['test'])
    if tests.empty:raise ValueError('至少需要一个冻结问题')
    apply_style()
    fig,axes=plt.subplots(1,len(tests),figsize=(183/25.4,72/25.4),layout='constrained',squeeze=False,sharey=True)
    for label,ax,row in zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ',axes[0],tests.itertuples()):
        result=draw_calibration(null,row,ax)
        ax.set_title(f'{label}  '+ax.get_title())
    axes[0,0].set_ylabel('Permutations')
    fig.supxlabel('Gene count',fontsize=8)
    fig.legend(handles=[result['observed']],loc='outside upper center',frameon=False,fontsize=7)
    return fig


def draw_locus(data, ax):
    """同一位点内不同组学保持各自单位，在调用者轴上绘制。"""
    data=data.copy()
    require(data,['gene_id','symbol','assay','chr','start','end','effect','unit','direction'])
    checked_numeric(data,['start','end','effect'])
    if data.gene_id.nunique()!=1 or data.chr.nunique()!=1:raise ValueError('一个位点轴须为同一个gene和chr')
    if (data.start>data.end).any():raise ValueError('start>end')
    lanes={'WGBS':0,'ATAC':1,'RNA':2};colors={'positive':COLORS['PFOS'],'negative':COLORS['WT'],'zero':PROFILE['palettes']['de']['ns']}
    lane_labels=[]
    for assay in lanes:
        units=data.loc[data.assay.eq(assay),'unit'].unique()
        if len(units)>1:raise ValueError('同一locus/assay包含多量纲，需独立分面')
        unit=str(units[0]).removeprefix(assay+' ') if len(units) else 'not measured'
        lane_labels.append(assay+'\n'+textwrap.fill(unit,17))
    artists=[]
    for row in data.itertuples():
        if row.assay not in lanes or row.direction not in colors:raise ValueError('未登记assay/direction')
        y=lanes[row.assay];color=colors[row.direction]
        artists.extend(ax.plot([row.start,row.end],[y,y],color=color,linewidth=4,solid_capstyle='round'))
        if row.start==row.end:ax.scatter(row.start,y,s=25,c=color)
        ax.annotate(f'{row.effect:+.3g}',((row.start+row.end)/2,y),xytext=(0,6),textcoords='offset points',ha='center',fontsize=7)
    ax.set(yticks=list(lanes.values()),yticklabels=lane_labels,ylim=(-.6,2.7),xlabel='GRCm39 coordinate',title=f'{data.symbol.iloc[0]} | {data.chr.iloc[0]}');ax.margins(x=.1)
    ax.ticklabel_format(axis='x',style='plain',useOffset=False)
    return artists


def plot_shared_locus_tracks(data):
    apply_style()
    genes=list(dict.fromkeys(data.gene_id))
    if not genes:raise ValueError('位点源表为空')
    height=max(65,min(240,20+45*len(genes)))
    fig,axes=plt.subplots(len(genes),1,figsize=(183/25.4,height/25.4),layout='constrained',squeeze=False)
    for ax,gene in zip(axes[:,0],genes):
        draw_locus(data.loc[data.gene_id.eq(gene)],ax)
    return fig


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--kind',choices=['program_nes','calibration','locus'],required=True);p.add_argument('--input',type=Path,required=True);p.add_argument('--tests',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    data=pd.read_csv(a.input,sep='\t');secondary=None
    if a.kind=='calibration':
        if a.tests is None:p.error('calibration要求--tests，不能重算或猜测经验P')
        secondary=pd.read_csv(a.tests,sep='\t');fig=plot_background_calibration(data,secondary)
    elif a.kind=='program_nes':fig=plot_program_evidence_matrix(data)
    else:fig=plot_shared_locus_tracks(data)
    a.output.mkdir(parents=True,exist_ok=True);outputs=save_figure(fig,a.output/'figure.pdf');width,height=fig.get_size_inches()*25.4;plt.close(fig)
    sha=lambda path:hashlib.sha256(Path(path).read_bytes()).hexdigest()
    shutil.copy2(a.input,a.output/'source.tsv');inputs={'source.tsv':sha(a.input)}
    if a.tests:shutil.copy2(a.tests,a.output/'tests.tsv');inputs['tests.tsv']=sha(a.tests)
    record={'status':'COMPLETED','kind':a.kind,'input_sha256':inputs,'rows':len(data),'script_sha256':sha(__file__),'style_sha256':sha(Path(__file__).with_name('figure_style.py')),'width_mm':float(width),'height_mm':float(height),'profile_sha256':sha(Path(__file__).resolve().parent/'../config/figure_style.json'),'statistics_recomputed':False,'outputs':{k:sha(v) for k,v in outputs.items()}}
    (a.output/'figure.json').write_text(json.dumps(record,indent=2)+'\n');print(json.dumps({'status':'COMPLETED','kind':a.kind,'rows':len(data)}))
if __name__=='__main__':main()
