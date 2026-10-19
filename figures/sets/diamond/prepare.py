"""Freeze 26 games × 5 reported runs and fixed-benchmark stratified uncertainty."""
from pathlib import Path
import io
import json
import sys
import numpy as np
import pandas as pd
from scipy.stats import trim_mean
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/"scripts"))
from public_data import fetch,freeze
REPO="eloialonso/diamond"
COMMIT="5bcd1599755b4f2fae8e5e079e02f0728e174965"


def prepare():
    records=[]
    source=fetch(ROOT,REPO,COMMIT,"results/data/DIAMOND.json",records,license="MIT")
    for p in ["LICENSE","README.md"]:fetch(ROOT,REPO,COMMIT,p,records,license="MIT")
    paper=fetch(ROOT,"arXiv:2405.12399","v1","paper.html",records,license="CC-BY-4.0",url="https://arxiv.org/html/2405.12399v1")
    tab=next(t for t in pd.read_html(io.StringIO(paper.read_text())) if "Random" in t.to_string() and "Alien" in t.to_string())
    tab.columns=tab.iloc[0].tolist();tab=tab.iloc[1:27].copy().rename(columns={"Game":"game","diamond (ours)":"DIAMOND"})
    for c in tab.columns[1:]:tab[c]=pd.to_numeric(tab[c],errors="raise")
    raw=json.loads(source.read_text())
    if set(raw)!=set(tab.game) or any(len(v)!=5 for v in raw.values()):raise ValueError("Expected 26 games × 5 runs")
    rows=[]
    for game in sorted(raw):
        baseline=tab.set_index("game").loc[game]
        for run,value in enumerate(raw[game],1):
            rows.append(dict(game=game,run_index=run,score=value,random_score=baseline.Random,human_score=baseline.Human,
                             human_normalized=(value-baseline.Random)/(baseline.Human-baseline.Random)))
    points=pd.DataFrame(rows)
    scores=points.pivot(index="game",columns="run_index",values="human_normalized").to_numpy()
    rng=np.random.default_rng(20261016)
    # Games are the fixed Atari-100k suite. Independently resample 5 runs within
    # each game; do not pretend to have repeated baseline runs or sampled games.
    indices=rng.integers(0,5,size=(5000,26,5))
    boot=scores[np.arange(26)[None,:,None],indices]
    metrics={"Mean":(scores.mean(),boot.mean(axis=(1,2))),
             "IQM":(trim_mean(scores.ravel(),.25),trim_mean(boot.reshape(5000,-1),.25,axis=1))}
    summary=pd.DataFrame([dict(metric=k,estimate=v[0],lower=np.quantile(v[1],.025),upper=np.quantile(v[1],.975)) for k,v in metrics.items()])
    profile=[]
    for threshold in np.linspace(0,8,81):
        values=(boot>=threshold).mean(axis=(1,2))
        profile.append(dict(threshold=threshold,fraction=(scores>=threshold).mean(),lower=np.quantile(values,.025),upper=np.quantile(values,.975)))
    baselines=[]
    for method in ["SimPLe","TWM","IRIS","DreamerV3","STORM","DIAMOND"]:
        norm=(tab[method]-tab.Random)/(tab.Human-tab.Random)
        baselines.append(dict(method=method,mean_hns=float(norm.mean()),source="paper Table 1 reported per-game means",run_level_available=method=="DIAMOND"))
    freeze(ROOT,{"runs":points,"summary":summary,"profile":pd.DataFrame(profile),"baselines":pd.DataFrame(baselines),"paper_table":tab},records,
        {"status":"author_result_reanalysis","paper":"https://arxiv.org/html/2405.12399v1",
         "normalization":"(score - Random) / (Human - Random), Table 1 anchors; no clipping",
         "independent_unit":"independently trained reported run within game; 26 fixed benchmark tasks",
         "bootstrap":"5000 stratified resamples; 5 runs resampled independently in each fixed game; seed 20261016; percentile 95% intervals",
         "iqm":"25% trimmed mean of all game-run normalized scores (scipy.stats.trim_mean)",
         "baseline_uncertainty":"unavailable; published point estimates only, not replicated to manufacture intervals",
         "scope":"Author score redraw/reanalysis; no model training or environment rerun"})

if __name__=="__main__":prepare()
