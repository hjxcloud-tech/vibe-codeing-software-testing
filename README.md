# VIBE-CODEING 软件测试

GitHub 仓库：https://github.com/hjxcloud-tech/vibe-codeing-software-testing

一个面向 AI 编码的意图验收测试技能（v0.2）。它把测试重心从“实现是否通过既定测试”前移到“意图是否被捕获、oracle 是否独立、测试是否真的能区分误读、证据是否足以放行”。

它是**控制面（control plane）**，不是测试工具集：宿主 Agent 作为主控确认意图、定义 oracle、决定所需证据、路由到能观察该证据的现有工具，并审核工具交回的结果。工具可以换，预期不能由工具反推。

本仓库位于 Vault 的 `07 coding project/vibe-codeing-software-testing/`，同时是技能源目录。技能页面显示名为 **VIBE-CODEING 软件测试**；受 DSH 技能发现要求 `name` 必须为 kebab-case 的限制，注册标识为 `vibe-codeing-software-testing`。

## 它解决什么

吸收 DevIntent（arXiv:2608.07614）的核心结论：模型生成的代码可以通过公开测试却违反未写明的意图，但该研究是小样本试点，不能把论文的 54.5%–63.5% 当作所有项目比例。本技能不靠“多生成测试”应对，而是增加四道机制：

1. 经确认的意图基线：`confirmed` 只能来自权威条款或人的决定，AI 推断只记 `proposed`。
2. 独立 oracle：测试设计封存前不读实现；封存后才做机械接线。
3. 区分性测试：每个 P0 意图至少一个合理误读与能区分它的用例。
4. 测试反查与证据门禁：P0 测试须在错误变体上实际失败；未运行、跳过、过期或缺证据不算通过。
5. 按意图路由工具：先有已确认 oracle，再选能观察该行为的最简现有工具；工具是观察者，不是 oracle；工具缺失或不可用就记缺口并阻断，不自行安装或伪造通过。

## 环境与测试

- Python 3.10+
- PyYAML（见 `requirements.txt`）
- 无网络请求、无大模型 API 调用、无自动安装 hook。

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## 在一个目标项目中使用

产物默认放目标项目 `docs/intent/<change-id>/`。从 `templates/` 复制所需 YAML（不要复制成空项目符号后直接宣称完成）：

| 文件 | 用途 |
|---|---|
| `intent-baseline.yaml` | 范围、来源、意图、问题、决定 |
| `test-design.yaml` | oracle、误读、区分性案例、测试映射、策略 |
| `evidence.yaml` | 实际结果与变体反查 |
| `waivers.yaml` | 可选；仅 P1 的 release 豁免 |

主流程：

1. 填写意图基线，向负责人提问；未决 P0 或缺失 oracle 时不进入测试设计。
2. 人确认后封存基线，渲染 Markdown，校验 baseline 阶段。
3. 从封存基线设计 oracle、误读和区分性测试，并按 `references/tool-routing.md` 路由工具（v0.2 建议登记 `tools`/`tool_ids`）；不读实现源码。
4. 人确认测试设计后封存，才读实现做接线并写测试；封存后才可实际运行工具。
5. 用声明工具实际运行目标实现；同时用错误变体做 test-the-test。
6. 生成 merge/release 裁决并校验记录一致性。

命令（`<skill>` 指本仓库根目录，`<change>` 指目标项目中的变更目录）：

```powershell
python "<skill>/scripts/seal.py" "<change>" baseline --approved-by "<确认人>" --basis "<批准依据>"
python "<skill>/scripts/render_views.py" "<change>"
python "<skill>/scripts/intent_check.py" "<change>" --stage baseline

python "<skill>/scripts/seal.py" "<change>" test-design --approved-by "<确认人>" --basis "<确认依据>"
python "<skill>/scripts/render_views.py" "<change>"
python "<skill>/scripts/intent_check.py" "<change>" --stage design

# 运行验收测试、错误变体并填写 evidence.yaml 后
python "<skill>/scripts/evaluate_gate.py" "<change>" --write
python "<skill>/scripts/intent_check.py" "<change>" --stage gate
python "<skill>/scripts/render_views.py" "<change>" --check
```

**退出码 0 只表示该阶段记录有效**；`--stage gate` 是否放行必须读 JSON 的 `verdicts` 或 `gate-result.json` 的 `gates`。

## 默认门禁

| 级别 | 默认作用 |
|---|---|
| P0 | 进入 merge 与 release；违反、缺 oracle、缺测试、缺可用工具、缺区分性证据或过期结果会阻断 |
| P1 | 只进入 release；默认阻断发布，可由具名责任人按当前版本写入 release 豁免后转为 `CONDITIONAL` |
| P2 | 仅记录，不阻断 |

每个门禁内优先级：`FAIL` > `BLOCKED` > `CONDITIONAL` > `PASS`。

- `FAIL`：适用范围内有已确认意图被当前有效测试证明违反。
- `BLOCKED`：无 FAIL，但适用范围内有未验证意图（未运行、跳过、过期、缺测试或 P0 缺区分性证据）。
- `CONDITIONAL`：无 FAIL/BLOCKED，但适用范围内有合规 P1 豁免（默认只会出现在 release）。
- `PASS`：适用范围内全部 verified，无缺口、无豁免。

