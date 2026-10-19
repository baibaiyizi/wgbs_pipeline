# 代谢组执行验证

2026-10-18执行修复：从已核验提交`9da794c`恢复显式输入、样本身份和生产门的适用段，保留现役绘图与生命周期；未整文件回滚。

## 已实际执行

- Python静态编译：produce/replot/check_outputs通过。
- R解析与真实API探针：XCMS 4.8.0；一份真实mzML读取msLevel、rtime、totIonCurrent、basePeakIntensity；确认XcmsExperiment的rtime/adjustedRtime为逐谱向量。
- 初轮4项外部峰表端到端回归通过：两组detected阈值、NA保留；同极性全候选且统计无注释强度；固定feature/factor的敏感性及CI；只读check及输出tamper拒绝。
- 扩展11项回归全部通过（159.851秒）：case/control互换时log2FC反向且P不变、缺detected/producer拒绝、只读check及篡改拒绝、真实检出门与NA保留、同极性全候选且无注释强度、固定特征及因子的12项敏感性拟合与CI、plots-only科学表SHA不变、nominal显示下BH计数仍正确、实体named-sources对象及未完成全程拒绝、EIC输入/产物/代码SHA验证。随后4项下游checker回归通过（0.073秒），包含新增的声明绘图器却缺失清单时必须拒绝。

## 失败与修复

- 首轮producer JSON使用命名向量导致JSON键丢失，check拒绝输出SHA。改用命名list后4项通过。
- 新增全流程汇总状态在feature发布后写入触发原PlotRun整目录签名清理拒绝。将feature原子事务和后续明确扩展分成两段持锁生命周期；不修改科学值、不掩盖失败。

- 真实XCMS首尝试发现三个方法默认chunkSize=2，使4workers仅2文件并行。只读API与进程CPU核实后，经项目编排授权中断；未发布stage删除、旧科学结果SHA保持一致，完整中断凭据保留。新尝试将workers/chunkSize均设13，科学算法参数不变。

## 真实项目状态：宽质量窗口已撤回，修正后的实际全程已执行

首轮26 mzML真实提峰成功，但后续发现PeakDensityParam默认0.25 Da/0 ppm与featureValues(method="sum")会合并不同质荷比离子；原31,785峰组/19,144主特征及所有下游实体、通路数值均已撤回，不能因原算术/签名PASS宣称科学有效。最小原始执行证据和36成员错误组保留于PFOS模块result/01_audit/provenance中的最小原始执行证据；宽组结果压缩包已在严格来源提取后清除。

修复明确使用group_bin_size=0.001 Da、group_ppm=15和固定medret。XCMS 4.8.0的ppm是binSize之上的加量，不称纯15ppm。binSize=0虽然构造器接受，但实际breaks_ppm会因by=0失败，不采用。成员质心跨度逐组通过理论半窗重叠宽度硬门；同样本多峰只选最接近组中位RT的一个，保存所选索引/面积。

实际POS缓存验证：dropFilledChromPeaks后258,054条原centWave峰逐值不变；dropFeatureDefinitions(keepAdjustedRtime=TRUE)后原峰与全部校正RT仍identical。原CentWave/Obiwarp不伪称重新执行；缓存、原producer、原执行代码、原始文件SHA、样本顺序及参数签名作为新运行来源。重新group/fill/stat及实体、EIC、绘图全程已实际完成，`all_run.json`各阶段均为COMPLETED，官方all退出0；最终显示修订后的plots-only与图形审校另行记录。

模板与项目分别保存代码。完整回归命令：python3 -m unittest discover -s templates/metabolomics/tests -v。fixture为合成验证，不是生物学证据。

### 修正后实际特征产物

同核心项目副本已真实重新group/fill/stat：POS21,698、NEG17,109组，总38,807；两组分别≥4/5检出的主定量18,417、单组检测支持8,134、低检测排除12,256。新producer `ce53b8b8530b1ccb98003a4bd9e5f0427703d3d86f96e2da7f5df89b2dbbcc3e` 已原子发布，记录61项科学输出。独立审校从两份对象的peakidx/rtmed/chromPeaks手工重建504,491个feature×sample选峰索引，0不符；原检出索引改变0，面积相对误差≤2.23e-16；全部组内质心跨度在明确质量窗口界内。审校stage与发布后的对象/审计表SHA完全相同。新实体、EIC、绘图全程也已退出0：378实体、161个完整10动物且满足唯一身份背景的定量实体，21个可检验类别和25个可检验KEGG集合。此处仅报告处理规模，不将集合计数当作显著结果。独立数值与EIC核验已PASS；最终只读check和科学文件冻结检验也已通过，见下节。图形审校证据独立于统计有效性保存。

