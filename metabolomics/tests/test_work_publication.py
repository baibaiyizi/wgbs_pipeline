"""Result tables and work objects must publish or recover together."""
import importlib.util,json,tempfile,unittest
from pathlib import Path
PATH=Path(__file__).resolve().parents[1]/'scripts/plot_lifecycle.py'
spec=importlib.util.spec_from_file_location('lifecycle',PATH);life=importlib.util.module_from_spec(spec);spec.loader.exec_module(life)
class WorkPublication(unittest.TestCase):
 def test_result_and_work_publish_and_no_previous_tree(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);(root/'result').mkdir();(root/'result/old.csv').write_text('old')
   old=root/'work/03_qc';old.mkdir(parents=True);(old/'processed_data.rds').write_bytes(b'old')
   with life.PlotRun(root) as run:
    stage=run.stage('.test-');result=stage/'result';result.mkdir();(result/'new.csv').write_text('new')
    obj=stage/'work/03_qc';obj.mkdir(parents=True);(obj/'processed_data.rds').write_bytes(b'new')
    run.publish(result,root/'result',work_stage=stage/'work')
   self.assertEqual((old/'processed_data.rds').read_bytes(),b'new')
   self.assertFalse((root/'result/old.csv').exists());self.assertFalse(any(root.glob('.test-*')))
 def test_interruption_before_result_publish_restores_objects(self):
  with tempfile.TemporaryDirectory() as folder:
   root=Path(folder);(root/'result').mkdir();(root/'result/old.csv').write_text('old')
   obj=root/'work/03_qc';obj.mkdir(parents=True);(obj/'processed_data.rds').write_bytes(b'old')
   with life.PlotRun(root) as run:
    stage=run.stage('.test-');marker=json.loads((stage/'.plot-stage.json').read_text())
    previous=stage/'previous_work/03_qc';previous.parent.mkdir();obj.rename(previous)
    obj.mkdir();(obj/'processed_data.rds').write_bytes(b'new')
    marker['publication_expected']={'new.csv':'not-published'}
    marker['work_publication']={'03_qc':{'old_present':True,'expected':life._files(obj)}}
    (stage/'.plot-stage.json').write_text(json.dumps(marker))
   self.assertEqual((obj/'processed_data.rds').read_bytes(),b'old')
   self.assertEqual((root/'result/old.csv').read_text(),'old')
if __name__=='__main__':unittest.main()
