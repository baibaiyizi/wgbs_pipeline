# 造血身份、伪时间与命运概率

问题：从已知 HSC 起点出发，状态排序是否与不同终末命运的概率分布相接？完整图依次显示细胞身份、DPT、四条命运概率、细胞类型均值及沿伪时间的描述性均值趋势。A–F 共享同一 UMAP 坐标并显示全部细胞。它适合有可靠起点、连续状态和已解释终末态的数据。

```bash
python figures/sets/cellrank/run.py
python figures/sets/cellrank/run.py --output /tmp/cellrank-figure
```

在复制后的 `figures` 模块根运行 `python sets/cellrank/run.py`。入口以脚本位置解析输入，启动目录不影响结果。离线绘图只需要 pandas、NumPy、Matplotlib 及模块共用的 figurekit；输出在 `result/tables/`、`result/plots/`。

实际完成：24,440 个细胞、9 类细胞、6 个宏态及 4 个终末态。命运概率行和最大误差为 1.69×10⁻⁸。[查看完整图](result/plots/figure.png)，[PDF](result/plots/figure.pdf)。最终画布 183 × 220 mm，最低字级 7 pt。20 个区间均有真实观察，合计仍为 24,440 个细胞。

## 分析与输入

`data/cells.tsv.gz` 是逐细胞冻结表，含唯一 cell_id、作者细胞类型、重算 UMAP、DPT 和四条命运概率。`analysis_receipt.json` 记录源对象、实际执行的 `prepare.py` SHA256、软件版本和参数；源码身份在分析开始捕获、结束复核。`summarize.py` 从冻结逐细胞表计算 20 个固定等宽 DPT 区间内的命运均值，源表为 `dpt_binned_fates.tsv`，每个区间保留真实细胞数；`summary_receipt.json` 绑定逐细胞表、派生源码和汇总表 SHA256。G 使用既有细胞类型均值并核对冻结逐细胞表。H 的线色沿用 A 的细胞类型图例，不额外重复图例；它描述不同状态混合后的平均概率，不表示个体细胞的实际时间轨迹，不计算 CI 或 GAM。终末态由作者解释后的宏态指定；状态概率不表示单细胞谱系追踪的实验频率，细胞数量也不作为独立供者数。

完整上游分支单独运行：

```bash
conda create -n cellrank-figure --override-channels -c conda-forge python=3.13 petsc4py slepc4py pip
conda run -n cellrank-figure pip install cellrank==2.3.3
conda run -n cellrank-figure python figures/sets/cellrank/prepare.py --download
```

下载约 1.27 GB 的公开预处理对象到 `.cache`，使用已提供 MultiVI 潜在空间重算邻居、UMAP、15 个 diffusion components、DPT（6 DC）、soft PseudotimeKernel、6 个 GPCCA 宏态和命运概率。稀疏 Schur 依赖 PETSc/SLEPc，缺失时停止，避免转为巨大稠密矩阵。命运概率使用 SciPy GMRES（tol=1e-10，单进程）求解；比作者 tol=1e-7 更严格的容差用于满足行和数值检查。每次分析均完整重算；`dpt.h5ad` 仅作为审计对象写出，不作为续跑输入。MultiVI 训练、RNA velocity 对照、基因趋势 GAM 和原文统计比较均不在本样板分支。

重画前会比对分析与汇总源码 SHA256；不一致便停止，重新导出不能替代重新分析。图件回执同时绑定两个原始分析/汇总回执文件。首次执行没有捕获分析源码身份，随后仅补充过校验与回执字段；当前回执由补齐源码记录后的完整重算产生，未向旧回执追填执行身份。

`execution_receipt.json` 单独保留这一轮实际命令、显式线程环境、起止时间和日志摘要，注明启动上下文由实际工具调用在完成后补记，并绑定本轮分析回执；它不冒称由 `prepare.py` 自动捕获，也不代表后续重跑。

## 学到的分析与构图方法

阅读了 [CellRank 2 正文的造血结果、Fig. 2 / Extended Data Fig. 3 及对应方法](https://doi.org/10.1038/s41592-024-02303-9)，以及 [作者 DPT notebook](https://github.com/theislab/cellrank2_reproducibility/blob/8020e797c0afcde5ba9b8c2f0182b1c25d56f11f/notebooks/pseudotime_kernel/hematopoiesis/dpt.ipynb)。先给出身份，再给方向依据，最后给各分支概率，使读者能逐个对照同一细胞群；四个命运面板共用 0–1 色标。没有把 UMAP 箭头当成真实细胞运动，也没有用概率热图代替起点和终末态的生物学解释。

作者 notebook 以 `X_diffmap[:, 5]` 的 HSC 最大值定根；这里明确记录零起始列号，避免正文“第五分量”的表述与实际代码产生隐式差异。使用固定随机种子和当前记录的软件环境，结果属于公开预处理对象上的分支重算，不保证逐像素复制原文。

## 来源与许可

数据：[Figshare 23739102](https://figshare.com/articles/dataset/23739102)，CC BY 4.0；代码参照版本 `8020e797c0afcde5ba9b8c2f0182b1c25d56f11f`，BSD-3-Clause，许可全文见 `LICENSE.source`。数据来自作者公开的造血预处理对象，转用时保留论文及数据引用。
