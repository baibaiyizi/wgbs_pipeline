#!/usr/bin/env python3
"""从冻结逐细胞表计算20个固定DPT区间内的描述性命运均值。"""
from pathlib import Path
import hashlib,json
import numpy as np,pandas as pd
ROOT=Path(__file__).resolve().parent
FATES=['pDC','cDC2','CD14+ Mono','Normoblast']

def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def summarize():
    data=ROOT/'data';source=data/'cells.tsv.gz';upstream=json.loads((data/'analysis_receipt.json').read_text())
    if digest(source)!=upstream['outputs'][source.name]:raise ValueError('逐细胞冻结表已变化')
    cells=pd.read_csv(source,sep='\t');cols=['fate_'+f for f in FATES]
    means=pd.read_csv(data/'mean_fates.tsv',sep='\t',index_col='cell_type')
    recomputed=cells.groupby('cell_type')[cols].mean().reindex(means.index)
    if not np.allclose(means[cols],recomputed,atol=1e-7,rtol=0):raise ValueError('细胞类型均值与逐细胞冻结表不一致')
    edges=np.linspace(0,1,21);bins=pd.cut(cells.dpt,bins=edges,labels=False,include_lowest=True,right=True)
    if bins.isna().any():raise ValueError('DPT不在0–1范围内')
    result=cells.groupby(bins)[cols].mean().reindex(range(20))
    result.insert(0,'n_cells',bins.value_counts().reindex(range(20),fill_value=0))
    result.insert(0,'dpt_center',(edges[:-1]+edges[1:])/2)
    result.insert(0,'dpt_right',edges[1:]);result.insert(0,'dpt_left',edges[:-1]);result.index.name='bin'
    result.to_csv(data/'dpt_binned_fates.tsv',sep='\t',float_format='%.10g')
    receipt={'status':'COMPLETED','input_cell_sha256':digest(source),'summary_producer_sha256':digest(Path(__file__)),'parameters':{'bins':20,'range':[0,1],'edges':edges.tolist(),'interval':'(left,right], first bin includes 0','aggregation':'arithmetic mean over all observed cells in each bin','CI':'not estimated','GAM':'not fitted','empty_bins':'NaN, shown as gaps'},'n_cells':len(cells),'interpretation':'descriptive mixture of cell states, not a cell-level or donor-level independent replicate comparison','mean_table_rounding_tolerance':1e-7,'outputs':{name:digest(data/name) for name in ['mean_fates.tsv','dpt_binned_fates.tsv']}}
    (data/'summary_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':summarize()
