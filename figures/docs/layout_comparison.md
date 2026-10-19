# 同一公开数据的版式对照

取临床样板中全部 13 个可估计研究的性别差异及原有 95% CI，换算为百分点；Pakistan 2 和 Uganda 1 无法估计，未放入这张单独效应图。完整临床 Figure 仍显示这两行及其状态。

| | 旧实现 | 当前实现 |
| --- | --- | --- |
| 实际尺寸 | 183 × 140 mm | 89 × 86.5 mm |
| 数据和区间 | 同一冻结表 | 完全相同 |
| 正文 / 刻度字体 | 8 / 7 pt | 8 / 7 pt |
| 布局 | 固定双栏画布 | 单栏宽度，高度随行数确定 |

该例画布面积减少约 70%，保留全部估计、区间、标签和次序；没有重算统计，也没有缩小字体。这个数值只描述本例，不能外推为所有图的改善幅度。浏览器可能把两张图各自放大到相近宽度，判断实际阅读尺寸请打开 PDF。

[旧版 PDF](../result/layout_comparison/before/figure.pdf) · [新版 PDF](../result/layout_comparison/after/figure.pdf) · [完整对照记录](../result/layout_comparison/comparison.json) · [共同源表](../result/layout_comparison/source.tsv)

旧实现取自记录中的 Git commit，临时检出后运行；现役库不保留旧代码或兼容入口。仅为旧实现注册机器已安装的同一 Liberation Sans 字体，未改变其布局逻辑。完整 Figure 的改进还包括共享行列、图例与面板间分析联系，见[临床样板](../sets/clinical/README.md)。

旧版：

![旧版固定画布](../result/layout_comparison/before/figure.png)

当前版：

![当前内容决定尺寸](../result/layout_comparison/after/figure.png)
