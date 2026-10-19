# 已审计小表：输入与绘图记录

[中心目录](../README.md)按科学问题选实现；本页说明 [`scripts/plot_table.py`](../scripts/plot_table.py) 的七类小表接口。使用 NumPy、Pandas、Matplotlib 与其现有 Pillow 依赖；输入是分析流程已冻结的表，不在绘图时拟合模型或重算显著性。缺依赖报错，不自动安装。

| kind | 必需列 | 展示内容与输入边界 |
|---|---|---|
| effect | feature,effect | 按绝对效应取 `--top`（默认20），展示原效应与零线；不推算区间 |
| volcano | feature,effect,pvalue或padj | 显式选择P列及两种阈值；scope必须为 `condition_inference` 或 `cluster_marker`，资格由上游审查 |
| heatmap | feature,sample,value | 完整网格的冻结值；保留当前数值，不自动z-score或聚类；显示按feature/sample排序 |
| composition | sample,category,count | 非负整数count转换为样本内捕获比例；所有sample/category组合须齐全，零值显式填写 |
| embedding | point,x,y,group | 展示已有坐标，不计算嵌入；point全局唯一，group不超过20类 |
| enrichment | term,score,overlap | 按score取 `--top`，展示用户定义score；overlap须非负整数，点面积为 `15 + 6*sqrt(overlap)` |
| curve | series,x,y；可选lower,upper | 按series和连续x排序，显示冻结y及区间；series/x组合唯一，最多8个系列；lower/upper成对、有限，且 `lower <= y <= upper` |

本接口的composition接收count；中心其他composition模板可能接收冻结proportion。这里的enrichment接收自定义score，其他ORA图可能接收GeneRatio/Count。相似图名不意味着输入和统计含义可互换。

TSV每条记录的字段数必须与表头完全一致；多字段、缺字段与空白记录均报错，不允许Pandas隐式把首字段吞为索引或截断数据。

最多100000行；必需列名不能重复或空白，绘图值不能缺失、NaN或Inf，绘图键不能重复。完整原始表会原样保留到 `input.tsv`，额外列不参与本次画图。效应、火山、热图、富集、曲线必须给 `--value-label`；curve还须给 `--x-label` 和显式 `--scope descriptive|benchmark_summary`。curve提供区间时，`--interval-label`说明这些已存在的区间是什么；不把示意范围标成实测CI。线条、点形和文字共同区分系列。

## 从问题走到图形

例如“提高推理预算后，质量增加了多少”：先由评估流程冻结相同任务、模型版本、预算口径与评估单位下的结果，导出series/x/y及已有区间，再选择curve。图形可以显示质量与成本的关系；任务分母、失败处理和区间计算仍由原评估记录解释。缺少重复运行时不补造seed或误差条。

“哪些特征效应较大”选择effect；“哪些效应同时满足冻结统计阈值”选择volcano；“样本间哪些值呈共同模式”选择heatmap。图中的排序与显示子集要服务问题，不能替代原始全表。

```bash
python3 /path/to/templates/figures/scripts/plot_table.py curve \
  --input /project/result/quality_cost/tables/curve.tsv \
  --outdir /project/result/quality_cost/plots/curve \
  --title 'Accuracy across inference budgets' \
  --scope benchmark_summary \
  --x-label 'Token budget (tokens / task)' --value-label 'Accuracy (%)' \
  --interval-label 'Task bootstrap 95% CI'
```

上例区间标签只适用于上游确实完成相应估计的输入。输出目录必须不存在；尺寸默认160×110 mm，可用 `--width-mm` / `--height-mm` 调整；字体默认已安装的Liberation Sans，可用 `--font`更换。新文字缺字会阻止导出。

脚本从任意启动目录运行；未显式指定 `MPLCONFIGDIR` 时，使用脚本所属模块的 `.cache/matplotlib`，与中心其他绘图入口一致。复制到项目后使用项目自己的字体缓存，不修改全局缓存；缺少所选字体时直接报错。

## 产物与核验

每次输出 `figure.pdf`、RGB 300 dpi `figure.png`、完整原始 `input.tsv`、实际绘图 `source.tsv` 和 `figure.json`。source保留被显示的行；composition额外保存fraction，volcano额外保存neg_log10_p，curve保留真实排序及原有区间。

回执 `receipt_schema=table-figure-v1`：`status=COMPLETED`表示渲染完成，`statistics_recomputed=false`表示未重算推断；另有 `data_kind`、输入/显示表哈希、PDF/PNG哈希、脚本/字体哈希、字体路径、参数、DPI及依赖版本。`visual_review`和`scientific_validation`初始均为`NOT_CHECKED`。文件生成、目视可读和研究结论有效分别检查。

## 七套合成示例

```bash
python3 /path/to/templates/figures/run_table_examples.py --output /tmp/table-figure-demo
```

该命令创建七个 `table_<kind>/` 子目录，全部显式传入 `--data-kind synthetic_fixture`，图题包含Synthetic。curve的预算、准确率与范围均为手写演示值，不代表真实AI测量；其余示例同样不代表真实研究。默认输出到中心 `previews/`；已有同名子目录时停止，可用全新的 `--output` 重跑。显式 `--replace` 仅允许替换回执已确认的同名合成示例目录，不覆盖其他预览。

需要复杂图时继续从中心目录按输入契约选择成熟实现；热图聚类、PCA椭圆、空间配准等分析由对应模块完成。已有实现学习证据见 [Bizard/Matplotlib记录](../../../skills/sources/learning/20260917-agents-figures-pathways.json)，教程可读与复制许可分开核对。

## 组合图接口

`draw_table(table, args, ax, guides=False)`在调用者提供的Axes上绘制，返回实际显示表、图元与图例句柄；`render()`复用同一函数创建单图。显式width_mm/height_mm优先；缺省效应图采用89 mm宽、按行数确定高度，其余小表采用160 × 110 mm。字号在建图前设置，导出不缩小字体或自动裁切画布。
