#!/usr/bin/env python3
"""非配对队列的效应层 RNA—蛋白整合；保留实体和未检验状态。"""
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

ROOT=Path(__file__).resolve().parents[1]
SOURCES={
 "rna":("https://aging-proteomics.info/downloads/DESeq2_normalized-aorta.xlsx","32755439f6d7c7f0dde7e35adea1188a407c64e79dd64a2ba5274ba4c0cf87e8"),
 "protein":("https://aging-proteomics.info/downloads/soluble-aorta.xlsx","9fdc8608146fe9f8e76baa8c262338b0828c0d9e9f6c31f88b29164809f3e5ef")}


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resolve(path):
    p=Path(path);return p if p.is_absolute() else ROOT/p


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
    dest=ROOT/"examples/public_aorta/.cache";dest.mkdir(parents=True,exist_ok=True)
    provenance={"doi":"10.1038/s41467-024-52845-x","pmid":"39353907","sources":{},
                "direction_check":"Header says 6 vs 30 mo; publisher Supplementary Data 5 and Aebp1 positive protein effect establish 30 minus 6 mo. No sign inversion.",
                "pairing":"RNA from other aorta animals; no cross-modality individual pairing",
                "background":"complete author tables, not significant-only Supplementary Data 5"}
    for modality,(url,digest) in SOURCES.items():
        source=dest/f"{modality}.xlsx"
        if not source.exists(): subprocess.run(["curl","-L","--fail","--connect-timeout","20","--max-time","180",url,"-o",str(source)],check=True)
        if sha(source)!=digest: raise ValueError(f"{modality} source SHA256 mismatch")
        raw=pd.read_excel(source)
        symbol_col="Gene name" if modality=="protein" else "Ensembl gene name"
        id_col="Protein ID" if modality=="protein" else "source_row (author table supplies symbols only)"
        identifiers=raw[id_col] if modality=="protein" else pd.Series([f"RNA_Sheet1_row_{i+2}" for i in range(len(raw))])
        effect=pd.to_numeric(raw["log2FC (6 vs 30mo)"],errors="raise")
        fdr=pd.to_numeric(raw["FDR (6 vs 30mo)"],errors="raise")
        sample_columns=[c for c in raw if str(c).startswith(("6M","15M","24M","30M"))] if modality=="rna" else [c for c in raw if "mo-" in str(c)]
        if len(sample_columns)!=16: raise ValueError("Frozen source must contain all 16 author sample columns")
        sample_values=raw[sample_columns].apply(pd.to_numeric,errors="raise")
        not_detected=sample_values.notna().all(axis=1)&sample_values.eq(0).all(axis=1)
        table=pd.DataFrame({"feature_id":identifiers,"gene_symbol":raw[symbol_col],"effect":effect,"fdr":fdr,
                            "measurement_status":np.where(not_detected,"not_detected","detected"), "test_status":np.where(fdr.notna(),"tested","not_tested"),
                            "source_row":np.arange(len(raw))+2})
        if modality=="protein":
            ae=table.loc[table.gene_symbol=="Aebp1"]
            if len(ae)!=1 or not np.isclose(ae.iloc[0].effect,.628376906,atol=1e-8) or not np.isclose(ae.iloc[0].fdr,.000889413,atol=1e-9):
                raise ValueError("Frozen direction anchor Aebp1 differs from publisher-verified values")
        table.to_csv(dest/f"{modality}.tsv",sep="\t",index=False)
        provenance["sources"][modality]={"url":url,"sha256":digest,"sheet":"Sheet1","source_effect_column":"log2FC (6 vs 30mo)",
            "source_fdr_column":"FDR (6 vs 30mo)","symbol_column":symbol_col,"identifier_column":id_col,"sign_multiplier":1,
            "not_detected_definition":"all 16 author sample values are observed zero; missing values are not zeros",
            "not_detected_rows":int(not_detected.sum())}
    (dest/"source.json").write_text(json.dumps(provenance,ensure_ascii=False,indent=2)+"\n")


