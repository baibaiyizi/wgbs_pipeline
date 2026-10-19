"""Weighted acceptance and clustered uncertainty from the authors' public survey data."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import statsmodels.api as sm
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from public_data import fetch,freeze
REPO="wzb-ipi/covid_vaccines_nmed"
COMMIT="d71e2f5120bf43c83d802d9472f5b06e394a8909"


def estimate(d, cluster, weight, *, gender=False):
    needed=["take_vaccine_num",cluster,weight]+(["gender"] if gender else [])
    d=d.dropna(subset=needed).copy()
    if gender:
        d=d[d.gender.isin(["Female","Male"])]
    if gender and d.gender.nunique()<2:
        return dict(estimate=np.nan,lower=np.nan,upper=np.nan,n=len(d),clusters=d[cluster].nunique(),status="gender contrast not estimable")
    if (d[weight]<=0).any():raise ValueError("Weights must be positive")
    x=np.ones((len(d),1)) if not gender else np.column_stack([np.ones(len(d)),d.gender.eq("Male").astype(float)])
    g=d[cluster].nunique()
    if g<2:raise ValueError("Too few independent clusters")
    fit=sm.WLS(d.take_vaccine_num.astype(float).to_numpy(),x,weights=d[weight].astype(float).to_numpy()).fit(
        cov_type="cluster",cov_kwds={"groups":d[cluster].to_numpy(),"use_correction":True,"df_correction":True},use_t=True)
    pos=1 if gender else 0
    ci=np.asarray(fit.conf_int())[pos]
    return dict(estimate=float(fit.params[pos]),lower=float(ci[0]),upper=float(ci[1]),n=len(d),clusters=g,status="estimated")


def prepare():
    records=[]
    file=fetch(ROOT,REPO,COMMIT,"3_rep_data/combined.csv",records,license="public replication data; repository license not declared")
    for p in ["2_tables.Rmd","3_main_text.Rmd","README.md"]:
        fetch(ROOT,REPO,COMMIT,p,records,license="not declared; inspected, not copied into implementation")
    df=pd.read_csv(file,low_memory=False)
    # Author code: missing clusters become respondent-level IDs within the study;
    # wholly missing study weights become 1. There are no partially missing weights.
    blocks=[]
    for _,d in df.groupby("study",sort=False):
        d=d.copy()
        if d.weight.isna().any() and not d.weight.isna().all():
            raise ValueError("Partially missing weights require a documented design decision")
        d["weight"]=d.weight.fillna(1.)
        d["weight"]=d.weight/d.weight.sum()
        ids=d.cluster.astype("string")
        ids=ids.fillna(pd.Series([str(i+1) for i in range(len(d))],index=d.index))
        d["cluster_id"]=d.country.str.lower().str.replace(" ","_")+"_"+ids
        blocks.append(d)
    df=pd.concat(blocks)
    main,gender=[] , []
    for country,d in df.groupby("country",sort=True):
        main.append(dict(study=country,**estimate(d,"cluster_id","weight")))
        gender.append(dict(study=country,**estimate(d,"cluster_id","weight",gender=True)))
    lmic=df[~df.country.isin(["USA","Russia"])].dropna(subset=["take_vaccine_num"]).copy()
    lmic["country_unit"]=lmic.country.str.replace(r" [12]$","",regex=True)
    lmic["study_weight"]=lmic.weight/lmic.groupby("country").weight.transform("sum")
    lmic["country_weight"]=lmic.study_weight/lmic.groupby("country_unit").study_weight.transform("sum")
    sensitivity=[dict(variant="Equal study",left_out="",**estimate(lmic,"country","study_weight")),
                 dict(variant="Equal country",left_out="",**estimate(lmic,"country_unit","country_weight"))]
    for country in sorted(lmic.country.unique()):
        sensitivity.append(dict(variant="Leave one study out",left_out=country,**estimate(lmic[lmic.country.ne(country)],"country","study_weight")))
    freeze(ROOT,{"acceptance":pd.DataFrame(main),"gender_difference":pd.DataFrame(gender),"sensitivity":pd.DataFrame(sensitivity)},records,
        {"status":"public_data_analysis_rerun","paper":"https://www.nature.com/articles/s41591-021-01454-y",
         "model":"WLS with author weights; cluster-robust CR1 correction, t reference with G-1 df; statsmodels 0.14.5",
         "panel_B":"male minus female risk difference from a weighted intercept plus male indicator model; unadjusted descriptive subgroup comparison",
         "cluster":"original study cluster; missing cluster replaced by respondent ID; pooled LMIC clustered on study/country as indicated",
         "pooling":"13 LMIC studies; Russia and USA excluded from pooled estimate. Equal country merges numbered study labels.",
         "independent_unit":"survey-design cluster, not number of rows for standard errors",
         "interval":"95% cluster-robust confidence interval; leave-one-out dots are sensitivity estimates",
         "scope":"Redraw/reanalysis of public cleaned replication data, not raw-country cleaning or a population-weighted global estimate"})

if __name__=="__main__":prepare()
