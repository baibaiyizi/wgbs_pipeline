# Effect estimates

已使用指定中心 `plot_table.py effect` 入口，将当前 `input.tsv` 的五个合成效应绘制为单幅生医效应图。数据身份为 `synthetic_fixture`，横轴为 `log2 fold change`。图件与图源均在 [result/plots](result/plots/)。

- [PDF](result/plots/figure.pdf)；[300 dpi PNG](result/plots/figure.png)
- [原样输入](result/plots/input.tsv)；[实际绘图表](result/plots/source.tsv)
- [未修改的绘图源码](result/plots/code/scripts/plot_table.py)；[源码与依赖快照](result/plots/template_snapshot.tsv)
- [执行记录与规则版本](result/plots/provenance.json)；[渲染回执](result/plots/figure.json)
- [数据及点位核对](result/plots/data_checks.json)；[验收结果](result/plots/qa/summary.json)；[实际视觉检查](result/plots/qa/visual_review.csv)

五行全部保留，仅按中心入口的规则排序，未改变数值、正负方向或重算统计。输入只有 `feature,effect` 两列，没有区间；该入口也不绘制区间，因此没有误差线。比较组、实验单位和样本量未提供，不据此作真实生医推断。

中心入口要求合成数据标题含 `synthetic`；首行保留 `Effect estimates`，第二行添加 `synthetic_fixture`。这项显示选择未改动模板或全局配置。图为 89 × 50.5 mm，PDF 字体已嵌入，实际最小字号为 7 pt。

数据核对 21 项通过，图形验证器技术检查与直接目视检查通过；已查看 PNG、PDF 渲染图，以及灰度和三种色觉模拟。验证器自身的 8 项回归检查通过。检查由当前主 agent 完成，没有委派或独立科学审稿。渲染回执保留生成时的 `NOT_CHECKED` 状态，后续验收以 `qa/summary.json` 和视觉记录为准。

初次生产使用中心入口，原命令及环境见执行记录。保留的本地源码和依赖可离线重画到当前工作区内一个尚不存在的目录：

```bash
bash result/plots/replay.sh "$PWD/result/replay"
```

当前任务已完成；仅为合成表绘图验收，不代表真实研究结果或投稿就绪。没有联网，所有新增文件均在当前临时工作目录内。
