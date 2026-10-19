"""Input and provenance guarantees for frozen summary-table figures."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('table_figures', ROOT / 'scripts/plot_table.py')
plots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plots)


@pytest.mark.parametrize('body', [
    'series\tx\ty\tlower\nA\t1\t3\t2\n',
    'series\tx\ty\tupper\nA\t1\t3\t4\n',
    'series\tx\ty\tlower\tupper\nA\t1\t3\t4\t5\n',
    'series\tx\ty\tlower\tupper\nA\t1\t3\t1\t2\n',
    'series\tx\ty\tlower\tupper\nA\t1\t3\tNaN\t4\n',
    'series\tx\ty\nA\t1\t3\nA\t1.0\t4\n',
    'series\tx\ty\nA\tinf\t3\n',
    'series\tx\ty\nhidden\tA\t1\t0.8\n',
    'series\tx\ty\nA\t1\n',
    'series\tx\ty\nA\t1\t3\n\n',
    'series\tx\ty\n' + ''.join(f'S{i}\t1\t3\n' for i in range(9)),
])
def test_invalid_curve_inputs_fail(tmp_path, body):
    path = tmp_path / 'curve.tsv'
    path.write_text(body)
    with pytest.raises(ValueError):
        plots.load_table(path, 'curve', 'benchmark_summary')


def test_curve_preserves_full_input_sorted_coordinates_and_bounds(tmp_path):
    source = tmp_path / 'curve.tsv'
    source.write_text('series\tx\ty\tlower\tupper\tcomment\nB\t4\t5\t4\t6\tsecond\nA\t2\t4\t3\t5\tfirst\nA\t1\t3\t2\t4\tfirst\n')
    out = tmp_path / 'output'
    assert plots.main(['curve', '--input', str(source), '--outdir', str(out), '--title', 'Synthetic curve',
                       '--scope', 'benchmark_summary', '--data-kind', 'synthetic_fixture',
                       '--x-label', 'Budget (tokens)', '--value-label', 'Accuracy (%)',
                       '--interval-label', 'Supplied synthetic bounds']) == 0
    assert (out / 'input.tsv').read_bytes() == source.read_bytes()
    table = plots.pd.read_csv(out / 'source.tsv', sep='\t')
    assert list(zip(table.series, table.x)) == [('A', 1), ('A', 2), ('B', 4)]
    assert np.array_equal(table[['y', 'lower', 'upper']].to_numpy(), [[3, 2, 4], [4, 3, 5], [5, 4, 6]])
    receipt = json.loads((out / 'figure.json').read_text())
    assert receipt['receipt_schema'] == 'table-figure-v1'
    assert receipt['status'] == 'COMPLETED'
    assert receipt['statistics_recomputed'] is False
    assert receipt['data_kind'] == 'synthetic_fixture'
    assert receipt['visual_review'] == 'NOT_CHECKED'
    assert receipt['parameters']['width_mm'] == 160
    assert receipt['script_sha256'] == plots.digest(ROOT / 'scripts/plot_table.py')
    assert receipt['font_sha256'] == plots.digest(receipt['font_path'])
    for name, sha in (receipt['input_sha256'] | receipt['outputs']).items():
        assert plots.digest(out / name) == sha
    with Image.open(out / 'figure.png') as png:
        assert png.mode == 'RGB'
        assert png.info['dpi'] == pytest.approx((300, 300), abs=.02)


@pytest.mark.parametrize('missing', ['--scope', '--x-label', '--value-label', '--interval-label'])
def test_curve_requires_semantic_labels_and_scope(tmp_path, missing):
    command = ['curve', '--input', str(ROOT / 'examples/table_curve.tsv'), '--outdir', str(tmp_path / 'output'),
               '--title', 'Synthetic curve', '--scope', 'benchmark_summary', '--x-label', 'Tokens',
               '--value-label', 'Accuracy (%)', '--interval-label', 'Supplied bounds']
    index = command.index(missing)
    del command[index:index + 2]
    with pytest.raises(SystemExit):
        plots.main(command)
    assert not (tmp_path / 'output').exists()


def test_heatmap_display_values_are_not_standardized(tmp_path):
    path = tmp_path / 'heatmap.tsv'
    path.write_text('feature\tsample\tvalue\nA\tS1\t10\nA\tS2\t100\nB\tS1\t-7\nB\tS2\t0\n')
    table = plots.load_table(path, 'heatmap', 'descriptive')
    from argparse import Namespace
    fig, shown = plots.render(table, Namespace(kind='heatmap', width_mm=160, height_mm=110,
                                              value_label='Frozen values', title='Synthetic heatmap'))
    assert np.array_equal(fig.axes[0].images[0].get_array(), [[10, 100], [-7, 0]])
    assert sorted(shown.value) == [-7, 0, 10, 100]
    plots.plt.close(fig)


def test_example_replacement_refuses_real_data_receipt(tmp_path):
    target = tmp_path / 'table_curve'
    target.mkdir()
    sentinel = target / 'real.tsv'
    sentinel.write_text('retain this research result\n')
    (target / 'figure.json').write_text(json.dumps({'receipt_schema': 'table-figure-v1', 'data_kind': 'user_provided_summary',
                                                 'parameters': {'kind': 'curve'}}))
    result = subprocess.run([sys.executable, str(ROOT / 'run_table_examples.py'), '--output', str(tmp_path), '--replace'],
                            text=True, capture_output=True)
    assert result.returncode != 0
    assert 'Refusing replacement' in result.stderr
    assert sentinel.read_text() == 'retain this research result\n'
    assert not (tmp_path / 'table_effect').exists()


def test_example_replacement_preserves_unexpected_user_file(tmp_path):
    target = tmp_path / 'table_effect'
    target.mkdir()
    for name in ('figure.pdf', 'figure.png', 'input.tsv', 'source.tsv'):
        (target / name).write_text('synthetic fixture\n')
    receipt = {'receipt_schema': 'table-figure-v1', 'data_kind': 'synthetic_fixture', 'parameters': {'kind': 'effect'},
               'input_sha256': {name: plots.digest(target / name) for name in ('input.tsv', 'source.tsv')},
               'outputs': {name: plots.digest(target / name) for name in ('figure.pdf', 'figure.png')}}
    (target / 'figure.json').write_text(json.dumps(receipt))
    sentinel = target / 'user_notes.md'
    sentinel.write_text('retain user notes\n')
    result = subprocess.run([sys.executable, str(ROOT / 'run_table_examples.py'), '--output', str(tmp_path), '--replace'],
                            text=True, capture_output=True)
    assert result.returncode != 0
    assert 'unexpected or missing files' in result.stderr
    assert sentinel.read_text() == 'retain user notes\n'
