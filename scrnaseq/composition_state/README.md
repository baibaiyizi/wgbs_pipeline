# 配对供者的细胞组成与细胞状态

本模块回答：同一批供者在两个条件下，捕获组成是否变化，细胞类型内部的表达是否变化？输入是已经冻结注释的原始整数 counts 汇总，入口独立于上级 FASTQ/单文库流程，不会把混样文库当作独立供者。

## 运行与环境

Python ≥3.11，依赖见 `requirements.txt`；本次实际验证环境为 Python 3.13、PyDESeq2 0.5.4。R 需要 SingleCellExperiment、Matrix（准备阶段）及 speckle、limma、statmod（分析阶段）。可使用模块内隔离 `.venv` 与 `.r-library`，不修改原项目环境。

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements.txt
mkdir -p .r-library
Rscript -e 'BiocManager::install("speckle", lib=".r-library", ask=FALSE, update=FALSE)'
.venv/bin/python run.py prepare-kang
.venv/bin/python run.py analyze --config config/kang.json --output examples/kang/result
.venv/bin/python run.py plot --output examples/kang/result
.venv/bin/python run.py verify --output examples/kang/result
.venv/bin/python -m unittest discover -s tests -v
```

分析拒绝覆盖已有输出；准备阶段拒绝覆盖已有数据目录。相对输入路径基于配置文件所在目录。复制到项目时同时复制整个 `figures` 模块并调整 `figure_library`，项目只使用自己的冻结源码。`plot` 只读取现有表，不重新运行模型；参数 `--figure-library` 用于明确指定项目绘图库，不搜索其它工作区路径。`plot/verify` 均核对原始输入、原配置、冻结配置和统计源码签名；任一漂移即拒绝旧结果。已完成交付的重画先在同级临时副本内成图并验收，成功后替换，失败保留原结果。`verify` 输出 JSON `passed/reason/valid_negative/metrics` 并以退出码表示成功或失败，供连续引擎使用。

## 输入协议

全部文件位于 `input_dir`，TSV 标识字段按字符串读取。

| 文件 | 必需字段与语义 |
| --- | --- |
| `sample_metadata.tsv` | `sample_id, subject_id, condition, sample_batch, unit_type`；每个供者×条件恰好一行，供者身份已知，单位为 individual，条件与配置中的 case/control 一致 |
| `cell_type_counts.tsv` | `sample_id, cell_type, n_cells`；完整样本×类型网格，实际未捕获的类型显式写 0，缺行属于缺失并报错；unknown 类型仍进入组成分母 |
| `pseudobulk_counts.tsv.gz` | `sample_id, cell_type` 加各基因整数计数列；恰好覆盖细胞数大于零的样本×类型，不为零细胞类型造表达行 |
| `cell_inclusion.tsv` | `cell_id, sample_id, cell_type, included, reason`；细胞 ID 全局唯一，逐细胞纳入记录必须精确重现类型计数 |

计数表可增加 `fragment_id` 声明不重叠的技术片段；同一样本×类型×片段只能有一行，片段先相加再分析，独立 n 始终取供者。没有 `fragment_id` 的重复行直接拒绝。片段不改变样本元数据；配对伙伴缺失、重复供者×条件、负值、小数 counts、空分母或不一致的细胞台账均拒绝。只有用户提供的真实零才可写 0。

组成要求至少 3 个完整供者对，以 `speckle::convertDataToList(transform="asin")` 取得比例转换，再使用 `limma` 的 `~0+condition+subject_id` 模型、case−control 对比、稳健经验贝叶斯与 95% moderated CI；BH 校正跨全部类型。比例属于捕获细胞构成，具有相对分母，不等同组织绝对丰度。

状态先按细胞类型要求每个样本至少 20 个细胞、至少 3 个完整供者对，缺少一个条件时该类型的整个供者对退出。仅保留跨纳入样本总 count ≥10 的基因，至少 2 个基因才拟合整数 pseudobulk `PyDESeq2 ~subject_id+condition`。输出类型内 `padj` 和跨所有有限基因×类型 p 值的 `padj_global`，两者不互相替换；NA 不改为零，未检验不写成阴性。unknown 类型保留组成分母、退出类型内状态分析。

默认不加入 batch。若用户显式 `adjust_batch:true`，必须知道真实批次并具有满秩设计；与 condition 混杂时直接报错，不静默删掉协变量。

## 公开实例与结果

[muscData 原始说明](https://bioconductor.org/packages/release/data/experiment/vignettes/muscData/inst/doc/muscData.html)提供 Kang18_8vs8，下载对象 [ExperimentHub EH2259](https://experimenthub.bioconductor.org/fetch/2259)，原论文 [Kang et al., 2018](https://doi.org/10.1038/nbt.4042)。准备脚本只使用原始 counts、供者分配和作者注释：known subject、singlet、非空注释；不额外挑选细胞或重新聚类。缺注释单独记录；有真实 unknown 标签时保留在组成分母。条码添加 `GSM2560248` 或 `GSM2560249` 前缀，避免跨捕获文库冲突。

对象共 35,635 个基因、29,065 个细胞；保留 24,673 个细胞、8 位供者、16 个供者×条件样本。排除 4,386 个 non-singlet 和 6 个 singlet 中的缺失注释细胞。两条件分别来自一个捕获文库，供者配对不能消除捕获文库与条件的混杂。本例报告探索性条件关联。

本次下载 SHA-256 为 `b631d72139ad157cfc7530800268a4a9d1194f81dce0d2b387ca3d600acce485`，39,078,983 bytes；准备阶段把真实来源记录到 `data/source.json`。分析完成后见 [实际结果](examples/kang/result/README.md)。`analysis_receipt.json` 保存输入与结果哈希、环境版本及实际统计数；`plots/composition_state/figure.json` 使用现有 figure-set-v1 回执。渲染与目视审阅状态分别记录，不以源码存在宣称完成。

四个面板由同一绘图文件在同一原生画布生成：供者组成→配对组成效应→固定干扰素响应基因集的类型内效应→ISG15/CD14 单核细胞的供者配对表达。固定展示集合写在配置中，图形不按显著性临时换基因；完整检验结果全部保留。图文数字定位于 `claim_locations.tsv`。

## 验收与复用边界

交付包含完整组成/状态表、每类型的纳入供者与跳过原因、逐细胞纳入表、显示用小表、PDF/PNG、中文 README、英文 Results/图注及哈希。单元测试覆盖技术片段聚合不增加 n、行顺序、未知身份、配对缺失、混杂设计、负值/小数/NA、缺失与零、过少完整供者及旧结果签名。真实结果验收不要求任何特定基因显著，也不以阳性数作为通过标准。

本例执行不包含 FASTQ 处理、聚类重现或原论文全部分析复现；已有工作项目采用本方法时需要自己的元数据、冻结配置和重新验证。
