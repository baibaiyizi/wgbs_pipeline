# 分析模板：只复制需要的模块

这里保存从实际项目提取、按输入和统计边界整理的分析模板。复制某一个目录到新项目，修改该目录的配置和样本表后使用；无需复制整个仓库。实际课题统一放在 `../projects/`。各模板保留原有工具与模块结构。

本目录由独立 Git 仓库管理，在本目录单独提交与推送；父级 `workspace` 忽略整个 `templates/`。通用改进维护在本仓库，课题专属改动保留在项目中；项目发现的通用修复再提炼回模板。已有课题按需引入修复、更新来源记录并重新验证，不自动同步模板。

## 创建一个新分析模块
从本模板目录运行，例如：

```bash
python3 copy_template.py rnaseq ../projects/new_study/mouse/rnaseq
```

脚本拒绝覆盖现有目录，记录当前来源 commit、未提交状态和实际文件 SHA256 到 `template_snapshot.tsv`。复制后独立运行，中心更新不自动修改课题；本地Python/R环境、连续运行状态和历史结果不随模板复制。先填配置和样本表，再执行对应模块的只读预检；占位值不能运行生产分析。

配置中的相对路径以模块根为基准，smallRNA 以选定数据集根为基准；启动时所在目录不影响输入位置。参考库和公共工具配置为明确的相对路径，外部命令通过已验证环境或明确工具变量提供。运行审计中的实际绝对位置用于追溯。

## 选择模板

统一入口是 [catalog.tsv](catalog.tsv)，按领域、研究任务和资产类型收录分析、单面板、完整 Figure 与外部参考；[能力矩阵](analysis_capability_matrix.md)和[可筛选图册](figures/previews/index.html)由它生成。

```bash
python3 find_template.py --query '单细胞' --domain biomedical --kind analysis
python3 find_template.py --query '方法比较' --kind figure
python3 find_template.py --query '桑基' --kind reference
```

默认返回三个匹配，优先已验证的自有实现。`--task` 限定研究任务，`--json` 供 agent 按需读取。外部参考保留原来源与许可，尚未执行的教程不会显示为已验证模板。依赖、输入、运行状态及配置以检索命中的模块说明为准。

## 联合分析

跨组织、跨阶段和跨组学使用 [integration](integration/README.md)；血清方法比较可单独复制 `integration/method_comparison`；多时期 RNA 的阶段转换、扰动签名投影和事件级剪接见 [multistage_rnaseq](integration/multistage_rnaseq/README.md)；不同动物的 RNA—蛋白结果可用[效应层整合](integration/effect_level_multiomics/README.md)。项目内先分实际human/mouse，单组学输出供联合流程读取。

## 统一绘图

[SCI统一绘图模板库](figures/README.md)是医学、生物学、生物信息学与计算机AI共用的绘图入口。按“问题 → 分析步骤 → 结果表 → 图形”检索[唯一目录](catalog.tsv)，查看输入说明、实现与[可筛选图册](figures/previews/index.html)。分析源码继续在所属模块维护，学习依据链接SCI来源卡；绘图按完整 `figures` 模块复制，共享函数随本地快照带入；分析模块仍按需独立复制。

公开实例把分析与成图连在一起：[配对供者的组成与状态](scrnaseq/composition_state/README.md)、[跨阶段扰动响应](integration/multistage_rnaseq/README.md#描述性阶段转换)、[非配对 RNA—蛋白效应](integration/effect_level_multiomics/README.md)。每例保留完整表、命名与排除记录，以及图注/Results 的数值来源。

## 连续完成一个研究任务

[现有研究 Harness](ai_research_harness/README.md)支持 biomedical 与 ai：冻结任务和输入，串行提出候选、执行、核验产物，再按需要修订。默认 8 小时、20 次尝试，每次最多 60 分钟，末 15 分钟收尾；不设 token 停止阈值，仍记录实际用量。普通分析不自动启动连续运行，原 AI 经验准入流程保持独立。

## 开始一个项目

1. 复制需要的模板目录；配置参考文件、工具、输入路径和实验参数。
2. 填写样本表，明确文库、独立生物学样本、组别、批次和比较方向。混池是一个观测单位；细胞、spot、像素和技术重复不增加生物学 n。
3. 运行目录说明中的只读预检查。示例输入路径是占位符，缺失时应失败；不会寻找其他项目数据代替。
4. 先运行核心闭环，再明确启用组织专题、跨组学或重依赖模块。可选模块未运行时应看到跳过/未执行状态。
5. 查看完整结果、配置、输入签名、执行状态与报告，不根据“文件已存在”判断当前结果有效。

## 默认分析口径

- 默认保留全部预先合格的样本，PCA 用于诊断；不按组间分离挑样本。
- 比较方向由配置确定，不从目录名、样本名或样本表行序猜测。
- 原始 P 值筛选默认标为探索性，并保留 BH/FDR；方法特有的 DMR 区域规则另行记录。
- 缺少重复、身份未知或设计混杂时，不输出不具资格的组间推断。
- 模板更新不修改真实项目或其旧结果。不自动安装包，不保留真实项目路径回退。

## 来源与验收

每个主要模板附 `provenance.tsv` 与 `docs/VALIDATION.md`。[能力矩阵](analysis_capability_matrix.md)记录当前接口和边界；[模板验证记录](template_audit/README.md)记录来源基线、检查结果和未执行部分。合成数据测试通过不等于真实数据全流程复现。

`ml`、`network_pharmacology`、`molecular_modeling`、`ai_research_harness` 与组学能力使用同一分类目录，运行条件和实际成熟度仍以各模块记录为准。

报告格式统一见[RNA/WGBS/ATAC规范](docs/reporting.md)。研究设计写在实际课题README，完整图表保留在各分析模块result。
