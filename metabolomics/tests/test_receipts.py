import hashlib,importlib.util,json,tempfile,unittest
from pathlib import Path
PATH=Path(__file__).resolve().parents[1]/'scripts/check_outputs.py'
spec=importlib.util.spec_from_file_location('metabo_check_outputs',PATH);checker=importlib.util.module_from_spec(spec);spec.loader.exec_module(checker)
class ReceiptRegression(unittest.TestCase):
 def test_r_named_sources_object_and_tamper(self):
  with tempfile.TemporaryDirectory() as work:
   root=Path(work);(root/'01_audit').mkdir();(root/'05_annotation/tables').mkdir(parents=True)
   (root/'01_audit/all_run.json').write_text(json.dumps({'status':'COMPLETED'}))
   source=root/'source.tsv';source.write_text('a\tb\n1\t2\n')
   record={'path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
   manifest={'status':'COMPLETED_WITH_LIMITATIONS','sources':{'matrix':record},'outputs':[record],'code':record}
   (root/'05_annotation/tables/entity_analysis_manifest.json').write_text(json.dumps(manifest))
   self.assertEqual(checker.verify(root,{'entity_script':'declared.R'})['downstream_artifacts_checked'],3)
   source.write_text('tampered')
   with self.assertRaisesRegex(ValueError,'STALE entity artifact'):checker.verify(root,{'entity_script':'declared.R'})
 def test_eic_sources_outputs_and_code_are_verified(self):
  with tempfile.TemporaryDirectory() as work:
   root=Path(work);(root/'01_audit').mkdir();(root/'05_annotation/tables').mkdir(parents=True)
   (root/'01_audit/all_run.json').write_text(json.dumps({'status':'COMPLETED','eic_script':'declared.R','eic':'COMPLETED'}))
   source=root/'source.tsv';source.write_text('x\n1\n')
   record={'path':str(source),'sha256':hashlib.sha256(source.read_bytes()).hexdigest()}
   (root/'05_annotation/tables/eic_extraction_manifest.json').write_text(json.dumps({'status':'COMPLETED','sources':[record],'outputs':[record],'code':record}))
   self.assertEqual(checker.verify(root,{})['downstream_artifacts_checked'],3)
   source.write_text('changed')
   with self.assertRaisesRegex(ValueError,'STALE EIC artifact'):checker.verify(root,{})
 def test_declared_figures_require_manifests(self):
  with tempfile.TemporaryDirectory() as work:
   root=Path(work);(root/'01_audit').mkdir();(root/'01_audit/all_run.json').write_text(json.dumps({'status':'COMPLETED'}))
   with self.assertRaises(FileNotFoundError):checker.verify(root,{'figure_script':'figures.py'})
 def test_incomplete_whole_run_rejected(self):
  with tempfile.TemporaryDirectory() as work:
   root=Path(work);(root/'01_audit').mkdir();(root/'01_audit/all_run.json').write_text(json.dumps({'status':'FEATURES_COMPLETED'}))
   with self.assertRaisesRegex(ValueError,'incomplete'):checker.verify(root,{})
if __name__=='__main__':unittest.main()
