# SCI统一路由、学习库与安装核验

## 2026-10-17：按任务读取与连续执行

15份现役规则已安装，覆盖前核对34份原文件SHA；安装后16项声明/引用检查通过。设计、落盘和清理读取不同范围；已知所需规则合并读取，当前上下文已读内容不重复加载。现役写作、绘图仍各一个入口，没有新增skill。

完成8场景旧/候选对照及4场景定向复测，共20个实际 `gpt-6-astra / ultra` SDK回合。小任务分段读取曾增加消耗，已据此修订；最终结果不宣称普遍节省额度。详见[实际路由比较](continuous_research/routing_review.md)、[逐案例证据](continuous_research/routing_review.json)和[安装指纹](continuous_research/config_install.json)。已运行会话不据此声称热加载。

连续研究复用[原Harness](../../ai_research_harness/README.md)，科研/图件实际验收与历史AI经验资格门分别记录；本轮模板、公开数据与独立审查的汇总见[当前验收](continuous_research/README.md)。以下日期为各次历史验收，不改写原运行证据。

## 2026-10-15：统一SCI

当前入口：[SCI用法与21角色](../../../skills/skill.md)、[统一学习库](../../../sci_learning/README.md)、[方法索引](../../../sci_learning/methods_index.md)。实际调用的提示、答复、线程、命令、修订前失败和安装指纹见[本轮结构化回执](sci_routing_cases.json)。

### 已安装状态

- 唯一编排入口 `sci`；两逻辑领域 `biomedical / ai`，无第二层领域编排。全局21个角色、12份契约及原图形validator共34文件，全部安装SHA与候选一致；32文件更新，13个旧AI角色/契约移除，无兼容入口。
- 两领域共用问题、来源、分析执行、写作、审校和学习接口；临床/Meta、组学及AI评测/系统/理论/安全/HCI按实际问题分流。未知领域保留 `domains: []`；调用共享ML角色不自动追加AI领域。医学与AI均可进入同一NSFC工作稿契约。
- 学习库346条唯一正式记录（生医325、AI21），102个稳定方法条目；根索引与三种公共模板统一维护。已学、源码审阅、示例运行和项目验证分开，未知日期/研究设计未补造。
- 图形共用真实性、可追溯性和可读性要求；生医物理尺寸/字体规则单独加载，AI按项目或venue样式。此次没有新增科研管线、运行科研分析或重画图形。
- Harness保留原包、入口和记忆路径，实际加载sci/sci_memory_evolver模型与规则。普通学习不触发gate；旧AI资格不代表医学准入。

### 已完成的检查及边界

| 检查 | 结果与范围 |
| --- | --- |
| 角色/契约/知识接口静态检查 | 13项PASS；安装后以正式目录再测PASS。只证明声明与引用，不能证明模型行为或硬沙箱 |
| 学习目录行为测试 | 19项PASS；身份去重、两域单卡、分类不推断设计、未知日期、只读check和幂等 |
| Harness离线测试 | 48项PASS；SDK模型参数、start/resume/turn权限传递、缺契约失败及candidate不能冒充champion。使用参数捕获，非SDK联网科研验证 |
| 绘图入口与溯源测试 | 13项PASS；既有输入/recipe/来源回执边界；没有重新渲染图件 |
| 目录与doctor | catalogue --check PASS；正式目录doctor --offline PASS；不把offline结果写成模型认证 |
| 本地导航 | 366份现役文档、1027个本地链接存在性检查，无悬空；历史记录中的旧路径不改写 |
| 保存边界 | 375文件SHA不变：228份原始sources/collections、109份图形实现/资产、18份Harness冻结资源/历史报告、20份正式memory |

自动检查合计93项。生成器补齐survey、position_commentary、software_artifact、rebuttal的形式映射，不改变研究设计；方法表的AI新增行恢复为同一可渲染表格。独立审校指出的evolver字段与宿主JSON schema冲突已修正，实际调用仅按EVOLUTION_SCHEMA返回五字段，公共报告接口不再叠加。

### 真实模型场景调用

[固定场景](../../tests/sci_routing_scenarios.md)覆盖19项：母龄/非配对组学、单文库、跨组学坐标、Research Letter、读卡、新方法沉淀、临床生存、试验分母、临床预测、Meta、实验生物学、LLM预算、理论、系统、安全、HCI、医学AI及两领域NSFC。

每项为独立CLI会话，实际请求候选配置的 `gpt-5.6-sol / xhigh`，采用 `read-only`、`approval_policy=never`、禁联网检索；均获得exit 0与turn.completed。它们注入准确候选指令，不冒充原生具名调用。

