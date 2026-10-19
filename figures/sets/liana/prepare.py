#!/usr/bin/env python3
"""公开 Visium 对象重算空间 LR/NMF 和线性 MISTy；绘图独立离线运行。"""
from pathlib import Path
import argparse,hashlib,json,urllib.request,tarfile,importlib.metadata as md,os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMBA_NUM_THREADS'):os.environ.setdefault(key,'8')
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
URL='https://ndownloader.figshare.com/files/47332417'
COMMIT='37c712d280ed4f6ef55cd17490366c2f062ee513'
META=f'https://raw.githubusercontent.com/saezlab/lianaplus_manuscript/{COMMIT}/notebooks/spot_calling/visium_meta.csv'
ABBR={'Adipo':'AD','CM':'CM','Endo':'EN','Fib':'FB','PC':'PC','prolif':'PR','vSMCs':'VM','Neuronal':'NE','Myeloid':'MY','Mast':'MA','Lymphoid':'LY'}

def digest(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def main():
    producer_sha256=digest(Path(__file__))
    started_at=datetime.now(timezone.utc).isoformat()
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--download',action='store_true');a=ap.parse_args()
    cache=ROOT/'.cache';cache.mkdir(exist_ok=True);data=ROOT/'data';data.mkdir(exist_ok=True)
    bundle=cache/'heart_visium.tar.xz';meta=cache/'visium_meta.csv'
    if a.download:
        if not bundle.exists():urllib.request.urlretrieve(URL,bundle)
        if not meta.exists():urllib.request.urlretrieve(META,meta)
    if not bundle.exists() or not meta.exists():raise FileNotFoundError('运行 prepare.py --download 获取公开输入')
    with bundle.open('rb') as stream:
        if hashlib.file_digest(stream,'md5').hexdigest()!='f6e0932c8b6494f0a50d2e3534b0504a':raise ValueError('下载对象与 Figshare MD5 不一致')
    if not (cache/'heart_visium').exists():
        with tarfile.open(bundle) as archive:archive.extractall(cache,filter='data')
    import scanpy as sc,anndata as ad,liana as li,numpy as np,pandas as pd
    metadata=pd.read_csv(meta);lrdatas={};interactions=[];metrics=[];counts=[]
    resource=li.rs.select_resource('consensus');resource.to_csv(data/'lr_resource.tsv',sep='\t',index=False)
    for row in metadata.itertuples():
        slide=row.slide_name;sample=row.hca_sample_id;print('Processing',slide,sample,flush=True)
        source=cache/'heart_visium'/f'{slide}.h5ad'
        if not source.exists():raise FileNotFoundError(source)
        x=sc.read_h5ad(source)
        x.obs_names=[f'{slide}-{v}' for v in x.obs_names]
        x.obsm['compositions'].index=x.obs_names
        sc.pp.filter_cells(x,min_genes=400);sc.pp.filter_genes(x,min_cells=5)
        sc.pp.normalize_total(x,target_sum=1e4);sc.pp.log1p(x)
        li.ut.spatial_neighbors(x,bandwidth=150,set_diag=True,cutoff=.1)
        lrpath=cache/f'lr_{slide}.h5ad'
        # 冻结每张切片中间量以恢复耗时分支；上游输入需保持不变。
        lr=li.mt.bivariate(x,resource=resource,local_name='cosine',nz_prop=.1,n_perms=None,use_raw=False,add_categories=False,remove_self_interactions=False,verbose=False)
        lr.obs['sample']=slide
        lr.write_h5ad(lrpath);lrdatas[slide]=lr
        counts.append({'slide':slide,'sample':sample,'spots':x.n_obs,'genes':x.n_vars,'lr_pairs':lr.n_vars,'patient_group':row.patient_group})
        li.ut.spatial_neighbors(x,bandwidth=150,set_diag=False,cutoff=.1)
        x.obsm['compositions'].columns=[ABBR.get(v,v) for v in x.obsm['compositions'].columns]
        comps=li.ut.obsm_to_adata(x,'compositions')
        comps=comps[:,comps.var_names!='Proliferating'].copy()
        misty=li.mt.MistyData({'intra':comps.copy(),'inter':comps.copy()})
        misty(model=li.mt.sp.LinearModel,verbose=False,bypass_intra=True,seed=1337)
        for dest,key in [(interactions,'interactions'),(metrics,'target_metrics')]:
            f=misty.uns[key].copy();f['slide']=slide;dest.append(f)
    pd.DataFrame(counts).to_csv(data/'samples.tsv',sep='\t',index=False)
    ints=pd.concat(interactions,ignore_index=True);tm=pd.concat(metrics,ignore_index=True)
    ints.to_csv(data/'misty_slide_interactions.tsv',sep='\t',index=False)
    tm.to_csv(data/'misty_slide_metrics.tsv',sep='\t',index=False)
    grouped=ints.groupby(['target','predictor'],as_index=False)['importances'].median()
    gains=tm.groupby('target').gain_R2.median();kept=gains[gains>.05].index
    grouped['keep']=(grouped.importances>1.645)&grouped.target.isin(kept)&grouped.predictor.isin(kept)
    grouped.to_csv(data/'ct_interactions.tsv',sep='\t',index=False)
    freq=pd.Series(np.concatenate([lr.var_names.values for lr in lrdatas.values()])).value_counts()
    all_lr=ad.concat(lrdatas,join='outer',fill_value=0)
    all_lr=all_lr[:,freq[freq>=5].index].copy()
    print('NMF matrix',all_lr.shape,flush=True)
    # 作者文章已定为五因子；本绘图样板复算该预定 rank，省去重新选择 rank。
    li.multi.nmf(all_lr,n_components=5,inplace=True,random_state=1337,max_iter=400)
    loadings=pd.DataFrame(all_lr.varm['NMF_H'],index=all_lr.var_names,columns=[f'Factor{i+1}' for i in range(5)])
    loadings.index.name='interaction';loadings.to_csv(data/'lr_loadings.tsv',sep='\t')
    scores=pd.DataFrame(all_lr.obsm['NMF_W'],columns=loadings.columns,index=all_lr.obs_names)
    scores['slide']=all_lr.obs['sample'].values
    summary=scores.groupby('slide').mean().reset_index().merge(metadata,left_on='slide',right_on='slide_name',how='left')
    summary.to_csv(data/'factor_samples.tsv',sep='\t',index=False)
    chosen=metadata.loc[metadata.hca_sample_id=='ACH0014','slide_name'].iloc[0]
    mask=all_lr.obs['sample'].to_numpy()==chosen
    spatial=pd.DataFrame(all_lr.obsm['spatial'][mask],columns=['x','y'])
    for i in range(5):spatial[f'Factor{i+1}']=all_lr.obsm['NMF_W'][mask,i]
    for pair in ['FN1^ITGA5_ITGB1','SPP1^ITGA5_ITGB1']:
        if pair not in all_lr.var_names:raise ValueError(f'预先指定的 LR 对缺失：{pair}')
        v=all_lr[mask,pair].X;spatial[pair]=v.toarray().ravel() if hasattr(v,'toarray') else np.asarray(v).ravel()
    spatial.to_csv(data/'spatial_ACH0014.tsv',sep='\t',index=False)
    receipt={'analysis_status':'recomputed_public_spatial_objects','paper':'https://doi.org/10.1038/s41556-024-01469-w','input_url':URL,'input_sha256':digest(bundle),'input_bytes':bundle.stat().st_size,'metadata_url':META,'metadata_sha256':digest(meta),'data_license':'CC BY 4.0','code_repository':'https://github.com/saezlab/lianaplus_manuscript','code_commit':COMMIT,'code_license':'GPL-3.0','source_notebooks':['notebooks/kuppe/1.Pre_x_NMF.ipynb','notebooks/kuppe/2.ColocCTs.ipynb','notebooks/kuppe/7.Plots.ipynb'],'input_md5_verified':'f6e0932c8b6494f0a50d2e3534b0504a','n_slides':len(counts),'n_spots':all_lr.n_obs,'n_lr_pairs':all_lr.n_vars,'parameters':{'min_genes':400,'min_cells':5,'target_sum':10000,'spatial_bandwidth':150,'spatial_cutoff':.1,'lr_min_nonzero_proportion':.1,'lr_min_slides':5,'nmf_rank':5,'nmf_rank_source':'Paper Results: LIANA+ infers intercellular programmes from spatial data; Fig.5b; source notebook 1.Pre_x_NMF.ipynb final five-factor scores','nmf_rank_selection':'fixed to published five factors; elbow sweep not rerun','nmf_seed':1337,'nmf_max_iter':400,'MISTy_model':'LinearModel','MISTy_bypass_intra':True},'scope':'spatial LR / fixed-rank NMF / linear MISTy rerun; no pseudobulk DE, pathway enrichment, causal network or rank re-selection','versions':{p:md.version(p) for p in ['liana','scanpy','anndata','numpy','scipy','scikit-learn']},'outputs':{p.name:digest(p) for p in data.glob('*.tsv')}}
    if digest(Path(__file__))!=producer_sha256:raise RuntimeError('分析运行期间 prepare.py 发生变化，拒绝写入回执')
    receipt.update(analysis_producer_sha256=producer_sha256,started_at_utc=started_at,completed_at_utc=datetime.now(timezone.utc).isoformat(),producer_identity_status='captured_at_execution_start_and_verified_at_completion')
    (data/'analysis_receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print('Completed',len(counts),all_lr.shape,flush=True)
if __name__=='__main__':main()
