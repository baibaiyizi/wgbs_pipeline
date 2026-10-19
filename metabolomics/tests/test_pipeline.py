"""Real R producer regression on a small explicit peak-table fixture."""
import csv,json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
import numpy as np
import yaml
ROOT=Path(__file__).resolve().parents[1]
class PipelineRegression(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.work=tempfile.TemporaryDirectory(prefix='metabo-regression-');cls.root=Path(cls.work.name)
  for part in ('R','scripts'):shutil.copytree(ROOT/part,cls.root/part)
  shutil.copy2(ROOT/'run.sh',cls.root/'run.sh');(cls.root/'config').mkdir();(cls.root/'inputs').mkdir()
  samples=[f'C{i}' for i in range(5)]+[f'T{i}' for i in range(5)]+['Q0','Q1','Q2']
  def table(path,columns,rows,delimiter=','):
   with (cls.root/path).open('w') as f:w=csv.writer(f,delimiter=delimiter);w.writerow(columns);w.writerows(rows)
  table('config/samples.tsv',['sample','group','biological_sample_id','run_order'],[[s,'control' if s[0]=='C' else 'treated' if s[0]=='T' else 'QC',s,i+1] for i,s in enumerate(samples)],'\t')
  rng=np.random.default_rng(812);x=np.exp(rng.normal(10,1,(60,13)));x[:6,5:10]*=4;d=x.copy();d[0,:2]=np.nan;d[1,[1,6]]=np.nan;x[1,1]=np.nan
  ids=[f'F{i}' for i in range(60)]
  for name,a in [('filled',x),('detected',d)]:table('inputs/'+name+'.csv',['feature_id',*samples],[[ids[i],*a[i]] for i in range(60)])
  table('inputs/features.csv',['feature_id','mz','rt','polarity'],[[ids[i],100+i,20+i,'POS' if i<30 else 'NEG'] for i in range(60)])
  table('inputs/annotation.tsv',['annotation_id','mz','rt','polarity','name','confidence_level','C0'],[['a',101,21,'POS','right','2',999],['b',101,21,'NEG','wrong','2',999],['c',101,21,'POS','ambiguous','3',999]],'\t')
  cfg=yaml.safe_load((ROOT/'config/project.yml').read_text());cfg['input'].update(filled_table='inputs/filled.csv',detected_table='inputs/detected.csv',feature_table='inputs/features.csv');cfg['annotation']['table']='inputs/annotation.tsv';cfg['result_dir']='result';cfg['sample_info_file']='config/samples.tsv'
  (cls.root/'config/project.yml').write_text(yaml.safe_dump(cfg))
  cls.cmd=['bash',str(cls.root/'run.sh')];r=subprocess.run(cls.cmd+['all'],capture_output=True,text=True)
  if r.returncode:raise RuntimeError(r.stdout+r.stderr+(cls.root/'work/logs/production.log').read_text())
 @classmethod
 def tearDownClass(cls):cls.work.cleanup()
 def read(self,p):
  with (self.root/'result'/p).open() as handle:return list(csv.DictReader(handle))
 def test_case_control_reversal(self):
  # An independent model gets its own module/work scope; never overwrite the current cache.
  other=self.root/'independent_reversal';other.mkdir()
  for part in ('R','scripts','config','inputs'):shutil.copytree(self.root/part,other/part)
  shutil.copy2(self.root/'run.sh',other/'run.sh')
  cfg=yaml.safe_load((other/'config/project.yml').read_text());cfg['case_group'],cfg['control_group']=cfg['control_group'],cfg['case_group']
  (other/'config/project.yml').write_text(yaml.safe_dump(cfg))
  r=subprocess.run(['bash',str(other/'run.sh'),'all'],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
  original={r['feature_id']:r for r in self.read('04_statistics/tables/treated_vs_control_differential_features.csv')}
  with (other/'result/04_statistics/tables/control_vs_treated_differential_features.csv').open() as handle:reverse=list(csv.DictReader(handle))
  for row in reverse:
   self.assertAlmostEqual(float(row['log2FC']),-float(original[row['feature_id']]['log2FC']),places=10)
   self.assertAlmostEqual(float(row['limma_p']),float(original[row['feature_id']]['limma_p']),places=10)
 def test_invalid_metadata_and_missing_producer_rejected(self):
  cfg=yaml.safe_load((self.root/'config/project.yml').read_text());cfg['input']['detected_table']='inputs/absent.csv';p=self.root/'config/missing.yml';p.write_text(yaml.safe_dump(cfg))
  r=subprocess.run(self.cmd+['all','--config',str(p),'--dry-run'],capture_output=True,text=True);self.assertNotEqual(r.returncode,0)
  rec=self.root/'result/01_audit/producer.json';old=rec.read_bytes();rec.unlink()
  r=subprocess.run(self.cmd+['check'],capture_output=True,text=True);self.assertNotEqual(r.returncode,0);rec.write_bytes(old)
 def test_plots_only_preserves_scientific_tables(self):
  import hashlib
  def scientific():return {str(p.relative_to(self.root/'result')):hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.root/'result').rglob('*') if p.is_file() and p.suffix in ('.csv','.tsv','.rds') and not p.name.endswith(('manifest.csv','manifest.tsv'))}
  before=scientific();r=subprocess.run(self.cmd+['--plots-only'],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertEqual(before,scientific())
  r=subprocess.run(self.cmd+['check'],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
 def test_report_bh_count_is_independent_of_nominal_display(self):
  import re,math
  data=self.read('04_statistics/tables/treated_vs_control_differential_features.csv')
  expected=sum(float(r['fdr'])<.05 and abs(float(r['log2FC']))>=math.log2(1.5) for r in data)
  report=(self.root/'work/logs/LCMS_template_full_report.md').read_text()
  observed=int(re.search(r'稳健差异特征：(\d+)',report).group(1));self.assertEqual(observed,expected)
  self.assertEqual(len(self.read('04_statistics/tables/treated_vs_control_robust_differential_features.csv')),expected)
 def test_main_gate_and_no_imputation(self):
  f={x['feature_id']:x for x in self.read('03_qc/tables/feature_filter_decision.csv')};self.assertEqual(f['F0']['analysis_layer'],'detection_support');self.assertEqual(f['F1']['analysis_layer'],'main_quantitative')
  m={x['feature_id']:x for x in self.read('03_qc/tables/matrix_log2.csv')};self.assertEqual(m['F1']['C1'],'NA')
 def test_polarity_candidates_and_no_annotation_intensities(self):
  c=self.read('05_annotation/tables/annotation_candidates.csv');self.assertEqual({r['annotation_id'] for r in c if r['feature_id']=='F1'},{'a','c'})
  stat=self.read('04_statistics/tables/treated_vs_control_differential_features.csv');self.assertNotIn('C0',stat[0]);self.assertEqual(len({r['feature_id'] for r in stat}),len(stat))
 def test_sensitivity_and_ci(self):
  x=self.read('04_statistics/tables/sensitivity_effects.csv');self.assertEqual({r['analysis'] for r in x},{'unfilled_fixed_factors','run_order_adjusted','leave_one_out_fixed_features_factors'});self.assertEqual(len({r['omitted_sample'] for r in x if r['analysis'].startswith('leave')}),10)
  self.assertTrue(all(float(r['ci_low'])<=float(r['log2FC'])<=float(r['ci_high']) for r in x))
 def test_work_object_tamper_rejected(self):
  p=self.root/'work/03_qc/processed_data.rds';old=p.read_bytes()
  try:
   p.write_bytes(old+b'tampered')
   r=subprocess.run(self.cmd+['check'],capture_output=True,text=True)
   self.assertNotEqual(r.returncode,0)
   self.assertIn('work object SHA mismatch',r.stderr)
  finally:p.write_bytes(old)
 def test_check_is_readonly_and_tamper_rejected(self):
  paths=list((self.root/'result').rglob('*'));before={str(p):p.stat().st_mtime_ns for p in paths if p.is_file()}
  r=subprocess.run(self.cmd+['check'],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr)
  self.assertEqual(before,{str(p):p.stat().st_mtime_ns for p in paths if p.is_file()})
  p=self.root/'result/03_qc/tables/matrix_log2.csv';old=p.read_bytes();p.write_bytes(old+b'\n')
  r=subprocess.run(self.cmd+['check'],capture_output=True,text=True);self.assertNotEqual(r.returncode,0);p.write_bytes(old)
if __name__=='__main__':unittest.main()
