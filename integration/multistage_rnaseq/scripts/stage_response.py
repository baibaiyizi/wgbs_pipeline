#!/usr/bin/env python3
"""固定阶段顺序的描述性转换；不从 TPM 生成推断统计。"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import shutil
import tempfile
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
URL = "https://media.springernature.com/original/springer-static/esm/art%3A10.1038%2Fs41594-026-01811-w/MediaObjects/41594_2026_1811_MOESM2_ESM.xlsx"
SHA = "8e5deb56221dc578085b40daeb3632b8e48701fbeecdccf2c08c7f8554847702"
STAGES = ["MII", "E2C", "L2C"]


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve(path):
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def verify_frozen(output,config_path,input_paths):
    provenance=json.loads((output/"provenance.json").read_text())
    for relative,digest in provenance["result_tables_sha256"].items():
        if sha(output/relative)!=digest: raise ValueError(f"STALE_OUTPUTS: {relative} changed; rerun analysis")
    if sha(config_path)!=provenance["config_sha256"]: raise ValueError("STALE_OUTPUTS: config changed; rerun analysis")
    if sha(__file__)!=provenance["producer_sha256"]: raise ValueError("STALE_OUTPUTS: analysis producer changed; rerun analysis")
    if set(input_paths)!=set(provenance["inputs_sha256"]): raise ValueError("STALE_OUTPUTS: input contract changed")
    for name,path in input_paths.items():
        if not path.is_file(): raise ValueError(f"MISSING: analysis input {name}")
        if sha(path)!=provenance["inputs_sha256"][name]: raise ValueError(f"STALE_OUTPUTS: input {name} changed; rerun analysis")


def prepare_public():
    dest = ROOT / "examples/public_stage/.cache"
    dest.mkdir(parents=True, exist_ok=True)
    source = dest / "source.xlsx"
    if not source.exists():
        subprocess.run(["curl", "-L", "--fail", "--connect-timeout", "20", "--max-time", "180", URL, "-o", str(source)], check=True)
    if sha(source) != SHA: raise ValueError("公开原表 SHA256 与冻结来源不符")
    raw = pd.read_excel(source, sheet_name="Supplementary Table 5", header=1, usecols=range(13))
    raw = raw.dropna(subset=["Gene"]).rename(columns={"Gene": "feature_id"})
    audit = pd.DataFrame({"source_row":raw.index+3,"source_value":raw.feature_id.astype(str),
                          "source_type":raw.feature_id.map(lambda v:type(v).__name__)})
    named = raw.feature_id.map(lambda v:isinstance(v,str))
    symbols = raw.feature_id.map(lambda v:v.strip() if isinstance(v,str) else "")
    duplicate = symbols.duplicated(keep=False) & named
    audit["status"] = np.select([~named,duplicate],["excluded_excel_date_or_nontext_identifier","excluded_ambiguous_symbol"],default="included")
    audit.to_csv(dest/"source_entity_audit.tsv",sep="\t",index=False)
    raw.to_csv(dest/"source_expression_all_rows.tsv",sep="\t",index=False)
    raw = raw.loc[named & ~duplicate].copy()
    raw["feature_id"] = raw.feature_id.str.strip()
    sample_rows = []
    for sample in raw.columns[1:]:
        stage, condition, rep = sample.split("_")
        sample_rows.append(dict(sample_id=sample, stage=stage, condition=condition, replicate=rep,
                                biological_pairing="not_reported", source_sheet="Supplementary Table 5"))
    samples = pd.DataFrame(sample_rows)
    long = raw.melt(id_vars="feature_id", var_name="sample_id", value_name="tpm")
    long = long.merge(samples[["sample_id", "stage", "condition"]], on="sample_id", validate="many_to_one")
    long.to_csv(dest / "expression.tsv", sep="\t", index=False)
    samples.to_csv(dest / "samples.tsv", sep="\t", index=False)
    programs = pd.read_excel(source, sheet_name="Supplementary Table 1", header=1, usecols=[0,1])
    programs = programs.rename(columns={"Gene": "feature_id", "Category": "program"}).dropna()
    program_audit=programs.copy();program_audit["source_row"]=program_audit.index+3
    program_audit["status"]=np.where(program_audit.feature_id.map(lambda v:isinstance(v,str)),"included","excluded_excel_date_or_nontext_identifier")
    program_audit.to_csv(dest/"program_source_audit.tsv",sep="\t",index=False)
    programs=programs.loc[program_audit.status=="included"].copy()
    programs["program"]=programs.program.replace({"minor":"Minor"})
    programs.to_csv(dest / "programs.tsv", sep="\t", index=False)
    provenance = {"source_url": URL, "source_sha256": SHA, "doi": "10.1038/s41594-026-01811-w",
                  "expression_sheet": "Supplementary Table 5", "expression_columns": "A:M", "header_row": 2,
                  "program_sheet": "Supplementary Table 1", "program_columns": "A:B",
                  "source_rows":len(audit),"excluded_identifier_rows":int((audit.status!="included").sum()),
                  "identifier_policy":"Exclude all ambiguous or Excel-date identifiers; never infer gene symbols from dates",
                  "source_entity_audit":"examples/public_stage/.cache/source_entity_audit.tsv",
                  "program_source_audit":"examples/public_stage/.cache/program_source_audit.tsv",
                  "source_expression_all_rows":"examples/public_stage/.cache/source_expression_all_rows.tsv",
                  "program_label_normalization":{"minor":"Minor"},
                  "right_hand_gene_lists": "not_read", "replicate_pairing": "not_assumed",
                  "intervention_context": "MII Kdm3a/b-cDKO; embryos maternal Kdm3a/b-mDKO; preserve source distinction"}
    (dest / "source.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2)+"\n")
    return dest


def analyze(expression, samples, programs, stages):
    if len(stages) != 3 or len(set(stages)) != 3: raise ValueError("本入口要求三个不重复且显式排序的阶段")
    for frame, cols in ((expression, {"feature_id","sample_id","stage","condition","tpm"}),
                        (samples, {"sample_id","stage","condition","replicate"}),
                        (programs, {"feature_id","program"})):
        if not cols <= set(frame): raise ValueError(f"缺少输入列: {cols-set(frame)}")
        if frame[list(cols - {"tpm"})].isna().any().any(): raise ValueError("标识或分组含缺失")
    if samples.sample_id.duplicated().any(): raise ValueError("重复样本标识")
    if expression.duplicated(["feature_id","sample_id"]).any(): raise ValueError("重复基因×样本")
    if programs.feature_id.duplicated().any(): raise ValueError("程序集合存在重复或歧义基因")
    if set(programs.program) != {"Maternal", "Minor", "Major"}: raise ValueError("需要固定 Maternal/Minor/Major 程序")
    if set(samples.stage) != set(stages) or set(samples.condition) != {"Ctrl","DKO"}:
        raise ValueError("样本的阶段或条件与配置不符")
    # Every stage × condition is represented; replicate names do not imply pairing.
    groups = samples.groupby(["stage","condition"]).size()
    if len(groups) != 6 or groups.min() < 2: raise ValueError("每个阶段×条件需要至少两个独立来源文库")
    if set(expression.sample_id) != set(samples.sample_id): raise ValueError("表达样本与样本表不一致")
    check = expression.merge(samples[["sample_id","stage","condition"]], on="sample_id", suffixes=("","_expected"), validate="many_to_one")
    if not ((check.stage == check.stage_expected) & (check.condition == check.condition_expected)).all():
        raise ValueError("表达表分组与样本表冲突")
    counts = expression.groupby("feature_id").sample_id.nunique()
    if (counts != len(samples)).any(): raise ValueError("缺失基因×样本观测，不能补零")
    expression = expression.copy()
    expression["tpm"] = pd.to_numeric(expression.tpm, errors="raise")
    if not np.isfinite(expression.tpm).all() or (expression.tpm < 0).any(): raise ValueError("TPM 必须完整、有限、非负")
    expression["log2_tpm_plus1"] = np.log2(expression.tpm + 1)
    means = expression.groupby(["feature_id","stage","condition"], as_index=False).agg(
        mean_log2_tpm_plus1=("log2_tpm_plus1","mean"), n_libraries=("sample_id","nunique"))
    m = means.pivot(index="feature_id", columns=["stage","condition"], values="mean_log2_tpm_plus1")
    effects = pd.DataFrame(index=m.index)
    for a,b in zip(stages[:-1], stages[1:]):
        for cond in ("Ctrl","DKO"):
            effects[f"{a}_to_{b}_{cond}"] = m[(b,cond)]-m[(a,cond)]
        effects[f"{a}_to_{b}_difference"] = effects[f"{a}_to_{b}_DKO"] - effects[f"{a}_to_{b}_Ctrl"]
    for stage in stages: effects[f"{stage}_DKO_minus_Ctrl"] = m[(stage,"DKO")] - m[(stage,"Ctrl")]
    effects = effects.reset_index()
    effects["interaction_status"] = "not_reported"
    effects["display_score"] = effects[[f"{a}_to_{b}_Ctrl" for a,b in zip(stages[:-1],stages[1:])]].abs().max(axis=1)
    membership = programs.merge(effects[["feature_id","display_score"]], on="feature_id", how="left", validate="one_to_one", indicator=True)
    membership["status"] = np.where(membership._merge == "both", "eligible", "absent_from_expression")
    candidates = membership[membership.status == "eligible"].sort_values(["display_score","feature_id"],ascending=[False,True])
    selected = pd.concat([candidates[candidates.program == p].head(2) for p in ("Maternal","Minor","Major")],ignore_index=True)
    if selected.empty: raise ValueError("固定程序没有可展示成员；请核查标识体系")
    selected=selected.drop(columns="_merge")
    selected["display_reason"] = "largest_control_transition_magnitude_within_program"
    return expression, means, effects, membership.drop(columns="_merge"), selected


def render(effects, expression, selected, samples, stages, figure_scripts, output):
    sys.path.insert(0, str(figure_scripts))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from figure_style import apply_style, WIDTH_MM
    from figurekit import export_figure
    from stage_effect import effect_plane, expression_heatmap, PROGRAM_COLORS, PROGRAM_MARKERS
    apply_style()
    fig = plt.figure(figsize=(WIDTH_MM/25.4,166/25.4))
    grid = fig.add_gridspec(2,2,left=.105,right=.91,bottom=.10,top=.91,hspace=.48,wspace=.48)
    axes = [fig.add_subplot(grid[i,j]) for i in range(2) for j in range(2)]
    cols = [f"{a}_to_{b}_{cond}" for a,b in zip(stages[:-1],stages[1:]) for cond in ("Ctrl","DKO")]
    limit = max(float(effects[cols].abs().max().max())*1.06,1)
    for ax,a,b in zip(axes[:2],stages[:-1],stages[1:]):
        effect_plane(ax,effects,f"{a}_to_{b}_Ctrl",f"{a}_to_{b}_DKO",selected,
                     "Control transition", "DKO transition",limit)
        ax.set_title(f"{a} → {b}",pad=7)
    x,y = [f"{s}_DKO_minus_Ctrl" for s in stages[1:]]
    effect_plane(axes[2],effects,x,y,selected,f"{stages[1]} DKO − control",f"{stages[2]} DKO − control",
                 max(float(effects[[x,y]].abs().max().max())*1.06,1))
    axes[2].set_title("Stage-specific effects",pad=7)
    im = expression_heatmap(axes[3], expression, selected, samples)
    axes[3].set_title("Display genes · library expression",pad=7)
    cb = fig.colorbar(im, ax=axes[3], fraction=.045,pad=.04)
    cb.set_label("log2(TPM + 1)")
    for label, ax in zip("ABCD",axes): ax.text(-.22,1.10,label,transform=ax.transAxes,fontweight="bold",fontsize=11)
    handles=[Line2D([],[],marker=PROGRAM_MARKERS[p],lw=0,color=c,label=p,markersize=5) for p,c in PROGRAM_COLORS.items()]
    fig.legend(handles=handles,loc="upper center",ncol=3,frameon=False,bbox_to_anchor=(.54,.99))
    export_figure(fig, output/"plots", sources=[output/"tables"/f"{name}.tsv" for name in ("effects","expression","display_genes","samples")],
                  producer=__file__, metadata={"data_kind":"public","analysis_status":"author_result_reanalysis",
                    "question":"How do control and DKO transcriptional transitions differ across stages?",
                    "stage_order":stages,"independent_unit":"source library; replicate labels do not denote paired longitudinal donors",
                    "interval":"not_reported; descriptive TPM summaries"},dependencies=[figure_scripts/"stage_effect.py"])
    plt.close(fig)


def _run(config_path,render_only=False,output_override=None):
    config = json.loads(resolve(config_path).read_text())
    paths = {k: resolve(config[k]) for k in ("expression","samples","programs","figure_scripts","output")}
    if output_override is not None: paths["output"]=output_override
    input_paths={k:paths[k] for k in ("expression","samples","programs")}
    input_paths["source_metadata"]=resolve(config["source_metadata"])
    if render_only:
        verify_frozen(paths["output"],resolve(config_path),input_paths)
        tables=paths["output"]/"tables"
        effects,expression,selected,samples=[pd.read_csv(tables/f"{n}.tsv",sep="\t") for n in ("effects","expression","display_genes","samples")]
        render(effects,expression,selected,samples,config["stage_order"],paths["figure_scripts"],paths["output"])
        return
    source_path = resolve(config["source_metadata"])
    source = json.loads(source_path.read_text())
    frames = [pd.read_csv(paths[k], sep="\t", dtype={"feature_id":str,"sample_id":str}) for k in ("expression","samples","programs")]
    stages = config["stage_order"]
    expression,means,effects,membership,selected = analyze(*frames,stages)
    samples = frames[1].copy();samples["_order"] = samples.stage.map({s:i for i,s in enumerate(stages)})
    samples = samples.sort_values(["_order","condition","replicate"]).drop(columns="_order")
    output = paths["output"]; tables=output/"tables";tables.mkdir(parents=True,exist_ok=True)
    for key in ("source_entity_audit","program_source_audit","source_expression_all_rows"):
        if key in source:
            pd.read_csv(resolve(source[key]),sep="\t").to_csv(tables/f"{key}.tsv",sep="\t",index=False)
    for name,frame in (("expression",expression),("group_means",means),("effects",effects),("program_membership",membership),("display_genes",selected),("samples",samples)):
        frame.to_csv(tables/f"{name}.tsv",sep="\t",index=False)
    summary=pd.DataFrame([{"metric":"source_rows","value":source.get("source_rows",len(effects))},
                          {"metric":"excluded_identifier_rows","value":source.get('excluded_identifier_rows',0)},
                          {"metric":"genes","value":len(effects)},{"metric":"libraries","value":len(samples)},
                          {"metric":"stages","value":len(stages)},{"metric":"display_genes","value":len(selected)}])
    summary.to_csv(tables/"summary.tsv",sep="\t",index=False)
    program_effects=effects.merge(membership[["feature_id","program"]],on="feature_id",validate="one_to_one")
    program_rows=[]
    for program in ("Maternal","Minor","Major"):
        group=program_effects[program_effects.program==program]
        for a,b in zip(stages[:-1],stages[1:]):
            row={"program":program,"transition":f"{a}_to_{b}","n_genes":len(group)}
            for condition in ("Ctrl","DKO"):
                values=group[f"{a}_to_{b}_{condition}"]
                row[f"median_{condition}"]=float(values.median())
                row[f"negative_n_{condition}"]=int((values<0).sum())
            program_rows.append(row)
    program_summary=pd.DataFrame(program_rows)
    program_summary.to_csv(tables/"program_transition_summary.tsv",sep="\t",index=False)
    render(effects,expression,selected,samples,stages,paths["figure_scripts"],output)
    claims=[]
    for i,row in summary.iterrows(): claims.append(dict(claim_id=row.metric,value=row.value,table="tables/summary.tsv",row_1based=i+2,column="value"))
    for i,row in program_summary.iterrows():
        for column in ("n_genes","median_Ctrl","median_DKO","negative_n_Ctrl","negative_n_DKO"):
            claims.append(dict(claim_id=f"{row.program}_{row.transition}_{column}",value=row[column],table="tables/program_transition_summary.tsv",row_1based=i+2,column=column))
    for _,row in selected.iterrows():
        i=effects.index[effects.feature_id==row.feature_id][0]
        claims.append(dict(claim_id="display_score_"+row.feature_id,value=row.display_score,table="tables/effects.tsv",row_1based=int(i)+2,column="display_score"))
    pd.DataFrame(claims).to_csv(tables/"claim_result_map.tsv",sep="\t",index=False)
    source["inputs_sha256"]={k:sha(p) for k,p in input_paths.items()}
    source["producer_sha256"]=sha(__file__)
    source["figure_code_sha256"]={p.name:sha(p) for p in [paths["figure_scripts"] / "stage_effect.py",paths["figure_scripts"] / "figure_style.py",paths["figure_scripts"].parent / "config/figure_style.json"]}
    source["stage_order"]=stages;source["inference"]="descriptive_only"
    source["config_sha256"]=sha(resolve(config_path))
    source["result_tables_sha256"]={str(p.relative_to(output)):sha(p) for p in sorted(tables.glob("*.tsv"))}
    (output/"provenance.json").write_text(json.dumps(source,ensure_ascii=False,indent=2)+"\n")
    names = ", ".join(selected.feature_id)
    first=f"{stages[0]}_to_{stages[1]}";second=f"{stages[1]}_to_{stages[2]}"
    ps=program_summary.set_index(["program","transition"])
    def val(program,transition,condition):
        number=ps.loc[(program,transition),f"median_{condition}"]
        return f"{number:.2f}" if np.isfinite(number) else "unavailable"
    results=(f"The analysis compared {len(effects):,} uniquely named genes across {len(samples)} libraries. "
             f"For the predefined minor-ZGA program, the median {stages[0]}-to-{stages[1]} change was "
             f"{val('Minor',first,'Ctrl')} in controls and {val('Minor',first,'DKO')} in DKO libraries. "
             f"The major-ZGA program showed median {stages[1]}-to-{stages[2]} changes of "
             f"{val('Major',second,'Ctrl')} and {val('Major',second,'DKO')}, respectively. "
             f"Maternal-program medians across the two control transitions were "
             f"{val('Maternal',first,'Ctrl')} and {val('Maternal',second,'Ctrl')}, compared with "
             f"{val('Maternal',first,'DKO')} and {val('Maternal',second,'DKO')} in DKO libraries. "
             "All changes are expressed in log2(TPM + 1) units and summarize the supplied library profiles.")
    (output/"caption_results.md").write_text(f"Figure. Stage-dependent transcriptional responses. (A–B) Control and DKO transitions between consecutive stages, calculated as differences of mean log2(TPM + 1). (C) DKO-minus-control effects at the two embryonic stages. Each point represents one uniquely named gene; dashed lines indicate equal effects. (D) Library-level expression of up to two display genes per predefined program, ranked by the largest control transition magnitude. The heatmap retains the original log-transformed scale. The source defines MII cDKO and embryonic maternal DKO separately; replicate labels denote libraries, not longitudinally paired donors.\n\nResults. {results}\n",encoding="utf-8")
    (output/"README.md").write_text(f"# 跨阶段公开示例结果\n\n来源有 {source.get('source_rows',len(effects)):,} 个表达行；其中 {source.get('excluded_identifier_rows',0)} 行标识无法唯一确认而排除。主图与效应表包含 {len(effects):,} 个唯一命名基因、{len(samples)} 个文库、{len(stages)} 个阶段。来源及校验值见 [provenance.json](provenance.json)，所有汇总数值见 [逐项来源](tables/claim_result_map.tsv)。\n\n[组合图](plots/figure.png)以转换、阶段内效应和逐文库表达连接同一问题。[完整效应](tables/effects.tsv)保留全部纳入基因，[作者完整表达行](tables/source_expression_all_rows.tsv)与[标识审计](tables/source_entity_audit.tsv)保留排除记录；[程序覆盖](tables/program_membership.tsv)保留缺失成员。展示基因为对照转换幅度较大的成员，不能当作独立验证。\n\n均值先对每个文库做 log2(TPM+1)，再组内平均；转换为后期减前期，阶段效应为 DKO 减 Ctrl。展示基因保留原始对数尺度，不做行标准化。来源表右侧独立排序的差异基因列表没有按行并入。MII 的 cDKO 与胚胎 maternal DKO 来源背景保持原义，rep 编号不表示纵向供者配对。交互状态为 not_reported；未制造显著性、标准误或区间。\n\n[英文图注及 Results](caption_results.md)。本次执行状态为 example_executed；它验证该公开处理表的描述性计算及成图，不等同于原论文原始数据复现或真实课题验证。\n",encoding="utf-8")
    pd.DataFrame([{"status":"example_executed","genes":len(effects),"libraries":len(samples),"inference":"descriptive_only"}]).to_csv(output/"status.tsv",sep="\t",index=False)
    print(summary.to_string(index=False))


def run(config_path,render_only=False):
    config=json.loads(resolve(config_path).read_text());destination=resolve(config["output"])
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".stage-response-",dir=destination.parent) as folder:
        candidate=Path(folder)
        if render_only:
            shutil.copytree(destination,candidate,dirs_exist_ok=True)
            (candidate/"plots/visual_review.json").unlink(missing_ok=True)
        _run(config_path,render_only,output_override=candidate)
        previous=Path(folder+".previous")
        if destination.exists():destination.rename(previous)
        try:candidate.rename(destination)
        except BaseException:
            if previous.exists():previous.rename(destination)
            raise
        if previous.exists():shutil.rmtree(previous)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["prepare-public","run","render"])
    parser.add_argument("--config",default="config/stage_response_public.json")
    args=parser.parse_args()
    prepare_public() if args.command == "prepare-public" else run(args.config,render_only=args.command=="render")
