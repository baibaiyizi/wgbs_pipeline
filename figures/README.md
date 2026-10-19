# SCI 分析与绘图模板库

从问题找到分析路线，再把已有结果组织为完整 Figure。自有代码统一在本库维护，日常入口是 [scientific-visualization](/home/h1028/skills/scientific-visualization/SKILL.md)。

## 查找与浏览

这一节的查询在中心模板库执行。项目副本只运行已选定的实现，不携带全库目录与图册生成器。

[中心统一目录](/home/h1028/workspace/templates/catalog.tsv)同时收录分析、单面板、完整 Figure 和外部参考；[中心图册](/home/h1028/workspace/templates/figures/previews/index.html)按领域、任务和类型筛选，展示实际执行状态。

```bash
python3 /path/to/templates/find_template.py --query '方法比较' --kind figure
python3 /path/to/templates/find_template.py --query '组成' --domain biomedical
python3 /path/to/templates/find_template.py --query '桑基' --kind reference --json
```

只读取命中条目的输入说明。已有结果表直接选图；需要上游分析时沿 `analysis_ref` 进入所属模块。外部图库可搜索到具体教程，但只有经过实际适配与运行的实现才计为自有模板。

## 完整 Figure 的使用

八套公开绘图样板在 `sets/`：临床分层、CellBench 方法比较、TCGA 注释矩阵、Mowgli 因子解释、CellRank 命运分析、LIANA 空间通讯、DIAMOND 评测和 Ladder 系统性能。每套 README 连接问题、分析、面板关系、来源及运行命令；是否实际完成以目录和回执为准。

三个分析模块提供从公开输入到完整 Figure 的实例：[单细胞组成与状态](../scrnaseq/composition_state/README.md)、[阶段转换响应](../integration/multistage_rnaseq/README.md#描述性阶段转换)、[RNA—蛋白效应](../integration/effect_level_multiomics/README.md)。分析在所属模块完成，共享绘图函数统一在 `scripts/`；目录同时登记两者，避免只记住一种画法却找不到它所需的分析。

```bash
python3 /path/to/templates/copy_template.py figures /path/to/project/figures
python3 /path/to/project/figures/sets/ladder/run.py --output /path/to/project/result/ladder
```

以整个 `figures` 模块为复制单元：八套样板共用 `scripts/figurekit.py`，项目运行自己的冻结副本。`data/` 保存可重画的小表；`.cache/` 是显式准备阶段的下载缓存；`result/tables` 和 `result/plots` 是实际运行产物。复制器排除缓存与结果，记录实际源码和输入 SHA 到 `template_snapshot.tsv`。默认绘图离线，不重新训练或下载。

离线重画需要 Python ≥3.11，以及 NumPy、pandas、Matplotlib、Pillow；本轮使用已有环境，没有为绘图增加新框架。重新准备或分析的专门依赖见各套 README 和分析回执。

## 单面板、组合和导出

通用小表见[小表接口](docs/table_inputs.md)，组学和机制图见[原生接口](docs/native_inputs.md)。

- Python：`draw_table(..., ax)`、`draw_panel(..., ax)`接收已有轴并返回图元、显示表或图例句柄；使用 GridSpec/SubFigure 组织完整图。
- R：`plot_*()`返回 ggplot 或 Heatmap 绘制对象；使用 patchwork/ComplexHeatmap 组合，再显式指定宽高导出。
- `figurekit.setup_style()`在建图前设置字号；`export_figure()`保留画布尺寸，检查可见文字，保存 PDF、RGB PNG 和源表/代码/依赖哈希。

面板之间共享相同含义的样本排序、单位、颜色和图例；尺寸依据内容分配。小效应图采用单栏，密集矩阵按行列留足文字空间，注释轨道与主矩阵对齐。复杂图的入口说明各面板分别回答什么，完整图围绕同一个主问题组织。

[中心库的同一公开数据前后对照](/home/h1028/workspace/templates/figures/docs/layout_comparison.md)保留 13 个研究的原始估计、区间和字体，将单图从固定双栏改为按内容确定尺寸。

绘图读取冻结结果；模型、区间和敏感性分析在准备阶段完成。既有 PFOS/GRCm39 原生示例的输入边界见其说明；不能从示例名称推断新项目的比较方向。

## 图册与验证

以下命令仅在中心库执行；项目复制时排除旧预览、中心图册生成器和库内测试。

```bash
python3 /path/to/templates/figures/scripts/update_previews.py
```

生成器从统一目录派生导航、能力矩阵和图册，不运行统计或绘图。源表、生产器或依赖变化时旧预览显示 `STALE`；旧文件和回执保持原样。新图以真实重画结果重新登记，不把源码审计当成执行。

导出自动检查与人工视觉审阅分别记录。最终尺寸检查阅读顺序、标签、编码、对齐及裁切；数据检查关注原值、分母、方向和缺测语义。独立单图与组合图应复用同一绘制函数并保持数值一致。

## 持续学习

学习成果进入[既有学习库](/home/h1028/workspace/sci_learning/README.md)的原卡及方法条目；可执行实现进入此处。先查已有模板，再沉淀新增的问题—面板关系、输入要求和失败条件。一次学习不新增一个 skill，也不为相同画法建立多份代码。
