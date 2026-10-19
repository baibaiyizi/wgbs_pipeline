# 非配对 RNA—蛋白效应层整合

从两个单组学已完成的结果表回答“同一组织、同一方向的 RNA 与蛋白效应是否一致”。样本来自不同动物时，以唯一实体匹配连接效应摘要，不能把样本名或组均值变成配对数据。

```bash
# 显式下载冻结公开处理表、核对 SHA256，执行并生成图文。
bash examples/public_aorta/run_example.sh
# 实际输入由配置指定；相对路径基于本模块根。
python3 scripts/effect_integration.py run --config config/public_aorta.json
# 只从既有冻结小表成图，不联网、不重算统计。
python3 scripts/effect_integration.py render --config config/public_aorta.json
python3 -m unittest discover -s tests -v
```

每个模态表最少包含 `feature_id/gene_symbol/effect/fdr/measurement_status/test_status`；`source_row` 可保留作者原表行号。`measurement_status` 为 `detected` 或 `not_detected`，`test_status` 为 `tested` 或 `not_tested`。未检验允许保留作者给出的描述性效应，但不能附 FDR；未检出不填零效应。真实缺失保持缺失。组织、物种、年龄比较、方向、模型和分馏统一记录于配置，不重复填满每行。默认 FDR 阈值 0.05。

组织、方向或年龄比较冲突会阻断；蛋白分馏必须符合配置的预定问题。完整作者表作为背景。唯一且无歧义的 symbol 才进入主比较；所有多对一、多 symbol、缺失及单层实体保留在 `entity_audit.tsv`。不按最小 P、最大效应或行顺序择一。蛋白组 ID（如 `Q8BG07|Q8BG07-2`）保持一个实体。

`direction_class` 区分同向正、同向负、反向和含精确零；`support_class` 单独记录双层、仅 RNA、仅蛋白、均不满足阈值及未检验。不显著不等于不变。没有标准误和置信区间时不画推算区间，不计算个体相关 P 或“解耦显著性”。

公开示例使用 [PMID 39353907 的主动脉数据](https://www.nature.com/articles/s41467-024-52845-x)和[作者完整下载表](https://aging-proteomics.info/downloads.php)：RNA 来自另一些主动脉动物，蛋白为 whole-tissue lysate（WTL）。网页表头写 `6 vs 30mo`，出版社补表 5 的明确对比及 Aebp1 正效应锚点表明实际为 30 月减 6 月，保留原符号。RNA 的 `Ensembl gene name` 实际是 symbol，没有稳定 Ensembl ID；`feature_id` 使用明确的冻结来源行号，未冒充稳定基因编号。

三面板把来源覆盖、全体共同实体效应平面和至多八个最大绝对效应展示候选连接起来。绘图在 183 mm 原生画布完成，使用中心 `figures/scripts/effect_multiomics.py` 和既有主题。PDF、PNG、回执、完整结果、逐实体排除表、中文说明、英文图注及 Results 见 [公开运行结果](examples/public_aorta/result/README.md)，逐数值来源在 `tables/claim_result_map.tsv`。此示例是作者处理表再分析，不等同于原始数据独立复现。

生成的图注、Results 和结果说明按本次配置中的组织、比较、方向、FDR 阈值、模型、分馏以及实际展示数成文。来源特定的配对、方向核验和列名解释仅在来源元数据明确提供相应字段时附加，不沿用公开主动脉示例的事实。

依赖为 Python、pandas、numpy、openpyxl、matplotlib 和 curl。项目应复制本模块及冻结的 `figures` 模块，配置中的 `figure_scripts` 指向项目本地副本，来源记录随输入保留。

运行先写入受管理的同级临时候选目录，全部分析和成图成功后才替换目标结果；普通失败保留原有效结果并清理候选。`render` 核对当前配置、实际分析输入（含来源元数据）、分析入口源码及冻结结果表的 SHA256，改变后报告 `STALE_OUTPUTS`。修改本分析入口需重新 `run`；独立中心图型函数和主题可更新后只 `render`，新绘图依赖签名进入回执。重画会撤销旧媒体的视觉检查状态，需再次实际看图。
