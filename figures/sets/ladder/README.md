# Ladder：工作负载、精度配置与性能支持范围

不同工作负载和数据精度下，实际加速与不支持范围是什么？

[查看完整 Figure](result/plots/figure.png) · [PDF](result/plots/figure.pdf) · [执行回执](result/plots/figure.json) · [来源与输入校验](data/provenance.json) · [视觉核验](result/plots/visual_review.json)

## 分析思路与面板关系

A 汇总六类模型的 14 个工作负载和全部 17 个实现/精度标签，色彩和数字均为同工作负载下相对 Welder 的加速比；B 沿相同列序比较 Ladder 默认精度与各工作负载已报告精度中的最高加速。

原始 0 标为 unsupported，缺少该配置为 unreported，二者分开显示。作者内部标签 Bitter 只在显示时规范为 Ladder，原始标签仍在源表。LLAMA2/BLOOM 是单 decoder layer 代理，不能用本图声称完整服务吞吐/延迟。B 的“best”是已报告配置中的最大值，不代表精度损失相同的公平优胜结论。没有重复计时来源，因此不增加误差条。

## 输入与复用

`measurements.csv`：model、workload、method_source、measurement、baseline_measurement、speedup、status、measurement_scope。prepare 用 ast.literal_eval 读取固定数据字面量，不执行作者 Python。作者 artifact README 的绝对单位描述与原文示例不同，本模板只使用无量纲比值。

`prepare.py` 负责下载和统计/整理，`run.py` 只读取冻结表并在同一原生画布绘制。每个 draw 函数接收 Axes；组合与导出单独完成。复制时复制整个 figures 模块，保持共享 helper、配置和本套 data，不复制单个 run.py。

## 运行

从任意启动目录执行（以下以工作区为例）：

```bash
# 使用已冻结小表，完全离线重画
python3 templates/figures/sets/ladder/run.py
# 显式从固定来源准备小表，再重画
python3 templates/figures/sets/ladder/run.py --prepare
# 将输出写到指定结果目录；不改变本套冻结输入
python3 templates/figures/sets/ladder/run.py --output /tmp/ladder-figure
```

默认写入本套 `result/tables/` 和 `result/plots/`；实际小表保存在 `data/`，随模板源码冻结。下载缓存按 repository、commit 和 URL 的联合身份隔离，并校验缓存 SHA256；离线重画同时核验数据表与 prepare/helper 源码签名。改变分析代码后需显式重新 prepare，旧源表会报 `STALE_INPUTS`。

## 阅读、提炼与边界

已读 [OSDI 2024 原文](https://www.usenix.org/system/files/osdi24-wang-lei.pdf) §5.2.1、Fig. 8 相关说明及单 decoder 层限制；核对[作者 Figure 8 artifact](https://github.com/tile-ai/Ladder/tree/cf8d30c2502a3694d30c4df33c2d8dcd1f13a5cd/artifact/Figure8)的 README、paper_result/data_a100.py 和 plot_figures.py，确认原脚本第 48 行基准为 Welder。

学习到的组织方法：模型与工作负载先形成公共列，完整支持矩阵和精度收益沿这些列对应。相较大量重复条形面板，这种表示能直接定位缺失组合、负收益和极端收益。使用作者冻结记录重画，没有编译、GPU 调优或重测。作者代码 MIT。

阅读日期：2026-10-16。精确源文件 URL、commit、字节数、许可状态及 SHA256 见 `data/provenance.json`。论文正文用于确认问题与解释边界，实际图形只从有来源的数值表生成。

## 执行状态

已实际完成公开输入准备、离线重画和 PNG 视觉检查。最终尺寸、实际最小字体、生产代码及数据 SHA256 见执行回执。技术完成对应本套明确范围，不代表完整重现原论文所有分析。
