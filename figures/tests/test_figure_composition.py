"""实际几何和数据不变量：组合不能改值，导出不能重设画布或字级。"""
import argparse
import json
from pathlib import Path
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import fitz
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from figurekit import setup_style, export_figure, inspect_canvas
from plot_table import draw_table, render
from render import draw_panel
from dense_recipes import draw_program_matrix, draw_calibration, draw_locus


def test_export_keeps_dimensions_title_hierarchy_and_source_hash(tmp_path):
    setup_style()
    fig, ax = plt.subplots(figsize=(89/25.4, 55/25.4), layout='constrained')
    ax.plot([0, 1], [1, 2]);ax.set_title('Public comparison', fontsize=10)
    source=tmp_path/'source.tsv';source.write_text('x\ty\n0\t1\n1\t2\n')
    receipt=export_figure(fig,tmp_path/'plots',sources=[source],producer=Path(__file__),metadata={'data_kind':'synthetic_fixture'})
    assert np.allclose(fig.get_size_inches()*25.4, [89,55])
    assert ax.title.get_fontsize()==10
    with fitz.open(tmp_path/'plots/figure.pdf') as doc:
        assert doc[0].rect.width*25.4/72 == pytest.approx(89,abs=.05)
        sizes=[s['size'] for b in doc[0].get_text('dict')['blocks'] if 'lines' in b for l in b['lines'] for s in l['spans']]
        assert max(sizes)>=10
    assert receipt['sources'][0]['path']=='../source.tsv'
    assert receipt['statistics_recomputed'] is False
    plt.close(fig)


def test_panel_and_standalone_use_identical_coordinates_and_bounds():
    setup_style()
    data=pd.DataFrame({'series':['A','A','B','B'], 'x':[1,2,1,2], 'y':[.2,.4,.3,.5], 'lower':[.1,.2,.2,.4], 'upper':[.3,.6,.4,.6]})
    args=argparse.Namespace(kind='curve',width_mm=160,height_mm=110,x_label='Budget',value_label='Score',interval_label='Frozen CI',title='Comparison')
    stand,source=render(data,args)
    combined,axes=plt.subplots(1,2,figsize=(183/25.4,70/25.4),layout='constrained')
    result=draw_table(data,args,axes[0],guides=False)
    pd.testing.assert_frame_equal(source,result['source'])
    for left,right in zip(stand.axes[0].lines,axes[0].lines):
        np.testing.assert_array_equal(left.get_xydata(),right.get_xydata())
    assert len(combined.axes)==2
    assert axes[0].get_legend() is None
    plt.close('all')


def test_native_effect_uses_supplied_axis_without_creating_figure():
    setup_style()
    data=pd.DataFrame({'feature':['Long label A','Long label B'], 'effect':[-1,2], 'lower':[-2,1], 'upper':[0,3]})
    fig,axes=plt.subplots(1,2)
    before=plt.get_fignums()
    draw_panel(data,'effect','Effect',axes[1],guides=False)
    assert plt.get_fignums()==before
    np.testing.assert_allclose(axes[1].collections[1].get_offsets()[:,0],[-1,2])
    pd.testing.assert_frame_equal(data,pd.DataFrame({'feature':['Long label A','Long label B'], 'effect':[-1,2], 'lower':[-2,1], 'upper':[0,3]}))
    plt.close(fig)


def test_geometry_rejects_small_or_clipped_text_and_ignores_unpainted_log_ticks(tmp_path):
    setup_style()
    fig,ax=plt.subplots(layout='constrained')
    ax.plot([1,10],[1,10]);ax.set_yscale('log');ax.set_ylim(.9,11)
    assert not inspect_canvas(fig)['text_outside_canvas']
    text=fig.text(.5,.5,'Too small',fontsize=5)
    assert inspect_canvas(fig)['small_text'][0]['pt']==5
    text.set_fontsize(8);text.set_position((1.1,.5))
    assert 'Too small' in inspect_canvas(fig)['text_outside_canvas']
    plt.close(fig)


def test_composition_rejects_negative_proportions_even_when_sum_is_one():
    setup_style()
    data=pd.DataFrame({'library_id':['WT_1','WT_1'], 'cell_type':['a','b'], 'proportion':[-.2,1.2]})
    fig,ax=plt.subplots()
    with pytest.raises(ValueError,match=r'\[0,1\]'):
        draw_panel(data,'composition','Fraction',ax,guides=False)
    plt.close(fig)


def test_volcano_returns_semantic_guides_for_shared_legend():
    setup_style()
    data=pd.DataFrame({'feature':['a','b','c'], 'effect':[-1,1,.1], 'pvalue':[.001,.01,.4], 'evidence':['robust','exploratory','not_sig']})
    fig,ax=plt.subplots()
    result=draw_panel(data,'volcano','Effect',ax,guides=False)
    handles,labels=result['legend_handles']
    assert len(handles)==len(labels)==5
    assert 'Nominal-P candidate' in labels
    assert ax.get_legend() is None
    plt.close(fig)


@pytest.mark.parametrize('adjusted_p',[-.3,1.01])
def test_program_matrix_rejects_invalid_adjusted_p(adjusted_p):
    fig,ax=plt.subplots()
    frame=pd.DataFrame({'context':['x'],'collection':['c'],'pathway':['p'],'NES':[1.],'padj_context_collection':[adjusted_p]})
    with pytest.raises(ValueError,match='调整P值'):
        draw_program_matrix(frame,ax)
    plt.close(fig)


def test_dense_primitives_draw_on_supplied_axes_without_new_figures():
    setup_style()
    null=pd.DataFrame({'permutation':[1,2,3], 'test':['Open-Up']*3, 'count':[0,1,2]})
    test=argparse.Namespace(test='Open-Up',observed=3,empirical_p=.25,B=3,seed=7)
    locus=pd.DataFrame({'gene_id':['G'], 'symbol':['G'], 'assay':['RNA'], 'chr':['chr1'], 'start':[10], 'end':[20], 'effect':[1.2], 'unit':['log2FC'], 'direction':['positive']})
    fig,axes=plt.subplots(1,2)
    before=plt.get_fignums()
    result=draw_calibration(null,test,axes[0])
    np.testing.assert_array_equal(result['null_values'],[0,1,2])
    assert list(result['observed'].get_xdata())==[3,3]
    artists=draw_locus(locus,axes[1])
    np.testing.assert_array_equal(artists[0].get_xdata(),[10,20])
    assert plt.get_fignums()==before
    plt.close(fig)
