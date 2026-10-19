# 原生组学与机制绘图接口

本页对应目录中的原生R/Python变体，按`family`定位。输入为已完成分析的TSV；源码不估计新的组间效应或显著性。零值、缺测、比较方向和单位在准备源表时明确。原生默认配色及部分图内文字仍沿用PFOS示例，专用限制逐项列出。

## 调用与产物

`scripts/render.py`所有图型必需`--kind / --input / --output / --value-label`，可加`--profile`指定项目配置。`scripts/dense_recipes.py`必需`--kind / --input / --output`，calibration另需`--tests`。`scripts/mechanism_recipes.py`必需`--kind / --input / --output / --data-kind`，drivers和reactions另需`--secondary`；`--data-kind`取`real_PFOS_source / real_project_source / public_source / synthetic_example`。后两脚本读取本地`config/figure_style.json`，当前没有`--profile`选项。

Python的`draw_panel(frame, kind, value_label, ax, guides=False)`可在组合图的已有轴上绘制；返回图元与图例句柄。`draw()`负责独立画布，导出阶段保持尺寸与字级。

Python命令以`--output`为目录，写入`figure.pdf`、`figure.png`、`source.tsv`和`figure.json`；存在辅助表时同时保存其副本。回执记录实际输入、脚本、profile及输出SHA。机制回执另记`publication_figure_gate: not_run`。

R的`entrypoint`表示函数调用，不是可以直接执行的CLI。先`source()`，再传数据框；函数返回 ggplot 或 ComplexHeatmap 对象，组合和导出由调用者决定。例如：

```r
source("/path/to/figures/scripts/recipes.R")
data <- read.delim("/path/to/frozen_ora.tsv", check.names = FALSE)
p <- plot_ora(data)
pfos_save(p, "/path/to/new_output/figure.pdf", width_mm = 183, height_mm = 120)
```

`pfos_save()`按显式width_mm/height_mm保存PDF/PNG；批量示例生产器`scripts/render_examples.R`另外保存来源与hash回执，单独调用函数不自动建立该回执。可在`source()`后用`pfos_set_profile("/path/to/project_profile.json")`加载项目配置。Python/R示例均使用本地style依赖，复制时保留`scripts/`与`config/`相对关系。

<a id="volcano"></a>
## volcano：冻结证据分类

- 入口：`render.py --kind volcano`，内部`draw(frame, "volcano", value_label)`。
- 必需列：`feature,effect,pvalue,evidence`；`feature`唯一，P在[0,1]，`evidence`仅接受`robust / exploratory / not_sig`。
- 颜色表示效应符号，形状沿用上游证据分类；P=0仅为绘图取可表示的最小正值，源表保持原样。图例和纵轴固定为PFOS/WT方向与nominal P，并把robust解释为BH+FC支持，须与源表语义一致。不同P类型或条件需在项目副本适配，不能仅改`--value-label`。

<a id="ora_dot"></a>
## ora_dot：命中比例、数量与P

- Python：`render.py --kind ora`；R：`plot_ora(data)`。
- 必需列：`term,count,query_size,pvalue`；term唯一，query_size>0，0≤count≤query_size，P在[0,1]。
- 横轴为count/query_size，点面积表示count，色为已有nominal P的−log10，固定0–10并标上端饱和。不会计算ORA或补背景；已有调整P不能沿用当前nominal P标签。

<a id="marker_dot"></a>
## marker_dot：表达与检出率

- Python：`render.py --kind marker`；必需`gene,group,fraction,value`，也接受`feature`替代gene。基因×group唯一，fraction在[0,1]，仅容忍并夹紧1e−12以内浮点误差。
- R：`plot_marker(data)`；列名必须是gene，group须已登记在profile的clusters中。
- 点面积为检出比例，颜色为已算好的marker z-score，范围±2.5。Python颜色标签来自`--value-label`，R固定为within-gene cluster z-score。该图描述群注释，不提供供体级条件检验。

<a id="effect"></a>
## effect：已有有符号效应与区间

