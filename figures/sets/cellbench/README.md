# CellBench：性能、变异与计算代价

同一上游处理条件下，方法在不同基准数据集上的表现是否稳定，代价如何？

[查看完整 Figure](result/plots/figure.png) · [PDF](result/plots/figure.pdf) · [执行回执](result/plots/figure.json) · [来源与输入校验](data/provenance.json) · [视觉核验](result/plots/visual_review.json)

## 分析思路与面板关系

A 展示归一化的 silhouette，B 展示聚类 ARI，C 展示轨迹与已知轨迹的相关，D 展示整合后的细胞类型 silhouette。四块共享“数据集散点 → 中位数/IQR → 同行耗时”的阅读方式；不同指标保留各自尺度，不能互相排名。

归一化保留 no-imputation；下游任务固定 scran + no-imputation。包含该切片实际存在的全部方法与数据集。归一化切片的作者耗时均为 NA，图中明确标注，不借用其他处理配置补齐。IQR 描述跨数据集分布，不代表生物学置信区间。

## 输入与复用

`points.csv`：task、dataset、method、metric、score、time_seconds、upstream；每行是一个方法/基准数据集结果。`summary.csv`：median、q25/q75、n_datasets、median_seconds、n_timed。复用时先冻结同一上游配置和指标含义，再替换源表；勿将技术重复当成新数据集。

`prepare.py` 负责下载和统计/整理，`run.py` 只读取冻结表并在同一原生画布绘制。每个 draw 函数接收 Axes；组合与导出单独完成。复制时复制整个 figures 模块，保持共享 helper、配置和本套 data，不复制单个 run.py。

## 运行

从任意启动目录执行（以下以工作区为例）：

```bash
# 使用已冻结小表，完全离线重画
python3 templates/figures/sets/cellbench/run.py
# 显式从固定来源准备小表，再重画
python3 templates/figures/sets/cellbench/run.py --prepare
# 将输出写到指定结果目录；不改变本套冻结输入
python3 templates/figures/sets/cellbench/run.py --output /tmp/cellbench-figure
```

默认写入本套 `result/tables/` 和 `result/plots/`；实际小表保存在 `data/`，随模板源码冻结。下载缓存按 repository、commit 和 URL 的联合身份隔离，并校验缓存 SHA256；离线重画同时核验数据表与 prepare/helper 源码签名。改变分析代码后需显式重新 prepare，旧源表会报 `STALE_INPUTS`。

## 阅读、提炼与边界

[Nature Methods 原文](https://www.nature.com/articles/s41592-019-0425-8)的公开摘要、Fig. 2–6 任务说明、Supplementary Figs. 4–8 图注及数据/代码声明；正文和完整 Methods 受订阅限制，本次未完整阅读。实际阅读并核对[作者 plot_summary.R](https://github.com/LuyiTian/sc_mixology/blob/7d00ffb0bd043467f365a9358d7312f294f13c9f/script/manuscript_figure/plot_summary.R)中 DE_methods、regress_running_time、clustering、trajectory、integration、normalization 段，并解析八个 RDS。

学到的组织方法：性能、变异与速度应沿同一方法身份对应。作者的总览还含回归系数和可扩展性；本图选择更小的固定上游切片，用直接分布说明稳定性，没有宣称复现作者全部回归总览。

阅读日期：2026-10-16。精确源文件 URL、commit、字节数、许可状态及 SHA256 见 `data/provenance.json`。公开摘要、图注和作者源码用于确认问题与解释边界，实际图形只从有来源的数值表生成。

## 执行状态

已实际完成公开输入准备、离线重画和 PNG 视觉检查。最终尺寸、实际最小字体、生产代码及数据 SHA256 见执行回执。技术完成对应本套明确范围，不代表完整重现原论文所有分析。
