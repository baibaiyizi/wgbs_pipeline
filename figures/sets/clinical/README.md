# 临床与公共健康：估计、亚组和敏感性

接受率的跨研究差异，与亚组对比和汇总方式是否一致？

[查看完整 Figure](result/plots/figure.png) · [PDF](result/plots/figure.pdf) · [执行回执](result/plots/figure.json) · [来源与输入校验](data/provenance.json) · [视觉核验](result/plots/visual_review.json)

## 分析思路与面板关系

A 为 15 个公开调查样本的加权接受率及 95% 聚类稳健 CI，样本量在独立文字列；B 与 A 共用研究行序，展示未调整的男性减女性风险差；C 使用 13 个 LMIC 研究，比较等研究权重、等国家权重和逐一剔除研究。

保留作者权重与抽样 cluster；缺少 cluster 的受访者按独立 ID 处理，整项缺失的权重取 1。WLS 使用 CR1 小样本修正及 G−1 自由度的 t 区间。Pakistan 2 无性别记录、Uganda 1 全为女性，差值不可估计并在图上保留。B 是清楚标明的新描述性对比，不是调整后的性别因果效应。

## 输入与复用

`acceptance.csv` / `gender_difference.csv`：study、estimate、lower、upper、n、clusters、status。`sensitivity.csv` 另含 variant、left_out。概率和风险差在源表中均为 0–1 单位，绘制时转为百分比/百分点。输入必须保留权重和抽样设计；不要套用未加权二项式 CI。

`prepare.py` 负责下载和统计/整理，`run.py` 只读取冻结表并在同一原生画布绘制。每个 draw 函数接收 Axes；组合与导出单独完成。复制时复制整个 figures 模块，保持共享 helper、配置和本套 data，不复制单个 run.py。

## 运行

从任意启动目录执行（以下以工作区为例）：

```bash
# 使用已冻结小表，完全离线重画
python3 templates/figures/sets/clinical/run.py
# 显式从固定来源准备小表，再重画
python3 templates/figures/sets/clinical/run.py --prepare
# 将输出写到指定结果目录；不改变本套冻结输入
python3 templates/figures/sets/clinical/run.py --output /tmp/clinical-figure
```

默认写入本套 `result/tables/` 和 `result/plots/`；实际小表保存在 `data/`，随模板源码冻结。下载缓存按 repository、commit 和 URL 的联合身份隔离，并校验缓存 SHA256；离线重画同时核验数据表与 prepare/helper 源码签名。改变分析代码后需显式重新 prepare，旧源表会报 `STALE_INPUTS`。

## 阅读、提炼与边界

已读 [Nature Medicine 原文](https://www.nature.com/articles/s41591-021-01454-y) Results 的主结果、Fig. 1 图注、Statistical analysis、Data availability，以及 Extended Data Fig. 2 说明；已核对[作者 2_tables.Rmd](https://github.com/wzb-ipi/covid_vaccines_nmed/blob/d71e2f5120bf43c83d802d9472f5b06e394a8909/2_tables.Rmd)的 study_weighting/lm_helper、样本权重准备、主结果和 aggregation/leave-out 段。

本次重算得到等研究 80.2534%（74.9311–85.5758%）、等国家 80.7869%（74.4736–87.1003%），与论文按一位小数报告的 80.3%（74.9–85.6%）和 80.8%（74.5–87.1%）一致。原文声明清理后的去标识数据可供任何用途；原始国家数据清理没有重跑。

阅读日期：2026-10-16。精确源文件 URL、commit、字节数、许可状态及 SHA256 见 `data/provenance.json`。论文正文用于确认问题与解释边界，实际图形只从有来源的数值表生成。

## 执行状态

已实际完成公开输入准备、离线重画和 PNG 视觉检查。最终尺寸、实际最小字体、生产代码及数据 SHA256 见执行回执。技术完成对应本套明确范围，不代表完整重现原论文所有分析。
