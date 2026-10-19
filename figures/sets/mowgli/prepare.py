"""Read frozen author gene-set and motif enrichment; no factor retraining."""
from pathlib import Path
import sys
import re
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from public_data import fetch,freeze
REPO="cantinilab/mowgli_reproducibility"
COMMIT="af413dc6f208b28fb8fe1b34298403500b03234f"
DIMS=[2,33,44,49]


def prepare():
    records=[]
    gene=fetch(ROOT,REPO,COMMIT,"enrich/enrichment.csv",records,license="repository license not declared; public author result table")
    for p in ["enrich/enrichment.py","visualize/visualize_biology.py","README.md"]:
        fetch(ROOT,REPO,COMMIT,p,records,license="not declared; inspected, implementation written independently")
    enr=pd.read_csv(gene,index_col=0)
    enr=enr[enr.method.eq("mowgli") & enr.source.eq("azimuth")].copy()
    enr["dimension"]=enr["query"].str.split().str[-1].astype(int)
    enr=enr[enr.dimension.isin(DIMS)]
    selected=[]
    for dim in DIMS:
        selected.extend(enr[enr.dimension.eq(dim)].sort_values(["p_value","native"]).head(3).native.tolist())
    terms=list(dict.fromkeys(selected))
    rows=[]
    for term in terms:
        for dim in DIMS:
            match=enr[enr.native.eq(term)&enr.dimension.eq(dim)]
            if len(match)>1:raise ValueError("Duplicate enrichment term/factor")
            row=match.iloc[0] if len(match) else None
            rows.append(dict(feature=term,label=re.sub(r" CL[0-9]+","",term),dimension=dim,
                adjusted_p=row.p_value if row is not None else np.nan,
                precision=row.precision if row is not None else np.nan,
                intersection=row.intersection_size if row is not None else np.nan,
                query_size=row.query_size if row is not None else np.nan,
                status="reported" if row is not None else "not in author significant-results table"))
    motifs=[]
    for dim in DIMS:
        path=fetch(ROOT,REPO,COMMIT,f"enrich/top_motifs_mowgli/motifs_{dim}.csv",records,license="repository license not declared; public author result table")
        m=pd.read_csv(path,index_col=0);m=m[m.motif.str.startswith("MA")].copy()
        m["dimension"]=dim;motifs.append(m)
    motifs=pd.concat(motifs).sort_values(["p.adjust","motif"]).drop_duplicates(["dimension","motif.name"])
    names=[]
    for dim in DIMS:names.extend(motifs[motifs.dimension.eq(dim)].head(3)["motif.name"].tolist())
    names=list(dict.fromkeys(names))
    mrows=[]
    for name in names:
        for dim in DIMS:
            d=motifs[motifs["motif.name"].eq(name)&motifs.dimension.eq(dim)]
            r=d.iloc[0] if len(d) else None
            mrows.append(dict(feature=name,dimension=dim,adjusted_p=r["p.adjust"] if r is not None else np.nan,
                fold_enrichment=r["fold.enrichment"] if r is not None else np.nan,
                observed=r["observed"] if r is not None else np.nan,
                status="reported" if r is not None else "not reported"))
    freeze(ROOT,{"gene_sets":pd.DataFrame(rows),"motifs":pd.DataFrame(mrows)},records,
        {"status":"author_result_redraw","paper":"https://www.nature.com/articles/s41467-023-43019-2",
         "selection":"author compact_plot factors 2,33,44,49; union of top 3 Azimuth gene sets and top 3 MA motifs per factor, sorted by source adjusted p",
         "gene_statistic":"g:Profiler p_value from author enrichment.py significance_threshold_method='bonferroni'; top 150 RNA genes per factor",
         "motif_statistic":"source p.adjust; motif identities restricted to MA prefix as author's plot",
         "independent_unit":"learned latent factor, not biological replicate",
         "absence":"gene table contains significant reported entries only; absent cells remain missing, never p=1",
         "scope":"No RNA/ADT weights or TEA matrices downloaded; enrichment association only, not proof of TF activity or mechanism"})

if __name__=="__main__":prepare()