修正后回归12项全部PASS（151.202秒），另真实XCMS API的合成质量反例fixture PASS：同RT的两种相邻不同m/z离子被窄窗口分开、宽窗口错误组被硬门拒绝、medret面积对应单一索引而非sum/maxint，binSize=0实际API陷阱确认。具体命令：`Rscript templates/metabolomics/tests/test_mass_grouping.R templates/metabolomics/R/metabo_core.R`。

新入口逐条保存warning：特征阶段为grid文字测量的Liberation Sans PostScript字体数据库登记提示；不将这一提示等同于Cairo成品缺字，实际PDF字体/几何另审。R摘要中“峰表特征数”标签实际为过滤后主定量数，项目现役README必须区分原始/主定量分母；报告有效配置路径是执行stage历史位置，发布后的真实文件为work/logs/effective_config.yml。


### 最终正式重绘与只读验收

实际入口为PFOS项目自己的本地副本：`bash projects/pfos/mouse/metabolomics/liver/run.sh all`、`bash projects/pfos/mouse/metabolomics/liver/run.sh --plots-only`和`bash projects/pfos/mouse/metabolomics/liver/run.sh check`均退出0。最终plots-only保留82份科学CSV/TSV/RDS的文件集合和SHA完全不变；只读check核验266项下游产物，并对比全部227个result文件的内容SHA、大小和mtime，完全未变。正式输出58对PNG/PDF；原生清单包含46项atomic和23项complete（两清单包含同名standalone，不能相加当成独立图数）。

实际凭据保留在`projects/pfos/mouse/metabolomics/liver/work/logs/mass_regroup_final_validation.json`、`mass_regroup_final_check.log`、`mass_regroup_heatmap_plots_only.log`及`result/01_audit/{producer,all_run,replot}.json`。新版统计producer输入签名为`ce53b8b8530b1ccb98003a4bd9e5f0427703d3d86f96e2da7f5df89b2dbbcc3e`；最终绘图源码和来源另由20行`template_snapshot.tsv`及当前图清单冻结。原始数据从未修改，未安装或升级环境依赖。

实际R图审阅发现三张热图的显示不足，由项目native绘图层覆盖：POS/NEG Spearman直接读冻结相关矩阵，保留原complete-linkage行列顺序，改为0.85–1的正值渐变并逐格标注；top20按原候选评分、原13进样row Z和原聚类顺序显示10个动物，逐格保留带符号数值。没有重估标准化、检验或筛选集合，没有新增科学表。最小字号约7 pt、嵌入Liberation Sans和边界核验通过；normal/灰度/三CVD的实际可读性由项目图件审校记录报告，技术PASS不自动等于投稿就绪。

模板目录的公开样例仍是fixture范围：私有PFOS数据和项目专属实体/EIC/原生绘图代码不随模板分发。catalog保留`synthetic_fixture_executed`和未绑定公开预览的`not_run`，其limitations明确这次同核心真实项目验证；未重绘既有24张模板预览，也未以旧宽窗口运行冒充当前有效证据。

## 当前work/result分层核验（2026-10-18）

- `run.sh`为唯一模块根入口，辅助first/second在scripts；从`/tmp`通过根绝对入口运行help及dry-run四项通过。配置为config/project.yml，当前对象在work/02_peak_table和work/03_qc，日志在work/logs。
- producer分别校验相对result的`output_sha256`和相对work的`work_output_sha256`。result与work联动发布及中断恢复、work对象篡改拒绝等共15项Python回归通过（148.530秒）；实际XCMS双离子/medret/零bin反例通过。反向模型回归使用独立临时模块，避免另一个模型覆盖同一work域。
- PFOS从新路径真实执行all及固定seed plots-only、删除旧压缩包后再次check均退出0；核验266个下游产物。75份科学CSV/TSV逐字节一致，3个现役RDS全部数值字段等价；CentWave/Obiwarp本轮未重新运行。
- 58份PDF的页面渲染、文字、物理及矢量几何一致；52张PNG逐字节一致，另外6张仅标准tIME和date:create/date:modify时间戳变化。视觉状态明确为inherited_identical_render，不冒称新hash独立人工审阅。当前46原子/23完整图技术及对应视觉记录PASS。
- 已从旧结果压缩包提取精确producer、执行代码/配置及原缓存制备断言，不以整包作为在线依赖。原source-XCMS转换对象未保留这一限制继续明确；当前原始文件、缓存、参数、峰和RT严格验证。完整实际凭据以PFOS模块result/01_audit/structure_cleanup.json及其链接为准，不将项目运行称为模板附带公共数据复现。