- 目录入口：`render.py --kind effect`。R源码另有`plot_effect(data, value_label)`，尚未作为独立已执行变体登记。
- 必需列：`feature,effect`，feature唯一；`lower,upper`同时存在时绘制已有区间。
- 效应单位由`--value-label`或R的value_label说明，零线和方向颜色固定。该变体适合以0为无效值的有符号尺度；HR/OR等比值应使用已正确转换且明确标注的尺度或另行适配。程序不计算CI，也不替代调用者核对区间上下界。展示临床/Meta结果前须已有合格的上游估计。

<a id="effect_heatmap"></a>
## effect_heatmap：已有标准化值

- 入口：`render.py --kind heatmap`。
- 必需列：`feature,sample,value`，feature×sample唯一；sample按首次出现顺序排列，未出现的矩阵单元保持缺测。
- 不重新z-score；当前色阶是row-z的±2.5。此原生变体仍为`source_audited / not_run`，未登记执行预览。

<a id="embedding"></a>
## embedding：已有投影坐标

- 入口：`render.py --kind embedding`。
- 必需列：`x,y,group`；坐标已由上游计算，group需在本地profile类别色中登记，或具有可识别的条件前缀。
- 图不重新计算嵌入；轴标题为Embedding 1/2，不可直接当空间组织坐标。此原生变体仍为`source_audited / not_run`。

<a id="composition"></a>
## composition：已冻结捕获比例

- 入口：`render.py --kind composition`。
- 必需列：`library_id,cell_type,proportion`，library_id×cell_type唯一；必须有完整网格，各库比例和为1。
- cell_type在profile中登记；排序按library_id的下划线前缀匹配group，现有示例使用WT/PFOS。输入须自行保证每项比例合法，缺格或NA会报错。该接口读取比例；从sample/category/count开始的任务用[小表接口](table_inputs.md)。

<a id="program_matrix"></a>
## program_matrix：程序×文库×细胞类型

- Python：`render.py --kind evidence_matrix`；必需`feature,library_id,condition,cell_type,value`，feature×library_id×cell_type唯一，condition及cell_type在profile登记。
- R：`plot_program_matrix(data, captured)`；data列相同。captured另有`library_id,cell_type`与以下一种计数列：`cells / n_cells / count / captured_cells`。每个显示组合必须能匹配真实计数；调用者核对唯一性及非负计数。
- value为已算好的module-wise z，范围±2.5；R使用ComplexHeatmap添加真实捕获细胞数。这些源表示例每条件一文库，仅描述性定位；样本单位及推断范围写入配套图注。

<a id="program_nes"></a>
## program_nes：跨背景排序富集

- 入口：`dense_recipes.py --kind program_nes`；函数`plot_program_evidence_matrix(data)`。
- 必需列：`context,collection,pathway,NES,padj_context_collection`，前三列组合唯一，context在profile登记。
- 整图最多40个集合—pathway组合，集合在冻结顺序中连续；超出须由上游明示显示子集或拆页。NES色阶±3，圈表示已有padj_context_collection<0.05；其输入检验族为context×collection，写在图注与源表说明。输入检验族必须与此一致，绘图不重算GSEA或BH。

<a id="calibration"></a>
## calibration：冻结零分布

- 入口：`dense_recipes.py --kind calibration --tests tests.tsv`；函数`plot_background_calibration(null, tests)`。
- `--input`必需`permutation,test,count`，permutation×test唯一；tests必需`test,observed,empirical_p,B,seed`，test唯一。
- 当前test名称仅接受`Open-Up / Closed-Down / Concordant`；每个test的null行数须等于B。原始统计须已核对完整合格背景、有效经验P与计数；绘图展示已有结果，不生成置换样本或P值。

<a id="locus"></a>
## locus：共同参考坐标多轨

