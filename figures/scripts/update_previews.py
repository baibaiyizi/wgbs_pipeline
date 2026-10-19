#!/usr/bin/env python3
"""从根 catalog.tsv 生成能力矩阵与可筛选图册；只核验、不重算或改写成图回执。"""
from pathlib import Path
import html
import json
import math
import os
import sys

import fitz
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from find_template import SEARCH_FIELDS, check_receipt, local_path, read_catalog, sha, visual_review_status, write_navigation


def inspect_media(png, pdf, receipt):
    """核验该 producer 声明的物理尺寸及真实字体；不改变媒体。"""
    schema = receipt.get('receipt_schema')
    table = schema == 'table-figure-v1'
    complete = schema == 'figure-set-v1'
    parameters = receipt['parameters'] if table else receipt
    width = float(parameters.get('width_mm', 183))
    height = parameters.get('height_mm')
    height = float(height) if height is not None else None
    dpi = float(receipt.get('dpi', 300))
    if not math.isfinite(width) or width <= 0 or (height is not None and (not math.isfinite(height) or height <= 0)):
        raise ValueError('图件尺寸必须为正数')
    issues = []
    with Image.open(png) as im:
        media = {'mode': im.mode, 'size': list(im.size), 'dpi': list(im.info.get('dpi', ()))}
        if (im.mode != 'RGB' or abs(im.width - width / 25.4 * dpi) > 2
                or (height is not None and abs(im.height - height / 25.4 * dpi) > 2)
                or len(media['dpi']) != 2 or any(abs(value - dpi) > 1 for value in media['dpi'])):
            issues.append('PNG规格')
    with fitz.open(pdf) as doc:
        if len(doc) != 1:
            raise ValueError('预览 PDF 必须恰有一页')
        fonts = [{'name': font[3], 'type': font[2], 'embedded': bool(doc.extract_font(font[0])[3])}
                 for font in doc.get_page_fonts(0)]
        text = doc[0].get_text()
        width_mm, height_mm = doc[0].rect.width * 25.4 / 72, doc[0].rect.height * 25.4 / 72
        if (abs(width_mm - width) > .4 or (height is not None and abs(height_mm - height) > .4)
                or not fonts or not all(font['embedded'] for font in fonts) or not text.strip()):
            issues.append('PDF规格/字体/文本')
        if table or complete:
            normalize = lambda value: ''.join(c for c in value.casefold() if c.isalnum())
            family = normalize(parameters['font'])
            if not family or any(family not in normalize(font['name']) for font in fonts):
                issues.append('PDF字体与参数不符')
        sizes = [span['size'] for block in doc[0].get_text('dict')['blocks'] if block.get('type') == 0
                 for line in block['lines'] for span in line['spans'] if span['text'].strip()]
    return {'media': media, 'pdf_width_mm': width_mm, 'pdf_height_mm': height_mm,
            'pdf_fonts': fonts, 'pdf_text_characters': len(text),
            'pdf_min_text_pt': min(sizes) if sizes else None}, issues


