#!/usr/bin/env python3
"""Render audited TSV summaries; never calculate inferential statistics."""
import argparse
import csv
import hashlib
import json
import math
import os
import platform
import shutil
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from figure_style import resolve_font

os.environ.setdefault('MPLCONFIGDIR', str(Path(__file__).resolve().parents[1] / '.cache/matplotlib'))

try:
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager, ft2font
    import numpy as np
    import pandas as pd
    from PIL import Image
except ImportError as exc:
    raise SystemExit(f'Missing dependency: {exc}. Use an isolated environment with numpy, pandas, matplotlib.')

SCHEMAS = {
    'effect': ['feature', 'effect'], 'volcano': ['feature', 'effect'],
    'heatmap': ['feature', 'sample', 'value'], 'composition': ['sample', 'category', 'count'],
    'embedding': ['point', 'x', 'y', 'group'], 'enrichment': ['term', 'score', 'overlap'],
    'curve': ['series', 'x', 'y'],
}
NUMERIC = {'effect', 'value', 'count', 'x', 'y', 'score', 'overlap', 'pvalue', 'padj', 'lower', 'upper'}
CURVE_COLORS = ['#0072B2', '#D55E00', '#009E73', '#CC79A7', '#E69F00', '#56B4E9', '#000000', '#7B611B']