def validate_metadata(metadata):
    if metadata.get("pairing")!="unpaired": raise ValueError("本入口仅用于明确非配对的效应层整合")
    if not 0<metadata.get("alpha",0)<1: raise ValueError("alpha 必须在 0 与 1 之间")
    required={"tissue","species","contrast","direction","effect_scale","fraction","model"}
    for modality in ("rna","protein"):
        if not required<=set(metadata[modality]): raise ValueError("模态元数据缺少必要域信息")
    for field in ("tissue","species","contrast","direction","effect_scale"):
        if metadata["rna"][field]!=metadata["protein"][field]: raise ValueError(f"跨模态 {field} 不一致")
    if metadata["rna"]["effect_scale"]!="log2_fold_change": raise ValueError("本入口仅比较同向 log2 fold change")
    if metadata["protein"]["fraction"]!=metadata.get("expected_protein_fraction"):
        raise ValueError("蛋白分馏与预设问题不符")


def validate_table(frame, modality):
    required={"feature_id","gene_symbol","effect","fdr","measurement_status","test_status"}
    if not required<=set(frame): raise ValueError(f"{modality} 缺少字段")
    frame=frame.copy()
    if frame.feature_id.isna().any() or frame.feature_id.astype(str).str.strip().eq("").any() or frame.feature_id.duplicated().any():
        raise ValueError(f"{modality} 标识缺失或重复；蛋白组实体不能拆成重复行")
    if not set(frame.measurement_status)<={"detected","not_detected"}: raise ValueError("未知检出状态")
    if not set(frame.test_status)<={"tested","not_tested"}: raise ValueError("未知检验状态")
    for col in ("effect","fdr"): frame[col]=pd.to_numeric(frame[col],errors="raise")
    if np.isinf(frame[["effect","fdr"]].to_numpy()).any(): raise ValueError("效应与 FDR 不能为无穷")
    if ((frame.fdr<0)|(frame.fdr>1)).any(): raise ValueError("FDR 超出 0–1")
    tested=frame.test_status=="tested"
    if frame.loc[tested,["effect","fdr"]].isna().any().any(): raise ValueError("已检验行缺少效应或 FDR")
    if frame.loc[~tested,"fdr"].notna().any(): raise ValueError("未检验行不能带 FDR")
    absent=frame.measurement_status=="not_detected"
    if frame.loc[absent,["effect","fdr"]].notna().any().any() or (frame.loc[absent,"test_status"]!="not_tested").any():
        raise ValueError("未检出行不能伪装成零效应或已检验")
    frame["gene_symbol"]=frame.gene_symbol.fillna("").astype(str).str.strip()
    return frame


