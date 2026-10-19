#!/usr/bin/env python3
"""配对供者的组成与状态；准备、分析、纯重画、验收分开执行。"""
from __future__ import annotations
import argparse
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import warnings
import numpy as np
import pandas as pd
from scipy.stats import false_discovery_control

ROOT = Path(__file__).resolve().parent
KEY = ["sample_id", "cell_type"]

def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()

def verify_sources(output, receipt):
    """Current inputs and analysis code must still be the recorded producer."""
    for path, expected in receipt["input_sha256"].items():
        if sha(path) != expected:
            raise ValueError(f"STALE_INPUTS: {path}")
    if sha(receipt["config_path"]) != receipt["config_sha256"]:
        raise ValueError("STALE_CONFIG: analysis configuration changed")
    if sha(Path(output)/"config.json") != receipt["frozen_config_sha256"]:
        raise ValueError("STALE_CONFIG: frozen configuration changed")
    root = Path(receipt["analysis_root"])
    for path, expected in receipt["analysis_code_sha256"].items():
        if sha(root/path) != expected:
            raise ValueError(f"STALE_CODE: {path}")

def tsv(frame, path):
    frame.to_csv(path,sep="\t",index=False)

def require_columns(frame, names, label):
    if not set(names)<=set(frame.columns):
        raise ValueError(f"{label}: missing columns {set(names)-set(frame.columns)}")
    if frame[list(names)].isna().any().any():
        raise ValueError(f"{label}: missing values are not zeros")
    if any(frame[c].astype(str).str.strip().eq("").any() for c in names):
        raise ValueError(f"{label}: blank identifiers/values are missing")

def integer_nonnegative(frame, label):
    a=frame.to_numpy(dtype=float)
    if not np.isfinite(a).all() or (a<0).any() or (a!=np.floor(a)).any():
        raise ValueError(f"{label}: finite nonnegative integer counts required")

def aggregate_fragments(frame, value_columns, label):
    require_columns(frame,KEY+list(value_columns),label)
    if "fragment_id" in frame:
        require_columns(frame,["fragment_id"],label)
        if frame.duplicated(KEY+["fragment_id"]).any():
            raise ValueError(f"{label}: duplicated technical fragment")
    elif frame.duplicated(KEY).any():
        raise ValueError(f"{label}: duplicate sample/type requires explicit disjoint fragment_id")
    integer_nonnegative(frame[list(value_columns)],label)
    return frame.groupby(KEY,sort=True,as_index=False)[list(value_columns)].sum()

def paired_metadata(meta, cfg):
    cols=["sample_id","subject_id","condition","sample_batch","unit_type"]
    require_columns(meta,cols,"sample metadata")
    if meta.sample_id.duplicated().any() or meta.duplicated(["subject_id","condition"]).any():
        raise ValueError("one biological sample per subject-condition required")
    if not set(meta.condition)=={cfg["control"],cfg["case"]}:
        raise ValueError("condition set differs from explicit contrast")
    if meta.subject_id.str.lower().isin(["unknown","","na","nan"]).any():
        raise ValueError("independent subject identities must be known")
    if not meta.unit_type.eq("individual").all():
        raise ValueError("this paired template requires individual subjects")
    pairs=meta.groupby("subject_id").condition.nunique()
    if not pairs.eq(2).all() or len(pairs)<cfg["min_pairs"]:
        raise ValueError("complete subject pairs below minimum or missing condition")
    if cfg.get("adjust_batch",False) and meta.sample_batch.str.lower().isin(["unknown","","na"]).any():
        raise ValueError("unknown batch cannot be modeled")
    design=pd.get_dummies(meta[["subject_id"]],drop_first=True,dtype=float)
    design.insert(0,"intercept",1.)
    design["case"]=(meta.condition==cfg["case"]).astype(float).to_numpy()
    if cfg.get("adjust_batch",False):
        design=pd.concat([design,pd.get_dummies(meta[["sample_batch"]],drop_first=True,dtype=float)],axis=1)
    if np.linalg.matrix_rank(design.to_numpy())<design.shape[1]:
        raise ValueError("rank-deficient paired design")
    if len(meta)<=design.shape[1]:
        raise ValueError("no residual degrees of freedom")
    return meta.sort_values(["subject_id","condition"]).reset_index(drop=True)