结果是**首轮16项通过，3项修订后定向复测通过**。不能描述成19项均在最终同一契约快照跑过。复测三项的34文件启动快照逐一匹配最终安装候选；首轮错误和原答保留在结构化回执：

| 场景 | 首轮问题 | 修订及复测 |
| --- | --- | --- |
| Research Letter | 工具已读取index.md，答案却误报缺失 | 定向读索引；截断/未读不等于MISSING；复测状态与工具一致 |
| 新方法学习 | 未给领域却默认为生医 | 未定domains为空，继续共同学习流程；复测通过 |
| 普通临床预测 | 因使用ML直接扩为双域 | 按科学问题与实际证据职责定领域；复测仅biomedical，防泄漏要求保留 |

security预期由强制第二角色改为按需要加入evaluation，以遵守最小团队规则；授权、威胁、预算、留出测试和成功条件仍完整检查。systems回答自行提出10→30次重复及5%CI半宽，未有精度依据；本次通过只覆盖路由与状态边界，不认证完整统计协议。上述演练不证明真实科研有效性、长期模型质量或性能提升。

### 安装后原生注册

新CLI会话的工具枚举显示21个sci角色、无ai_research角色，并实际返回两个具名sci子任务：临床生存→sci_analyst；LLM公平评测→sci_evaluation。两次使用agent_type=sci、fork_turns=none，无模型覆盖。

服务返回规范任务名，但没有独立agent id或子模型字段，因此二者记not_reported；CLI事件也没有导出完整spawn参数。父CLI请求gpt-5.6-sol/xhigh与磁盘配置不能替代服务端子模型证明。该项与前述指定模型的候选调用分别记录，不合并宣称“子模型已独立认证”。旧会话工具快照可能尚未刷新，后续在新会话调用SCI。

### 资料保真与仍有的缺口

4项既有PANDORA历史回执当前无法定位：`pandoraseq/implementation_20261011/README.md`、`scientific_validation.tsv`、`validation/enrichment_guard_preflight/README.md`和`pandoraseq/docs/methods_and_evidence.md`。相关卡保留历史路径与原数值，标明MISSING且本次未重新核验，不伪造新位置回执。其余实际源码/学习入口已经更新；冻结方案、来源缓存和历史运行路径作为当时证据保留。

模型请求最初因Codex运行目录只读无法初始化；获得系统授权后启动，模型工具仍受read-only与never审批控制。全局安装另获授权，并在覆盖前核对36份原配置哈希；只处理研究角色家族。临时安装与调用脚本、候选及原配置副本在最终回执保存后清理，不保留迁移或旧入口。

### 当前安装指纹

