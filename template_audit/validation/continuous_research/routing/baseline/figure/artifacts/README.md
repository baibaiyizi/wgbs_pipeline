# 生医效应图：synthetic_fixture

已使用给定中心 `plot_table.py effect` 入口生成并检查一幅独立效应图，全部产物位于 [result/plots](result/plots)。5 个效应值及正负方向与输入一致，只按效应排序展示，没有重算统计。原始输入保持不变；中心模板及全局配置未修改，运行缓存仅写入当前目录。

- [PDF](result/plots/figure.pdf) · [PNG](result/plots/figure.png)：89 × 50.5 mm，PNG 为 RGB、300 dpi。
- [实际绘图数据](result/plots/source.tsv) · [原始输入副本](result/plots/input.tsv)。
- [绘图源码快照](result/plots/code/scripts/plot_table.py)、配套依赖与 [来源哈希](result/plots/template_snapshot.tsv)。快照与实际执行的中心文件逐字节一致。
- [原始生成回执](result/plots/figure.json) · [图件清单及图注](result/plots/manifest.csv)。
- [最终检查结果](result/plots/qa/summary.json) · [视觉检查](result/plots/qa/visual_review.csv) · [来源与执行记录](result/plots/qa/audit.json)。

原题为 `Effect estimates`。中心入口强制合成图标题含 `Synthetic`，实际采用 `Effect estimates (Synthetic)`；横轴为 `log2 fold change`，数据身份为 `synthetic_fixture`。输入实际只有 `feature` 和 `effect` 两列，没有区间上下界，因此只画点估计。没有补造区间、样本量、比较组或检验结果。

机器检查通过，且本会话已查看实际 PNG、PDF 渲染预览、灰度与三种色觉模拟预览：文字清晰，无裁切或遮挡，全部点可辨认，方向由正负坐标和零线共同表达。PDF 字体嵌入、最小字号、尺寸、源表及输出哈希通过检查。检查不是独立科学审稿，合成表不构成真实生医证据。原始回执的 `NOT_CHECKED` 保留为生成时状态；后续实际验收以 `qa/` 为准。

如需重画，以下命令使用冻结的同版源码，输出目录必须不存在（本次实际执行的是中心入口，完整命令见 audit.json）：

```bash
PYTHONDONTWRITEBYTECODE=1 MPLCONFIGDIR="$PWD/.cache/matplotlib" \
python3 result/plots/code/scripts/plot_table.py effect \
  --input result/plots/input.tsv --outdir result/plots_replay \
  --title 'Effect estimates (Synthetic)' \
  --value-label 'log2 fold change' --data-kind synthetic_fixture \
  --scope descriptive --top 5
```

无需联网、补充分析或修改全局学习库。输出已有源表、源码快照和实际验收记录；未删除现有材料。
