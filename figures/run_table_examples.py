#!/usr/bin/env python3
"""Render seven labelled synthetic table examples without changing other previews."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
EXAMPLES = {
    'effect': ['--value-label', 'Synthetic log2 ratio', '--effect-cutoff', '0.58', '--scope', 'descriptive'],
    'volcano': ['--value-label', 'Synthetic log2 fold change', '--scope', 'condition_inference',
                '--p-column', 'padj', '--p-cutoff', '0.05', '--effect-cutoff', '0.58'],
    'heatmap': ['--value-label', 'Synthetic intensity (a.u.)', '--scope', 'descriptive'],
    'composition': ['--scope', 'descriptive'],
    'embedding': ['--scope', 'descriptive'],
    'enrichment': ['--value-label', 'Synthetic fold enrichment', '--scope', 'gene_set'],
    'curve': ['--x-label', 'Synthetic token budget (tokens / task)',
              '--value-label', 'Synthetic task accuracy (%)', '--scope', 'benchmark_summary',
              '--interval-label', 'Supplied synthetic bounds'],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'previews',
                        help='Parent of seven table_<kind> directories.')
    parser.add_argument('--replace', action='store_true',
                        help='Replace only existing table_<kind> directories with verified synthetic-fixture receipts.')
    args = parser.parse_args()
    output = args.output.resolve()
    existing = [output / f'table_{kind}' for kind in EXAMPLES if (output / f'table_{kind}').exists()]
    if existing and not args.replace:
        parser.error('Choose a new --output root or explicit --replace; examples exist: ' + ', '.join(map(str, existing)))
    for directory in existing:
        try:
            receipt = json.loads((directory / 'figure.json').read_text())
        except (OSError, ValueError):
            parser.error(f'Refusing replacement without a valid synthetic receipt: {directory}')
        expected_kind = directory.name.removeprefix('table_')
        if (directory.is_symlink() or not directory.is_dir()
                or receipt.get('receipt_schema') != 'table-figure-v1'
                or receipt.get('data_kind') != 'synthetic_fixture'
                or receipt.get('parameters', {}).get('kind') != expected_kind):
            parser.error(f'Refusing replacement of an unverified synthetic example: {directory}')
        expected_files = {'figure.json', 'figure.pdf', 'figure.png', 'input.tsv', 'source.tsv'}
        if {p.name for p in directory.iterdir()} != expected_files:
            parser.error(f'Refusing replacement with unexpected or missing files: {directory}')
        hashes = receipt.get('input_sha256', {}) | receipt.get('outputs', {})
        if set(hashes) != expected_files - {'figure.json'}:
            parser.error(f'Refusing replacement without complete artifact hashes: {directory}')
        for name, expected in hashes.items():
            path = directory / name
            if path.is_symlink() or not path.is_file():
                parser.error(f'Refusing replacement of a linked or non-file artifact: {path}')
            with path.open('rb') as handle:
                actual = hashlib.file_digest(handle, 'sha256').hexdigest()
            if actual != expected:
                parser.error(f'Refusing replacement after artifact content changed: {path}')
    for directory in existing:
        shutil.rmtree(directory)
    results = []
    env = dict(os.environ)
    env.setdefault('MPLCONFIGDIR', str(ROOT / '.cache/matplotlib'))
    for kind, parameters in EXAMPLES.items():
        destination = output / f'table_{kind}'
        command = [sys.executable, str(ROOT / 'scripts/plot_table.py'), kind,
                   '--input', str(ROOT / f'examples/table_{kind}.tsv'), '--outdir', str(destination),
                   '--title', f'Synthetic example: {kind}', '--data-kind', 'synthetic_fixture', *parameters]
        process = subprocess.run(command, text=True, capture_output=True, env=env)
        if process.returncode:
            sys.stderr.write(process.stderr)
            return process.returncode
        results.append({'kind': kind, 'receipt': str(destination / 'figure.json'), 'status': 'COMPLETED'})
    print(json.dumps({'data_kind': 'synthetic_fixture', 'examples': results}, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
