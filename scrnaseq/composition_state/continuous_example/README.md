# 连续引擎的生医重画例

这个小任务验证连续引擎能读取真实公开分析的小表、执行现有共享绘图代码，并把 PDF、PNG 和说明交给独立检查器。上游的 EH2259 准备、配对组成和 pseudobulk 分析已在 [主模块](../README.md) 执行；本任务明确 `statistics_recomputed:false`。

启动项目根为整个 `templates` 仓库，任务文件为 `scrnaseq/composition_state/continuous_example/task.yaml`。七个输入文件保存冻结配置和六张小表；`expected.json` 固定来源分析回执、输入 SHA 与审核图的 PNG SHA。绘图代码直接从原 `figures/scripts` 和共享 profile 冻结，避免维护重复实现。任务使用环境中实际可用的 `python3`，需要 pandas、NumPy、Matplotlib、Pillow 与 PyMuPDF。

宿主设置 `FROZEN_DIR` 后，在候选根执行 `redraw.py`。它只复制冻结小表并调用现有原生绘图函数；检查器核对小表内容、真实 PDF/PNG、四面板声明、尺寸、实际最小字号、嵌入字体、生产器及参考几何。统计显著性和阳性数不作为运行完成门槛。模型正常退出或自报完成也不构成验收。

任务使用引擎默认 8 小时、20 次尝试上限，达到验收即结束；这份示例通常只需一次重画。实际引擎执行记录由引擎自己的运行目录保留，本目录不把本地脚本试跑冒充模型驱动的运行。