def validate_inputs(directory,cfg):
    directory=Path(directory)
    meta=paired_metadata(pd.read_csv(directory/"sample_metadata.tsv",sep="\t",dtype=str,keep_default_na=False),cfg)
    cells_raw=pd.read_csv(directory/"cell_type_counts.tsv",sep="\t",dtype={"sample_id":str,"cell_type":str,"fragment_id":str})
    cells=aggregate_fragments(cells_raw,["n_cells"],"cell type counts")
    pb_raw=pd.read_csv(directory/"pseudobulk_counts.tsv.gz",sep="\t",dtype={"sample_id":str,"cell_type":str,"fragment_id":str})
    genes=[c for c in pb_raw if c not in KEY+["fragment_id"]]
    if len(genes)<2: raise ValueError("fewer than two genes")
    pb=aggregate_fragments(pb_raw,genes,"pseudobulk counts")
    if set(cells.sample_id)!=set(meta.sample_id) or not set(pb.sample_id)<=set(meta.sample_id):
        raise ValueError("sample identities disagree across inputs")
    expected=pd.MultiIndex.from_product([meta.sample_id,sorted(cells.cell_type.unique())],names=KEY)
    if set(map(tuple,cells[KEY].to_numpy()))!=set(expected):
        raise ValueError("composition table must explicitly contain all observed sample/type zeros; missing is not zero")
    if cells.groupby("sample_id").n_cells.sum().le(0).any(): raise ValueError("empty sample denominator")
    positive=set(map(tuple,cells.loc[cells.n_cells>0,KEY].to_numpy()))
    if set(map(tuple,pb[KEY].to_numpy()))!=positive:
        raise ValueError("pseudobulk rows must exactly match positive cell-count sample/types")
    inc=pd.read_csv(directory/"cell_inclusion.tsv",sep="\t",dtype=str,keep_default_na=False)
    require_columns(inc,["cell_id","sample_id","cell_type","included","reason"],"cell inclusion")
    if inc.cell_id.duplicated().any(): raise ValueError("cell_id must be globally unique")
    if not inc.included.str.lower().isin(["true","false"]).all(): raise ValueError("included must be TRUE/FALSE")
    observed=inc.loc[inc.included.str.lower().eq("true")].groupby(KEY).size()
    if not set(observed.index)<=set(expected): raise ValueError("included cell has unknown sample/type")
    if not np.array_equal(observed.reindex(expected,fill_value=0).to_numpy(),cells.set_index(KEY).reindex(expected).n_cells.to_numpy()):
        raise ValueError("cell inclusion ledger does not reproduce counts")
    return meta,cells,pb,inc,genes

def state_subset(meta,cells,pb,ct,cfg,genes):
    enough=set(cells.loc[(cells.cell_type==ct)&(cells.n_cells>=cfg["min_cells"]),"sample_id"])
    candidates=meta.loc[meta.sample_id.isin(enough)]
    complete=candidates.groupby("subject_id").condition.nunique()
    keep_subjects=complete[complete==2].index
    sub=candidates.loc[candidates.subject_id.isin(keep_subjects)].copy()
    audit=meta.copy(); audit["cell_type"]=ct
    audit=audit.merge(cells.loc[cells.cell_type==ct,["sample_id","n_cells"]],on="sample_id",validate="1:1")
    audit["included_state"]=audit.sample_id.isin(sub.sample_id)
    audit["reason"]=np.where(audit.included_state,"included",np.where(audit.n_cells<cfg["min_cells"],"below_min_cells","pair_partner_below_min_cells"))
    if len(keep_subjects)<cfg["min_pairs"]: return None,None,audit,"insufficient_complete_pairs"
    paired_metadata(sub.reset_index(drop=True),cfg)
    counts=pb.loc[pb.cell_type==ct].set_index("sample_id")[genes].loc[sub.sample_id]
    counts=counts.loc[:,counts.sum(axis=0)>=cfg["min_gene_total_count"]]
    if counts.shape[1]<2: return None,None,audit,"insufficient_testable_genes"
    sub=sub.set_index("sample_id").loc[counts.index]
    return counts,sub,audit,"eligible"

