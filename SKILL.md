---
name: vibe-codeing-software-testing
description: "VIBE-CODEING 软件测试 — 面向 AI 编码的意图验收控制面：建立经确认的意图基线、独立 oracle 与可核验的验收证据，按意图路由测试工具，诊断意图遗漏、误读与假绿门禁。触发短语：“意图违反”“意图验收测试”“AI 生成的测试可信吗”“验收测试设计”“网站验收测试”。适用于需求或设计定稿后、验收测试设计前、测试全绿仍疑偏离真实意图、审查现有测试集时。领域关键词：intent violation、oracle、区分性测试、test-the-test、工具路由、验收测试、门禁。"
---

# VIBE-CODEING 软件测试

核心：**先确认意图是否被捕获，再验证实现是否符合意图。** 测试全绿只证明已运行断言通过，不证明意图被完整验证。

定位：本技能是**控制面（control plane）**，不是测试工具集。加载技能的 Agent 是主控：它确认意图、定义 oracle、决定需要什么证据、选择能做到该观察的现有工具，并审核工具交回的证据；具体执行交给宿主已有的测试、浏览器、契约、测量或扫描工具。工具可替换，预期不能由工具反推。

## 铁律

1. **AI 只起草，不替负责人确认。** 只有权威文档的明确条款或人类负责人的回答可标 `confirmed`；AI 推断写 `proposed`，待决问题写 `open`。`proposed`/`open` 不得作为阻断断言。
2. **预期与实现分源。** 意图基线、误读、区分性案例与测试设计封存之前，不读取实现源码、不执行现有程序来推导预期。封存后才可读实现做导入、选择器、fixture、adapter 等机械接线。
3. **先区分再覆盖。** 每个 P0 已确认意图至少一个合理误读、一个区分性案例、一条同时关联该意图和误读的验收测试。覆盖不是测试数量或行覆盖率。
4. **测试也要被测试。** P0 必须有不触发真实实现的错误变体让断言失败的证据。禁止从当前实现输出生成 oracle/快照；禁止只断言状态码 200、不抛错或 mock 调用；被 mock 掉的行为必须由真实测试补证。
5. **工具是观察者，不是 oracle。** 先有已确认的 oracle，再选最贴近该意图、能观察真实边界的现有工具。工具通过只给观测结果，必须映射回意图；截图快照、当前实现输出或 mock 调用不能当正确性依据。工具缺失、未授权或无法观察该证据时，如实记 `unverified`，不得自行安装工具、改用空断言或把工具自报当通过。
6. **证据说话。** 结果必须来自实际运行并带所用工具/命令、代码版本、时间、日志引用与当前基线/设计版本。未运行、跳过、未知或过期均为 `unverified`，不得写成 `pass`。
7. **封存后改义留痕。** 修改已确认的意图、优先级、oracle、误读或测试设计，必须重开版本、递增版本号并重新确认。不得为了让测试变绿而改弱预期或断言。

## 产物（目标仓库 `docs/intent/<change-id>/`）

YAML/JSON 是机器可读源；`intent-ledger.md`、`questions.md`、`test-design.md` 只由脚本从 YAML 渲染，不手改作为依据。验收测试留在项目既有测试目录。

- `intent-baseline.yaml` — 范围、来源、意图、问题、决定；确认后封存。
- `test-design.yaml` — oracle、误读、区分性案例、测试映射、数据/mock/环境策略，以及 v0.2 的工具路由 `tools`/`tool_ids`；确认后封存。
- `evidence.yaml` — 实际运行结果与错误变体反查证据；可反复更新，不入封存哈希。
- `waivers.yaml` — 可选，仅 P1 的 release 豁免。
- `seal.json`、`gate-result.json` — 分别由 `seal.py`、`evaluate_gate.py --write` 生成。

## 执行流程（`<change>` 指变更目录）