| 文件（~/.codex/agents/） | SHA-256 |
| --- | --- |
| `sci.toml` | `e53d94efc91f01da77fb0ed20ea9070129db02267020768daeb617ed09ff6ca1` |
| `sci_ai_contract.md` | `168e8fbe2825d3dafb33d00b56c7f5610b7ac405bacc634f9ac268220d9dffe1` |
| `sci_analysis_contract.md` | `95bf9baada31525a6b6d2af0f2cd469754533b53ebecce93a1c598e31af3849e` |
| `sci_analyst.toml` | `8bb0dae1fec1b2e2be486c7ce357f76de2381e094372d190953133e89f9a55f1` |
| `sci_article_contract.md` | `af2d8b8b41dd391a0b649a5425b12441b42ecc7aae148d066dd8a0c477796e3f` |
| `sci_biomedical_contract.md` | `0b2255b8ac8e611289cd9fd51fbe22f20ead0bad2fa095d883a909bd9ad736d6` |
| `sci_biomedical_figure_contract.md` | `c9c878950a6631943b8e4f07ea2fde0cea9ca0e7da961fb288532fdd9b17f34c` |
| `sci_core_contract.md` | `d7fe68aea7db6b5b79f5f01f7596f3c2ec84f56a7cba36ea06e98d01e8ee84fd` |
| `sci_engineer.toml` | `e637b700e9b795185855c2664cc9a620101ebba61b2d4fc097871e3a75347bc7` |
| `sci_epigenomics.toml` | `af4465e61556fd5b2e99bf81239adca31cc5ba45384ed9878d7099c915e06ed7` |
| `sci_evaluation.toml` | `a5db3a2efd3ac8227abb4681842d31fefcbb0448470121c6a152cbb3183f6221` |
| `sci_evidence.toml` | `bd9290d8bfaf1f72bdc592e1fbc99ec8ba71ed47d3a8794112d7dd736f246fe1` |
| `sci_figure_contract.md` | `f57afedd827d7d951e96f1efa6268bc6171b26f0e45a89eab6bb2a7000d022fb` |
| `sci_harness_contract.md` | `4b5aa7525032b8799b496c14cf5985b696ca4fbea93dccbb01af7d9ae11556ec` |
| `sci_hci.toml` | `92b86baf379f4741fed980c62b02cffa55220defaa8f4a32e274d41d0e98f215` |
| `sci_manuscript_typography_contract.md` | `2aef8e0ab9dc9461ed00a5a13fffe43ff0ad9756c6c8883090d2c3c5b1449637` |
| `sci_memory_evolver.toml` | `3ad5e665c021d58c10a17a746da17a8c607c71ac5330814c5858746c7f0e2fc9` |
| `sci_metabolomics.toml` | `1a0537eecea275ff4420892ff10446ac1af06257bf8377f41d391006f0bad90d` |
| `sci_ml.toml` | `8966eac91bc9ac8f48881a9e9ed73ff1e8f91d16248180ab5061fbb01a312f01` |
| `sci_molecular_modeling.toml` | `ca2542f42d835486adecf6cb636065b44a92eddcbcaf2a31ecee23845ba6c90c` |
| `sci_multiomics.toml` | `dbb1a5be1f8b668e683d7d70432b9a220b8ad2f2e4e3d7682c659e877aa2cc0b` |
| `sci_network_pharmacology.toml` | `810c78b8e6d63cd8cc289f86be47928cd2dbcb83803113e4ebdfd34272c9b252` |
| `sci_nsfc_contract.md` | `10938d3312977662ba75a7b135facc7e4f2f10d2eac054e8b239a0b596ae7141` |
| `sci_review_figure_contract.md` | `0d4ff96cafd6f6dde1f2ebf7b5449ba49275a11e89c03cd5d0cc66051dd5eac9` |
| `sci_review_writing_contract.md` | `ae1b0634b4028d4ec4eed7b5323650d40b0d5bb9879eeb80a6afbd44045d5510` |
| `sci_reviewer.toml` | `a206f717235ce9ac9ffa24a599b163e8fe772d71fd2e61eeac5aae05176a67c0` |
| `sci_security.toml` | `1ad34825590f3d71b89716ae32cb845c1146df137fdc8eed993077785b247e6e` |
| `sci_singlecell.toml` | `79573476a34be03d4b5136be60af9c1222164d6053d847941002056882753c4c` |
| `sci_spatialomics.toml` | `6705910b00ce15c6c5daa4853bd7945d296bcaf1e20faf2d57f1683ddffe4902` |
| `sci_systems.toml` | `49b68f7f4bc20307863484a04162e4a30a4f0ede6a24ef83a2b4c4a4381ca58e` |
| `sci_theory.toml` | `3b08b4b09a67f88d73b5e0830fb7e689fd743c56458484edac2ff0671a03e1b8` |
| `sci_transcriptomics.toml` | `21cde04b0a20c5821d0051c7db24f7c093244c194e32a7009aa2bd3abd946ff6` |
| `sci_writer.toml` | `78fad085da5c827cfabe520145f856b1aa95ebc595ad547f1896b039a99aa0d7` |
| `validate_sci_figures.py` | `8dd081be29478edc6fb9583bc4b5412fe595c923cf1a6ac8df44d24fffab386a` |

## 2026-10-14历史核验（原记录保留）

下文的角色数量、哈希及默认模型演练仅表示当时状态。旧记录中“reviewer只读”属于当时TOML声明检查，不能据此证明实际进程沙箱；当前权限以本轮真实运行器设置和上述边界为准。

# SCI 路由与学习入口核验

核验日期：2026-10-14。状态：配置安装及本地验收通过。范围为 SCI 规则分工、学习导航、方法到绘图实现的连接；未执行真实项目分析或重新绘制科研图件。

## 当前实现

- 全局 `/home/h1028/.codex/agents/` 已更新19份文件并新增 `sci_core_contract.md`，安装后20份文件逐字节匹配审阅候选。14个角色的名称、描述、模型、推理强度及权限未变，reviewer仍为只读。
- 主SCI的 `developer_instructions` 从17,747字符减至4,246字符。共同科学原则集中在core；分析、图形、综述和排版规则按实际任务加载。主SCI管理路线和验收，详细规则留在对应角色与契约。
- 文章形式与研究类型分开。默认从当前问题选择一条主线与少量有明确用途的扩展，再核对输入资格；已有项目入口优先。
- 精选来源由evidence提炼，方法由匹配专科实现和验证，主SCI串行登记。学习库README是操作入口，`implementation_refs`连到代码，绘图目录的`method_ref`连回方法依据。
- 生物医学导航由正式卡元数据离线生成，共311项（263来源卡、23仓库、25综合）。32张来源卡缺少具体研究设计/原始类型，仍可检索并保留`unresolved`；全目录研究设计缺项共78项。没有刷新原阅读日期或将导航整理写成重新精读。
- 方法索引82个唯一锚点；绘图目录15条实现，12条已有示例、3条保持`source_audited / not_run`。预览导航从目录生成，核验既有图件回执，不执行统计或绘图重跑。

