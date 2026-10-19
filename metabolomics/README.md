# 非靶向 LC-MS 模板

复制模块并修改配置、样本和采集清单；项目运行自己的冻结源码。比较方向为 `case_group - control_group`，当前适用于独立两组，每组至少3个已确认生物学样本。模板不附带真实项目数据。

## 输入和执行

- `input.mode: mzml`：采集清单含 `file,sample,polarity,acquired_at,run_order`，每个极性覆盖全部纳入样本。组别与样本身份仅来自显式清单；WIFF转mzML在外部完成。
- `input.mode: peak_table`：必须明确提供detected、filled和feature三表；矩阵首列为唯一feature_id，样本列和行键必须完全对应。feature表含mz、rt（秒）、polarity。缺失填峰前矩阵直接失败，不用filled或旧缓存代替。
- `annotation.table`为CSV/TSV，至少含mz、rt、明确极性，建议提供唯一annotation_id及original_feature_id。仅同极性15 ppm、2秒内匹配，保留所有候选；重复或歧义身份不拆成独立定量峰。注释携带的样本强度不进入统计。

```bash
bash run.sh all --dry-run          # 只读输入配置预检查
bash run.sh all                    # 一次XCMS及feature闭环，完成后原子发布
bash run.sh check                  # 只读核验输入、代码、生产状态和产物哈希
bash run.sh all --resume-features  # 先验证已完成feature，再执行声明的实体/图形扩展
bash run.sh --plots-only --check
bash run.sh --plots-only           # 冻结科学表，只重绘
```

`run.sh all`每个极性只执行一次声明的XCMS流程。默认从mzML提峰；显式设置`input.xcms_cache_manifest`时只复用经SHA/样本顺序/参数签名验证的原centWave峰和Obiwarp校正RT，重新group/fill及全部下游，不伪称重新提峰。缓存准备入口为`Rscript scripts/prepare_xcms_regroup_cache.R --root ROOT --config CONFIG`，会清除旧填峰和组定义并验证原峰/RT逐值不变。该准备入口只接受当前真实producer登记的work对象，冻结原producer与精确执行代码的小型凭据，绝不要求保存整个旧结果压缩包。若已有缓存来自未保留的源XCMS对象，历史转换明确不可重放；当前缓存可通过原始文件、样本、参数、峰矩阵和RT签名直接核验。原回执不由新代码覆盖。

分组明确`group_bin_size=0.001 Da + group_ppm=15`，为绝对宽度加相对ppm项；不是纯15ppm。每组成员质心跨度必须通过实际算法理论宽度门，同一样本有多个成员峰时固定`medret`选最接近组中位RT的一条，绝不相加；原索引/面积另表审计。binSize=0虽构造器接受但本机4.8算法会失败，因此不采用。`xcms.chunk_size`控制每批载入文件数，缺省采用workers；与`xcms.workers`一起按可用内存设置，避免框架默认2文件分块闲置worker。`first`负责上游，`second`消费已完成上游，不重跑XCMS。首次预检查使用`all --dry-run`；`check`要求真实已完成的producer，不能把旧文件存在视为通过。可选`entity_script`、`figure_script`是显式声明的后段生产者；后段失败保留已核验的feature结果，整体状态仍为失败。不得把feature完成写成整体完成。需要实际提取离子色谱时，显式传入 `all --eic-script scripts/export_metabolic_eic.R`；执行顺序为实体、EIC、绘图。EIC 脚本由项目提供并生成独立输入、代码和输出回执，模板不默认运行。

结果按 `01_audit`至`06_pathway`组织；各阶段数值表在`tables/`，图在`plots/`，计算对象在`work/02_peak_table`和`work/03_qc`，日志在`work/logs`。XCMS输出同时保留detected/filled、完整feature边界、原始TIC/BPC、逐扫描RT校正和XcmsExperiment；combined表包含样本强度。输入与执行代码SHA、版本、命令、退出状态及产物SHA写入producer回执；`output_sha256`相对result，`work_output_sha256`相对work，check必须同时通过。RDS随结果联动发布，中断时恢复上一套对象及结果；失败只保留单个work/logs/failures.jsonl中的命令与错误尾部，不保留日期临时树。

## 统计和证据边界

主定量集合要求两组**分别**满足真实detected比例阈值（默认0.8）；只有一组满足者进入检出支持层。使用XCMS填峰后的实际积分，残余非正或缺失保留NA；不做half-min填补。逐极性中位数归一化，参考中心只由生物样本决定；QC不改变生物样本归一化因子。

主模型为log2尺度robust limma，保留效应、95%CI、原始P与全feature域BH。固定敏感性包括：unfilled矩阵沿用主因子、真实run_order调整、逐生物样本留一（固定feature集合与归一化因子）。缺乏真实run_order的peak-table项目不运行顺序敏感性，不能用行号替代。默认原始P与FC筛选仅作探索候选；BH独立保存在完整表。

QC pooled身份未知时仅做诊断，不启用依赖pooled QC的过滤或漂移校正，不因PCA分离自动删样本。注释等级与名称不等于标准品确认。旧厂商通路分数不重新进入当前推断；实体、类别和通路需要有独立成员、背景及生产回执的显式扩展。不同动物的组学只在实体/反应/效应层整合。

## 绘图和验证

绘图由源表或冻结RDS产生，使用项目本地字体、线宽和尺寸配置。纯绘图不重估统计，前后核对科学表SHA，PNG/PDF成对并保留完整图册。声明原生绘图器后，两份 atomic/complete 清单必须存在且非空，checker核验图件、源表和代码hash。新增图形扩展读取已完成实体层，不能反向改变统计集合。

回归检查见[验证记录](docs/VALIDATION.md)，环境见[依赖版本](docs/dependencies.tsv)。fixture、真实项目运行和科学解释分别记录，不由测试成功替代科学有效性。运行时不自动安装或升级依赖。
