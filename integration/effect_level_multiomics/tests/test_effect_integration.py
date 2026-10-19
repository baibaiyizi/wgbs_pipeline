import copy
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import tempfile
import numpy as np
import pandas as pd

ROOT=Path(__file__).parents[1]
spec=importlib.util.spec_from_file_location("effect_integration",ROOT/"scripts/effect_integration.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class EffectIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.meta=json.loads((ROOT/"config/public_aorta.json").read_text())["metadata"]
        self.rna=pd.DataFrame({"feature_id":["r1","r2","r3"],"gene_symbol":["A","B","C"],
            "effect":[1.,-2.,0.],"fdr":[.01,.2,.04],"measurement_status":"detected","test_status":"tested"})
        self.protein=self.rna.copy();self.protein["feature_id"]=["p1|iso2","p2","p3"]
        self.protein["effect"]=[-1.,-1.,1.];self.protein["fdr"]=[.02,.04,.4]

    def test_direction_and_support_are_independent(self):
        common,_,coverage,_,_=module.analyze(self.rna,self.protein,self.meta)
        self.assertEqual(common.direction_class.tolist(),["opposite","both_negative","contains_exact_zero"])
        self.assertEqual(common.support_class.tolist(),["both","protein_only","rna_only"])
        self.assertEqual(coverage.common.tolist(),[3,3])
        self.assertEqual(common.loc[0,"protein_feature_id"],"p1|iso2")

    def test_all_ambiguous_entities_are_retained_but_not_matched(self):
        duplicate=self.rna.iloc[[0]].copy();duplicate["feature_id"]="r4"
        common,_,_,audit,_=module.analyze(pd.concat([self.rna,duplicate]),self.protein,self.meta)
        self.assertEqual(set(common.gene_symbol),{"B","C"})
        self.assertEqual((audit.mapping_status=="ambiguous_symbol").sum(),2)

    def test_missing_is_not_zero_and_untested_is_not_nonsignificant(self):
        self.rna.loc[0,["fdr","test_status"]]=[np.nan,"not_tested"]
        common=module.analyze(self.rna,self.protein,self.meta)[0]
        self.assertEqual(common.loc[0,"support_class"],"not_tested")
        self.rna.loc[0,"effect"]=np.nan
        common,_,_,audit,_=module.analyze(self.rna,self.protein,self.meta)
        self.assertNotIn("A",set(common.gene_symbol))
        self.assertIn("missing_effect",set(audit.mapping_status))

    def test_not_detected_cannot_carry_a_zero_effect(self):
        self.rna.loc[0,["effect","fdr","measurement_status","test_status"]]=[0,np.nan,"not_detected","not_tested"]
        with self.assertRaises(ValueError):module.analyze(self.rna,self.protein,self.meta)

    def test_direction_tissue_and_fraction_conflicts_fail(self):
        for field in ("direction","tissue","contrast","fraction"):
            metadata=copy.deepcopy(self.meta);metadata["protein"][field]="wrong"
            with self.assertRaises(ValueError):module.analyze(self.rna,self.protein,metadata)

    def test_input_row_order_does_not_create_pairing(self):
        expected=module.analyze(self.rna,self.protein,self.meta)[0]
        actual=module.analyze(self.rna.iloc[::-1],self.protein.iloc[[1,0,2]],self.meta)[0]
        pd.testing.assert_frame_equal(expected,actual)

    def test_modified_frozen_table_is_stale(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);table=root/"effects.tsv";table.write_text("effect\n1\n")
            config=root/"config.json";config.write_text('{"direction":"treated_minus_control"}')
            source=root/"input.tsv";source.write_text("value\n1\n")
            (root/"provenance.json").write_text(json.dumps({"result_tables_sha256":{"effects.tsv":module.sha(table)},
                "config_sha256":module.sha(config),"producer_sha256":module.sha(module.__file__),"inputs_sha256":{"input":module.sha(source)}}))
            module.verify_frozen(root,config,{"input":source})
            table.write_text("effect\n2\n")
            with self.assertRaisesRegex(ValueError,"STALE_OUTPUTS"):module.verify_frozen(root,config,{"input":source})

    def test_live_input_config_and_analysis_changes_invalidate_frozen_results(self):
        for changed in ("input","config","producer"):
            with self.subTest(changed=changed),tempfile.TemporaryDirectory() as d:
                root=Path(d);table=root/"effects.tsv";table.write_text("effect\n1\n")
                config=root/"config.json";config.write_text('{"direction":"treated_minus_control"}')
                source=root/"input.tsv";source.write_text("value\n1\n")
                producer=root/"producer.py";producer.write_text("old producer")
                with patch.object(module,"__file__",str(producer)):
                    (root/"provenance.json").write_text(json.dumps({"result_tables_sha256":{"effects.tsv":module.sha(table)},
                        "config_sha256":module.sha(config),"producer_sha256":module.sha(producer),"inputs_sha256":{"input":module.sha(source)}}))
                    module.verify_frozen(root,config,{"input":source})
                    target={"input":source,"config":config,"producer":producer}[changed]
                    target.write_text("changed")
                    with self.assertRaisesRegex(ValueError,"STALE_OUTPUTS"):
                        module.verify_frozen(root,config,{"input":source})

    def test_failed_attempt_preserves_valid_output(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);output=root/"result";output.mkdir();(output/"valid.txt").write_text("baseline")
            config=root/"config.json";config.write_text(json.dumps({"output":str(output)}))
            with patch.object(module,"_run",side_effect=RuntimeError("failed figure")):
                with self.assertRaises(RuntimeError):module.run(config)
            self.assertEqual((output/"valid.txt").read_text(),"baseline")
            self.assertFalse(list(root.glob(".effect-integration-*")))

    def test_reports_follow_actual_tissue_contrast_alpha_and_display_count(self):
        metadata=copy.deepcopy(self.meta);metadata["alpha"]=.1
        for modality in ("rna","protein"):
            metadata[modality].update(tissue="liver",contrast="treatment_vs_control",direction="treatment_minus_control",
                                      model=f"custom_{modality}_model")
        metadata["protein"]["fraction"]="nuclear_fraction"
        metadata["expected_protein_fraction"]="nuclear_fraction"
        self.rna.loc[1,"fdr"]=.08
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);self.rna.to_csv(root/"rna.tsv",sep="\t",index=False)
            self.protein.to_csv(root/"protein.tsv",sep="\t",index=False)
            (root/"source.json").write_text("{}")
            config={"metadata":metadata,"rna":str(root/"rna.tsv"),"protein":str(root/"protein.tsv"),
                    "source_metadata":str(root/"source.json"),"figure_scripts":str(root/"unused_plot_stub"),"output":str(root/"result")}
            path=root/"config.json";path.write_text(json.dumps(config))
            with patch.object(module,"render"):
                module.run(path)
            caption=(root/"result/caption_results.md").read_text()
            report=(root/"result/README.md").read_text()
            for text in (caption,report):
                self.assertIn("liver",text);self.assertIn("treatment vs control",text)
                self.assertIn("treatment minus control",text);self.assertIn("0.1",text)
                for forbidden in ("aorta","主动脉","30-month","30 月","6-month","0.05","Eight","八个","Aebp1","Ensembl","WTL","limma","DESeq2"):
                    self.assertNotIn(forbidden,text)
            self.assertIn("3 display candidates",caption);self.assertIn("3 个按固定规则选择的候选",report)
            self.assertIn("nuclear_fraction",report);self.assertIn("custom_rna_model",report)
            counts=pd.read_csv(root/"result/tables/report_summary.tsv",sep="\t").set_index("metric").value
            self.assertEqual(counts["both_fdr_supported"],2)
            self.assertEqual(counts["display_candidates"],3)
            self.assertEqual(counts["fdr_threshold"],.1)


if __name__=="__main__":unittest.main()
