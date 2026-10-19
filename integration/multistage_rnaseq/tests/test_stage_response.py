import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import tempfile
import json
import numpy as np
import pandas as pd

spec=importlib.util.spec_from_file_location("stage_response",Path(__file__).parents[1]/"scripts/stage_response.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)


class StageResponseTest(unittest.TestCase):
    def setUp(self):
        self.samples=pd.DataFrame([dict(sample_id=f"{s}_{c}_{r}",stage=s,condition=c,replicate=str(r))
            for s in module.STAGES for c in ("Ctrl","DKO") for r in (1,2)])
        self.programs=pd.DataFrame({"feature_id":list("abcdef"),"program":["Maternal"]*2+["Minor"]*2+["Major"]*2})
        self.expression=pd.DataFrame([dict(feature_id=g,sample_id=row.sample_id,stage=row.stage,condition=row.condition,
            tpm=2**(module.STAGES.index(row.stage)+1+(row.condition=="DKO"))-1)
            for g in self.programs.feature_id for row in self.samples.itertuples()])

    def run_analysis(self,expression=None,samples=None,stages=None):
        return module.analyze(self.expression if expression is None else expression,self.samples if samples is None else samples,
                              self.programs,module.STAGES if stages is None else stages)

    def test_exact_direction_and_no_invented_inference(self):
        _,means,effects,_,selected=self.run_analysis()
        self.assertTrue(np.allclose(effects.MII_to_E2C_Ctrl,1))
        self.assertTrue(np.allclose(effects.E2C_DKO_minus_Ctrl,1))
        self.assertTrue(np.allclose(effects.MII_to_E2C_difference,0))
        self.assertEqual(set(effects.interaction_status),{"not_reported"})
        self.assertFalse({"p","fdr","se","ci_lower"}&set(effects.columns))
        self.assertEqual(selected.feature_id.tolist(),list("abcdef"))

    def test_row_order_does_not_pair_donors_or_change_results(self):
        expected=self.run_analysis()[2]
        actual=self.run_analysis(self.expression.sample(frac=1,random_state=4),self.samples.sample(frac=1,random_state=5))[2]
        pd.testing.assert_frame_equal(expected,actual)
        reverse=self.run_analysis(stages=module.STAGES[::-1])[2]
        self.assertTrue(np.allclose(reverse.L2C_to_E2C_Ctrl,-1))

    def test_duplicate_and_missing_cells_fail(self):
        for frame in (pd.concat([self.expression,self.expression.iloc[[0]]]),self.expression.iloc[1:]):
            with self.assertRaises(ValueError):self.run_analysis(frame)

    def test_invalid_tpm_and_metadata_fail(self):
        for value in (-1,np.nan,np.inf):
            frame=self.expression.astype({"tpm":float}).copy();frame.loc[0,"tpm"]=value
            with self.assertRaises(ValueError):self.run_analysis(frame)
        samples=self.samples.copy();samples.loc[0,"condition"]="other"
        with self.assertRaises(ValueError):self.run_analysis(samples=samples)

    def test_short_program_is_reported_without_fabricated_genes(self):
        self.programs=self.programs.iloc[:-1]
        selected=self.run_analysis()[4]
        self.assertEqual(len(selected),5)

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
            self.assertFalse(list(root.glob(".stage-response-*")))


if __name__=="__main__":unittest.main()
