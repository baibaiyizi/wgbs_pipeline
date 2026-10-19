"""Catalogue builds must keep historical evidence intact and isolate stale examples."""
import csv
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
spec = importlib.util.spec_from_file_location('update_previews',ROOT/'figures/scripts/update_previews.py')
updater=importlib.util.module_from_spec(spec)
spec.loader.exec_module(updater)


class PreviewCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='sci-preview-',dir='/tmp')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'templates'
        self.root.mkdir()
        shutil.copy2(ROOT/'find_template.py',self.root/'find_template.py')
        shutil.copytree(ROOT/'figures',self.root/'figures',ignore=shutil.ignore_patterns('__pycache__','.cache','tests','sets'))
        rows=updater.read_catalog(ROOT)
        self.catalog=[r for r in rows if r['kind']=='reference' or r['variant'] in {'table_curve','table_effect'}]
        for row in self.catalog:
            for field in ('input_contract','analysis_ref','method_ref'):
                value=row[field]
                if not value or value.startswith('ref:'):continue
                path=self.root/value.split('#')[0]
                if not path.exists():
                    path.parent.mkdir(parents=True,exist_ok=True);path.write_text('fixture module protocol\n')
        # Isolated fixture uses the current producer: never rewrite real historical receipts.
        for row in self.catalog:
            if row['preview']:
                path=self.root/row['preview'];receipt_path=path.with_suffix('.json')
                receipt=json.loads(receipt_path.read_text())
                receipt['script_sha256']=updater.sha(self.root/row['entrypoint'].split()[0])
                receipt_path.write_text(json.dumps(receipt))
        self.write_rows(self.catalog)

    def rows(self):return updater.read_catalog(self.root)

    def write_rows(self,rows):
        with (self.root/'catalog.tsv').open('w',newline='',encoding='utf-8') as stream:
            writer=csv.DictWriter(stream,fieldnames=rows[0].keys(),delimiter='\t',lineterminator='\n')
            writer.writeheader();writer.writerows(rows)

    def navigation(self):
        return {name:(self.root/'figures/previews'/name).read_bytes() for name in ('index.html','manifest.json','validation.json')}

    def test_cwd_idempotence_and_evidence_preservation(self):
        preserved={p:updater.sha(p) for p in self.root.rglob('*') if p.is_file() and (p.suffix in {'.png','.pdf'} or p.name=='figure.json')}
        command=[sys.executable,str(self.root/'figures/scripts/update_previews.py')]
        subprocess.run(command,cwd='/',check=True,capture_output=True)
        first=self.navigation()
        subprocess.run(command,cwd=self.temp.name,check=True,capture_output=True)
        self.assertEqual(first,self.navigation())
        self.assertEqual(preserved,{p:updater.sha(p) for p in preserved})
        manifest=json.loads(first['manifest.json'])
        self.assertEqual(manifest['figure_pairs'],2)
        self.assertEqual(manifest['stale_pairs'],0)

    def test_catalogue_content_and_filters_drive_gallery(self):
        rows=self.rows();row=next(r for r in rows if r['preview'])
        row['preview_title']='<script>alert("x")</script>'
        row['question']="Question & 'quoted'"
        row['preview_distribution']='Changed distribution'
        self.write_rows(rows)
        updater.build(self.root)
        page=(self.root/'figures/previews/index.html').read_text()
        self.assertNotIn('<script>alert',page)
        self.assertIn('&lt;script&gt;',page)
        self.assertIn('Question &amp; &#x27;quoted&#x27;',page)
        self.assertIn('Changed distribution',page)
        for control in ('query','domain','kind','task'):self.assertIn(f"id='{control}'",page)
        self.assertIn('<details>',page)

    def test_stale_producer_does_not_block_navigation(self):
        script=self.root/'figures/scripts/plot_table.py'
        script.write_text(script.read_text()+'\n# modified fixture producer\n')
        result=updater.build(self.root)
        self.assertEqual(result['figure_pairs'],0)
        self.assertEqual(result['stale_pairs'],2)
        self.assertTrue(all('hash' in row['reason'] for row in result['stale_previews']))
        self.assertIn('STALE',(self.root/'figures/previews/index.html').read_text())

    def test_one_changed_source_keeps_other_preview_valid(self):
        source=self.root/'figures/previews/table_curve/source.tsv'
        source.write_text(source.read_text()+'\n')
        result=updater.build(self.root)
        self.assertEqual(result['stale_pairs'],1)
        self.assertEqual(result['figure_pairs'],1)
        self.assertIn('source.tsv',result['stale_previews'][0]['reason'])

    def test_unknown_schema_is_visible_stale(self):
        path=self.root/'figures/previews/table_curve/figure.json'
        receipt=json.loads(path.read_text());receipt['receipt_schema']='unsupported'
        path.write_text(json.dumps(receipt))
        result=updater.build(self.root)
        self.assertEqual(result['stale_pairs'],1)
        self.assertIn('未知回执',result['stale_previews'][0]['reason'])

    def test_declared_geometry_and_font_hash_checked(self):
        path=self.root/'figures/previews/table_curve/figure.json'
        receipt=json.loads(path.read_text())
        receipt['parameters']['width_mm']=183
        path.write_text(json.dumps(receipt))
        result=updater.build(self.root)
        self.assertIn('规格',result['stale_previews'][0]['reason'])
        receipt['font_sha256']='0'*64
        path.write_text(json.dumps(receipt))
        result=updater.build(self.root)
        self.assertIn('hash',result['stale_previews'][0]['reason'])

    def test_different_kind_cannot_borrow_preview(self):
        rows=self.rows();drawn=[r for r in rows if r['preview']]
        drawn[0]['preview'],drawn[1]['preview']=drawn[1]['preview'],drawn[0]['preview']
        self.write_rows(rows)
        result=updater.build(self.root)
        self.assertEqual(result['stale_pairs'],2)
        self.assertTrue(all('kind' in row['reason'] for row in result['stale_previews']))

    def test_no_unrun_or_escaped_owned_preview(self):
        rows=self.rows();row=next(r for r in rows if r['preview'])
        row['execution_state']='not_run';self.write_rows(rows)
        with self.assertRaisesRegex(ValueError,'未执行'):updater.build(self.root)
        row['execution_state']='COMPLETED';row['preview']='../../outside/figure.png';self.write_rows(rows)
        with self.assertRaisesRegex(ValueError,'路径越界'):updater.build(self.root)

    def make_complete_figure(self):
        folder=self.root/'figures/sets/fixture/result/plots';folder.mkdir(parents=True)
        base=folder.parents[1]
        (base/'run.py').write_text('# isolated receipt fixture\n')
        (base/'README.md').write_text('# fixture inputs\n')
        (base/'data').mkdir();(base/'data/source.tsv').write_text('x\ty\n1\t2\n')
        source_folder=self.root/'figures/previews/table_curve'
        old=json.loads((source_folder/'figure.json').read_text())
        for name in ('figure.pdf','figure.png'):shutil.copy2(source_folder/name,folder/name)
        receipt=dict(receipt_schema='figure-set-v1',status='COMPLETED',statistics_recomputed=False,data_kind='synthetic_test_fixture',
                     producer={'path':'../../run.py','sha256':updater.sha(base/'run.py')},
                     sources=[{'path':'../../data/source.tsv','sha256':updater.sha(base/'data/source.tsv')}],
                     dependencies=[{'path':'../../README.md','sha256':updater.sha(base/'README.md')}],
                     outputs={name:updater.sha(folder/name) for name in ('figure.pdf','figure.png')},
                     width_mm=old['parameters']['width_mm'],height_mm=old['parameters']['height_mm'],dpi=old['dpi'],
                     font=old['parameters']['font'],font_path=old['font_path'],font_sha256=old['font_sha256'],parameters={},visual_check='not_reviewed')
        (folder/'figure.json').write_text(json.dumps(receipt))
        row=dict(next(r for r in self.catalog if r['preview']))
        row.update(id='figure_fixture',kind='figure',entrypoint='figures/sets/fixture/run.py',input_contract='figures/sets/fixture/README.md',preview='figures/sets/fixture/result/plots/figure.png',preview_data_kind='synthetic_test_fixture')
        self.catalog.append(row);self.write_rows(self.catalog)
        return folder,receipt

    def test_complete_figure_schema_checks_sources_dependencies_and_geometry(self):
        folder,receipt=self.make_complete_figure()
        result=updater.build(self.root)
        self.assertEqual(result['figure_pairs'],3)
        self.assertEqual(result['stale_pairs'],0)
        (folder.parents[1]/'README.md').write_text('changed dependency\n')
        result=updater.build(self.root)
        self.assertEqual(result['stale_pairs'],1)
        self.assertIn('README.md',result['stale_previews'][0]['reason'])

    def test_visual_review_is_bound_to_image_and_review_file(self):
        folder,receipt=self.make_complete_figure()
        row=next(r for r in self.catalog if r['id']=='figure_fixture')
        path=folder/'visual_review.json'
        review={'status':'PASS','image_sha256':updater.sha(folder/'figure.png'),'reviewer':'fixture reviewer'}
        path.write_text(json.dumps(review))
        row['visual_review']=str(path.relative_to(self.root))
        row['visual_review_sha256']=updater.sha(path)
        self.write_rows(self.catalog)
        result=updater.build(self.root)
        record=next(r for r in result['figures'] if r['id']=='figure_fixture')
        self.assertEqual(record['visual_review']['status'],'PASS')
        review['reviewer']='changed reviewer';path.write_text(json.dumps(review))
        result=updater.build(self.root)
        record=next(r for r in result['figures'] if r['id']=='figure_fixture')
        self.assertEqual(record['visual_review']['status'],'STALE')
        self.assertIn('审阅文件 hash',record['visual_review']['note'])
        self.assertEqual(result['stale_pairs'],0)

    def test_review_for_another_image_cannot_pass_after_registration(self):
        folder,receipt=self.make_complete_figure()
        row=next(r for r in self.catalog if r['id']=='figure_fixture')
        path=folder/'visual_review.json'
        path.write_text(json.dumps({'result':'PASS','image_sha256':'0'*64}))
        row['visual_review']=str(path.relative_to(self.root));row['visual_review_sha256']=updater.sha(path)
        self.write_rows(self.catalog)
        result=updater.build(self.root)
        record=next(r for r in result['figures'] if r['id']=='figure_fixture')
        self.assertEqual(record['visual_review']['status'],'STALE')
        self.assertIn('PNG hash',record['visual_review']['note'])

    def test_receipt_relative_path_must_stay_in_template_root(self):
        folder,receipt=self.make_complete_figure()
        receipt['sources'][0]['path']='../../../../../../../outside.tsv'
        (folder/'figure.json').write_text(json.dumps(receipt))
        result=updater.build(self.root)
        self.assertEqual(result['stale_pairs'],1)
        self.assertIn('路径越界',result['stale_previews'][0]['reason'])


if __name__=='__main__':unittest.main()