def analyze(cfg_path,output):
    cfg_path=Path(cfg_path).resolve(strict=True)
    cfg=json.loads(cfg_path.read_text())
    directory=(cfg_path.parent/cfg["input_dir"]).resolve()
    figures=(cfg_path.parent/cfg["figure_library"]).resolve(strict=True)
    meta,cells,pb,inc,genes=validate_inputs(directory,cfg)
    output=Path(output).resolve()
    if output.exists(): raise ValueError("output already exists; choose a fresh run directory")
    tables=output/"tables"; tables.mkdir(parents=True)
    frozen=dict(cfg); frozen["figure_library"]=os.path.relpath(figures,output)
    (output/"config.json").write_text(json.dumps(frozen,indent=2)+"\n")
    tsv(meta,tables/"sample_metadata.tsv"); tsv(cells,tables/"composition_counts.tsv")
    cells=cells.merge(meta,on="sample_id",validate="m:1")
    cells["denominator"]=cells.groupby("sample_id").n_cells.transform("sum")
    cells["proportion"]=cells.n_cells/cells.denominator
    tsv(cells,tables/"composition_proportions.tsv")
    tsv(inc,tables/"cell_inclusion.tsv")
    source_files=[directory/name for name in ["sample_metadata.tsv","cell_type_counts.tsv","pseudobulk_counts.tsv.gz","cell_inclusion.tsv"]]
    if (directory/"source.json").exists(): source_files.append(directory/"source.json")
    receipt={"status":"running","source":cfg["source"],"interpretation":cfg["interpretation"],"input_sha256":{str(p):sha(p) for p in source_files},"config_sha256":sha(cfg_path),"producer_sha256":sha(__file__),"n_pairs":meta.subject_id.nunique(),"n_samples":len(meta),"n_cells":int(cells.n_cells.sum()),"versions":{p:importlib.metadata.version(p) for p in ["numpy","pandas","pydeseq2","scipy"]}}
    receipt["analysis_code_sha256"]={str(p.relative_to(ROOT)):sha(p) for p in [ROOT/"run.py",ROOT/"scripts/composition.R",ROOT/"scripts/prepare_kang.R"]}
    receipt.update(config_path=str(cfg_path), analysis_root=str(ROOT),
                   frozen_config_sha256=sha(output/"config.json"))
    receipt["public_source"]=json.loads((directory/"source.json").read_text()) if (directory/"source.json").exists() else {"status":"not_provided"}
    (output/"analysis_receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    try:
        subprocess.run(["Rscript",str(ROOT/"scripts/composition.R"),str(tables),cfg["control"],cfg["case"],str(cfg.get("adjust_batch",False)).lower(),str(ROOT/".r-library")],check=True)
        from pydeseq2.dds import DeseqDataSet
        from pydeseq2.ds import DeseqStats
        results=[]; normalized=[]; audits=[]; statuses=[]
        for ct in sorted(cells.cell_type.unique()):
            counts,sub,audit,reason=state_subset(meta,cells,pb,ct,cfg,genes)
            if ct.lower()=="unknown":
                counts=None; reason="unknown_annotation"; audit["included_state"]=False; audit["reason"]=reason
            audits.append(audit)
            status={"cell_type":ct,"status":"skipped_ineligible" if counts is None else "running","reason":reason,"n_pairs":0 if sub is None else sub.subject_id.nunique(),"n_available_complete_pairs":audit.loc[audit.included_state,"subject_id"].nunique(),"n_retained_genes":0 if counts is None else len(counts.columns),"dispersion_fit":"not_run","model_warnings":""}
            if counts is None:
                audit["included_state"]=False; audit["reason"]=reason
            statuses.append(status); tsv(pd.DataFrame(statuses),tables/"state_status.tsv")
            if counts is None: continue
            print(f"state: {ct}, {len(sub)//2} pairs, {len(counts.columns)} genes",flush=True)
            model_meta=sub.copy()
            for col in ["subject_id","condition","sample_batch"]: model_meta[col]=pd.Categorical(model_meta[col])
            design="~subject_id+condition"+("+sample_batch" if cfg.get("adjust_batch",False) else "")
            dds=DeseqDataSet(counts=counts.astype(np.int64),metadata=model_meta,design=design,refit_cooks=True,n_cpus=cfg["n_cpus"],quiet=True)
            with warnings.catch_warnings(record=True) as recorded:
                warnings.simplefilter("always")
                dds.deseq2()
                stats=DeseqStats(dds,contrast=["condition",cfg["case"],cfg["control"]],alpha=cfg["alpha"],n_cpus=cfg["n_cpus"],quiet=True)
                stats.summary()
            status["model_warnings"]=" | ".join(dict.fromkeys(str(w.message) for w in recorded))
            status["dispersion_fit"]=str(dds.uns.get("disp_function_type",getattr(dds,"fit_type","unknown")))
            res=stats.results_df.reset_index(names="gene_id")
            res["cell_type"]=ct; res["n_pairs"]=sub.subject_id.nunique(); res["direction"]=f'{cfg["case"]} - {cfg["control"]}'
            results.append(res)
            wanted=set(cfg["display_genes"]+[cfg["display_pair"]["gene"]])
            display=[g for g in counts.columns if g in wanted]
            nrm=pd.DataFrame(dds.layers["normed_counts"],index=counts.index,columns=counts.columns)[display].reset_index().melt(id_vars="sample_id",var_name="gene_id",value_name="normalized_count")
            nrm=nrm.merge(sub.reset_index()[["sample_id","subject_id","condition"]],on="sample_id",validate="m:1"); nrm["cell_type"]=ct
            normalized.append(nrm); status["status"]="completed"; status["reason"]="paired_pseudobulk_deseq2"
            tsv(pd.DataFrame(statuses),tables/"state_status.tsv")
        tsv(pd.concat(audits,ignore_index=True),tables/"state_sample_eligibility.tsv")
        if not results: raise ValueError("no eligible cell type for state inference")
        allres=pd.concat(results,ignore_index=True)
        allres["padj_global"]=np.nan
        valid=allres.pvalue.notna()
        allres.loc[valid,"padj_global"]=false_discovery_control(allres.loc[valid,"pvalue"].to_numpy(),method="bh")
        allres["tested"]=valid; allres["within_type_FDR_pass"]=allres.padj.lt(cfg["alpha"]); allres["global_FDR_pass"]=allres.padj_global.lt(cfg["alpha"])
        tsv(allres,tables/"state_effects.tsv")
        tsv(pd.concat(normalized,ignore_index=True),tables/"display_normalized_counts.tsv")
        display=allres.loc[allres.gene_id.isin(cfg["display_genes"])].copy()
        tsv(display,tables/"display_state_effects.tsv")
        receipt.update(status="COMPLETED",n_state_types=len(results),n_gene_type_rows=len(allres),n_finite_tests=int(valid.sum()),alpha=cfg["alpha"])
        receipt["output_sha256"]={str(p.relative_to(output)):sha(p) for p in sorted(tables.iterdir())}
        (output/"analysis_receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
        plot(output)
        write_report(output)
        seal(output)
    except Exception as exc:
        if receipt["status"]=="COMPLETED": receipt["delivery_status"]="FAILED"
        else: receipt["status"]="FAILED"
        receipt["error"]=f"{type(exc).__name__}: {exc}"
        (output/"analysis_receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
        raise

def plot(output,figure_library=None):
    output=Path(output).resolve()
    cfg=json.loads((output/"config.json").read_text())
    receipt=json.loads((output/"analysis_receipt.json").read_text())
    if receipt["status"]!="COMPLETED": raise ValueError("analysis producer is not completed")
    verify_sources(output, receipt)
    if (output/"delivery_sha256.json").exists():
        for path,expected in json.loads((output/"delivery_sha256.json").read_text()).items():
            if sha(output/path)!=expected: raise ValueError(f"delivery changed before replot: {path}")
    for path,expected in receipt["output_sha256"].items():
        if sha(output/path)!=expected: raise ValueError(f"STALE_OUTPUTS: {path}")
    figures=Path(figure_library).resolve() if figure_library else (output/cfg["figure_library"]).resolve(strict=True)
    sys.path.insert(0,str(figures))
    from composition_state import render
    if not (output/"delivery_sha256.json").exists():
        render(output,cfg)
        return
    # Candidate is a sibling, so recorded relative source paths survive promotion.
    with tempfile.TemporaryDirectory(prefix=".composition-render-",dir=output.parent) as temporary:
        candidate=Path(temporary)
        shutil.copytree(output,candidate,dirs_exist_ok=True)
        render(candidate,cfg)
        write_report(candidate)
        seal(candidate)
        result=verify(candidate)
        if not result["passed"]: raise ValueError(result["reason"])
        with tempfile.TemporaryDirectory(prefix=".composition-previous-",dir=output.parent) as backup:
            previous=Path(backup)/"result"
            output.rename(previous)
            try:
                candidate.rename(output)
            except BaseException:
                previous.rename(output)
                raise

def write_report(output):
    output=Path(output)
    cfg=json.loads((output/"config.json").read_text()); rec=json.loads((output/"analysis_receipt.json").read_text())
    comp=pd.read_csv(output/"tables/composition_effects.tsv",sep="\t")
    state=pd.read_csv(output/"tables/state_effects.tsv",sep="\t")
    pair=cfg["display_pair"]
    labels={"ctrl":"control","stim":"stimulated"}
    control_label=labels.get(cfg["control"],cfg["control"])
    case_label=labels.get(cfg["case"],cfg["case"])
    interpretation=cfg["interpretation"].rstrip(".。")
    item=state.loc[(state.gene_id==pair["gene"])&(state.cell_type==pair["cell_type"])]
    sentence=""
    if len(item)==1:
        row=item.iloc[0]
        sentence=f' In {pair["cell_type"]}, {pair["gene"]} had a log2 fold change of {row.log2FoldChange:.2f} ({int(row.n_pairs)} paired donors; global FDR {row.padj_global:.3g}).'
    results=f'In {cfg["source"]}, {rec["n_pairs"]} donors contributed {rec["n_cells"]:,} retained cells to paired {control_label} and {case_label} samples. Captured cell-type proportions differed at a Benjamini–Hochberg FDR below {cfg["alpha"]} for {int(comp.padj.lt(cfg["alpha"]).sum())} of {len(comp)} annotated types. Paired pseudobulk analysis was eligible for {rec["n_state_types"]} types and yielded {rec["n_finite_tests"]:,} finite gene–type tests; {int(state.global_FDR_pass.sum()):,} met the global FDR threshold.{sentence} Interpretation: {interpretation}.'
    caption=f'Figure 1. Paired cell composition and cell-state responses in {cfg["source"]}. (A) Captured proportions, with adjacent {control_label} and {case_label} samples for each donor. (B) {case_label}-minus-{control_label} effects on the arcsine-square-root scale; horizontal intervals are moderated 95% confidence intervals and filled circles indicate BH FDR < {cfg["alpha"]}. (C) Log2 fold changes for the configured display gene set, with the complete-pair count shown for each type; dots denote global BH FDR < {cfg["alpha"]}, and grey cells denote unavailable estimates. (D) {pair["gene"]} in {pair["cell_type"]}; lines connect donors and values are DESeq2-normalized pseudobulk counts on a log2(x+1) scale. Composition models use donor blocking and state models use paired pseudobulk DESeq2. The illustrated genes and gene–type pair are selected for display, not independent validation.'
    (output/"results_and_caption.md").write_text(results+"\n\n"+caption+"\n")
    refs=[{"claim":"retained cells and pairs","table":"analysis_receipt.json","selector":"n_cells;n_pairs"},{"claim":"composition FDR count","table":"tables/composition_effects.tsv","selector":f'padj < {cfg["alpha"]}'},{"claim":"global state FDR count","table":"tables/state_effects.tsv","selector":"global_FDR_pass == True"},{"claim":"display pair effect","table":"tables/state_effects.tsv","selector":f'gene_id == {pair["gene"]}; cell_type == {pair["cell_type"]}'}]
    tsv(pd.DataFrame(refs),output/"claim_locations.tsv")
    (output/"README.md").write_text(f'# 配对细胞组成与状态示例\n\n来源：{cfg["source"]}。本次保留 {rec["n_cells"]:,} 个细胞、{rec["n_pairs"]} 位供者、{rec["n_samples"]} 个供者×条件样本。对比为 {case_label} − {control_label}。状态分析完成 {rec["n_state_types"]} 类细胞；完整结果见 [状态效应表](tables/state_effects.tsv) 与 [组成效应表](tables/composition_effects.tsv)。\n\n![Figure 1](plots/composition_state/figure.png)\n\n图 A 展示每位供者实际捕获的组成，图 B 给出配对组成变化及区间；图 C 将同一固定展示基因集的类型内效应并列，图 D 回到真实供者的配对归一化表达。组成分母为纳入细胞，不推断总体绝对细胞数。解释范围：{interpretation}。\n\n统计单位为供者。组成比例先做 asin√ 转换，以 speckle/limma 加供者项估计，BH 校正跨细胞类型；状态使用整数 pseudobulk 与配对 PyDESeq2，保留类型内 FDR 和所有有限基因×类型检验的全局 BH。少于 {cfg["min_cells"]} 个细胞的样本×类型及其配对伙伴退出该类型状态检验；组成中的观测零仍保留。\n\n英文文字和图注见 [results_and_caption.md](results_and_caption.md)，数值定位见 [claim_locations.tsv](claim_locations.tsv)，运行和源表签名见 [analysis_receipt.json](analysis_receipt.json)。\n')

def seal(output):
    output=Path(output)
    files=[p for p in output.rglob("*") if p.is_file() and p.name!="delivery_sha256.json"]
    (output/"delivery_sha256.json").write_text(json.dumps({str(p.relative_to(output)):sha(p) for p in sorted(files)},indent=2)+"\n")

def verify(output):
    output=Path(output)
    try:
        rec=json.loads((output/"analysis_receipt.json").read_text())
        if rec["status"]!="COMPLETED": raise ValueError("analysis incomplete")
        for path,expected in rec["output_sha256"].items():
            if sha(output/path)!=expected: raise ValueError(f"STALE_OUTPUTS: {path}")
        verify_sources(output, rec)
        required=["tables/composition_counts.tsv","tables/composition_proportions.tsv","tables/sample_metadata.tsv","tables/composition_effects.tsv","tables/state_effects.tsv","tables/state_status.tsv","tables/state_sample_eligibility.tsv","tables/cell_inclusion.tsv","tables/display_state_effects.tsv","tables/display_normalized_counts.tsv","results_and_caption.md","claim_locations.tsv","README.md","plots/composition_state/figure.pdf","plots/composition_state/figure.png","plots/composition_state/figure.json"]
        for name in required:
            if not (output/name).is_file() or (output/name).stat().st_size==0: raise ValueError(f"required artifact missing: {name}")
        for path,expected in json.loads((output/"delivery_sha256.json").read_text()).items():
            if sha(output/path)!=expected: raise ValueError(f"delivery changed: {path}")
        fig=json.loads((output/"plots/composition_state/figure.json").read_text())
        if fig["parameters"]["actual_panel_count"]!=4: raise ValueError("wrong scientific panel count")
        if fig["statistics_recomputed"] or fig["geometry"]["small_text"] or fig["geometry"]["text_outside_canvas"]: raise ValueError("figure contract mismatch")
        from PIL import Image
        with Image.open(output/"plots/composition_state/figure.png") as im:
            im.verify()
        if not (output/"plots/composition_state/figure.pdf").read_bytes().startswith(b"%PDF"): raise ValueError("invalid PDF")
        meta=pd.read_csv(output/"tables/sample_metadata.tsv",sep="\t",dtype=str)
        cfg=json.loads((output/"config.json").read_text()); paired_metadata(meta,cfg)
        state=pd.read_csv(output/"tables/state_effects.tsv",sep="\t")
        comp=pd.read_csv(output/"tables/composition_effects.tsv",sep="\t")
        if len(state)!=rec["n_gene_type_rows"] or int(state.pvalue.notna().sum())!=rec["n_finite_tests"]: raise ValueError("reported test family disagrees with actual table")
        if not comp.n_pairs.eq(meta.subject_id.nunique()).all(): raise ValueError("composition independent n mismatch")
        valid=state.pvalue.notna()
        if not np.allclose(state.loc[valid,"padj_global"],false_discovery_control(state.loc[valid,"pvalue"].to_numpy()),rtol=1e-9,atol=1e-14): raise ValueError("global FDR family mismatch")
        return {"passed":True,"reason":"input-linked analysis, tables, figure, prose and hashes verified","valid_negative":not bool(state.global_FDR_pass.any() or comp.padj.lt(cfg["alpha"]).any()),"metrics":{"n_pairs":rec["n_pairs"],"n_state_types":rec["n_state_types"],"n_finite_tests":rec["n_finite_tests"]}}
    except (OSError,ValueError,KeyError) as exc:
        return {"passed":False,"reason":str(exc),"valid_negative":False,"metrics":{}}

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest="command",required=True)
    a=sub.add_parser("prepare-kang"); a.add_argument("--output",type=Path,default=ROOT/"examples/kang/data"); a.add_argument("--source",type=Path,default=ROOT/"examples/kang/.cache/Kang18_8vs8.Rda")
    a=sub.add_parser("analyze"); a.add_argument("--config",type=Path,default=ROOT/"config/kang.json"); a.add_argument("--output",type=Path,required=True)
    a=sub.add_parser("plot"); a.add_argument("--output",type=Path,required=True); a.add_argument("--figure-library",type=Path)
    a=sub.add_parser("verify"); a.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    if args.command=="prepare-kang":
        if not args.source.exists():
            args.source.parent.mkdir(parents=True,exist_ok=True)
            part=args.source.with_suffix(".part")
            urllib.request.urlretrieve("https://experimenthub.bioconductor.org/fetch/2259",part)
            part.replace(args.source)
        subprocess.run(["Rscript",str(ROOT/"scripts/prepare_kang.R"),str(args.source),str(args.output)],check=True)
        (args.output/"source.json").write_text(json.dumps({"url":"https://experimenthub.bioconductor.org/fetch/2259","sha256":sha(args.source),"bytes":args.source.stat().st_size,"accession":"EH2259","source_doi":"10.1038/nbt.4042"},indent=2)+"\n")
    elif args.command=="analyze": analyze(args.config,args.output)
    elif args.command=="plot":
        plot(args.output,args.figure_library)
    elif args.command=="verify":
        result=verify(args.output); print(json.dumps(result)); sys.exit(0 if result["passed"] else 1)

if __name__=="__main__": main()
