from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch
import subprocess
import numpy as np
import pandas as pd

spec=importlib.util.spec_from_file_location("composition_state_run",Path(__file__).parents[1]/"run.py")
run=importlib.util.module_from_spec(spec); spec.loader.exec_module(run)

class PairedContract(unittest.TestCase):
    def setUp(self):
        self.cfg={"control":"ctrl","case":"stim","min_cells":20,"min_pairs":3,"min_gene_total_count":10,"adjust_batch":False}
        self.meta=pd.DataFrame([{"sample_id":f"s{i}_{c}","subject_id":f"s{i}","condition":c,"sample_batch":c,"unit_type":"individual"} for i in range(4) for c in ["ctrl","stim"]])
        self.cells=pd.DataFrame([{"sample_id":s,"cell_type":ct,"n_cells":25} for s in self.meta.sample_id for ct in ["A","B"]])
        self.pb=self.cells.drop(columns="n_cells").assign(G1=20,G2=15)

    def test_subjects_are_categorical_and_row_order_independent(self):
        one=run.paired_metadata(self.meta,self.cfg)
        two=run.paired_metadata(self.meta.sample(frac=1,random_state=5),self.cfg)
        pd.testing.assert_frame_equal(one,two)
        self.assertEqual(one.subject_id.nunique(),4)

    def test_condition_confounded_batch_is_rejected_if_requested(self):
        run.paired_metadata(self.meta,self.cfg)
        with self.assertRaisesRegex(ValueError,"rank-deficient"):
            run.paired_metadata(self.meta,dict(self.cfg,adjust_batch=True))

    def test_missing_partner_and_unknown_identity_are_rejected(self):
        with self.assertRaisesRegex(ValueError,"complete subject"):
            run.paired_metadata(self.meta.iloc[:-1],self.cfg)
        bad=self.meta.copy(); bad.loc[0,"subject_id"]="unknown"
        with self.assertRaisesRegex(ValueError,"identities"):
            run.paired_metadata(bad,self.cfg)

    def test_technical_fragments_do_not_add_independent_units(self):
        fragments=pd.concat([self.pb.assign(fragment_id="f1"),self.pb.assign(fragment_id="f2")],ignore_index=True)
        total=run.aggregate_fragments(fragments,["G1","G2"],"PB")
        self.assertEqual(len(total),len(self.pb))
        self.assertEqual(total.G1.unique().tolist(),[40])
        self.assertEqual(run.paired_metadata(self.meta,self.cfg).subject_id.nunique(),4)
        with self.assertRaisesRegex(ValueError,"duplicated technical"):
            run.aggregate_fragments(pd.concat([fragments,fragments.iloc[:1]]),["G1","G2"],"PB")

    def test_negative_fractional_and_missing_counts_rejected(self):
        for value in [-1,.5,np.nan]:
            bad=self.pb.copy(); bad["G1"]=bad.G1.astype(float); bad.loc[0,"G1"]=value
            with self.assertRaises(ValueError): run.aggregate_fragments(bad,["G1","G2"],"PB")

    def test_cell_threshold_removes_complete_pair_only_for_that_type(self):
        cells=self.cells.copy(); cells.loc[(cells.sample_id=="s0_stim")&(cells.cell_type=="A"),"n_cells"]=0
        pb=self.pb.loc[~((self.pb.sample_id=="s0_stim")&(self.pb.cell_type=="A"))]
        counts,meta,audit,reason=run.state_subset(self.meta,cells,pb,"A",self.cfg,["G1","G2"])
        self.assertEqual(reason,"eligible"); self.assertEqual(meta.subject_id.nunique(),3)
        self.assertNotIn("s0_ctrl",counts.index)
        self.assertEqual(audit.loc[audit.sample_id=="s0_ctrl","reason"].iloc[0],"pair_partner_below_min_cells")
        _,other,_,_=run.state_subset(self.meta,cells,pb,"B",self.cfg,["G1","G2"])
        self.assertEqual(other.subject_id.nunique(),4)

    def test_two_pairs_is_ineligible(self):
        cells=self.cells.copy(); cells.loc[cells.sample_id.isin(["s0_stim","s1_stim"]),"n_cells"]=2
        counts,_,_,reason=run.state_subset(self.meta,cells,self.pb,"A",self.cfg,["G1","G2"])
        self.assertIsNone(counts); self.assertEqual(reason,"insufficient_complete_pairs")

    def write_fixture(self,directory):
        run.tsv(self.meta,directory/"sample_metadata.tsv")
        run.tsv(self.cells,directory/"cell_type_counts.tsv")
        self.pb.to_csv(directory/"pseudobulk_counts.tsv.gz",sep="\t",index=False)
        rows=[]
        for _,row in self.cells.iterrows():
            for i in range(row.n_cells): rows.append({"cell_id":f"{row.sample_id}_{row.cell_type}_{i}","sample_id":row.sample_id,"cell_type":row.cell_type,"included":True,"reason":"included"})
        run.tsv(pd.DataFrame(rows),directory/"cell_inclusion.tsv")

    def test_missing_composition_cell_is_not_silently_zero(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); self.write_fixture(d); run.validate_inputs(d,self.cfg)
            run.tsv(self.cells.iloc[1:],d/"cell_type_counts.tsv")
            with self.assertRaisesRegex(ValueError,"missing is not zero"):run.validate_inputs(d,self.cfg)

    def test_missing_pseudobulk_row_and_duplicate_cells_are_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); self.write_fixture(d)
            self.pb.iloc[1:].to_csv(d/"pseudobulk_counts.tsv.gz",sep="\t",index=False)
            with self.assertRaisesRegex(ValueError,"positive cell-count"):run.validate_inputs(d,self.cfg)
            self.write_fixture(d)
            inc=pd.read_csv(d/"cell_inclusion.tsv",sep="\t"); inc.loc[1,"cell_id"]=inc.loc[0,"cell_id"]
            run.tsv(inc,d/"cell_inclusion.tsv")
            with self.assertRaisesRegex(ValueError,"globally unique"):run.validate_inputs(d,self.cfg)

    def test_stale_artifact_rejected(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); path=d/"table.tsv"; path.write_text("x\n1\n")
            (d/"analysis_receipt.json").write_text(json.dumps({"status":"COMPLETED","output_sha256":{"table.tsv":run.sha(path)}}))
            path.write_text("x\n2\n")
            answer=run.verify(d)
            self.assertFalse(answer["passed"]); self.assertIn("STALE_OUTPUTS",answer["reason"])

    def test_input_configuration_and_analysis_code_changes_are_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary); output=root/"result"; output.mkdir()
            source=root/"input.tsv"; source.write_text("x\n1\n")
            config=root/"analysis.json"; config.write_text('{"case":"stim"}')
            frozen=output/"config.json"; frozen.write_bytes(config.read_bytes())
            code=root/"analysis.py"; code.write_text("# frozen statistics\n")
            receipt={"input_sha256":{str(source):run.sha(source)},
                     "config_path":str(config),"config_sha256":run.sha(config),
                     "frozen_config_sha256":run.sha(frozen),"analysis_root":str(root),
                     "analysis_code_sha256":{"analysis.py":run.sha(code)}}
            run.verify_sources(output,receipt)
            for path, message in ((source,"STALE_INPUTS"),(config,"STALE_CONFIG"),
                                  (frozen,"STALE_CONFIG"),(code,"STALE_CODE")):
                before=path.read_bytes(); path.write_bytes(before+b"\n")
                with self.assertRaisesRegex(ValueError,message):run.verify_sources(output,receipt)
                path.write_bytes(before)

    def test_failed_redraw_preserves_previous_delivery(self):
        import json
        import types
        with tempfile.TemporaryDirectory() as temporary:
            output=Path(temporary)/"result"; output.mkdir()
            (output/"config.json").write_text(json.dumps({"figure_library":"."}))
            (output/"analysis_receipt.json").write_text(json.dumps({"status":"COMPLETED","output_sha256":{}}))
            (output/"figure.pdf").write_bytes(b"previous valid artifact")
            run.seal(output)
            before={p.name:p.read_bytes() for p in output.iterdir()}
            def fail_after_first_media(candidate,cfg):
                (candidate/"figure.pdf").write_bytes(b"new partial artifact")
                raise RuntimeError("PNG export failed")
            module=types.SimpleNamespace(render=fail_after_first_media)
            with patch.object(run,"verify_sources"), patch.dict(run.sys.modules,{"composition_state":module}):
                with self.assertRaisesRegex(RuntimeError,"PNG export failed"):
                    run.plot(output)
            self.assertEqual(before,{p.name:p.read_bytes() for p in output.iterdir()})
            self.assertEqual([output],list(output.parent.iterdir()))

    def test_custom_conditions_and_source_do_not_inherit_kang_prose(self):
        import json
        import sys
        figures=Path(__file__).parents[3]/"figures/scripts"
        sys.path.insert(0,str(figures))
        try:
            spec=importlib.util.spec_from_file_location("composition_display",figures/"composition_state.py")
            display=importlib.util.module_from_spec(spec);spec.loader.exec_module(display)
            cfg=dict(self.cfg,control="vehicle",case="Drug-A",alpha=.05,
                     source="Synthetic paired tissue benchmark",interpretation="paired observational tissue comparison",
                     display_pair={"gene":"G1","cell_type":"A"})
            meta=self.meta.replace({"condition":{"ctrl":"vehicle","stim":"Drug-A"}})
            props=self.cells.assign(proportion=.5)
            comp=pd.DataFrame({"cell_type":["A","B"],"effect":[.01,-.01],"ci_low":[-.1,-.1],"ci_high":[.1,.1],"padj":[.7,.7]})
            normalized=meta.assign(gene_id="G1",cell_type="A",normalized_count=np.arange(len(meta))+100)
            fig,axes=display.plt.subplots(1,3)
            display.draw_composition(axes[0],props,meta,["A","B"],cfg)
            display.draw_effect(axes[1],comp,["A","B"],cfg)
            display.draw_pair(axes[2],normalized,cfg)
            self.assertEqual(axes[0].get_xlabel(),"Donor (vehicle, Drug-A)")
            self.assertEqual(axes[1].get_xlabel(),"Drug-A − vehicle\n(arcsine √fraction)")
            self.assertEqual([tick.get_text() for tick in axes[2].get_xticklabels()],["vehicle","Drug-A"])
            display.plt.close(fig)
            self.assertEqual(display.condition_label("ctrl",True),"Control")
            self.assertEqual(display.condition_label("stim",True),"Stimulated")
            with tempfile.TemporaryDirectory() as temporary:
                out=Path(temporary);(out/"tables").mkdir()
                (out/"config.json").write_text(json.dumps(cfg))
                (out/"analysis_receipt.json").write_text(json.dumps({"n_pairs":4,"n_cells":400,"n_samples":8,"n_state_types":1,"n_finite_tests":1}))
                run.tsv(comp,out/"tables/composition_effects.tsv")
                run.tsv(pd.DataFrame([{"gene_id":"G1","cell_type":"A","log2FoldChange":.25,"n_pairs":4,"padj_global":.7,"global_FDR_pass":False}]),out/"tables/state_effects.tsv")
                run.write_report(out)
                text=(out/"results_and_caption.md").read_text()+"\n"+(out/"README.md").read_text()
                for expected in [cfg["source"],cfg["interpretation"],"vehicle","Drug-A"]:self.assertIn(expected,text)
                for foreign in ["Kang","PBMC","stimulated","interferon","two capture libraries","两条件各来自一个捕获文库","外周血"]:self.assertNotIn(foreign,text)
        finally:
            sys.path.remove(str(figures))

    def test_paired_composition_direction_reversal_preserves_pvalues(self):
        root=Path(__file__).parents[1]
        if not (root/".r-library/speckle").exists():self.skipTest("speckle isolated library is not installed")
        with tempfile.TemporaryDirectory() as d:
            d=Path(d); run.tsv(self.meta,d/"sample_metadata.tsv")
            rng=np.random.default_rng(4)
            rows=[]
            for _,sample in self.meta.iterrows():
                for i in range(8):
                    rows.append({"sample_id":sample.sample_id,"cell_type":f"type{i}","n_cells":int(100+rng.integers(0,30)+(30 if i==0 and sample.condition=="stim" else 0))})
            run.tsv(pd.DataFrame(rows),d/"composition_counts.tsv")
            base=["Rscript",str(root/"scripts/composition.R"),str(d)]
            subprocess.run(base+["ctrl","stim","false",str(root/".r-library")],check=True,capture_output=True)
            first=pd.read_csv(d/"composition_effects.tsv",sep="\t")
            run.tsv(self.meta.sample(frac=1,random_state=3),d/"sample_metadata.tsv")
            subprocess.run(base+["stim","ctrl","false",str(root/".r-library")],check=True,capture_output=True)
            reverse=pd.read_csv(d/"composition_effects.tsv",sep="\t")
            np.testing.assert_allclose(first.effect,-reverse.effect,atol=1e-12)
            np.testing.assert_allclose(first.ci_low,-reverse.ci_high,atol=1e-12)
            np.testing.assert_allclose(first.pvalue,reverse.pvalue,atol=1e-12)
            self.assertTrue(first.n_pairs.eq(4).all())

if __name__=="__main__": unittest.main()
