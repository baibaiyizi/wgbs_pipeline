# Codex AI Research Harness

这是统一 `sci` 的受管执行工具。连续模式支持医学/生物/生物信息学与计算机 AI 两类任务；普通对话、局部润色和文献学习直接调用 `sci`。原单轮 E/W/rho/C 工具与冻结记忆资格门继续独立使用；现有 32 项资格题仍只覆盖 AI/计算机，不能证明医学资格。

公开知识统一从 `../../sci_learning/index.md` 与 `methods_index.md` 召回，AI 路线见 `../../sci_learning/ai/playbooks/README.md`。`SCI_LEARNING_ROOT` 可指定学习库根目录。角色默认读取 `${CODEX_HOME:-~/.codex}/agents/`，`SCI_AGENT_DIR` 可选择待核验配置。学习资料、项目运行状态和正式 memory champion 分别管理；普通学习不运行 gate、不改 champion。

`SCI_AGENT_DIR` 选择宿主加载的主角色、evolver 与契约，不会自动修改 Codex 原生子 agent 注册。实际委派需先安装对应全局角色；候选配置检查不能替代原生注册与真实调用验证。

## 安装

```bash
cd ai_research_harness
uv sync --extra test
./run_ai_research.sh doctor --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
./run_ai_research.sh doctor --offline
```

环境固定为 Python 3.12–3.13 与 `openai-codex==0.147.0`。SDK 通过公开 `CodexConfig.codex_bin` 使用 PATH 中的当前 Codex CLI 和现有登录；旧绑定 runtime 0.147.0 无法调用本次会话的 gpt-6-astra，因此不再作为隐式默认。CLI 缺失时直接报错；`doctor` 记录实际 CLI 路径与版本。研究执行读取 `sci.toml`，失败定位读取 `sci_memory_evolver.toml`，21 个 SCI 角色均不固定模型与推理档位，原生调用继承父会话且不传覆盖值。独立 Harness 必须由宿主通过 `--model` 与 `--effort` 明确传入本次设置；它不会从全局默认值猜测当前聊天。这里的 `SCI_SESSION_MODEL`、`SCI_SESSION_EFFORT` 是调用者从当前会话取得并设置的示例变量，程序不会自动读取它们。`doctor` 检查完整 21 角色、必要契约和学习入口；模型不可用时返回 4，不切换模型。`--offline` 只检查本地依赖、配置、冻结题和已有 memory，不验证登录、模型可用性或真实调用。

实际 Harness 调用加载 `sci_core_contract.md`、`sci_ai_contract.md`、`sci_harness_contract.md`；缺失时明确失败。`domains`、`research_family` 和 `knowledge_refs` 按 SCI 任务协议传递；跨域任务须明确双方适用范围。普通 `sci` 任务不会自动进入本工具，也不要求改写历史 working memory schema。

Harness 仅在自己的 App Server 子进程中禁用继承的可选 MCP、插件、通知和 Codex 内建 memory；普通单轮与资格用途关闭 web search，连续研究开启 live web search 并关闭原生嵌套 agent，由宿主串行调度角色。不会修改 `~/.codex/config.toml`。Python SDK 的实验接口被显式关闭。

## 连续科研入口

连续运行要求 Linux user systemd、cgroup v2 和 bubblewrap。启动前实际验证只读文件保护、挂起进程截止和脱离进程组的孙进程终止；能力缺失直接阻塞。模型与推理档位必须来自实际父会话，不从全局默认配置猜测。

```bash
./run_ai_research.sh run --continuous --project /absolute/project \
  --task-file /absolute/project/task.yaml --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
./run_ai_research.sh status --project /absolute/project --run-id continuous-xxxxxxxxxxxx
./run_ai_research.sh stop --project /absolute/project --run-id continuous-xxxxxxxxxxxx
./run_ai_research.sh resume --project /absolute/project --run-id continuous-xxxxxxxxxxxx \
  --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
```

`run` 返回后台 run ID；返回 0 仅表示成功启动。`status` 显示真实终态、剩余期限/尝试和已观察用量。默认总期限 8 小时、每次尝试 60 分钟、20 次尝试、最后 15 分钟整理，无 token 阈值；可在新任务 YAML 中显式设置其他预算。恢复保持首次启动的绝对截止时间、累计尝试、审校和用量，不延长预算。停止会先向真正的 SDK worker 请求 turn interruption，再终止整个受管 cgroup。