- 入口：`dense_recipes.py --kind locus`；函数`plot_shared_locus_tracks(data)`。
- 必需列：`gene_id,symbol,assay,chr,start,end,effect,unit,direction`；start≤end，同一gene_id只对应一个chr，每个locus×assay只用一种unit。
- assay仅接受`WGBS / ATAC / RNA`，direction仅接受`positive / negative / zero`。当前轴文字固定`GRCm39 coordinate`，只能直接展示已统一的小鼠GRCm39坐标；其他参考须适配并核验。该图保留各层单位，不把同坐标解释为配对或因果。

<a id="violin"></a>
## violin：观测分布与中位数

- 入口：R的`plot_violin(data, group_colors, value_label)`。
- 必需列：`category,group,value`；value为numeric，category/group无缺失；group_colors是覆盖全部group的命名颜色向量。
- 图内计算密度、中位数及Q1–Q3描述摘要；无组间检验。透明填色、无轮廓/箱体，点为中位数，细线为IQR。低样本量的实际观测应另以合适点图呈现，IQR不能标为CI。

<a id="program_driver"></a>
## program_driver：程序成员周转

- 入口：`mechanism_recipes.py --kind drivers --secondary pairs.tsv --data-kind ...`；函数`drivers(data, secondary)`。
- 主表必需`pathway,context,gene,log2fc,leading_edge,NES`，pathway×context×gene唯一，一图仅一个pathway，最多24个gene；leading_edge为0/1/缺测，同一context的NES一致。
- 辅表必需`context_a,context_b,jaccard,shared_n,universe_n`；Jaccard在[0,1]，背景及计数由上游提供。可选comparison加到标题。
- 展示子集不改变全程序检验背景；独立context之间不作纵向推断。该变体为内部探索共享画布，正式Figure完整验收未执行。

<a id="regulatory_bridge"></a>
## regulatory_bridge：分层调控证据

- 入口：`mechanism_recipes.py --kind regulatory --data-kind ...`；函数`regulatory(data)`。
- 必需列：`edge_id,tf,target,motif_label,methylation_qualified,tf_activity_delta,target_rna_log2fc,motif_deviation_delta,methylation_delta`；edge_id唯一，最多24条边。
- methylation_qualified的true/1表示合格，其他值按不合格处理；不合格行的methylation_delta必须缺测。可选comparison加到标题。
- 四层独立尺度；RNA派生TF分数与target RNA同属一个模态，motif偏差不是结合测量。图中箭头表示输入先验关系，当前为内部探索预览。

<a id="cpg_fate"></a>
## cpg_fate：逐CpG比例与覆盖

- 入口：`mechanism_recipes.py --kind cpg --data-kind ...`；函数`cpg(data)`。
- 必需列：`locus_id,context,sample_id,condition,chr,position,methylated_reads,total_reads`；locus_id×context×sample_id×chr×position唯一，一图一个locus_id与chr，最多500个位置。
- read计数为非负整数且methylated_reads≤total_reads，两列同时有值或同时缺测。图内计算计数比例，0覆盖显示缺测；覆盖1–9以×标记。
- 可选`genome_build,candidate_symbol,source_mincov`控制标签说明，源表须自行保证统一参考和1-based坐标。CpG列是类别间隔；当前页脚声明各阶段来自不同个体，纵向设计需适配。该图不判断甲基化继承，仍属内部探索预览。

<a id="metabolic_reaction"></a>
## metabolic_reaction：有来源的反应图

- 入口：`mechanism_recipes.py --kind reactions --secondary edges.tsv --data-kind ...`；函数`reactions(data, secondary)`。
- 节点表必需`node_id,label,x,y,measurement_state,effect`；node_id唯一，坐标完整。measurement_state取`measured_level1 / candidate_level2 / unmeasured / biochemical_assay`；unmeasured的effect必须缺测。
- 边表必需`source,target,label,edge_type,source_url`；端点必须存在，source_url非空。可选`reversible,curvature,label_dx,label_dy`控制双向箭头与文字位置；节点可选`comparison,effect_legend`说明效应。
- 布局由输入明确给出；身份级别、反应出处与效应量纲须在上游核验。箭头表示来源反应，不是测量通量；RNA效应不等同酶活。当前为内部探索预览。
