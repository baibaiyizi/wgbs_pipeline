"""从作者八个冻结 benchmark RDS 提取指定上游配置的描述性比较。"""
from pathlib import Path
import subprocess
import tempfile
import sys
import numpy as np
import pandas as pd
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parents[1] / "scripts"))
from public_data import fetch, freeze
REPO = "LuyiTian/sc_mixology"
COMMIT = "7d00ffb0bd043467f365a9358d7312f294f13c9f"
FILES = {
    "norm": ("normalization_imputation/norm_evaluation_result", "normalization_imputation/norm_timing_result", "norm_method", "norm_evaluation", "silhouette_mean"),
    "cluster": ("clustering/cluster_evaluation_result", "clustering/cluster_timing_result", "clustering_method", "clustering_evaluation", "ARI"),
    "trajectory": ("trajectory/trajectory_evaluation_result", "trajectory/trajectory_timing_result", "traj_method", "traj_eval_method", "traj_corr"),
    "integration": ("data_integration/res_int_eval_all", "data_integration/int_timing_result", "data_int_method", "data_int_eval", "silhouette_dr"),
}


def prepare():
    records, rows = [], []
    for p in ["LICENSE", "script/manuscript_figure/plot_summary.R"]:
        fetch(ROOT, REPO, COMMIT, p, records, license="MIT")
    with tempfile.TemporaryDirectory(prefix="cellbench-prepare-") as work:
        for task, (ef, tf, method, metric, value) in FILES.items():
            frames = []
            for name in (ef, tf):
                p = fetch(ROOT, REPO, COMMIT, f"data/benchmark_results/{name}.Rds", records, license="MIT repository; paper data")
                out = Path(work) / (p.stem + ".csv")
                subprocess.run(["Rscript", "-e", "a<-commandArgs(TRUE);write.csv(as.data.frame(readRDS(a[1])),a[2],row.names=FALSE)", str(p), str(out)], check=True)
                frames.append(pd.read_csv(out))
            ev, timing = frames
            ev = ev[ev[metric].eq(value) & ev.impute_method.isin(["no_impute", "no_imputation"])].copy()
            timing = timing[timing.impute_method.isin(["no_impute", "no_imputation"])].copy()
            if task != "norm":
                ev = ev[ev.norm_method.eq("scran")]
                timing = timing[timing.norm_method.eq("scran")]
            tw = timing.pivot(index=["data", method], columns="timing_method", values="result")
            cost = (tw.total_time - tw.method_time) if task == "norm" else tw.method_time
            ev = ev.rename(columns={method: "method", "result": "score"})
            for row in ev.itertuples():
                seconds = cost.get((row.data, row.method), np.nan)
                rows.append(dict(task=task, dataset=row.data, method=row.method, metric=value,
                                 score=row.score, time_seconds=seconds,
                                 upstream="no imputation" if task == "norm" else "scran; no imputation"))
    points = pd.DataFrame(rows)
    if points.duplicated(["task", "dataset", "method"]).any():
        raise ValueError("Unexpected duplicate method/dataset observations")
    summary = points.groupby(["task", "method"], sort=False).agg(
        median=("score", "median"), q25=("score", lambda x:x.quantile(.25)),
        q75=("score", lambda x:x.quantile(.75)), n_datasets=("score", "count"),
        median_seconds=("time_seconds", "median"), n_timed=("time_seconds", "count")).reset_index()
    freeze(ROOT, {"points": points, "summary": summary}, records,
           {"status": "author_result_reanalysis", "paper": "https://www.nature.com/articles/s41592-019-0425-8",
            "independent_unit": "benchmark dataset/configuration; not patients",
            "selection": "No imputation; scran fixed for downstream tasks. All available methods/datasets retained.",
            "interval": "empirical interquartile range across datasets; not a confidence interval",
            "time": "Author method_time; normalization total_time minus imputation method_time, as plot_summary.R"})

if __name__ == "__main__":
    prepare()