1. **界定与取证。** 填基线模板的范围、来源与权威、意图；保留原文位置与摘录。现有代码与旧测试不是意图来源。没有人类负责人或权威材料时停下问，不编规则。
2. **提问与确认。** 问题只问会影响断言或放行的事；每个问题给出至少两种带具体例子和后果的解释，建议标注“建议（待确认）”。负责人回答后写入 `questions`/`decisions`，把确认结果写回意图的 `status`、`confirmation`、`oracle`。P0 有未决问题或缺 oracle 时只输出 `BLOCKED` 与问题单，不生成硬验收测试。
3. **封存基线（人工确认点 H1）。** 得到确认后运行 `seal.py ... baseline`；再 `render_views.py <change>`。运行 `intent_check.py --stage baseline` 应 `ok: true`。无确认不得封存。
4. **设计区分性测试并路由工具。** 从已封存基线写 oracle（可观测对象、期望、容差、时间窗、前置条件）；每个 P0 写合理误读与具体区分性案例；再决定测试层、数据、mock、环境。按工具路由参考，先查目标项目已有工具，选能观察该 oracle 的最简可用工具，登记 `tools`（用途、能力、限制、可用性）并在测试上用 `tool_ids` 关联；P0 区分性测试至少要有一个 `availability: available` 的工具。工具缺口入问题/缺口记录，不自行安装工具。NFR 必须有指标、阈值、方法、环境、窗口。**此时仍不读实现源码。**
5. **封存测试设计（人工确认点 H2）。** 人确认设计与 oracle 后运行 `seal.py ... test-design`；再 `render_views.py <change>`，运行 `intent_check.py --stage design` 应 `ok: true`。封存后才可读实现并写验收测试或最小 fixture，不得用实现改变预期。
6. **测试反查与实际运行（H3 仅用于豁免）。** 由声明的工具实际运行测试并把结果写入 `evidence.yaml`：P0 必须有错误变体测试失败的记录（`variant_result: fail`）；实际目标实现的 pass/fail 也必须带真实证据引用、工具/命令与版本。工具不可用或无法观察时留 `unverified`，不得改写为 `pass`。需 P1 豁免时才创建 `waivers.yaml`，P0 永不豁免。
7. **裁决。** 运行 `evaluate_gate.py <change> --write` 生成 `gate-result.json`，再运行 `intent_check.py --stage gate`。**命令退出 0 只表示记录结构一致，放行与否读 `verdicts` / `gates`**。汇报时必须同时给出 `merge` 与 `release` 的 verdict、阻断项和剩余风险。

## 核心命令

```text
python @scripts/seal.py <change> baseline --approved-by "<确认人>" --basis "<依据>"
python @scripts/render_views.py <change>
python @scripts/seal.py <change> test-design --approved-by "<确认人>" --basis "<依据>"
python @scripts/evaluate_gate.py <change> --write
python @scripts/intent_check.py <change> --stage baseline|design|gate
python @scripts/render_views.py <change> --check
```

`intent_check.py` 总是输出 JSON 诊断；`--stage gate` 看到的 `verdicts` 才是放行结论。`PASS` 只证明基线范围内证据充分，不证明穷尽了未言明意图。

## 模板与参考（按需读取）

| 文件 | 用途 |
|---|---|
| `templates/intent-baseline.yaml` | 基线模板（复制后填写，勿把占位内容当真实需求） |
| `templates/test-design.yaml` | 测试设计模板 |
| `templates/evidence.yaml` | 实际结果与区分性证据模板 |
| `templates/waivers.yaml` | P1 release 豁免模板（可选） |
| `templates/seal.schema.json`、`templates/gate-result.schema.json` | 输出结构契约 |
| `references/intent-and-questions.md` | 权源、状态、问题与决定格式 |
| `references/oracle-and-test-design.md` | oracle、误读、区分性测试、数据/mock、反查 |
| `references/tool-routing.md` | 控制面定位、意图到工具的路由、能力矩阵、工具登记与缺口 |
| `references/gate-and-evidence.md` | 证据、封存、裁决、改义与常见错误 |

上级边界：不改生产代码，不自行安装工具/浏览器/依赖，不自动安装 hook/CI，不自动提交；只写 `docs/intent/<change-id>/` 与（经同意的）验收测试/最小夹具。最终范围与限制见 [[07 coding project/vibe-codeing-software-testing/docs/任务清单|任务清单]] 与仓库 README。

## 记忆接口

- 执行前读取：`99 记忆/协作记忆.md`、`99 记忆/用户偏好.md`、相关领域状态文件（本技能为 `99 记忆/协作状态/技能清单.md`）。
- 执行中记录：关键决定、人工确认、修改要求与验证证据写入本次变更目录；不把未经确认的推断写成记忆事实。
- 执行后更新：技能开发或修改时更新技能领域状态文件、同步 `99 记忆/协作记忆.md`；新教训写入 `99 记忆/lessons-learned.md`。