def analyze(rna, protein, metadata):
    validate_metadata(metadata)
    frames={k:validate_table(f,k) for k,f in (("rna",rna),("protein",protein))}
    for modality,frame in frames.items():
        duplicate=frame.gene_symbol.duplicated(keep=False)
        frame["mapping_status"]="eligible"
        frame.loc[duplicate,"mapping_status"]="ambiguous_symbol"
        frame.loc[frame.gene_symbol.str.contains(r"[;|,]",regex=True),"mapping_status"]="multiple_symbols"
        frame.loc[frame.gene_symbol.eq(""),"mapping_status"]="missing_symbol"
        frame.loc[frame.measurement_status=="not_detected","mapping_status"]="not_detected"
        frame.loc[(frame.measurement_status=="detected")&frame.effect.isna(),"mapping_status"]="missing_effect"
        frame["modality"]=modality
    eligible={k:f[f.mapping_status=="eligible"].copy() for k,f in frames.items()}
    common=eligible["rna"].merge(eligible["protein"],on="gene_symbol",suffixes=("_rna","_protein"),validate="one_to_one")
    common=common.rename(columns={f"{c}_{m}":f"{m}_{c}" for m in ("rna","protein") for c in ("effect","fdr","feature_id","source_row","test_status")})
    if common.empty: raise ValueError("无可比较的一对一实体")
    for modality,frame in frames.items():
        matched=set(common.gene_symbol)
        frame.loc[(frame.mapping_status=="eligible")&~frame.gene_symbol.isin(matched),"mapping_status"]="single_modality_or_other_ineligible"
        frame.loc[(frame.mapping_status=="eligible")&frame.gene_symbol.isin(matched),"mapping_status"]="common"
    x,y=common.rna_effect,common.protein_effect
    common["direction_class"]=np.select([(x>0)&(y>0),(x<0)&(y<0),x*y<0],["both_positive","both_negative","opposite"],default="contains_exact_zero")
    r=common.rna_fdr<=metadata["alpha"];p=common.protein_fdr<=metadata["alpha"]
    both_tested=(common.rna_test_status=="tested")&(common.protein_test_status=="tested")
    common["support_class"]=np.select([~both_tested,r&p,r&~p,~r&p],["not_tested","both","rna_only","protein_only"],default="neither")
    common["display_score"]=common[["rna_effect","protein_effect"]].abs().max(axis=1)
    ordered=["gene_symbol","rna_feature_id","protein_feature_id","rna_effect","protein_effect","rna_fdr","protein_fdr",
             "rna_test_status","protein_test_status","rna_source_row","protein_source_row","direction_class","support_class","display_score"]
    common=common[[c for c in ordered if c in common]]
    common=common.sort_values("gene_symbol").reset_index(drop=True)
    selected=common.sort_values(["display_score","gene_symbol","rna_feature_id","protein_feature_id"],ascending=[False,True,True,True]).head(8).copy()
    selected["display_reason"]="largest_maximum_absolute_modality_effect"
    coverage=pd.DataFrame([{"modality":k,"total":len(frames[k]),"unique_eligible":len(eligible[k]),"common":len(common),
                            "not_common":len(frames[k])-len(common)} for k in ("rna","protein")])
    audit=pd.concat(frames.values(),ignore_index=True)
    summary=common.groupby(["direction_class","support_class"],dropna=False).size().rename("n").reset_index()
    return common,selected,coverage,audit,summary


def render(common,selected,coverage,figure_scripts,output,metadata):
    sys.path.insert(0,str(figure_scripts))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from figurekit import setup_style,export_figure
    from effect_multiomics import coverage_flow,effect_plane,display_effects
    setup_style()
    fig=plt.figure(figsize=(183/25.4,110/25.4))
    grid=fig.add_gridspec(1,3,width_ratios=[1.1,1.6,1.25],left=.015,right=.985,bottom=.30,top=.85,wspace=.68)
    axes=[fig.add_subplot(grid[0,i]) for i in range(3)]
    coverage_flow(axes[0],coverage);effect_plane(axes[1],common);display_effects(axes[2],selected)
    for label,title,ax in zip("ABC",["Comparable entities","Cross-layer effects","Display candidates"],axes):
        ax.set_title(title,pad=15,fontsize=8)
        ax.text(0 if label == "A" else -.18,1.19,label,transform=ax.transAxes,fontweight="bold",fontsize=11)
    handles,labels=axes[1].get_legend_handles_labels()
    fig.legend(handles,labels,loc="lower center",bbox_to_anchor=(.46,.02),ncol=3,columnspacing=1.1,handletextpad=.3,
               title="FDR support (within each source model)",fontsize=7,title_fontsize=7)
    handles,labels=axes[2].get_legend_handles_labels()
    fig.legend(handles,labels,loc="lower center",bbox_to_anchor=(.87,.04),ncol=2,handletextpad=.3,columnspacing=.7)
    export_figure(fig,output/"plots",sources=[output/"tables"/f"{n}.tsv" for n in ("common_effects","display_candidates","coverage")],
                  producer=__file__,metadata={"data_kind":"public","analysis_status":"author_result_reanalysis","pairing":"unpaired",
                    "question":f"How do RNA and protein effects compare in {metadata['rna']['tissue']}?","direction":metadata["rna"]["direction"],
                    "independent_unit":"source animals within modality; cross-layer plotted units are gene/protein-group matches",
                    "interval":"not_reported; no reconstructed uncertainty"},dependencies=[figure_scripts/"effect_multiomics.py"])
    plt.close(fig)