`PASS` 仅表示当前封存基线范围内证据充分，不证明穷尽未言明意图，也不替代代码评审、安全评审或业务验收。

## 产物与校验

目标变更目录默认结构：

```text
docs/intent/<change-id>/
  intent-baseline.yaml   # 机器可读源（封存）
  intent-ledger.md       # 渲染视图
  questions.md           # 渲染视图
  test-design.yaml       # 机器可读源（封存）
  test-design.md         # 渲染视图
  seal.json              # 封存记录；seal.py 生成
  evidence.yaml          # 实际运行与区分性证据；不封存，但哈希进入 gate-result
  waivers.yaml           # 可选 P1 release 豁免；哈希进入 gate-result
  gate-result.json       # evaluate_gate.py --write 生成
  evidence/...           # 可选日志；也可引用外部 CI
```

校验边界：

- `intent_check.py` 检查结构、引用、状态、G0/G1、封存哈希、证据到状态的映射与裁决一致性；它不判断自然语言 oracle 是否符合真实业务。
- `evaluate_gate.py` 确定性计算；不手改 `gate-result.json`。
- 证据或豁免变化后重算；封存哈希不匹配或版本过期会拒绝通过。
- 仅改测试接线（imports、选择器、fixture 名称）时注明机械改动；改断言/期望属于改义，按版本重开。

## 仓库结构

```text
vibe-codeing-software-testing/
  SKILL.md
  references/
    intent-and-questions.md
    oracle-and-test-design.md
    tool-routing.md
    gate-and-evidence.md
  templates/
    intent-baseline.yaml
    test-design.yaml
    evidence.yaml
    waivers.yaml
    seal.schema.json
    gate-result.schema.json
  scripts/
    intentlib.py
    intent_check.py
    seal.py
    render_views.py
    evaluate_gate.py
  tests/
    test_workflow.py
  docs/
    设计文档.md
    任务清单.md
    验收记录.md
  requirements.txt
  README.md
```

## 设计与决定

- 完整设计：`docs/设计文档.md`（仓库同步副本）；Vault 权威版：[[06 skill&agent/设计文档/20261216 VIBE-CODEING 软件测试设计|VIBE-CODEING 软件测试设计]]
- 用户 2026-12-16 确认：D1 显示名改为 VIBE-CODEING 软件测试；D2 工程置于 `07 coding project` 新目录；D3 直接生成代码；D4（默认门禁）与 D5（仅 skill、模板、校验脚本，不自动接 hook/CI）按设计默认执行。
- 设计文档中的两项实现层修正：运行结果与反查证据从封存的 `test-design.yaml` 拆到 `evidence.yaml`；`test-design.yaml` 不保存运行结果，基线也不预填测试引用，避免“封存后才写结果/映射”破坏哈希。详见设计文档与 `docs/验收记录.md`。

## v0.2 更新（2026-12-16）

- 明确控制面定位：主控选择证据与工具，工具只提供观测；oracle 始终来自已确认意图。
- 新增 `references/tool-routing.md`：按意图路由的顺序、候选工具能力矩阵（浏览器 E2E、API 契约、属性测试、无障碍、性能、安全、视觉比较等）、工具缺口处理与反模式。
- `test-design.yaml` 支持可选的 `tools` 与 `tests[].tool_ids`：工具登记含用途、能力、限制、可用性和版本。新设计建议/按技能流程登记；未声明 `tools` 的 v0.1 旧设计仍兼容。
- 若声明了 `tools`：每个测试必须有 `tool_ids`，P0 区分性测试至少关联一个 `available` 工具；工具不可用时即使结果写 `pass`，门禁仍判 `unverified` 并报 `TOOL_UNAVAILABLE`。
- 新增 1 项工具缺口测试，自动化测试共 22 项。

## 限制

- 只支持单个功能/变更，不做全库批量意图台账。
- 不修改生产代码，不自行安装工具、浏览器或依赖，不自动安装 hook/CI。
- 阶段隔离是流程约束，不是强制沙箱；需要更强隔离应另接独立执行环境/代理。
- P0 之外的 P1/P2 默认不做误读反查。
- 不内置浏览器自动化、无障碍、性能或安全工具；按 `tool-routing.md` 检查目标环境已有工具并记录缺口。
- 仅处理可观测、可写 oracle 的意图；无法观测的纯主观范围排除项放 `scope.out_of_scope`。
- 不声称已降低 IVR；需独立对照实验。

## 参考

- [DevIntent: How Much Does LLM-Generated Code Violate Developer Intent?](https://arxiv.org/html/2608.07614) 与配套仓库 [Research-DevIntent](https://github.com/anote-ai/Research-DevIntent)
- [agent-spec](https://github.com/ZhangHanDong/agent-spec)、[TraceSpec](https://github.com/knrl/tracespec)、[Spec Kit](https://github.com/github/spec-kit)、[OpenSpec](https://github.com/Fission-AI/OpenSpec)、[Superpowers](https://github.com/obra/superpowers)、[stop-that-shit](https://github.com/lennney/stop-that-shit)
- 机制借鉴与不照搬的边界见设计文档第 11 节。
