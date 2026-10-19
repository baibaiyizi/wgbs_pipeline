# 胰岛专题示例

科学问题是：营养感知、丙酮酸进入线粒体、分泌程序的表达差异，有多少伴随捕获细胞状态与测序深度变化？本例把上游冻结估计组织为原生图，不在绘图层重算评分、显著性或置信区间。

## 已执行的紧凑证据图

[示例图](result/plots/figure.png)由四个源表直接绘制，183×200 mm、Liberation Sans、最小7 pt；输出PDF、RGB PNG、同一绘制函数生成的4对原生单面板和输入/源码/字体/图件SHA256。每个原子面板与组合图实际比较坐标、物理轴尺寸、折线、散点、图像、条形及文字，并保存两端相同的数据几何签名。默认Ref/Treat为**合成接口fixture**，不代表真实生物学结果。自动几何检查与原生彩图人工检查已完成；本例主图也完成灰度和三类色觉模拟人工检查，见[result/00_audit/visual_review.json](result/00_audit/visual_review.json)；真实数据科学验证不由fixture通过替代。

| 面板 | 问题 | 上游表与尺度 |
|---|---|---|
| A | 生理程序的原始方向是否一致？ | `coupling_program_contrasts.tsv`；同一种受控score的case−control均值差 |
| B | 捕获状态构成是否不同？ | `coupling_cells.tsv`；各库已捕获细胞中的状态比例，非组织细胞质量 |
| C | 候选表达与检出是否一致？ | `coupling_gene_summary.tsv`；颜色=平均log1p表达，面积=真实检出率 |
| D | 状态与深度共同支持内的方向是否保留？ | `coupling_gene_contrasts.tsv`；raw/state_standardized/depth_supported检出率差，单位百分点 |

每个科学坐标单独标字母；C旁颜色尺只解释C的色值。组名从参数和表读取，不要求特定暴露或对照名称。多文库不会在绘图层静默合并，多个生物学样本应先进行样本级估计，并选择对应的[组成与状态模块](../../composition_state/README.md)。

使用已具备pandas、NumPy、Matplotlib、Pillow的Python环境：

```bash
python scripts/render_coupling.py --tables fixture --output result \
  --control Ref --case Treat --data-kind synthetic_fixture --stem figure
python -m pytest tests -q
```

命令在本示例目录执行；所有命令路径也可改成绝对路径，输入与输出不依赖仓库根目录。`scripts/make_fixture.py --output fixture`重建确定性合成表。项目只需复制`render_coupling.py`和`coupling_gene_sets.tsv`，将复制来源和SHA256记录在项目的`template_snapshot.tsv`；运行项目自己的副本，不实时导入中心模板。

程序化入口为`render_evidence(tables_dir, out_dir, control=..., case=..., cell_type="beta", program_ids=..., genes=..., stem="islet_coupling")`。项目默认文件名仍是`islet_coupling`；中心预览显式使用`stem="figure"`。输出位于`out_dir/{tables,plots}`，不修改输入表。`plots/<stem>.json`遵循中心库`figure-set-v1`，所有源表、生产器与输出路径相对`plots/`，由现有`find_template.check_receipt`验证；`tables/render_receipt.json`是同一个对象的逐字节副本，路径也以`plots/`为基准。固定紧凑显示范围最多8程序/14基因；完整32个公开MIA程序另由上游提供全量图，不依据本图方向筛选程序。

## 输入与方法边界

四表共有字段按上游接口保留：`variant`取`raw/state_standardized/depth_supported/within_cluster`；汇总行用`cluster=all`；`case/control`明示效应方向；每行保留`status`。绘图读取汇总行，不把簇内行重复累加。

- `coupling_program_contrasts.tsv`：`variant,cell_type,cluster,program_id,program_label,case,control,delta_mean_score,status`，可含`score_type`。小集合`mean_log1p_gene_summary`禁止混入受控score轴。
- `coupling_gene_summary.tsv`：`variant,cell_type,cluster,gene,condition,library_id,mean_log1p,detection_rate,status`。检出率必须在0–1；同一显示单元不得有多行。
- `coupling_gene_contrasts.tsv`：`variant,cell_type,cluster,gene,case,control,delta_detection_rate,status`。缺少支持或未测基因保持NA；不将NA补0，不将原始值冒充深度标准化值。
- `coupling_cells.tsv`：`cell_id,condition,library_id,cluster`，可含`cell_type,total_counts`。细胞身份键为`library_id+cell_id`。该图是一组一文库的描述模板，禁止绘图时混合多个文库；更多细胞不能创造动物层面的精度。

状态标准化、深度共同支持和程序评分必须由上游完成并记录权重、支持覆盖和基因覆盖。推荐明确比较raw、对称共同状态权重、状态×UMI层内共同支持三种估计；后两者改变描述对象，不能“校正”条件与文库完全重合造成的因果不可识别。上游应检验纯构成变化可被标准化消除、簇内变化被保留、无共同支持返回NA。这里不重新实现分析算法。

[生理基因集合](coupling_gene_sets.tsv)按“感知→MPC→PDH/PC→KATP/Ca→外排→激素加工”拆分，并增加身份、低表达背景和自噬上下文。集合是本示例根据机制问题组装的**预设表达集合**，不是文献原作者公布的MIA GP，也不是已验证的功能量表。少于4成员仅作平均表达摘要；Mpc1/Mpc2是基因对，Pcx是单基因，不伪装成受控程序score。

MIA公开GP应分别保留S6的27组和S8的5组编号，先匹配Ensembl ID，再审计符号映射和成员覆盖；至少4个可用成员且覆盖率≥50%才计算score，未达门槛记NA。MIA的scArches参考映射与简单质心相关是不同方法，不得混称。本例不下载atlas、不执行scArches。

来源与解释界限：[MIA原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC10513934/)用于程序与状态异质性背景；[MPC功能原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC5021712/)支持进一步用GSIS、OCR和KCl旁路区分代谢与分泌环节；[ATG7时程原文](https://pmc.ncbi.nlm.nih.gov/articles/PMC7322075/)说明干预时间和营养条件改变功能方向。静态Atg7 RNA不是自噬通量，转录score不是胰岛素分泌或代谢通量。

## 历史参考源码

`example_parameters.yml`仅为来源专题参数，不是完整可执行项目配置；`markers_flat.yml`可作为核心marker输入，自动标签仍需人工复核。`gene_sets.tsv`保留原始专题集合以核对来源，不作为本例紧凑图的生理模块定义；本例使用`coupling_gene_sets.tsv`。

`optional/`为velocity、通讯、GRN、富集及beta专题等来源扩展的参考源码档案。它们不被打包、导入或执行，仍依赖原专题上下文，**不是已迁移验证的可运行模块**；独立验证仍为`not_run`。来源项目的107图执行不能代替这些源码在本模板中的执行。本次只验证上面的紧凑图，不包装或声称复现整个档案。
