# 模板检查与历史验收

当前模板目录为 `rnaseq`、`wgbs`、`atac`、`scrnaseq`、`smallrnaseq`、`metabolomics`、`spatial_transcriptomics` 等，使用方法见[模板总入口](../README.md)。

```bash
# 从 templates 目录运行，核验当前 Shell / R / Rmd / Python 语法
python3 template_audit/verify_templates.py
```

结果写入 [current_syntax.json](current_syntax.json)，仅证明所列源码语法通过。真实数据重跑、合成输入闭环、输入资格和生产完成状态分别记录，不能互相替代。

2026-09-29 的来源基线、预存修改核验、旧源码检查与验收记录保留于 [history/20260929](history/20260929/)。其中绝对路径表示当时位置，不是当前入口或运行依赖。各模块 `provenance.tsv` 同样记录提取时的来源，不能当作当前复制版本签名。

smallRNA 现采用 2026-10-11 新版 PANDORA 的本地冻结实现；当前验证见其 [VALIDATION.md](../smallrnaseq/docs/VALIDATION.md)，不能沿用旧编号模块的验收结论。

其他模板的具体重放方法和生产上游 `not_run` 边界，仍以各模块 README、VALIDATION 和 [能力矩阵](../analysis_capability_matrix.md) 为准。原有小数据证据保留于 [validation](validation/)。

SCI规则、学习索引及绘图实现入口的当前核验见 [SCI路由核验](validation/sci_routing_review.md)：按日期记录实际安装指纹、自动检查与调用演练，明确区分配置验收、运行权限和真实科研验证。


## 当前连续研究与公开分析（2026-10-17）

[统一目录](../catalog.tsv)现有920条：21个分析模块、44个单面板、16个完整Figure、839条外部参考。新增三条公开数据分析与三幅完整Figure，目录可按组成与状态、阶段转换、RNA蛋白直接检索。原8套公开Figure及24张STALE历史预览保留，旧回执未改写。

SCI规则按任务选择读取范围；连续研究复用现有Harness，默认一个任务8小时、20次尝试，无token停止阈值，记录真实用量。8个自动科研仓库的学习结论进入既有学习库，未增加skill或第二套知识库。源码阅读与本地机制验收分别记录。

具体执行、独立审查、模型用量与限制见[本轮验收](validation/continuous_research/README.md)。以下章节保留各次历史范围和数量。

## 统一目录与公开 Figure（2026-10-16）

[统一目录](../catalog.tsv)现有 914 条：18 个分析模块、44 个单面板能力、13 个完整 Figure、839 条外部参考；136 个绘图相关源码文件已明确所属能力。中文问题可直接检索，命令行与图册使用同一目录。

新增 8 套公开完整 Figure（6 生医、2 AI），均完成实际运行、来源核验、最终 PNG 视觉检查，以及独立项目的禁网离线复跑；8 套复跑 PNG 均与中心图逐字节一致。68 项相关 Python 测试通过，R 的原生对象组合也已实际检查。独立审查发现的缓存、来源绑定、绘图接口与裁切问题已修复；CellRank 和 LIANA 使用最终代码完整重算。24 张历史预览保留 STALE，不改写旧回执。

详见[总验收](validation/figure_library_consolidation.json)、[复制复跑](validation/figure_copy_replay.json)、[目录核验](validation/catalog_unification.json)及[同数据版式对照](../figures/docs/layout_comparison.md)。本次执行范围以各套 README 和回执为准；未重跑真实课题数据或全部原论文实验。

## 首轮统一科研绘图库（2026-10-16，整合前验收）

[统一入口](../figures/README.md)将问题、分析来源、输入协议与绘图实现连接到同一目录；26项实现、24组预览，其中7组合成示例，2项原生变体仍未运行。新增示例已执行并目视检查，组成与AI曲线在独立项目副本中重放成功；原有图件及历史回执保留。52项输入/工具测试、22项目录与图件测试、15项SCI配置测试通过；独立审查确认两项输入/图册问题已修复。具体命令、哈希及未验证范围见[验证记录](validation/figure_unification.json)。
