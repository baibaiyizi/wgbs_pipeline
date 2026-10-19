# 连续科研执行验证

日期：2026-10-17。连续模式已完成真实 CPU 分类与生医冻结表重画，两者均有宿主验收、实际独立审校及 SDK 终态。最终代码的回归测试覆盖预算、杀树、冻结保护、回执恢复和失败状态。原 32 题资格门与历史 `NOT_ADMITTED` 保持原义，本次没有重新运行资格晋升。

## 真实运行

| 任务 | run ID | 终态 | 尝试 / 审校 | SDK 已观察 totalTokens |
|---|---|---|---|---:|
| CPU 固定划分分类 | `continuous-7c1b977f4959` | complete | 2 / 1 | 956,517 |
| 生医冻结表重画 | `continuous-5da385c7ff93` | complete | 1 / 1 | 877,652 |

研究与审校回执的 requested、resolved 均为实际父会话的 `gpt-6-astra / ultra`，无 reroute。用量按 thread/turn 去重，包含工具迭代和已观察的中断回合；缓存输入已包含在输入和 totalTokens 内，不能重复相加。这里记录 SDK token 用量，不推算货币费用。

完整状态副本见 [CPU](cpu_completion.json)、[生医](biomedical_completion.json)；最终只读核验见 [live_evidence_audit.json](live_evidence_audit.json)。后者逐项记录候选整棵目录与已存哈希一致、必需产物签名一致、冻结任务/数据/角色快照一致、研究与审校真实终态、模型配置及临时凭据清理。

### CPU

项目：`examples/cpu_classification`。运行目录为该项目的 `.ai_research/runs/continuous-7c1b977f4959/`；通过候选为 `attempts/attempt-02/candidate/`，报告位于其中的 `result/report.md`。

Wine 的 178 个观测固定拆分为训练 124、验证 27、测试 27。多数类基线验证准确率为 11/27，测试准确率为 10/27；候选验证准确率为 27/27，测试准确率为 26/27。冻结验收器独立重拟合并核对预测、数据划分与报告。

第一次尝试在真实 SDK turn 执行中停止，保存 `interrupted` 终态；缺失必需结果，因此拒绝该候选。恢复沿用原 run ID、绝对截止时间和已用尝试，第二次尝试实际补跑 C=1 并运行 C=0.1。两者验证准确率相同，报告明确未观察到提升，也没有声称等效或外部泛化。`minimum_attempts=2` 按受管尝试计数，第一次中断仍消耗一次；第二次补跑没有被冒充为第一次已完成结果。

原始 stop、resume 回执分别见 [graceful_stop_receipt.json](graceful_stop_receipt.json)、[resume_receipt.json](resume_receipt.json)。同一个绝对 deadline `1792171617.3829699` 始终保持，launches 为 1→2→2，尝试数为 1→1→2。独立 reviewer 为全新 thread，候选只读，结论为 pass、无待处理意见。

### 生医

项目：`/home/h1028/workspace/templates`，任务为 `scrnaseq/composition_state/continuous_example/task.yaml`。运行目录为 `.ai_research/runs/continuous-5da385c7ff93/`；产物位于 `attempts/attempt-01/candidate/plots/composition_state/`，报告位于候选的 `report.md`。

本次真实执行范围为六张冻结统计表的四面板重画，生成实际 PDF、PNG 与 figure manifest，`statistics_recomputed=false`。冻结表来自 8 位供者、16 个配对样本的公开单细胞分析；该运行没有重新计算上游统计。验收器核对表哈希、实际图像、PDF 文字与几何；独立 reviewer 检查方向、有效配对数、缺失值、展示子集和结论。报告保留细胞类型实际 5–8 对、巨核细胞未拟合及文库/条件混杂的解释。

通过 PNG 的 SHA-256 为 `81f70e595ce896ddabe340088210bc8be60255d4dca2cee7932435c529d16440`。后续共享绘图代码更新不改写这次已完成运行的冻结来源与产物。

## 未完成的开发探针

以下记录保留真实状态，没有混入成功运行：

| run ID | 状态和原因 | 已观察 totalTokens |
|---|---|---:|
| `continuous-1649347fa027` | blocked；旧停止实现未取得 SDK 终态 | 104,158，partial |
| `continuous-940ded60a420` | stopped；旧停止实现缺少终态回执 | 105,367，partial |
| `continuous-be8a1bce556f` | blocked；运行期间原始绘图源码变化，宿主拒绝验收 | 851,715，已观察 SDK 回执 |

前两次暴露了向 bubblewrap monitor 发信号不能替代 SDK worker interruption 的问题。现在先定位 cgroup 中真正的 Python SDK worker，请求 turn interruption，再结束整个 cgroup；成功 CPU 运行验证了该路径。没有终态的探针用量只能按已观察下界报告。第一次生医虽生成图，也因来源变更保持 blocked；随后才以当时最终来源启动成功运行。来源阻塞详情见 [biomedical_source_changed.json](biomedical_source_changed.json)。

五个受审计 run 均无活动 runner；私有 auth home、关联 systemd 环境文件及项目内 `auth.json` 残留为零。只核对路径与存在性，没有把凭据内容写进验证文件。

## 最终代码验证与独立审查

执行命令：

```bash
.venv/bin/python -m pytest -q -o addopts='' --junitxml=validation/continuous/tests.xml
```

最终 **100 项通过**，包含原 68 项和连续模式 32 项；结果见 [pytest.txt](pytest.txt) 和 [tests.xml](tests.xml)。测试使用显式 fixture 模拟 SDK 故障窗口；这些 fixture 不是模型实跑。systemd 截止、`setsid` 后代杀树、父子 unit 生命周期绑定、bubblewrap 文件写保护与冻结验收器执行则使用了真实本机机制。

覆盖项包括：默认第 21 次尝试不能启动；新任务可显式提高预算而恢复不能重置；挂起父进程和脱离进程组的后代在截止后消失；固定评估代码和候选产物在 checker 中不可写；缺一项产物、无 JSON、非零退出和 `STALE_OUTPUTS` 均不通过；合法阴性可以完成；失败候选不覆盖已通过候选；用量通知和恢复去重；无终态的已观察用量标为 partial；连续三轮无新增通过项停止。

独立代码 reviewer 对以下实际复现的问题进行了只读复验，均已修复：

1. 要求审校的中间候选不能仅因机械通过写入 `CURRENT`。
2. 无 SDK 回执或仅有 Python 异常 JSON 不能判 complete；已知 interrupted 终态与未知远端状态分别处理。
3. 审校回执落盘但状态未提交时，恢复回收原结果，不新增审校和用量。
4. 崩溃恢复回收旧 runner/worker 私有环境文件。
5. 恢复共享正常流程的待决策与两轮审校上限；第二次 major 和 durable needs_decision 均不会再启动 worker。

CPU 与生医 live 验证对应各自当时的任务、候选源码、冻结验收器和角色快照。CPU 较早启动，未记录引擎源码指纹，未补写；生医记录了启动引擎指纹。上述恢复修复及候选源码签名加固发生在 live 完成后，使用定点故障注入与最终回归验证，**没有宣称最终源码又完整运行了一遍模型**。最终审核时使用当前代码只读检查旧回执，不修改历史结果。

这些验证支持受管执行、证据保存和指定小例闭环。新任务仍需冻结适合其科学问题的验收器和必需产物；机械验收和独立审校各自按任务范围判断，不构成任意科研问题的普遍有效性证明。