def report_text(metadata,source,coverage,common,selected):
    """只用本次配置、结果和明确提供的来源说明生成图注及报告。"""
    tissue=metadata["rna"]["tissue"]
    contrast=metadata["rna"]["contrast"].replace("_"," ")
    direction=metadata["rna"]["direction"].replace("_"," ")
    alpha=metadata["alpha"]
    totals=coverage.set_index("modality").total
    nr,np_=int(totals["rna"]),int(totals["protein"])
    opposite=int((common.direction_class=="opposite").sum())
    both=int((common.support_class=="both").sum())
    caption=(f"Figure. RNA and protein effects in {tissue} from unpaired cohorts. "
             "(A) Coverage from input tables to unambiguous, effect-available symbol matches. "
             f"(B) Source-reported log2 fold changes ({direction}). Colors and markers show FDR support "
             f"within each source model at {alpha:g}; effect direction is classified separately. "
             "The dashed line marks equal effects (y = x); the axes retain different displayed ranges. "
             f"(C) {len(selected)} display candidates ranked by the larger absolute effect across modalities. "
             "Connecting segments link RNA and protein effect summaries for the same symbol, not measurements from paired samples.\n\n"
             f"Results. For {contrast} in {tissue}, the input tables contained {nr:,} RNA entities and {np_:,} protein groups. "
             f"After retaining unambiguous symbol matches with available effects, {len(common):,} entities could be compared across modalities. "
             f"Of these, {opposite:,} had effects of opposite sign and {both:,} met the FDR threshold "
             f"({alpha:g}) in both source models.\n")
    source_notes=[]
    if source.get("pairing"):source_notes.append("来源配对说明："+source["pairing"])
    if source.get("direction_check"):source_notes.append("来源方向核验："+source["direction_check"])
    for modality,label in (("rna","RNA"),("protein","蛋白")):
        details=source.get("sources",{}).get(modality,{})
        if details.get("symbol_column"):source_notes.append(f"{label} 来源 symbol 列：{details['symbol_column']}")
        if details.get("identifier_column"):source_notes.append(f"{label} 来源实体标识列或规则：{details['identifier_column']}")
    source_section=("\n\n"+"；".join(source_notes)+"。") if source_notes else ""
    report=(f"# {tissue} 非配对 RNA—蛋白效应整合\n\n"
            f"输入表包括 {nr:,} 个 RNA 实体及 {np_:,} 个蛋白组；当前纳入 {len(common):,} 个一对一、有效应记录的共同 symbol。"
            "数值逐项来源见 [claim_result_map.tsv](tables/claim_result_map.tsv)，所有输入实体与排除原因见 [entity_audit.tsv](tables/entity_audit.tsv)。\n\n"
            f"比较为 {contrast}，效应方向为 {direction}，FDR 阈值为 {alpha:g}。"
            f"RNA 模型为 {metadata['rna']['model']}，蛋白模型为 {metadata['protein']['model']}；"
            f"对应分馏分别为 {metadata['rna']['fraction']} 和 {metadata['protein']['fraction']}。\n\n"
            f"[组合图](plots/figure.png)先展示可比较性，再展示效应平面与 {len(selected)} 个按固定规则选择的候选。"
            "[完整共同效应](tables/common_effects.tsv)分别保存 direction_class 与 support_class。"
            "FDR 不显著不等于无变化；未检验不等于不显著，缺失不补零。"
            "模态间为非配对来源，不做样本配对、相关 P 值、联合潜变量或解耦显著性检验。"
            "连线只连接同一 symbol 的两层效应；蛋白组内多个 ID 保持一个实体。"
            f"{source_section}\n\n"
            "来源与配置见 [provenance.json](provenance.json)，[英文图注与 Results](caption_results.md)采用同一输入和结果。"
            "本次状态 example_executed，表示所提供结果表的效应层整合和成图已执行。\n")
    return caption,report


