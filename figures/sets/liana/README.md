# 空间通讯：程序、细胞邻域与组织位置

问题：跨切片的空间配体–受体程序由哪些分子特征及细胞邻域支持，发生在组织何处？图组按“跨样本程序 → 特征与邻域 → 同一切片局部位置”组织。上方保留全部切片；下方三个空间面板共享 ACH0014 的全部通过过滤 spots 与坐标。

```bash
python figures/sets/liana/run.py
python figures/sets/liana/run.py --output /tmp/liana-figure
```

在复制后的 `figures` 模块根运行 `python sets/liana/run.py`。输入相对脚本定位；绘图离线读取 `data/`，只需 pandas、NumPy、Matplotlib 与模块的 figurekit，不下载、不重新拟合。源表与 PDF/PNG/回执分别写入 `result/tables/` 和 `result/plots/`。

实际完成：28 张切片、91,205 个通过过滤的 spots、819 个 LR 对；ACH0014 的三个空间面板共用 3,644 个 spots。[查看完整图](result/plots/figure.png)，[PDF](result/plots/figure.pdf)。最终画布 183 × 190 mm，文字最低 7 pt；导出几何检查及实际视觉检查已完成，记录绑定图像校验值。

## 分析与输入

- `factor_samples.tsv`：五因子在每张切片的平均载荷及作者分组。显示时每个因子除以该因子的最大切片均值；行内可比较、行间绝对量不可直接比较。
- `lr_loadings.tsv`：全部 LR 的 NMF 载荷，B 只显示预定 Factor 1 中载荷最高的 12 项；完整表保留。
- `ct_interactions.tsv`：跨切片的 MISTy 线性模型 t 值中位数。颜色饱和于 ±5；标点沿用作者 importance >1.645 且目标与预测类型 median gain_R² >0.05 的筛选，不表示校正后的显著性。
- `spatial_ACH0014.tsv`：同一切片中五因子分数及预定 FN1、SPP1 对 ITGA5/ITGB1 的空间余弦分数。切片内 spots 不当作独立供者。

上游环境与分支：

```bash
python -m venv .venv
.venv/bin/pip install liana==1.10.0 scanpy==1.12.4
.venv/bin/python figures/sets/liana/prepare.py --download
```

下载约 704 MB 数据包，按作者过滤和归一化，计算带宽 150、cutoff 0.1 的空间权重及 LR 余弦分数，保留至少 5 张切片出现的 LR；固定论文最终 5 因子，以 seed=1337、max_iter=400 重算 NMF；另以不含自身位置的空间权重重算线性 MISTy。当前 LIANA 的 `bivariate` / `LinearModel` 接口对应作者旧接口的同类分析，所有实际版本进入回执。未重跑 1–20 因子筛选、差异表达、富集、因果网络与实验验证；新拟合因子编号也不直接等同于原文因子编号。

`analysis_receipt.json` 在分析开始捕获 `prepare.py` SHA256，并在结束前复核；离线重画遇到源码变化会停止，图件回执也绑定原始分析回执文件。首次执行没有捕获源码身份，后续校验与元数据补充不能追溯证明旧源码；当前回执来自补齐源码记录后的完整重算。

`execution_receipt.json` 单独保留这一轮实际命令、显式线程环境、起止时间和日志摘要，注明启动上下文由实际工具调用在完成后补记，并绑定本轮分析回执；它不冒称由 `prepare.py` 自动捕获，也不代表后续重跑。

## 学到的分析与构图方法

阅读了 [LIANA+ 心脏案例正文、Fig. 5 和相关方法](https://doi.org/10.1038/s41556-024-01469-w)，以及 [作者 Kuppe 的 1、2、7 notebooks](https://github.com/saezlab/lianaplus_manuscript/tree/37c712d280ed4f6ef55cd17490366c2f062ee513/notebooks/kuppe)。关键是让跨样本程序、分子特征、细胞邻域和局部位置各回答一个具体问题；联合展示提供互补支持，但共定位本身仍只是一类间接证据。单张切片的空间图用于定位，不替代跨供者效应估计。

## 来源与许可

数据：[Figshare 26131789](https://figshare.com/articles/dataset/26131789) 的 `heart_visium.tar.xz`，CC BY 4.0；作者样本注释来自冻结 commit `37c712d280ed4f6ef55cd17490366c2f062ee513`。作者代码 GPL-3.0，衍生分析实现遵循该许可，全文见 `LICENSE.source`；数据和软件许可分别记录。