最小任务协议示例见 [CPU 分类任务](examples/cpu_classification/task.yaml)。`domains` 取 `[biomedical]`、`[ai]` 或两者；`research_family`、`article_type`、`deliverable_type`、`knowledge_refs` 与 SCI 通用协议一致。每项路径相对 `--project`，明确列出文件，不递归导入整个课题。

- `inputs`：冻结的数据文件；`seed_files`：候选可修改的初始代码；`frozen_files`：冻结的验收器及必要支持文件。
- `artifacts`：全部必需产物的相对路径与最小字节数；宿主逐个验证、签名，包含 shell 命令生成的文件。
- `acceptance_command`：argv 列表，支持 `{python}`、`{candidate}`、`{frozen}`。验收器在候选和冻结目录都只读的环境执行，stdout 必须是一个 JSON 对象：`passed` 为布尔值、`reason` 为说明，可含 `metrics`、`valid_negative` 和各项布尔 `checks`。只有 JSON 真值且退出码 0 才通过。
- `minimum_attempts` 默认 1；一次尝试包含一个候选及必要工具、调试和验收。重提交消耗新尝试，内部每条命令不单独计数。
- `require_review` 默认 true：机械验收满足交付条件后，由全新上下文的只读 `sci_reviewer` 实际审查，记录独立 turn/model/usage。major/critical 最多一次针对性修订及第二次审校；仍不通过时保持未完成。明确的纯工程 fixture 可设 false。

运行目录为 `<project>/.ai_research/runs/continuous-*/`。冻结任务、来源哈希、角色快照、逐轮代码和所有失败结果保留；`CURRENT` 仅指向已经通过相应检查的候选。每轮从前轮候选继续修改，修改不覆盖历史目录。必需输出不会从前轮继承，防止旧图表被当作新运行结果。`REPORT.md` 总结状态，`events.jsonl` 和 worker trace 保留过程。凭据只复制到 `/run/user/<uid>/` 的私有临时 home，正常退出、失败和停止后删除，不进入项目结果包；崩溃后的恢复也回收旧临时凭据。

需要独立审校时，机械检查通过但尚未审校的中间候选保持 `checked`，不会更新 `CURRENT`。恢复会先回收已经落盘的研究与审校终态回执，保持待决策边界与最多两轮审校的限制，不重复支付已经完成的审校。验收签名同时绑定候选代码与全部必需产物；只改代码而沿用旧输出也会判为 `STALE_OUTPUTS`。

有效阴性结果可以通过；没有改善、未显著和程序失败不是同一种状态。`complete` 需要冻结输入不变、每个必需产物齐备、独立验收通过以及所需独立审校通过。非空回答、模型自述完成或退出码 0 都不足以完成研究。验收器的科学适用性仍须在任务设计时核对：工程检查加一次审校不等于证明某个研究问题成立。恢复时先核对已生成产物和宿主验收回执；已知 interrupted turn 的产物可以被独立验收，但不会伪报为完整 SDK turn。没有终态回执、外部动作状态无法确认时标记 blocked，不能盲目重跑。

已观察 SDK 用量按 thread/turn 去重；中断前的通知也计入。通知不完整时显示 partial，不将未知消耗写成零。状态包括 pending/running、stopped、budget_exhausted、stalled、failed、blocked、needs_decision、review_failed、complete。连续三次没有新增独立检查通过项时停止；同一工程错误最多一次针对性修复。重大问题或主要比较变更进入 needs_decision。

### CPU 公开示例

```bash
uv sync --extra test --extra examples
./run_ai_research.sh run --continuous --project "$PWD/examples/cpu_classification" \
  --task-file "$PWD/examples/cpu_classification/task.yaml" \
  --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
```

使用 scikit-learn 自带 Wine 数据，178 个样本按固定随机种子 19 分成 124/27/27；训练集拟合缩放器，验证集比较固定多数类基线与 logistic regression 候选，冻结检查器独立重拟合、核对测试预测及报告数值。测试标签属于可读公开示例，不宣称密封评测；这个小例验证执行闭环，不证明模型创新或跨域科学能力。