def digest(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def load_table(path, kind, scope, p_column=None):
    if kind == 'volcano' and scope not in {'condition_inference', 'cluster_marker'}:
        raise ValueError('Volcano requires an upstream-approved inferential or cluster-marker analysis; not descriptive.')
    cols = SCHEMAS[kind] + ([p_column] if kind == 'volcano' else [])
    if any(c is None for c in cols):
        raise ValueError('Choose pvalue or padj explicitly.')
    with Path(path).open(newline='') as handle:
        reader = csv.reader(handle, delimiter='\t')
        header = next(reader, [])
        for record, row in enumerate(reader, start=2):
            if len(row) != len(header):
                raise ValueError(f'TSV record {record} has {len(row)} fields; expected {len(header)}. Blank or malformed records are not repaired.')
            if record > 100001:
                raise ValueError('Export a documented plotting summary first (limit 100000 rows).')
    if not header or len(set(header)) != len(header) or any(not x.strip() for x in header):
        raise ValueError('TSV needs unique nonempty column names; duplicate columns are not repaired.')
    if kind == 'curve':
        bounds = set(header) & {'lower', 'upper'}
        if bounds and bounds != {'lower', 'upper'}:
            raise ValueError('Curve lower and upper must be provided together.')
        if bounds:
            cols += ['lower', 'upper']
    table = pd.read_csv(path, sep='\t', dtype=str, keep_default_na=False)
    if not set(cols) <= set(table.columns) or table.empty:
        raise ValueError(f'Nonempty TSV with columns {cols} required.')
    if len(table) > 100000:
        raise ValueError('Export a documented plotting summary first (limit 100000 rows).')
    table = table[cols].copy()
    for column in cols:
        if table[column].str.strip().eq('').any():
            raise ValueError(f'Missing value: {column}')
        if column in NUMERIC:
            table[column] = pd.to_numeric(table[column], errors='raise')
            if not np.isfinite(table[column]).all():
                raise ValueError(f'Nonfinite values: {column}')
    keys = ['series', 'x'] if kind == 'curve' else [c for c in cols if c not in NUMERIC]
    if table.duplicated(keys).any():
        raise ValueError(f'Duplicate plotting key: {keys}')
    for column in ('count', 'overlap'):
        if column in table and ((table[column] < 0).any() or (table[column] % 1 != 0).any()):
            raise ValueError(f'{column} must contain nonnegative integers.')
    if kind == 'volcano' and ((table[p_column] <= 0) | (table[p_column] > 1)).any():
        raise ValueError('P must be in (0,1]; zero/underflow needs a documented upstream plotting floor.')
    if kind == 'composition' and (table.groupby('sample')['count'].sum() == 0).any():
        raise ValueError('Zero-total sample cannot be converted into composition.')
    group_column = {'composition': 'category', 'embedding': 'group'}.get(kind)
    if group_column and table[group_column].nunique() > 20:
        raise ValueError('At most 20 plotted categories; export a documented subset or choose a faceted/domain-specific plot.')
    if kind == 'composition' and table['sample'].nunique() * table['category'].nunique() != len(table):
        raise ValueError('Composition must list every sample/category including explicit zeros before pivoting.')
    if kind == 'heatmap':
        if table['sample'].nunique() * table['feature'].nunique() != len(table):
            raise ValueError('Heatmap must be a complete grid; missing does not mean zero.')
    if kind == 'curve':
        if scope not in {'descriptive', 'benchmark_summary'}:
            raise ValueError('Curve scope must be descriptive or benchmark_summary.')
        if table['series'].nunique() > 8:
            raise ValueError('At most 8 curve series; choose a documented comparison.')
        if 'lower' in table and ((table.lower > table.y) | (table.y > table.upper)).any():
            raise ValueError('Curve intervals must satisfy lower <= y <= upper.')
    return table


def draw_table(table, args, ax, *, guides=True):
    """在已有坐标轴上绘制；返回实际显示表与图元供组合图统一管理。"""
    fig = ax.figure
    shown = table.copy()
    if args.kind == 'effect':
        shown = table.assign(_m=table.effect.abs()).sort_values('_m', ascending=False).head(args.top).drop(columns='_m').sort_values('effect')
        ax.scatter(shown.effect, shown.feature, c=np.where(shown.effect >= 0, '#D55E00', '#0072B2'), s=22)
        ax.axvline(0, color='0.7', linewidth=.7)
        if args.effect_cutoff is not None:
            for x in (-args.effect_cutoff, args.effect_cutoff):
                ax.axvline(x, color='0.7', linestyle='--', linewidth=.7)
        ax.set(xlabel=args.value_label, ylabel='Feature')
    elif args.kind == 'volcano':
        shown['neg_log10_p'] = -np.log10(table[args.p_column])
        hit = (table[args.p_column] < args.p_cutoff) & (table.effect.abs() >= args.effect_cutoff)
        colors = np.where(hit, np.where(table.effect >= 0, '#D55E00', '#0072B2'), '#AAAAAA')
        ax.scatter(table.effect, shown.neg_log10_p, c=colors, s=9, rasterized=True)
        ax.axhline(-math.log10(args.p_cutoff), color='0.6', linestyle='--', linewidth=.7)
        for x in (-args.effect_cutoff, args.effect_cutoff):
            ax.axvline(x, color='0.6', linestyle='--', linewidth=.7)
        ax.set(xlabel=args.value_label, ylabel=f'-log10({args.p_column})')
    elif args.kind == 'heatmap':
        matrix = table.pivot(index='feature', columns='sample', values='value')
        shown = table.sort_values(['feature', 'sample'], kind='stable')
        image = ax.imshow(matrix.values, aspect='auto', cmap='viridis', interpolation='none')
        ax.set_xticks(range(len(matrix.columns)), matrix.columns, rotation=65, ha='right')
        ax.set_yticks(range(len(matrix.index)), matrix.index)
        if guides:
            fig.colorbar(image, ax=ax, label=args.value_label, shrink=.65)
    elif args.kind == 'composition':
        matrix = table.pivot(index='sample', columns='category', values='count')
        if matrix.isna().any().any():
            raise ValueError('List every sample/category, including explicit zeros.')
        matrix = matrix.div(matrix.sum(axis=1), axis=0)
        shown = table.sort_values(['sample', 'category'], kind='stable').copy()
        shown['fraction'] = shown['count'] / shown.groupby('sample')['count'].transform('sum')
        bottom = np.zeros(len(matrix))
        for j, col in enumerate(matrix.columns):
            ax.bar(matrix.index, matrix[col], bottom=bottom, label=col, color=plt.get_cmap('tab20')(j), hatch=['', '//', '..', 'xx', '++'][j % 5])
            bottom += matrix[col].to_numpy()
        ax.set(ylabel='Captured fraction', ylim=(0, 1))
        ax.tick_params(axis='x', rotation=60)
        if guides:
            ax.legend(fontsize=7, loc='upper left', bbox_to_anchor=(1, 1))
    elif args.kind == 'embedding':
        if table.point.duplicated().any():
            raise ValueError('Point IDs must be globally unique.')
        for j, (group, subset) in enumerate(table.groupby('group', sort=True)):
            ax.scatter(subset.x, subset.y, label=group, s=7, alpha=.8, rasterized=True, color=plt.get_cmap('tab20')(j), marker=['o', 's', '^', 'D', 'v', 'P', 'X'][j % 7])
        ax.set(xlabel='Coordinate 1', ylabel='Coordinate 2')
        if guides:
            ax.legend(fontsize=7, loc='upper left', bbox_to_anchor=(1, 1))
    elif args.kind == 'enrichment':
        shown = table.sort_values('score', ascending=False).head(args.top).sort_values('score')
        points = ax.scatter(shown.score, shown.term, s=15 + 6*np.sqrt(shown.overlap), c=shown.score, cmap='viridis')
        if guides:
            fig.colorbar(points, ax=ax, label=args.value_label, shrink=.65)
        levels = sorted(set([int(shown.overlap.min()), int(shown.overlap.median()), int(shown.overlap.max())]))
        handles = [ax.scatter([], [], s=15 + 6*math.sqrt(v), color='0.4', label=str(v)) for v in levels]
        if guides:
            ax.legend(handles=handles, title='Overlap genes', loc='lower right', fontsize=7, title_fontsize=7)
        ax.set(xlabel=args.value_label, ylabel='Gene set')
    elif args.kind == 'curve':
        shown = table.sort_values(['series', 'x'], kind='stable').copy()
        for j, (series, subset) in enumerate(shown.groupby('series', sort=True)):
            color = CURVE_COLORS[j]
            ax.plot(subset.x, subset.y, label=series, color=color,
                    marker=['o', 's', '^', 'D', 'v', 'P', 'X', '*'][j],
                    linestyle=['-', '--', '-.', ':'][j % 4], linewidth=1, markersize=4)
            if 'lower' in subset:
                ax.fill_between(subset.x.to_numpy(), subset.lower.to_numpy(), subset.upper.to_numpy(), color=color, alpha=.12, linewidth=0)
                ax.errorbar(subset.x.to_numpy(), subset.y.to_numpy(),
                            yerr=np.vstack([(subset.y-subset.lower).to_numpy(), (subset.upper-subset.y).to_numpy()]),
                            fmt='none', ecolor=color, elinewidth=.65, capsize=2)
        ax.set(xlabel=args.x_label, ylabel=args.value_label)
        if guides:
            ax.legend(frameon=False, fontsize=7, title=args.interval_label or None, title_fontsize=8)
    ax.set_title(args.title, fontsize=9)
    return {'source': shown, 'artists': list(ax.collections) + list(ax.lines) + list(ax.images),
            'legend_handles': ax.get_legend_handles_labels()}


def render(table, args):
    fig, ax = plt.subplots(figsize=(args.width_mm / 25.4, args.height_mm / 25.4), layout='constrained')
    shown = draw_table(table, args, ax)['source']
    return fig, shown


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=SCHEMAS)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--outdir', type=Path, required=True)
    parser.add_argument('--title', required=True)
    parser.add_argument('--value-label', help='Explicit units/scale for effect, score or heatmap values.')
    parser.add_argument('--x-label', help='Explicit continuous x variable and units for curve.')
    parser.add_argument('--interval-label', help='Meaning of the frozen curve bounds, required when present.')
    parser.add_argument('--scope', choices=['descriptive', 'condition_inference', 'cluster_marker', 'gene_set', 'benchmark_summary'])
    parser.add_argument('--data-kind', choices=['user_provided_summary', 'synthetic_fixture'], default='user_provided_summary')
    parser.add_argument('--p-column', choices=['pvalue', 'padj'])
    parser.add_argument('--p-cutoff', type=float)
    parser.add_argument('--effect-cutoff', type=float)
    parser.add_argument('--top', type=int, default=20)
    parser.add_argument('--width-mm', type=float, help='Physical canvas width; default depends on plot content.')
    parser.add_argument('--height-mm', type=float, help='Physical canvas height; default depends on plot content.')
    parser.add_argument('--font', default='Liberation Sans')
    args = parser.parse_args(argv)
    if args.kind in {'effect', 'volcano', 'heatmap', 'enrichment', 'curve'} and not args.value_label:
        parser.error('Explicit --value-label is required for this plot.')
    if args.kind == 'curve' and (not args.x_label or args.scope is None):
        parser.error('Curve requires explicit --x-label and --scope.')
    if args.scope is None:
        args.scope = 'descriptive'
    if args.data_kind == 'synthetic_fixture' and 'synthetic' not in args.title.lower():
        parser.error('Synthetic fixtures must be labelled Synthetic in the title.')
    if args.top < 1 or not all(x is None or math.isfinite(x) and x > 0 for x in (args.width_mm, args.height_mm)):
        parser.error('Positive top and figure dimensions required.')
    if args.effect_cutoff is not None and (not math.isfinite(args.effect_cutoff) or args.effect_cutoff < 0):
        parser.error('effect-cutoff must be finite and nonnegative.')
    if args.kind == 'volcano' and (args.effect_cutoff is None or args.p_cutoff is None or not 0 < args.p_cutoff <= 1):
        parser.error('Volcano requires explicit effect-cutoff and p-cutoff in (0,1].')
    if args.outdir.exists():
        parser.error('Output directory exists; choose a new run directory.')
    try:
        table = load_table(args.input, args.kind, args.scope, args.p_column)
        compact = args.kind == 'effect'
        args.width_mm = args.width_mm or (89 if compact else 160)
        args.height_mm = args.height_mm or (max(48, 28 + 4.5 * min(len(table), args.top)) if compact else 110)
        if args.kind == 'curve' and 'lower' in table and not args.interval_label:
            raise ValueError('Describe the frozen bounds with --interval-label; intervals are not recomputed.')
        font_path = resolve_font(args.font)
        glyphs = ft2font.FT2Font(font_path).get_charmap()
        text_values = args.title + (args.value_label or '') + (args.x_label or '') + (args.interval_label or '') + ''.join(str(x) for x in table.select_dtypes('object').to_numpy().flat)
        missing = {c for c in text_values if not c.isspace() and ord(c) not in glyphs}
        if missing:
            raise ValueError(f'Font does not cover these glyphs: {sorted(missing)}; use --font.')
        plt.rcParams.update({'font.family': args.font, 'font.size': 8,
                             'axes.labelsize': 8, 'axes.titlesize': 9,
                             'xtick.labelsize': 7, 'ytick.labelsize': 7,
                             'legend.fontsize': 7, 'legend.frameon': False,
                             'axes.spines.top': False, 'axes.spines.right': False,
                             'axes.linewidth': .65, 'axes.grid': False,
                             'pdf.fonttype': 42, 'ps.fonttype': 42})
        fig, shown = render(table, args)
        fig.canvas.draw()
        args.outdir.mkdir(parents=True, exist_ok=False)
        shutil.copyfile(args.input, args.outdir / 'input.tsv')
        shown.to_csv(args.outdir / 'source.tsv', sep='\t', index=False)
        for suffix in ('pdf', 'png'):
            fig.savefig(args.outdir / f'figure.{suffix}', dpi=300, facecolor='white')
        png_path = args.outdir / 'figure.png'
        with Image.open(png_path) as png:
            rgb = png.convert('RGB')
        rgb.save(png_path, dpi=(300, 300))
        plt.close(fig)
        transformations = {'composition': 'count / within-sample total; fraction stored in source.tsv',
                           'volcano': '-log10 of chosen P column; neg_log10_p stored in source.tsv',
                           'curve': 'sort by series and x; display supplied bounds unchanged',
                           'heatmap': 'display supplied values without normalization or clustering',
                           'effect': 'select top absolute effects and sort for display',
                           'enrichment': 'select top scores; marker area = 15 + 6*sqrt(overlap)'}
        report = {'receipt_schema': 'table-figure-v1', 'status': 'COMPLETED',
                  'statistics_recomputed': False, 'data_kind': args.data_kind,
                  'visual_review': 'NOT_CHECKED', 'scientific_validation': 'NOT_CHECKED',
                  'input_sha256': {name: digest(args.outdir / name) for name in ('input.tsv', 'source.tsv')},
                  'script_sha256': digest(__file__), 'font_sha256': digest(font_path),
                  'font_path': str(Path(font_path).resolve()), 'dpi': 300,
                  'input_rows': len(table), 'plotted_rows': len(shown),
                  'display_transformation': transformations.get(args.kind, 'display supplied coordinates'),
                  'parameters': {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
                  'versions': {'python': platform.python_version(), 'matplotlib': matplotlib.__version__, 'numpy': np.__version__, 'pandas': pd.__version__},
                  'outputs': {name: digest(args.outdir / name) for name in ('figure.pdf', 'figure.png')}}
        (args.outdir / 'figure.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n')
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