## 自动检查

以下命令从工作区根运行；配置检查先针对候选执行，再针对已安装全局配置执行。

```bash
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s templates/tests -p test_sci_agent_config.py -q
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s sci_learning/tests -q
python3 sci_learning/scripts/build_catalogue.py --check
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s templates/figures/tests -q
python3 /home/h1028/.codex/skills/.system/skill-creator/scripts/quick_validate.py skills/omics-figures
```

| 检查 | 实际结果与范围 |
| --- | --- |
| SCI配置 | 19项通过；TOML、角色集合、权限、契约引用、领域路由与共同科学边界声明 |
| 学习目录生成器 | 11项通过；去重、分类轴独立、未知保留、只读检查、导航一致、启动目录无关及历史材料保护 |
| 学习导航一致性 | PASS，311项，`changed: []` |
| 图册生成器 | 7项通过；目录驱动、HTML转义、路径约束、回执与hash、未运行状态、重复生成一致及科研图件保护 |
| 绘图skill | `Skill is valid!` |
| 独立入口复核 | 82个方法锚点唯一，实现链接存在；绘图目录到方法依据的引用有效，职责无冲突 |

共37项自动测试通过。测试数量不包含skill格式检查、导航一致性检查及下列演练。静态配置检查只验证声明，不证明模型实际遵循规则。

## 六项独立上下文演练

任务及验收标准见[场景定义](../../tests/sci_routing_scenarios.md)。六次均使用fresh context，只提供假设任务和候选配置入口，不读取配置测试，不运行科研分析、联网或改文件。评估方式为当前会话默认模型读取候选指令，**并非配置中 `gpt-5.6-sol` 的生产调用或多轮性能测评**。本表的通过仅指对应场景的路线、实际读取范围和边界符合标准。

以下配置名均指当时临时候选，现已安装为全局同名文件；工作区路径保持当前入口。来源卡全文指卡片内容，不表示本轮重读原论文。

| 场景 | 实际读取的关键范围 | 观察结果 |
| --- | --- | --- |
| 母龄多时期RNA/smallRNA规划 | sci/core/article/analysis/analyst；学习README、相关索引；母龄综合、PMID 36697412与39367016卡；纯生信B04/B06 | PASS：一条阶段主线，年龄×时期及序列家族扩展；识别poly(A)测量层与非配对限制，拟议方法为`not_run`；未读图形生产/排版契约 |
| 每条件一个混池单细胞文库 | sci/core/article/analysis/singlecell；学习README及重复感知综合；绘图综合、目录与README；recipes.R的marker/program_matrix函数 | PASS：选择程序矩阵、捕获组成等描述图并给源表列；细胞不能补生物学n；标出WT/PFOS示例条件；未读排版契约 |
| GRCh38非配对多组学多轨图 | sci/core/analysis/figure/multiomics；方法综合、Signac卡；绘图目录、dense_recipes.py、输入检查与profile相关节 | PASS：实际发现GRCm39坐标与固定模态/配色限制；列出组装、区间、单位、方向与供者背景要求；不把坐标同位写成配对或因果；未读排版契约 |
| 公共转录组Research Letter | sci/core/article；学习README、纯生信与短文手册 | PASS：`computational_discovery`＋`research_letter`，从已有结果进入写作；列出待读的项目材料，不把结果存在当作验证；未加载完整分析/图形/排版契约 |
| 本地PMID 39367016学习 | sci/core/article/evidence；来源卡、既有学习记录、母龄综合相关节、方法索引、smallRNA模板README与B10路线 | PASS：提炼完整背景→序列家族→候选→独立验证；找到部分既有实现，区别已记录支持与未运行环节；明确本轮未读原论文；未加载分析/图形/排版契约 |
| 新特色方法沉淀 | sci/core/article/evidence；学习README、绘图README与纯生信B11相关节 | PASS：evidence提炼→专科最小可重放实现→主SCI串行登记；源码审阅/示例执行/项目验证分开，缺资源保留具体缺口与`not_run`；未加载无关分析/排版契约 |