真实 CPU 中断续跑、生医冻结表重画、独立审校和最终回归结果见 [连续执行验证报告](validation/continuous/report.md)。示例为便于验证显式使用 40 分钟、最多 3 次尝试；引擎默认仍为 8 小时、20 次。真实运行保留各自当时的输入、代码、角色与验收回执；后续恢复逻辑修复由故障注入验证，未把旧运行标为最终代码的再次实跑。

## 原单轮与记忆资格入口

```bash
./run_ai_research.sh init --project /absolute/project
./run_ai_research.sh run --project /absolute/project --prompt "核验这篇论文和代码" --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
./run_ai_research.sh resume --project /absolute/project --run-id run-xxxx --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
./run_ai_research.sh status --project /absolute/project --run-id run-xxxx
./run_ai_research.sh evolve --project /absolute/project --run-id run-xxxx --scope project --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
./run_ai_research.sh gate --candidate recuris-v1 --scope global --model "$SCI_SESSION_MODEL" --effort "$SCI_SESSION_EFFORT"
./run_ai_research.sh rollback --version base-v1 --scope global
```

退出码：0 完成或 gate 通过；2 阻塞/需要输入；3 gate 未通过；4 环境或协议错误。

## 状态与权限

- 项目运行写入 `<project>/.ai_research/`；全局 memory 默认在 `~/.codex/ai_research_memory/`，可用 `AI_RESEARCH_MEMORY_ROOT` 在测试或隔离环境中重定向。
- SDK 固定使用 `approvalPolicy=never`（等价于 `ApprovalMode.deny_all`），在 thread 启动/恢复和每次 turn 显式传递 sandbox；研究执行使用项目 workspace-write，资格与 evolver 使用 read-only。角色 TOML 的文字要求不能代替宿主权限隔离；权限升级会阻塞。
- 模型只能提出状态。Harness 仅从 `item/completed` 形成 receipt，并在 checker 通过后提交 `done`。
- evolver 只读返回声明式提议，由宿主写入隔离候选。候选不能包含 Python/Shell，不能更改模型、权限、预算、资格题或 gate 阈值；evolver 不能直接写 champion。显式 `evolve` 命令随后运行冻结 gate，候选通过后才由宿主晋升。
- 全局候选运行冻结 32 项资格集；`init` 会把同一资格集及 SHA-256 建为项目初始回归锚点。若要加入项目特异题，必须在生成候选前冻结 `.ai_research/regression_anchors/qualification.yaml` 并同步更新 `qualification.sha256`；缺失或 hash 不匹配时返回 `NOT_ADMITTED`。

## 结果解释

`PROMOTED` 表示 candidate 满足工程资格门，不表示统计学普适提升、论文结果复现或外部独立验证。`NOT_ADMITTED` 保留 incumbent；未通过 gate 的 candidate 不参与后续正式任务。

当前内置 `recuris-v1` 的首次冻结 gate 已完成，结果为 `NOT_ADMITTED`；详情见 [VALIDATION_REPORT.md](VALIDATION_REPORT.md)。资格运行固定为单次回答一个 turn、零工具动作、零任务内重试、100,000 token 上限、120 秒上限与最多三个并发 SDK turn。报告同时保存匿名 reviewer、每次 trial、token/时间成本、memory 增量和 task-level 配对统计。

模型凭据由 SDK 公开 `AsyncCodexClient` 的 thread/start 或 thread/resume 响应产生，保存 requested、resolved 和 model/rerouted 事件。研究运行写入 `model.json` 及 trace；演化写入 `evolution_model.json`；资格题与审阅保存各自的 model_configuration。这些凭据记录实际执行配置，不能由模型自述替代。配置变更只影响后续加载；已经运行的原生会话没有据此热加载的验证。

本轮会话继承验收见 [原始凭据](../template_audit/validation/sci_session_inheritance.json)：现役 CLI 0.162.1 下，gpt-6-astra 的 medium、ultra 两组新父会话均经原生 sci→writer/reviewer 链保持设置；含子 agent 历史的恢复也已实测完成。基础设施验收共 13 个完成 turn，另有旧绑定 runtime 的 2 个失败请求，未计入写作质量评测预算。

首次生成前核对 SDK 返回的模型与推理档位；明确不匹配或档位为 `None`（未核实）时停止，不猜测默认值。SDK 公开的 `UnknownNotification.params` 按原始事件内容读取，使新版子 agent 通知保留在 trace 中。
