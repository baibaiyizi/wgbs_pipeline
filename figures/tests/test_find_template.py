"""Unified discovery: honest provenance, bounded paths, offline ranking and coverage."""
import csv
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('find_template', ROOT / 'find_template.py')
finder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(finder)


class FindTemplateTests(unittest.TestCase):
    def test_filters_default_limit_and_distinct_input_contracts(self):
        rows = finder.read_catalog(ROOT)
        self.assertEqual(len(finder.find_templates(rows)), 3)
        matches = finder.find_templates(rows, domain='ai', limit=1000)
        self.assertTrue(any(row['domain'] == 'ai' for row in matches))
        self.assertTrue(any(row['domain'] == 'shared' for row in matches))
        self.assertTrue(all(row['domain'] in {'ai', 'shared'} for row in matches))
        curve = finder.find_templates(rows, query='curve series', domain='ai', kind='panel')
        self.assertEqual(len(curve), 1)
        self.assertIn('curve', curve[0]['entrypoint'])
        self.assertEqual(finder.find_templates(rows, query='curve nonexistent_token'), [])
        proportions = finder.find_templates(rows, query='composition library_id')
        counts = finder.find_templates(rows, query='composition sample category')
        self.assertEqual(len(proportions), 1)
        self.assertEqual(len(counts), 1)
        self.assertNotEqual(proportions[0]['input_contract'], counts[0]['input_contract'])
        self.assertTrue(all(row['task'] == 'clinical' for row in finder.find_templates(rows, task='clinical', limit=100)))

    def test_common_chinese_tasks_match_cli_and_gallery(self):
        class Cards(HTMLParser):
            def __init__(self):
                super().__init__(); self.cards=[]
            def handle_starttag(self, tag, attrs):
                values=dict(attrs)
                if tag=='article' and values.get('class')=='recipe':self.cards.append(values)
        parser=Cards();parser.feed((ROOT/'figures/previews/index.html').read_text())
        cases=[('单细胞命运',None,'figure_cellrank'),('空间通讯',None,'figure_liana'),
               ('多组学',None,'figure_mowgli'),('临床统计',None,'figure_clinical'),
               ('临床',None,'figure_clinical'),('方法比较',None,'figure_cellbench'),
               ('系统性能','ai','figure_ladder'),('AI评测','ai','figure_diamond'),('组成与状态',None,'figure_composition_state'),
               ('阶段转换',None,'figure_stage_response'),('RNA蛋白',None,'figure_effect_multiomics')]
        for query,domain,expected in cases:
            with self.subTest(query=query):
                command=[sys.executable,'-S',str(ROOT/'find_template.py'),'--query',query,'--kind','figure','--limit','1000','--json']
                if domain:command+=['--domain',domain]
                response=subprocess.run(command,cwd='/',check=True,capture_output=True,text=True)
                found=json.loads(response.stdout)
                self.assertTrue(found)
                if query == '多组学':
                    # The broad topic now includes both factor integration and
                    # unpaired effect comparison; neither is universally first.
                    self.assertIn(expected,{row['id'] for row in found})
                    self.assertIn('figure_effect_multiomics',{row['id'] for row in found})
                else:
                    self.assertEqual(found[0]['id'],expected)
                gallery={card['id'] for card in parser.cards if card['data-kind']=='figure'
                         and (not domain or card['data-domain'] in {domain,'shared'})
                         and all(term in card['data-search'] for term in query.casefold().split())}
                self.assertEqual({row['id'] for row in found},gallery)

    def test_module_inventory_coverage_and_source_ownership(self):
        rows = finder.read_catalog(ROOT)
        self.assertEqual(sum(r['id'].startswith('ref_bizard_') for r in rows), 798)
        self.assertEqual(sum(r['id'].startswith('ref_academic_asset_') for r in rows), 32)
        self.assertTrue(finder.find_templates(rows, query='桑基', kind='reference'))
        self.assertEqual(finder.find_templates(rows, query='meta', kind='reference')[0]['task'], 'meta_analysis')
        analyses = [r for r in rows if r['kind'] == 'analysis']
        self.assertEqual(len(analyses), 21)
        self.assertEqual(sum('/' not in row['family'] for row in analyses), 15)
        executed = {'analysis_composition_state','analysis_stage_response','analysis_effect_multiomics'}
        self.assertEqual({row['id'] for row in analyses if row['execution_state']=='COMPLETED'}, executed)
        self.assertTrue(all(row['execution_state']=='not_run' for row in analyses if row['id'] not in executed))
        ids = {r['id'] for r in rows}
        with (ROOT/'template_audit/template_inventory.tsv').open() as stream:
            inventory = list(csv.DictReader(stream, delimiter='\t'))
        self.assertGreater(len(inventory), 90)
        for row in inventory:
            self.assertTrue((ROOT/row['path']).is_file())
            self.assertTrue(set(row['catalog_id'].split(';')) <= ids)
        for row in rows:
            if row['kind'] == 'reference':
                self.assertTrue(row['source_ref'])
                self.assertFalse(row['entrypoint'])
            else:
                self.assertFalse(Path(row['entrypoint'].split()[0]).is_absolute())
                self.assertNotIn('..', Path(row['input_contract'].split('#')[0]).parts)

    def test_complete_figures_are_classified_by_scientific_panels(self):
        rows = finder.read_catalog(ROOT)
        lookup = {row['id']: row for row in rows}
        public = [row for row in rows if row['variant'] == 'public_complete_figure']
        self.assertEqual(len(public), 11)
        self.assertEqual(sum(row['domain'] == 'biomedical' for row in public), 9)
        self.assertEqual(sum(row['domain'] == 'ai' for row in public), 2)
        self.assertTrue(all(row['kind'] == 'figure' and row['preview_data_kind'] == 'public' for row in public))
        for key in ('program_driver__leading_edge_turnover', 'regulatory_bridge__layer_specific_evidence',
                    'cpg_fate__exact_coordinate_coverage', 'locus__layer_specific_units', 'calibration__stratified_null'):
            self.assertEqual(lookup[key]['kind'], 'figure')
        self.assertEqual(lookup['metabolic_reaction__identity_qualified_map']['kind'], 'panel')
        self.assertEqual(lookup['program_matrix__annotation_strips']['kind'], 'panel')

    def test_cli_stdlib_cwd_independent_read_only(self):
        with tempfile.TemporaryDirectory(prefix='sci-find-', dir='/tmp') as temporary:
            root = Path(temporary)
            shutil.copy2(ROOT / 'find_template.py', root / 'find_template.py')
            shutil.copy2(ROOT / 'catalog.tsv', root / 'catalog.tsv')
            with (root/'catalog.tsv').open() as stream:
                rows = list(csv.DictReader(stream, delimiter='\t'))
            for row in rows:
                values = [row['input_contract'].split('#')[0]]
                values += [row['entrypoint'].split()[0]] if row['entrypoint'] else []
                values += [row[f].split('#')[0] for f in ('method_ref','analysis_ref') if row[f] and not row[f].startswith('ref:')]
                for filename in values:
                    if not filename: continue
                    target = root / filename
                    target.parent.mkdir(parents=True, exist_ok=True)
                    if not target.exists():target.write_text('fixture interface\n')
            before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
            result = subprocess.run([sys.executable, '-S', str(root/'find_template.py'), '--kind','analysis','--domain','ai','--json'], cwd='/', check=True,capture_output=True,text=True)
            matches = json.loads(result.stdout)
            self.assertTrue(matches)
            self.assertTrue(all(r['kind']=='analysis' for r in matches))
            self.assertEqual(before,{str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()})

    def test_missing_receipt_cannot_rank_as_verified(self):
        rows = finder.read_catalog(ROOT)
        candidate = dict(next(row for row in rows if row['preview']))
        candidate['preview'] = 'figures/sets/missing/result/plots/figure.png'
        match = finder.find_templates([candidate],root=ROOT)[0]
        self.assertEqual(match['execution_state'],'STALE')
        self.assertTrue(match['evidence_note'])

    def test_owned_paths_cannot_escape_or_be_absolute(self):
        for value in ('../outside','/tmp/outside'):
            with self.assertRaises(ValueError):finder.local_path(ROOT,value)


if __name__ == '__main__':
    unittest.main()
