# Mowgli：共享潜在因子的富集证据

同一潜在因子的细胞类型基因集与开放染色质 motif 是否形成可解释的对应？

[查看完整 Figure](result/plots/figure.png) · [PDF](result/plots/figure.pdf) · [执行回执](result/plots/figure.json) · [来源与输入校验](data/provenance.json) · [视觉核验](result/plots/visual_review.json)

## 分析思路与面板关系

A 为作者四个因子（2、33、44、49）的 Azimuth 基因集；B 为同一四列的 MA 前缀 motif。每因子取调整 P 最小的三个条目，取并集后展示它们在所有四个因子的结果。列身份一致，读者能跨模态追踪同一个因子。

基因集使用作者 g:Profiler 的 Bonferroni 校正值；motif 保留作者 p.adjust。基因富集原表只包含已报告显著条目，未出现的单元保留缺失，不填成 P=1；motif 表中的非显著值仍展示并加灰环。没有重跑因子模型，也没有补造 RNA/ADT 权重或 TF 活性证据。

## 输入与复用

`gene_sets.csv`：feature、label、dimension、adjusted_p、precision、intersection、query_size、status。`motifs.csv`：feature、dimension、adjusted_p、fold_enrichment、observed、status。P 值不能解释为效应量。将模板用于新数据时，先计算并冻结完整富集表与背景定义。

`prepare.py` 负责下载和统计/整理，`run.py` 只读取冻结表并在同一原生画布绘制。每个 draw 函数接收 Axes；组合与导出单独完成。复制时复制整个 figures 模块，保持共享 helper、配置和本套 data，不复制单个 run.py。

## 运行

从任意启动目录执行（以下以工作区为例）：

```bash
# 使用已冻结小表，完全离线重画
python3 templates/figures/sets/mowgli/run.py
# 显式从固定来源准备小表，再重画
python3 templates/figures/sets/mowgli/run.py --prepare
# 将输出写到指定结果目录；不改变本套冻结输入
python3 templates/figures/sets/mowgli/run.py --output /tmp/mowgli-figure
```

默认写入本套 `result/tables/` 和 `result/plots/`；实际小表保存在 `data/`，随模板源码冻结。下载缓存按 repository、commit 和 URL 的联合身份隔离，并校验缓存 SHA256；离线重画同时核验数据表与 prepare/helper 源码签名。改变分析代码后需显式重新 prepare，旧源表会报 `STALE_INPUTS`。

## 阅读、提炼与边界

已读 [Nature Communications 原文](https://www.nature.com/articles/s41467-023-43019-2) 的模型概览、TEA-seq interpretability/subpopulation 结果、Fig. 4–5 图注和 Methods 中 RNA/ATAC/ADT preprocessing、Gene set enrichment、Motif enrichment、Visualization 段。核对[作者 visualize_biology.py](https://github.com/cantinilab/mowgli_reproducibility/blob/af413dc6f208b28fb8fe1b34298403500b03234f/visualize/visualize_biology.py)的 enrichment 读取与 compact_plot，以及 enrich/enrichment.py。

关键方法条件：RNA 每因子取 150 个归一化权重最高基因；motif 来自 100 个最高权重 peak，背景为跨因子的 top-peak 并集。当前只重绘作者已有富集表，绘图可解释性不等于复现整个调控机制。复现仓库未声明许可，绘图代码由本库独立实现。

阅读日期：2026-10-16。精确源文件 URL、commit、字节数、许可状态及 SHA256 见 `data/provenance.json`。论文正文用于确认问题与解释边界，实际图形只从有来源的数值表生成。

## 执行状态

已实际完成公开输入准备、离线重画和 PNG 视觉检查。最终尺寸、实际最小字体、生产代码及数据 SHA256 见执行回执。技术完成对应本套明确范围，不代表完整重现原论文所有分析。