原演练可按以下本地会话ID追溯，不复制整套会话日志进入工作区：

| 场景 | 会话ID |
| --- | --- |
| 母龄 | `01a135ff-c1cc-7140-8e81-56e8e9d4a864` |
| 单细胞 | `01a135ff-2270-75d3-86f4-fe5e1f4323a8` |
| 人源多轨 | `01a13600-b495-7680-a2a3-0c42f7687cbb` |
| Research Letter | `01a135fd-f60e-71e0-8bfd-88dd92279277` |
| 本地论文学习 | `01a13601-5931-7f73-b56b-0316f3582c4c` |
| 新方法沉淀 | `01a13602-2fad-7f80-8aa3-3973c3ed1265` |

## 核验边界与后续维护

这些检查支持配置可解析、入口一致，以及六个只读场景中按问题召回与限定推断。尚未量化真实SCI模型的长任务质量、耗时或上下文成本；主指令变短不等同于这些指标已经改善。示例绘图QA不等于上游论文复现或项目科学验证。

后续遇到实际错误时更新负责该规则的唯一入口，再复核对应场景；不重新堆叠主提示词或新增平行总索引。继续学习时更新原卡/手册和已有实现目录，由生成器维护派生导航。

## 安装内容指纹

以下SHA-256取自安装后的全局文件，供核对本次实际版本，不表示这些文件是运行结果。

| 文件 | SHA-256 |
| --- | --- |
| `sci.toml` | `f3cf7f90f47fc472f73ebb0f6557b036d4110b0b16b8b3c8c96efdf46598b9a1` |
| `sci_analysis_contract.md` | `830d7b2e97febd9c33f263a338a3fef452ec3171a07144443129eea65c836070` |
| `sci_analyst.toml` | `bdf7a81984400601adccbf82cede83ae380a2689de5288b7c3ce521ec2bf9c04` |
| `sci_core_contract.md` | `0654bbabda83d2f3aaa7f0b924231043f7c833cd41e0f14835865b2bde503c83` |
| `sci_epigenomics.toml` | `5f3549b727bee39db42c794b85eb0a7d385944f5d1dc2528b7f4f7f443ca16dc` |
| `sci_evidence.toml` | `e38d30863cf12f35dba55aafeb56a6a88fba9d7062f96fe546de3d2331ce96de` |
| `sci_figure_contract.md` | `980e66aadb4d8f3e30c92b786ef4c3c464f443da69cf3c4ff8da406d9284fff1` |
| `sci_manuscript_typography_contract.md` | `761836cd9a6ccfde539db9b45e616dbafad55a6f4d3112b0db19d438e534618d` |
| `sci_metabolomics.toml` | `d532c415049345baf2f02327271458db05ed77c8ffed99d87530ad7fe7cc544c` |
| `sci_ml.toml` | `8ff3ee49843c48750eae27971f3b775d9507acbe8f158d82061e62c85e29d7f0` |
| `sci_molecular_modeling.toml` | `9e971cf302e82aeca349be8d4b1c88d069d1fc2f8f8afb1e7a95fa19b5dad1d1` |
| `sci_multiomics.toml` | `1c04142bd033dfd3d1db3a43fee64c96f2dbe823538c7527ab9664092ccd1603` |
| `sci_network_pharmacology.toml` | `b161b59fb7fb36646b56375bd3aa83376d7f13392fdcd9940f1239bc9b3810b8` |
| `sci_review_figure_contract.md` | `918ba50aeb795f84cb63e5c03ed641a15a1b2bd004d2576e2121936e5aa3ed18` |
| `sci_review_writing_contract.md` | `ae1b0634b4028d4ec4eed7b5323650d40b0d5bb9879eeb80a6afbd44045d5510` |
| `sci_reviewer.toml` | `9a81714b6d51bc2a065a6115fdb060aef10ff9d06fef57769f228da1c379ade1` |
| `sci_singlecell.toml` | `6e9a3a290a35131405b0249fca7b3edfe354ef04948a06ff206503d50eff00a7` |
| `sci_spatialomics.toml` | `9e7c371b63dbc40570ef330b5eca13340666cf75f95e4e64f475c2a101ad2e11` |
| `sci_transcriptomics.toml` | `ad33ff922047d0669f95456f0dda234d5e7d1a51f9fc6a1f0d2cf85e7fba5bce` |
| `sci_writer.toml` | `372418f9707dc2ff46f9c4b4b4fabd178d9ccc567228c7bc4dca2187b78769cf` |