def build(root=ROOT):
    root = Path(root).resolve()
    rows = read_catalog(root)
    refs = {row['id']: row for row in rows if row['kind'] == 'reference'}
    target = root / 'figures/previews'
    target.mkdir(parents=True, exist_ok=True)
    figures, unrendered, stale = [], [], []
    escape = html.escape
    def href(value):
        if value.startswith('ref:'):
            ref, _, anchor = value[4:].partition('#')
            return refs[ref]['source_ref'] + ('#' + anchor if anchor else '')
        if value.startswith(('https://', 'http://')) or Path(value).is_absolute():
            return value
        path, _, anchor = value.partition('#')
        return os.path.relpath(root / path, target) + ('#' + anchor if anchor else '')
    def link(value, label):
        return f"<a href='{escape(href(value))}'>{escape(label)}</a>" if value else ''
    kinds = {'figure': '完整 Figure', 'panel': '单面板与模块内图形', 'analysis': '分析模块', 'reference': '外部参考'}
    tasks = sorted({task for row in rows for task in row['task'].split(';')})
    lines = ["<!doctype html><html lang='zh'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>分析与绘图模板库</title>",
             "<style>body{font:16px sans-serif;max-width:1180px;margin:auto;padding:28px;color:#263445;background:#fafbfc}img{max-width:100%;height:auto}.recipe{margin:24px 0;padding:22px;background:white;border:1px solid #dce2e8;border-radius:8px}p,li{line-height:1.6}code{overflow-wrap:anywhere}input,select{font:inherit;padding:8px;margin:6px 12px 6px 0}input{width:min(90%,500px)}.meta{color:#536277;font-size:14px}.status{padding:8px 12px;background:#f0f5f6}.stale{background:#fff1d9;color:#714800}details{border-top:1px solid #eee;padding-top:12px}summary{cursor:pointer;font-weight:bold}figure{margin:16px 0}.filters{position:sticky;top:0;background:#fafbfc;border-bottom:1px solid #dde4e8;padding:10px 0;z-index:1}[hidden]{display:none!important}</style>",
             "<h1>分析与绘图模板库</h1><p>按科学问题找到分析、输入协议和图形。先看完整 Figure 的证据组织，再按需要展开实现。目录登记、自动规格核验和人工视觉审阅分别记录。</p>",
             f"<p>{link('README.md','使用说明')} · {link('catalog.tsv','唯一目录')} · {link('analysis_capability_matrix.md','能力矩阵')}</p>",
             "<div class='filters' role='search'><label for='query'>问题或关键词</label><input id='query' type='search' placeholder='效应 区间 / motif / 成本 / 空间'>",
             "<label for='domain'>领域</label><select id='domain'><option value=''>全部</option><option value='biomedical'>医学生物与生物信息学</option><option value='ai'>计算机与 AI</option><option value='shared'>跨领域通用</option></select>",
             "<label for='kind'>类型</label><select id='kind'><option value=''>全部</option>" + ''.join(f"<option value='{key}'>{name}</option>" for key,name in kinds.items()) + "</select>",
             "<label for='task'>任务</label><select id='task'><option value=''>全部</option>" + ''.join(f"<option value='{escape(task)}'>{escape(task)}</option>" for task in tasks) + "</select><p id='match-count' aria-live='polite'></p></div>"]
    reference_group = False
    for row in sorted(rows, key=lambda row: (list(kinds).index(row['kind']), row['variant'] != 'public_complete_figure', row['id'])):
        if row['kind'] == 'reference' and not reference_group:
            lines.append("<details id='reference-group'><summary>外部参考：具体教程与资产（展开或直接搜索）</summary>")
            reference_group = True
        title = row['preview_title'] or row['family'] + ' / ' + row['variant']
        search = ' '.join(row[name] for name in SEARCH_FIELDS).casefold()
        status, note, record = row['execution_state'], '', None
        review = visual_review_status(root, row)
        if row['preview']:
            png = local_path(root, row['preview'])
            folder, pdf = png.parent, png.with_suffix('.pdf')
            try:
                receipt = check_receipt(root, row, folder)
                media, problems = inspect_media(png, pdf, receipt)
                if problems:
                    raise ValueError('；'.join(problems))
                status = 'COMPLETED'
                record = {'id': row['id'], 'family': row['family'], 'variant': row['variant'],
                          'kind': row['kind'], 'domain': row['domain'], 'task': row['task'],
                          'title': title, 'question': row['question'], 'analysis_step': row['analysis_step'],
                          'input_contract': row['input_contract'], 'analysis_ref': row['analysis_ref'],
                          'data_kind': row['preview_data_kind'], 'validation_state': row['validation_state'],
                          'execution_state': status, 'png': row['preview'], 'pdf': str(pdf.relative_to(root)),
                          'png_sha256': sha(png), 'pdf_sha256': sha(pdf),
                          'receipt_schema': receipt.get('receipt_schema', 'native-historical'),
                          'statistics_recomputed': receipt['statistics_recomputed'],
                          'analysis_status': receipt.get('parameters', {}).get('analysis_status', 'frozen_source_redraw'),
                          'visual_review': review, **media}
                figures.append(record)
            except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
                status, note = 'STALE', str(error)
                stale.append({'id': row['id'], 'kind': row['kind'], 'variant': row['variant'], 'preview': row['preview'], 'execution_state': status, 'reason': note})
        else:
            unrendered.append({name: row[name] for name in ('id','kind','family','variant','domain','task','question','analysis_ref','analysis_step','input_contract','entrypoint','validation_state','execution_state')})
        lines.append(f"<article class='recipe' id='{escape(row['id'])}' data-domain='{escape(row['domain'])}' data-kind='{escape(row['kind'])}' data-task='{escape(row['task'])}' data-search='{escape(search)}'>"
                     f"<h2>{escape(title)}</h2><p class='meta'>{escape(kinds[row['kind']])} · {escape(row['domain'])} · {escape(row['task'])}</p>"
                     f"<p><strong>科学问题：</strong>{escape(row['question'])}</p>"
                     f"<p><strong>分析步骤：</strong>{escape(row['analysis_step'])}</p>")
        status_class = 'status stale' if status == 'STALE' else 'status'
        lines.append(f"<p class='{status_class}'>状态：{escape(row['validation_state'])} / {escape(status)} {escape(note)}</p>")
        if row['visual_review']:
            lines.append(f"<p class='meta'>视觉审阅：{escape(review['status'])} · {escape(review['note'])} {link(row['visual_review'], '审阅记录')}</p>")
        if row['preview']:
            if local_path(root, row['preview']).is_file():
                lines.append(f"<figure><img loading='lazy' src='{escape(href(row['preview']))}' alt='{escape(title)}'><figcaption><p>{escape(row['preview_distribution'])}</p><p class='meta'>来源：{escape(row['preview_data_kind'])}</p>")
                if status == 'STALE':
                    lines.append("<p class='stale'>历史图件仅供查看；当前源码或输入与回执不一致，不能作为当前执行成功证据。</p>")
                lines.append(link(str(local_path(root,row['preview']).with_suffix('.pdf').relative_to(root)), '原生 PDF') + ' · ' + link(str((local_path(root,row['preview']).parent/'figure.json').relative_to(root)), '原始执行回执') + '</figcaption></figure>')
        elif row['kind'] in {'panel','figure'}:
            lines.append("<p>尚无执行预览；按输入协议完成分析及绘图后登记。</p>")
        lines.append("<details><summary>输入、实现与来源</summary>"
                     f"<p><strong>结果表：</strong><code>{escape(row['inputs'])}</code> {link(row['input_contract'],'详细输入协议')}</p>"
                     f"<p><strong>实现入口：</strong><code>{escape(row['entrypoint'])}</code></p>"
                     f"<p><strong>输入前提：</strong>{escape(row['prerequisites'])}</p>"
                     f"<p><strong>解释范围：</strong>{escape(row['limitations'])}</p>"
                     f"<p>{link(row['analysis_ref'],'上游分析')} · {link(row['method_ref'],'方法与学习依据')} · {link(row['source_ref'],'来源资料')}</p></details></article>")
    if reference_group:
        lines.append("</details>")
    lines.append(r"""<script>
const controls = ['query','domain','kind','task'].map(id => document.getElementById(id));
const cards = Array.from(document.querySelectorAll('.recipe'));
function filterTemplates() {
  const [query,domain,kind,task] = controls;
  const terms = query.value.toLocaleLowerCase().trim().split(/\s+/u).filter(Boolean);
  let shown = 0;
  let references = 0;
  for (const card of cards) {
    const domainMatch = !domain.value || card.dataset.domain === domain.value || card.dataset.domain === 'shared';
    const match = domainMatch && (!kind.value || card.dataset.kind === kind.value)
      && (!task.value || card.dataset.task.split(';').includes(task.value))
      && terms.every(term => card.dataset.search.includes(term));
    card.hidden = !match;
    if (match) { shown += 1; if (card.dataset.kind === 'reference') references += 1; }
  }
  const referenceGroup = document.getElementById('reference-group');
  if (referenceGroup) {
    referenceGroup.hidden = references === 0;
    if (query.value || kind.value === 'reference' || task.value) referenceGroup.open = references > 0;
  }
  document.getElementById('match-count').textContent = `显示 ${shown} / ${cards.length} 个条目`;
}
controls.forEach(control => control.addEventListener('input', filterTemplates));
filterTemplates();
</script></html>""")
    manifest = {'status': 'COMPLETED_WITH_STALE' if stale else 'COMPLETED', 'catalog_count': len(rows),
                'kind_counts': {kind: sum(row['kind'] == kind for row in rows) for kind in kinds},
                'figure_pairs': len(figures), 'public_figure_pairs': sum(row['variant'] == 'public_complete_figure' for row in figures),
                'stale_pairs': len(stale), 'stale_public_figures': sum(row['variant'] == 'public_complete_figure' for row in stale), 'figures': figures,
                'stale_previews': stale, 'unrendered_entries': unrendered}
    validation = {'status': 'PASS_WITH_STALE' if stale else 'PASS', 'figure_pairs': len(figures), 'stale_pairs': len(stale),
                  'receipt_hashes_checked': True, 'scientific_model_rerun': False,
                  'visual_reviews_passed': sum(row['visual_review']['status'] == 'PASS' for row in figures),
                  'visual_review_binding': 'review file SHA256 + PNG SHA256; PDF SHA256 when recorded',
                  'manual_visual_review': 'not_run_by_updater；自动规格通过不等同视觉或投稿通过'}
    # Derived navigation only; PNG/PDF/source tables/receipts remain byte-identical.
    (target / 'index.html').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    for filename, record in (('manifest.json', manifest), ('validation.json', validation)):
        (target / filename).write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    write_navigation(root)
    return manifest


if __name__ == '__main__':
    result = build()
    print(f"{result['status']}: {result['catalog_count']} entries; {result['figure_pairs']} valid preview pairs; {result['stale_pairs']} stale historical previews.")
