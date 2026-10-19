# DIAMOND：任务分布、稳健汇总与性能轮廓

平均分提高是否掩盖跨任务及训练运行之间的差异？

[查看完整 Figure](result/plots/figure.png) · [PDF](result/plots/figure.pdf) · [执行回执](result/plots/figure.json) · [来源与输入校验](data/provenance.json) · [视觉核验](result/plots/visual_review.json)

## 分析思路与面板关系

A 保留 26 个游戏各 5 次作者运行的全部分数，并标出游戏均值；B 展示 mean 和 IQM；C 展示达到不同标准化分数阈值的运行比例；D 展示论文中六种方法的已报告均值。四个面板依次回答分布、稳健汇总、达标范围和已有比较。

使用论文 Table 1 的随机/人类分数计算 (score−random)/(human−random)，不截断原始值。5000 次分层 bootstrap 在每个固定游戏内独立重采样 5 次运行，seed=20261016，目标是固定 26 游戏上的运行不确定性。其他基线仅有论文汇总值，不复制均值制造重复或 CI。A 的 symlog 轴含线性零点邻域（linthresh=0.03），原始数值保留。

## 输入与复用

`runs.csv`：game、run_index、score、random_score、human_score、human_normalized。数组位置只叫 run_index，不冒充原作者训练 seed。`summary.csv` / `profile.csv`：估计和 95% 区间。`baselines.csv`：方法、论文均值及运行级可用状态；`paper_table.csv` 保留提取的 Table 1。

`prepare.py` 负责下载和统计/整理，`run.py` 只读取冻结表并在同一原生画布绘制。每个 draw 函数接收 Axes；组合与导出单独完成。复制时复制整个 figures 模块，保持共享 helper、配置和本套 data，不复制单个 run.py。

## 运行

从任意启动目录执行（以下以工作区为例）：

```bash
# 使用已冻结小表，完全离线重画
python3 templates/figures/sets/diamond/run.py
# 显式从固定来源准备小表，再重画
python3 templates/figures/sets/diamond/run.py --prepare
# 将输出写到指定结果目录；不改变本套冻结输入
python3 templates/figures/sets/diamond/run.py --output /tmp/diamond-figure
```

默认写入本套 `result/tables/` 和 `result/plots/`；实际小表保存在 `data/`，随模板源码冻结。下载缓存按 repository、commit 和 URL 的联合身份隔离，并校验缓存 SHA256；离线重画同时核验数据表与 prepare/helper 源码签名。改变分析代码后需显式重新 prepare，旧源表会报 `STALE_INPUTS`。

## 阅读、提炼与边界

已读 [DIAMOND 原文](https://arxiv.org/html/2405.12399v1) §4.1–4.2、Table 1、Fig. 2 图注、Appendix H 与 Fig. 6，以及作者 README 的 Results 段和完整 DIAMOND.json。

本次直接计算 mean=1.459024、IQM=0.640787，与论文三位小数 1.459 和 0.641 一致。学到的组织方法是把“单值排名”展开为运行分布、稳健指标和性能轮廓；这些仍围绕同一组任务，而不是并排添加无关图。没有训练模型或重新运行 Atari 环境。代码 MIT，论文版本 CC-BY-4.0。

阅读日期：2026-10-16。精确源文件 URL、commit、字节数、许可状态及 SHA256 见 `data/provenance.json`。论文正文用于确认问题与解释边界，实际图形只从有来源的数值表生成。

## 执行状态

已实际完成公开输入准备、离线重画和 PNG 视觉检查。最终尺寸、实际最小字体、生产代码及数据 SHA256 见执行回执。技术完成对应本套明确范围，不代表完整重现原论文所有分析。
