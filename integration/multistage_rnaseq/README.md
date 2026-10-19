# 多时期 RNA：扰动参照、剪接事件与阶段转换


本模板包含三个独立入口，均复制到项目本地运行。真实干预签名投影到本项目各时期的完整差异排序，同坐标剪接事件跨期对齐，描述性阶段转换比较固定阶段顺序的表达响应。三个入口分别回答对应问题。

## 描述性阶段转换

科学问题是“处理如何改变正常阶段转换”。输入为长表 `feature_id/sample_id/stage/condition/tpm`、独立样本表及固定程序成员表。配置文件中的相对路径以本模块根目录为基准，启动目录不影响输入。

```bash
# 首次显式下载和解析公开作者表；核对固定 SHA256。
bash examples/public_stage/run_example.sh
# 自己的数据：修改配置中的三个表、来源元数据、阶段顺序和输出目录。
python3 scripts/stage_response.py run --config config/stage_response_public.json
# 只从冻结结果表重画，不重算统计，也不联网。
python3 scripts/stage_response.py render --config config/stage_response_public.json
python3 -m unittest discover -s tests -v
```

先计算每文库 `log2(TPM+1)`，再按阶段×条件平均；后期减前期给出转换，DKO 减 Ctrl 给出阶段效应。转换差仅为描述性量，`interaction_status=not_reported`，不由 TPM 重建标准误、区间或交互 P 值。重复基因×样本、缺少观测、负值、组别冲突直接报错；rep 标签不用于配对。

公开示例来自 [Maeda 等的作者补表](https://www.nature.com/articles/s41594-026-01811-w)：只读取 Supplementary Table 5 的 A:M 和 Table 1 的 A:B，忽略右侧独立排序的显著基因列表。源表有 24,412 个表达行，其中 27 个 Gene 值已经被 Excel 保存成日期；无法确认其身份，全部排除出主效应表、图和程序匹配。完整原行与排除原因保留，不能猜测恢复 March/Sept 基因名。主分析包含 24,385 个唯一命名基因，12 个文库；Table 1 的 `minor` 明确规范为 `Minor`。

四面板依次展示两段转换平面、两个胚胎阶段的 DKO−Ctrl 效应，以及六个展示基因×12 文库的原尺度热图。每程序按对照两段转换绝对幅度最大值选前两名，平分按标识排序；可用成员不足时少展示，不补造。英文图注、Results 的每个数字均有行级来源。实际输出见 [公开示例结果](examples/public_stage/result/README.md)。

绘图仅调用中心 `figures/scripts/stage_effect.py` 与现有主题，在同一原生画布生成 183 mm PDF、300 dpi PNG 和 `figure-set-v1` 回执。复制到项目时同时冻结整套 `figures` 模块，并把配置 `figure_scripts` 指向项目本地副本；不依赖中心实时更新。依赖为 Python、pandas、numpy、openpyxl、matplotlib 和公开下载所用 curl。

运行先在受管理的同级候选目录完成全部产物，成功后替换目标，普通失败保留原结果并清理候选。独立 `render` 核对当前配置、实际分析输入（含来源元数据）、分析入口源码和冻结结果表的 SHA256，改变后报告 `STALE_OUTPUTS`。本入口源码包含分析与成图调度，修改它需重新 `run`；中心独立图型函数及主题可更新后只 `render`，新依赖签名进入回执，新媒体的视觉状态重新置为未审阅。

## 真实扰动签名

```bash
Rscript scripts/perturbation_signatures.R \
  --ranked stage_MO_minus_MY.tsv --vst vst_matrix.tsv --samples samples.tsv \
  --obox-signatures obox_signatures.tsv --pabpn-effects pabpn1_effects.tsv \
  --output result/perturbation_signatures
```

`ranked`必须保留各时期全部可排序基因及`gene_id/gene_symbol/stat/log2FC/padj`；`samples`给出`sample_id/stage/age_group`。签名包含`signature_id/source_stage/direction/gene_symbol`。默认以OBOX作者定义的4个有方向集合为参照，在六时期构成24项计划检验；映射小于10个基因的集合标为NT，不能写成阴性。BH校正保留全部计划检验数。大集合允许至5000成员；实际映射及排除原因留表。

PABPN1输入为公开FPKM组均值构成的效应量，主分析伪计数1，敏感性伪计数0.1，并要求至少一组均值≥1。它只与阶段匹配的项目效应描述性比较，不从外部处理矩阵编造差异P值或FDR。公开数据准备脚本位于`scripts/prepare_perturbation_references.py`；下载与解析留存原始文件、URL及hash。

输出包括完整富集检验、全部leading edge、明确选取的展示成员、逐文库表达、PABPN1效应一致性、英文PDF/PNG及输入签名。图上的一致性表示表达响应相似，不能据此推断本项目发生了相同的基因敲除或同一分子机制。

## 同坐标剪接事件

当前模板把不同阶段的 rMATS 结果按完整事件坐标对齐，并输出逐文库 PSI、原始阶段内 P/FDR、读段支持和可选的真实 Sashimi 图。它不重新拟合 rMATS，也不制造年龄×时期交互显著性。

复制 `scripts/splicing_trajectories.R` 与两张配置表到项目本地后运行：

```bash
Rscript scripts/splicing_trajectories.R \
  --config-dir config/splicing \
  --rnaseq-root /path/to/stage/rnaseq \
  --output result/splicing_trajectories
```

`analysis.tsv` 定义时期顺序、统一比较方向、JC/JCEC范围和 Sashimi 容器；`events.tsv` 为每个事件提供类型、完整坐标及代表性 Sashimi 时期。项目必须从各时期 `run_metadata.tsv` 恢复 b1/b2，不能按文件名推断方向。

主要产物为：

- `event_stage_summary.tsv`：所有阶段、事件和计数模式的标准长表；
- `cross_stage_event_recurrence.tsv`：按完整坐标形成的跨期复现表；
- `target_event_psi_long.tsv` 与 `target_event_read_support.tsv`：保留 NA 位置的逐文库数据；
- `target_event_stage_statistics.tsv`：保留原始精确 P/FDR 和统一方向的 ΔPSI；
- 英文 PSI PDF/PNG，以及在 BAM、BAI、contig 与执行器均满足时生成的真实 Sashimi PDF/PNG。

图中只显示 `* / ** / *** / ns`，精确数值留在源表。Sashimi 是位点读段支持图，不是额外统计检验。`examples/splicing/run_example.sh` 验证方向反转、完整坐标防碰撞、PSI NA 保留以及缺少 BAM 时的诚实状态。


## 复用与验收

统一合成示例入口为`bash run_examples.sh`，路径按脚本位置解析，启动目录不影响输入。

- [扰动示例](examples/perturbation/)与[剪接示例](examples/splicing/)使用明确标注的合成输入，验证计算接口和边界行为；不代表上游论文被独立复现。
- 实际项目运行必须另核对输入、物种、比较方向、库顺序和来源，记录自己的运行凭据与源表。
- `template_snapshot.tsv`冻结本模板的源码；项目的同名快照记录实际复制的文件及hash。项目运行不引用中心模板实时源码。
- 图内使用英文，星号对应明确的原检验/校正范围，精确数值保留在表中；未检验和未显著分别显示。
