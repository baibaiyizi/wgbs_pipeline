#!/usr/bin/env python3
"""Run the declared scientific producer once and publish only completed outputs."""
from pathlib import Path
import argparse,json,os,subprocess,sys,shutil
from plot_lifecycle import PlotRun
ROOT=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--result-dir');p.add_argument('--resume-features',action='store_true');p.add_argument('--eic-script',type=Path);a,extra=p.parse_known_args()
import yaml
cfg=yaml.safe_load(Path(a.config).read_text());result=Path(a.result_dir or cfg['result_dir']);result=result if result.is_absolute() else ROOT/result
if result.parent.resolve()!=ROOT: raise ValueError('Transactional result must be a direct module child')
eic_script = (a.eic_script if a.eic_script.is_absolute() else ROOT/a.eic_script) if a.eic_script else None
if eic_script is not None and not eic_script.is_file():raise FileNotFoundError(eic_script)
if not a.resume_features:
 with PlotRun(ROOT,result_name=result.name) as run:
  work=run.stage('.metabo-production-');stage=work/'result';objects=work/'work'
  command=[os.environ.get('RSCRIPT_BIN','Rscript'),str(ROOT/'scripts/pipeline.R'),'--config',str(Path(a.config).resolve()),'--module','all','--result-dir',str(stage),'--work-dir',str(objects),*extra]
  log=ROOT/'work/logs/production.log';log.parent.mkdir(parents=True,exist_ok=True)
  with log.open('w') as handle: run.command(command,stdout=handle,stderr=subprocess.STDOUT,check=True)
  receipt=json.loads((stage/'01_audit/producer.json').read_text())
  if receipt['status']!='COMPLETED' or not receipt['output_sha256']:raise RuntimeError('Incomplete scientific producer')
  # Static source evidence remains byte-identical across a new scientific run.
  provenance=result/'01_audit/provenance'
  if provenance.is_dir():shutil.copytree(provenance,stage/'01_audit/provenance')
  run.publish(stage,result,work_stage=objects)

else:
 subprocess.run([os.environ.get('RSCRIPT_BIN','Rscript'),str(ROOT/'scripts/pipeline.R'),'--config',str(Path(a.config).resolve()),'--result-dir',str(result),'--check',*extra],check=True)
with PlotRun(ROOT,result_name=result.name) as run:
 total={'status':'FEATURES_COMPLETED','features':'COMPLETED','entities':'not_run','eic':'not_run' if eic_script else 'not_requested','eic_script':str(eic_script) if eic_script else None,'figures':'not_run','command':sys.argv,'resumed_verified_features':a.resume_features}
 total_path=result/'01_audit/all_run.json'
 def status():total_path.write_text(json.dumps(total,ensure_ascii=False,indent=2)+'\n')
 status()
 try:
  if cfg.get('entity_script'):
   script=ROOT/cfg['entity_script']
   with (ROOT/'work/logs/entities.log').open('w') as handle:
    run.command([os.environ.get('RSCRIPT_BIN','Rscript'),str(script),'--root',str(ROOT),'--result',str(result)],stdout=handle,stderr=subprocess.STDOUT,check=True)
   total['entities']='COMPLETED';status()
  if eic_script is not None:
   with (ROOT/'work/logs/eic.log').open('w') as handle:
    run.command([os.environ.get('RSCRIPT_BIN','Rscript'),str(eic_script),'--root',str(ROOT),'--result',str(result)],stdout=handle,stderr=subprocess.STDOUT,check=True)
   total['eic']='COMPLETED';status()
  if cfg.get('figure_script'):
   with (ROOT/'work/logs/figures.log').open('w') as handle:
    run.command([os.environ.get('PYTHON_BIN','python3'),str(ROOT/cfg['figure_script']),'--result-dir',str(result)],stdout=handle,stderr=subprocess.STDOUT,check=True)
   total['figures']='COMPLETED';status()
  total['status']='COMPLETED';status()
  run.command([os.environ.get('PYTHON_BIN','python3'),str(ROOT/'scripts/check_outputs.py'),'--config',str(Path(a.config).resolve()),'--result-dir',str(result)],check=True)
 except BaseException as exc:
  total['status']='FAILED_AFTER_FEATURES';total['error']=str(exc);status();raise
 print(json.dumps({'status':total['status'],'result':str(result),'producer':str(result/'01_audit/producer.json')},ensure_ascii=False))
