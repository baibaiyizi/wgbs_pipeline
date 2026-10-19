#!/usr/bin/env python3
"""连续运行的生医例：重画冻结公开结果，不再次运行统计。"""
import json
import os
from pathlib import Path
import shutil
import sys

frozen=Path(os.environ["FROZEN_DIR"]).resolve(strict=True)
example=frozen/"scrnaseq/composition_state/continuous_example"
candidate=Path.cwd()
tables=candidate/"tables"; tables.mkdir(exist_ok=True)
expected=json.loads((example/"expected.json").read_text())
for name in expected["table_sha256"]:
    shutil.copy2(example/"tables"/name,tables/name)
sys.path.insert(0,str(frozen/"figures/scripts"))
from composition_state import render
cfg=json.loads((example/"config.json").read_text())
render(candidate,cfg)
(candidate/"report.md").write_text(
    "# Kang 配对组成与状态：冻结结果重画\n\n"
    "本次从已经完成的公开数据分析小表，在同一原生画布重画四个科学面板。"
    "组成使用 8 位供者；状态分析依细胞类型使用 5–8 个完整配对，巨核细胞因完整配对不足未拟合。"
    "展示基因和 ISG15/CD14 单核细胞实例沿用冻结配置。\n\n"
    "statistics_recomputed: false\n\n"
    "本次验证覆盖冻结输入复用、实际重画、图形输出及独立验收，不代表重新分析了原始单细胞矩阵。\n"
)
