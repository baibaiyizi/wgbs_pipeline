#!/usr/bin/env python3
"""Read-only verification of declared downstream scientific and media receipts."""
from pathlib import Path
import argparse,csv,hashlib,json
import yaml
ROOT=Path(__file__).resolve().parents[1]
def hashfile(p,algorithm='sha256'):
 h=hashlib.new(algorithm)
 with p.open('rb') as f:
  for chunk in iter(lambda:f.read(8*1024*1024),b''):h.update(chunk)
 return h.hexdigest()
def verify(result,cfg,verify_media=True):
 total=json.loads((result/'01_audit/all_run.json').read_text())
 if total['status']!='COMPLETED':raise ValueError('Whole analysis is incomplete: '+total['status'])
 checked=0
 if cfg.get('entity_script'):
  rec=json.loads((result/'05_annotation/tables/entity_analysis_manifest.json').read_text())
  if rec['status'] not in ('COMPLETED','COMPLETED_WITH_LIMITATIONS'):raise ValueError('Entity producer incomplete')
  for row in [*rec['sources'].values(),*rec['outputs'],rec['code']]:
   p=Path(row['path']);p=p if p.is_absolute() else ROOT/p
   if hashfile(p)!=row['sha256']:raise ValueError('STALE entity artifact: '+str(p))
   checked+=1
 if total.get('eic_script'):
  if total['eic']!='COMPLETED':raise ValueError('EIC phase incomplete')
  rec=json.loads((result/'05_annotation/tables/eic_extraction_manifest.json').read_text())
  if rec['status'] not in ('COMPLETED','NO_ELIGIBLE_CANDIDATES'):raise ValueError('EIC producer incomplete')
  for row in [*rec['sources'],*rec['outputs'],rec['code']]:
   p=Path(row['path']);p=p if p.is_absolute() else ROOT/p
   if hashfile(p)!=row['sha256']:raise ValueError('STALE EIC artifact: '+str(p))
   checked+=1
 if cfg.get('figure_script') and verify_media:
  for name in ('metabolomics_atomic_manifest.csv','metabolomics_complete_manifest.csv'):
   manifest=result/'01_audit/tables'/name
   with manifest.open() as f:rows=list(csv.DictReader(f))
   if not rows:raise ValueError('Empty declared figure manifest: '+str(manifest))
   for row in rows:
    for kind in ('pdf','png'):
     if hashfile(ROOT/row[kind],'md5')!=row[kind+'_md5']:raise ValueError('Media hash mismatch: '+row[kind])
     checked+=1
    if hashfile(ROOT/row['script'])!=row['code_sha256']:raise ValueError('Figure code is stale')
    if hashfile(ROOT/row['data_file'],'md5')!=row['data_md5']:raise ValueError('Figure data is stale: '+row['data_file'])
    checked+=1
  for audit in result.glob('*/plots/*.composition.json'):
   rec=json.loads(audit.read_text())
   for path,expected in rec['source_sha256'].items():
    if hashfile(Path(path))!=expected:raise ValueError('Composition source stale: '+path)
    checked+=1
 return {'status':'PASS','downstream_artifacts_checked':checked,'read_only':True}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--config',type=Path,required=True);p.add_argument('--result-dir',type=Path);p.add_argument('--skip-media',action='store_true');args,_=p.parse_known_args()
 cfg=yaml.safe_load(args.config.read_text());result=args.result_dir or Path(cfg['result_dir']);result=result if result.is_absolute() else ROOT/result
 print(json.dumps(verify(result,cfg,not args.skip_media),ensure_ascii=False))
