# TCGA：共享样本顺序的多模态 OncoPrint

同一患者的变异、表达、甲基化及临床注释如何相互对应？

[查看完整 Figure](result/plots/figure.png) · [PDF](result/plots/figure.pdf) · [执行回执](result/plots/figure.json) · [来源与输入校验](data/provenance.json) · [视觉核验](result/plots/visual_review.json)

## 分析思路与面板关系

全部使用 Marsilea 发布的 23 个 TCGA 乳腺癌样本子集。A 将 13 个基因的事件按样本对齐，顶部临床突变数和组织学作为辅助轨道；B 为三个基因的 mRNA Z-score；C 为两个原始探针的甲基化 β 值。所有轨道共用一次冻结的患者排序。

一个单元的多个事件分条显示，条带面积不代表发生比例。driver/passenger 保留区分；amp_rec 与 Amplification、sv_rec 与 sv 分别归为同类，原始名称仍在源表。灰底表示输入表没有该事件，不推断基因完全正常。本例是精选子集的描述展示，不能估计总体患病风险或机制效应。

## 输入与复用

`events.csv`：sample、track、event、event_class。`samples.csv`：患者 ID、原始临床注释、position。`genes.csv`：gene、position、samples_with_event。`mrna_exp.csv` / `methyl_exp.csv`：feature、sample、value。跨层必须一一核对样本，表达与甲基化使用独立色标。

`prepare.py` 负责下载和统计/整理，`run.py` 只读取冻结表并在同一原生画布绘制。每个 draw 函数接收 Axes；组合与导出单独完成。复制时复制整个 figures 模块，保持共享 helper、配置和本套 data，不复制单个 run.py。

## 运行

从任意启动目录执行（以下以工作区为例）：

```bash
# 使用已冻结小表，完全离线重画
python3 templates/figures/sets/tcga/run.py
# 显式从固定来源准备小表，再重画
python3 templates/figures/sets/tcga/run.py --prepare
# 将输出写到指定结果目录；不改变本套冻结输入
python3 templates/figures/sets/tcga/run.py --output /tmp/tcga-figure
```

默认写入本套 `result/tables/` 和 `result/plots/`；实际小表保存在 `data/`，随模板源码冻结。下载缓存按 repository、commit 和 URL 的联合身份隔离，并校验缓存 SHA256；离线重画同时核验数据表与 prepare/helper 源码签名。改变分析代码后需显式重新 prepare，旧源表会报 `STALE_INPUTS`。

## 阅读、提炼与边界

已读 [Marsilea / Genome Biology 正文](https://link.springer.com/article/10.1186/s13059-024-03469-3) Background、Results、Fig. 1 和 Fig. 2 图注及 OncoPrint 段；已读[作者 OncoPrint 示例](https://github.com/Marsilea-viz/marsilea/blob/05620dbe94415dddf3cc8d4abf7e4408deadbbe2/docs/examples/Gallery/plot_oncoprint.py)与 dataset.py，逐个核对四份实际数据文件。

沉淀的方法是先确定中心矩阵与患者身份，再添加共享顺序的注释和其他分子层。当前实现直接使用现有 Matplotlib 原生画布，未添加 Marsilea 依赖。作者代码 MIT；marsilea-data 的独立数据许可未声明，来源记作公开 TCGA/cBioPortal 教学子集。

阅读日期：2026-10-16。精确源文件 URL、commit、字节数、许可状态及 SHA256 见 `data/provenance.json`。论文正文用于确认问题与解释边界，实际图形只从有来源的数值表生成。

## 执行状态

已实际完成公开输入准备、离线重画和 PNG 视觉检查。最终尺寸、实际最小字体、生产代码及数据 SHA256 见执行回执。技术完成对应本套明确范围，不代表完整重现原论文所有分析。