def _run(config_path,render_only=False,output_override=None):
    config=json.loads(resolve(config_path).read_text());paths={k:resolve(config[k]) for k in ("rna","protein","source_metadata","figure_scripts","output")}
    if output_override is not None:paths["output"]=output_override
    input_paths={k:paths[k] for k in ("rna","protein","source_metadata")}
    output=paths["output"];tables=output/"tables"
    if render_only:
        verify_frozen(output,resolve(config_path),input_paths)
        render(*[pd.read_csv(tables/f"{n}.tsv",sep="\t") for n in ("common_effects","display_candidates","coverage")],paths["figure_scripts"],output,config["metadata"])
        return
    frames=[pd.read_csv(paths[k],sep="\t",dtype={"feature_id":str,"gene_symbol":str}) for k in ("rna","protein")]
    common,selected,coverage,audit,summary=analyze(*frames,config["metadata"])
    tables.mkdir(parents=True,exist_ok=True)
    for n,f in (("common_effects",common),("display_candidates",selected),("coverage",coverage),("entity_audit",audit),("direction_support_counts",summary)):
        f.to_csv(tables/f"{n}.tsv",sep="\t",index=False)
    claims=[]
    for i,row in coverage.iterrows():
        for col in ("total","unique_eligible","common","not_common"):
            claims.append(dict(claim_id=f"{row.modality}_{col}",value=row[col],table="tables/coverage.tsv",row_1based=i+2,column=col))
    for i,row in summary.iterrows():claims.append(dict(claim_id=f"{row.direction_class}_{row.support_class}",value=row.n,table="tables/direction_support_counts.tsv",row_1based=i+2,column="n"))
    pd.DataFrame(claims).to_csv(tables/"claim_result_map.tsv",sep="\t",index=False)
    source=json.loads(paths["source_metadata"].read_text());source["metadata"]=config["metadata"]
    source["inputs_sha256"]={k:sha(p) for k,p in input_paths.items()};source["producer_sha256"]=sha(__file__)
    (output/"provenance.json").write_text(json.dumps(source,ensure_ascii=False,indent=2)+"\n")
    render(common,selected,coverage,paths["figure_scripts"],output,config["metadata"])
    opposite=int((common.direction_class=="opposite").sum());both=int((common.support_class=="both").sum())
    # Every numerical result below is recoverable from the adjacent source tables.
    report_values=(("common",len(common)),("opposite_direction",opposite),("both_fdr_supported",both),
                   ("display_candidates",len(selected)),("fdr_threshold",config["metadata"]["alpha"]))
    pd.DataFrame([{"metric":metric,"value":value} for metric,value in report_values]).to_csv(tables/"report_summary.tsv",sep="\t",index=False)
    for i,(metric,value) in enumerate(report_values):
        claims.append(dict(claim_id=metric,value=value,table="tables/report_summary.tsv",row_1based=i+2,column="value"))
    pd.DataFrame(claims).to_csv(tables/"claim_result_map.tsv",sep="\t",index=False)
    caption,report=report_text(config["metadata"],source,coverage,common,selected)
    (output/"caption_results.md").write_text(caption,encoding="utf-8")
    (output/"README.md").write_text(report,encoding="utf-8")
    source["config_sha256"]=sha(resolve(config_path))
    source["result_tables_sha256"]={str(p.relative_to(output)):sha(p) for p in sorted(tables.glob("*.tsv"))}
    (output/"provenance.json").write_text(json.dumps(source,ensure_ascii=False,indent=2)+"\n")
    pd.DataFrame([{"status":"example_executed","common":len(common),"pairing":"unpaired","inference":"effect_level_descriptive"}]).to_csv(output/"status.tsv",sep="\t",index=False)
    print(coverage.to_string(index=False));print(summary.to_string(index=False))


def run(config_path,render_only=False):
    config=json.loads(resolve(config_path).read_text());destination=resolve(config["output"])
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".effect-integration-",dir=destination.parent) as folder:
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


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("command",choices=["prepare-public","run","render"])
    parser.add_argument("--config",default="config/public_aorta.json");args=parser.parse_args()
    prepare_public() if args.command=="prepare-public" else run(args.config,render_only=args.command=="render")
