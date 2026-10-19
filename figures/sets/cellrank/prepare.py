#!/usr/bin/env python3
"""从作者公开预处理对象重算 DPT / CellRank；与离线绘图分开。"""
from pathlib import Path
import argparse, hashlib, json, urllib.request, importlib.metadata as md
import os
from datetime import datetime, timezone
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMBA_NUM_THREADS'):
    os.environ.setdefault(key,'8')
ROOT=Path(__file__).resolve().parent
URL='https://ndownloader.figshare.com/files/41676384'
COMMIT='8020e797c0afcde5ba9b8c2f0182b1c25d56f11f'
TYPES=['HSC','MK/E prog','Proerythroblast','Erythroblast','Normoblast','G/M prog','CD14+ Mono','cDC2','pDC']
TERMINAL=['pDC','cDC2','CD14+ Mono','Normoblast']

def digest(path):
    with Path(path).open('rb') as handle:return hashlib.file_digest(handle,'sha256').hexdigest()

def main():
    producer_sha256=digest(Path(__file__))
    started_at=datetime.now(timezone.utc).isoformat()
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--download',action='store_true');args=parser.parse_args()
    cache=ROOT/'.cache';cache.mkdir(exist_ok=True);data=ROOT/'data';data.mkdir(exist_ok=True)
    source=cache/'gex_preprocessed.h5ad'
    if args.download and not source.exists():urllib.request.urlretrieve(URL,source)
    if not source.exists():raise FileNotFoundError('运行 prepare.py --download 获取公开预处理对象')
    with source.open('rb') as stream:
        if hashlib.file_digest(stream,'md5').hexdigest()!='40cfc673d5743c5095171802872f66a0':raise ValueError('下载对象与 Figshare MD5 不一致')
    import anndata as ad, scanpy as sc, cellrank as cr, numpy as np, pandas as pd
    import petsc4py, slepc4py  # sparse Schur is required; never silently densify 24,440 cells
    sc.settings.n_jobs=8
    raw=ad.read_h5ad(source,backed='r')
    if 'MultiVI_latent' not in raw.obsm or 'l2_cell_type' not in raw.obs:raise ValueError('作者字段缺失')
    mask=raw.obs.l2_cell_type.isin(TYPES).values
    # 本分支仅需潜在空间；复制两条预先指定的 marker 供图形校验，不复制原始大矩阵。
    genes=[g for g in ['RUNX2','TCF4'] if g in raw.var_names]
    x=raw[mask,genes].X
    if hasattr(x,'toarray'):x=x.toarray()
    a=ad.AnnData(X=x,obs=raw.obs.loc[mask].copy(),var=pd.DataFrame(index=genes))
    a.obsm['MultiVI_latent']=raw.obsm['MultiVI_latent'][mask].copy()
    a.obs['l2_cell_type']=a.obs.l2_cell_type.astype('category').cat.remove_unused_categories()
    raw.file.close();print('Subset',a.shape,flush=True)
    sc.pp.neighbors(a,use_rep='MultiVI_latent',random_state=0)
    sc.tl.umap(a,random_state=0)
    sc.tl.diffmap(a,n_comps=15,random_state=0)
    hsc=np.flatnonzero(a.obs.l2_cell_type.to_numpy()=='HSC')
    # 作者 notebook 使用 X_diffmap[:,5]；保留零起始索引并在回执中明示。
    root=int(hsc[np.argmax(a.obsm['X_diffmap'][hsc,5])]);a.uns['iroot']=root
    sc.tl.dpt(a,n_dcs=6)
    if not np.isfinite(a.obs.dpt_pseudotime).all():raise ValueError('DPT 含非有限值；邻域图需复核')
    a.write_h5ad(cache/'dpt.h5ad')
    k=cr.kernels.PseudotimeKernel(a,time_key='dpt_pseudotime').compute_transition_matrix(threshold_scheme='soft')
    g=cr.estimators.GPCCA(k)
    g.compute_schur(n_components=20,method='krylov')
    g.compute_macrostates(6,cluster_key='l2_cell_type')
    actual=list(g.macrostates.cat.categories);print('Macrostates',actual,flush=True)
    if not set(TERMINAL).issubset(actual):raise ValueError(f'未恢复作者指定终末态：{actual}')
    g.set_terminal_states(TERMINAL)
    g.compute_fate_probabilities(tol=1e-10,solver='gmres',use_petsc=False,n_jobs=1)
    fate=np.asarray(g.fate_probabilities)
    np.save(cache/'fate_probabilities.npy',fate)
    print('Maximum probability-row error',float(np.max(np.abs(fate.sum(axis=1)-1))),flush=True)
    if not np.allclose(fate.sum(axis=1),1,atol=1e-5):raise ValueError('命运概率行和异常')
    cells=pd.DataFrame({'cell_id':a.obs_names,'cell_type':a.obs.l2_cell_type.astype(str),'umap_1':a.obsm['X_umap'][:,0],'umap_2':a.obsm['X_umap'][:,1],'dpt':a.obs.dpt_pseudotime.to_numpy(),'is_root':np.arange(a.n_obs)==root})
    for i,name in enumerate(g.fate_probabilities.names):cells['fate_'+name]=fate[:,i]
    for i,gene in enumerate(genes):cells['expression_'+gene]=x[:,i]
    cells.to_csv(data/'cells.tsv.gz',sep='\t',index=False,float_format='%.8g')
    summary=cells.groupby('cell_type',sort=False).agg(n=('cell_id','size'),median_dpt=('dpt','median')).reindex(TYPES)
    summary.to_csv(data/'cell_types.tsv',sep='\t')
    means=cells.groupby('cell_type',sort=False)[['fate_'+n for n in TERMINAL]].mean().reindex(TYPES)
    means.to_csv(data/'mean_fates.tsv',sep='\t')
    receipt={'analysis_status':'recomputed_from_public_preprocessed_object','input_url':URL,'input_sha256':digest(source),'input_bytes':source.stat().st_size,'data_license':'CC BY 4.0','paper':'https://doi.org/10.1038/s41592-024-02303-9','code_repository':'https://github.com/theislab/cellrank2_reproducibility','code_commit':COMMIT,'code_license':'BSD-3-Clause','source_notebook':'notebooks/pseudotime_kernel/hematopoiesis/dpt.ipynb','input_md5_verified':'40cfc673d5743c5095171802872f66a0','max_probability_row_sum_error':float(np.max(np.abs(fate.sum(axis=1)-1))),'n_cells':a.n_obs,'cell_types':TYPES,'terminal_states':TERMINAL,'recovered_macrostates':actual,'root_cell':a.obs_names[root],'parameters':{'seed':0,'n_neighbors':15,'diffmap_components':15,'root_diffmap_column_zero_based':5,'n_dcs':6,'threshold_scheme':'soft','macrostates':6,'fate_solver':'gmres','fate_tol':1e-10,'fate_preconditioner':None,'fate_use_petsc':False},'dpt_checkpoint_used':False,'dpt_checkpoint_sha256':digest(cache/'dpt.h5ad'),'scope':'DPT/UMAP/PseudotimeKernel/GPCCA rerun; MultiVI and gene-trend GAM not rerun','versions':{p:md.version(p) for p in ['cellrank','scanpy','anndata','numpy','scipy','pygpcca','petsc4py','slepc4py']},'outputs':{name:digest(data/name) for name in ['cells.tsv.gz','cell_types.tsv','mean_fates.tsv']}}
    if digest(Path(__file__))!=producer_sha256:raise RuntimeError('分析运行期间 prepare.py 发生变化，拒绝写入回执')
    receipt.update(analysis_producer_sha256=producer_sha256,started_at_utc=started_at,completed_at_utc=datetime.now(timezone.utc).isoformat(),producer_identity_status='captured_at_execution_start_and_verified_at_completion')
    (data/'analysis_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    from summarize import summarize
    summarize()
    print('Completed',a.n_obs,flush=True)
if __name__=='__main__':main()
