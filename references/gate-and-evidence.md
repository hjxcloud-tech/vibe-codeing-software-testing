# 证据、封存与门禁

本参考用于第 6 步与全流程的收尾：如何写 `evidence.yaml`、何时封存、如何计算与核验 `gate-result.json`，以及怎样改义而不制造假绿。

## 1. 文件角色与封存规则

变更目录（默认 `docs/intent/<change-id>/`）内：

| 文件 | 是否入封存哈希 | 作用 |
|---|---|---|
| `intent-baseline.yaml` | 是（baseline） | 范围、来源、意图、问题、决定；确认后封存 |
| `test-design.yaml` | 是（test-design） | oracle、误读、区分性案例、测试映射、数据/mock/环境；确认后封存 |
| `evidence.yaml` | 否 | 实际运行结果与变体反查；可在测试运行后更新 |
| `waivers.yaml` | 否（其哈希写入 gate-result） | 可选的 P1 release 豁免 |
| `seal.json` | 不适用 | 记录版本、SHA-256、确认人、时间、history |
| `gate-result.json` | 不适用 | 由评估器确定性生成；含 evidence/waiver 哈希和 merge/release 裁决 |

`seal.json` 由脚本生成，不手写：

```text
python <skill>/scripts/seal.py <change> baseline --approved-by "<确认人>" --basis "<依据>" --at "<可选 ISO 时间>"
python <skill>/scripts/seal.py <change> test-design --approved-by "<确认人>" --basis "<依据>" --at "<可选 ISO 时间>"
```

规则：

- 先封存 baseline（H1），才能封存 test-design（H2）；未封存或哈希与当前文件不符时不得进入后续门禁。
- 重新封存改了内容的 baseline 时，必须在 YAML 递增 `baseline_version`，否则报 `VERSION_MUST_INCREASE`；成功后脚本清空当前 `test_design` 封存，须更新 `test-design.yaml` 的 `baseline_version`（必要时递增 `design_version`）并重封存。
- 重新封存改了内容的测试设计时，必须递增 `design_version`；同样内容的重复封存被告知已封存。
- `seal.json` 的 `history` 保留每次封存记录，用于追溯。不要手工改封存记录。

## 2. 证据结构 `evidence.yaml`

顶层：`schema_version: 1`、`change_id`、`discrimination: []`、`results: []`。字段细节见 [[07 coding project/vibe-codeing-software-testing/references/oracle-and-test-design|oracle-and-test-design]] 第 5 节与 `templates/evidence.yaml`。

- `discrimination[]`：`test_id`、`misread_id`、`variant`、`variant_result`（`fail`/`pass`/`not_run`）、`evidence_ref`。`variant_result: fail` 表示测试在错误变体上失败（成功区分），**不是**负结果。
- `results[]`：每个 `AC-*` 至多一条当前结果：`status`（`pass`/`fail`/`not_run`/`blocked`/`invalid`）、`command`、`code_revision`、`executed_at`、`evidence_ref`、`baseline_version`、`design_version`。`pass`/`fail` 必须带实际命令、代码版本、时间与证据引用。
- v0.2 起，`command` 应能看出实际调用的工具与关键参数；工具版本、能力与限制记在 `test-design.yaml` 的 `tools`，测试用 `tool_ids` 引用。工具只提供观察结果，不改变 `oracle_source`。详见 `references/tool-routing.md`。
- 证据可以是 `evidence/` 下日志，也可以是指向 CI 运行的外部引用字符串；不要谎填未运行的命令或版本。
- 证据不封存，但每次 `evaluate_gate.py --write` 会把当前 `evidence.yaml` 与 `waivers.yaml` 的 SHA-256 写进 `gate-result.json`。之后改了证据而未重算，旧 gate-result 会被 `intent_check.py --stage gate` 判为不一致。

## 3. 逐意图状态

| 状态 | 成立条件 |
|---|---|
| `verified` | 该意图映射的全部测试都有当前版本（baseline/design 版本匹配）的有效 `pass` 结果；P0 另有有效区分性证据（错误变体上测试 `fail` 且带引用） |
| `violated` | 至少一条当前版本的有效测试 `fail` |
| `unverified` | 无测试、无结果、结果为 `not_run`/`blocked`/`invalid`、结果版本过期、所用工具不可用/未授权/未检查、缺 P0 区分性证据，或部分测试无有效通过 |
| `waived` | 只有 P1，在 release 门适用范围内，且当前版本有有效豁免；不能用于 P0 |

证据映射规则：

- 一个意图的所有关联测试都必须有当前有效证据；有任一 `fail` 判 `violated`；否则有任一未验证项判 `unverified`；全部通过后才可能 `verified`。
- P0 没有“部分通过就算过”。缺一条 P0 必需证据即不能放行。
- P1 豁免只接受 `P0` 以外的 P1；P2 不参与任何阻断，不能用于豁免 P0。
- 测试声明的工具 `availability` 不是 `available` 时，即使 `results[].status` 写 `pass`，该意图仍为 `unverified` 并带 `TOOL_UNAVAILABLE:<TOOL-ID>`；工具缺失不能靠改写断言或自报通过消解。v0.1 兼容模式下未声明 `tools` 的旧设计不触发此项。

## 4. 默认优先级、门禁与裁决

| 级别 | 默认门禁作用 |
|---|---|
| P0 | 进入 merge 与 release；违反或缺证据影响两个门 |
| P1 | 只进入 release；默认阻断发布，可由具名责任人接受风险后 `waived` |
| P2 | 只记录，不影响放行 |

`merge` 与 `release` **分别计算**，每个门禁内按 **FAIL > BLOCKED > CONDITIONAL > PASS** 判定：

1. **FAIL**：适用范围内存在 `violated` 意图（P0；或发布门的 P1，未被合规豁免）。有 `FAIL` 时同时存在的缺口不再把结论降成 BLOCKED。
2. **BLOCKED**：没有 FAIL，但适用范围内有 `unverified` 意图（未运行、跳过、过期、缺测试、缺 P0 区分性证据、缺 oracle、工具不可用/未授权等）。
3. **CONDITIONAL**：没有 FAIL/BLOCKED，但适用范围内存在 `waived` 的 P1 缺口。默认规则只可能在 release 出现。
4. **PASS**：适用范围内全部 `verified`，无缺口、无豁免。

不要这样汇报：

- `intent_check.py --stage gate` 退出 0 只说记录一致，不代表 PASS；必须读 `verdicts` 或 `gate-result.json` 的 `gates.merge.verdict` 与 `gates.release.verdict`。
- 某条 P0 未运行、被跳过或只有“已手工验证”的描述时，结果只能是 BLOCKED，不是 PASS。
- `CONDITIONAL` 不能覆盖 P0 缺口；若 P0 存在未验证，输出 BLOCKED。
- `PASS` 只表示当前封存基线范围内的证据充分；不表示未言明意图已经穷尽，也不证明代码没有其他 Bug。
- 新增或改动任何证据/豁免后重新 `evaluate_gate.py --write`；旧 verdict 不用人工改。

## 5. 豁免 `waivers.yaml`

只有需要接受 P1 的 release 缺口时才创建。没有则该文件不必存在，`gate-result` 中 `waivers_sha256` 为 `null`。

```yaml
schema_version: 1
change_id: demo-discount
waivers:
  - intent_id: INT-002
    accepted_by: "发布负责人"
    accepted_at: "2026-12-16T11:00:00+08:00"
    reason: "本次内部试用暂缓分角舍入验证，下一迭代补齐。"
    scope: release
    baseline_version: 1
    design_version: 1
```

校验会拒绝 P0 豁免（`P0_WAIVER_FORBIDDEN`）、非 release 范围、重复豁免、过期版本或非 P1 的默认豁免。豁免是具名接受剩余风险，不是测试通过。被豁免的 P1 在 release 将 intent 状态记为 `waived` 并以 `CONDITIONAL` 汇报，不显示为 `verified`。

## 6. 生成与校验命令

完整收尾顺序：

```text
python <skill>/scripts/render_views.py <change>
python <skill>/scripts/intent_check.py <change> --stage baseline
python <skill>/scripts/intent_check.py <change> --stage design
python <skill>/scripts/evaluate_gate.py <change> --write
python <skill>/scripts/intent_check.py <change> --stage gate
python <skill>/scripts/render_views.py <change> --check
```

- `intent_check.py` 总是输出 JSON。退出 0 = 该阶段校验通过，退出 1 = 有错误。对 `--stage gate`，请同时检查输出里的 `verdicts`，不要把退出码当放行结论。
- `evaluate_gate.py` 不加 `--write` 只打印结果；`--write` 写 `gate-result.json` 并返回短摘要（含 `verdicts`）。校验失败（例如封存无效或证据引用了不存在的测试）返回 1。
- `render_views.py --check` 检查 `intent-ledger.md`、`questions.md`、`test-design.md` 是否与 YAML 渲染结果一致；不一致返回 1。修改一律改 YAML 再渲染。
- 校验器只机械检查结构、引用、版本、哈希、G0/G1、证据到状态的映射和裁决规则。语义正确性必须由负责人确认，脚本不判断自然语言 oracle 是否符合真实业务。

## 7. 改义与失败恢复

1. **需求/意图变化**：改 `intent-baseline.yaml`，递增 `baseline_version`，更新确认记录；重跑 `seal.py ... baseline`（旧 `test_design` 封存会清空）；把受影响的 `open` 问题走问答/决定；重渲染。之后更新 `test-design.yaml` 的 `baseline_version`（内容若有变则递增 `design_version`），重新封存、重新跑/补证据。
2. **只改测试实现机械接线**（imports、选择器、fixture 名），不改预期和断言：在变更记录或证据说明中标为机械改动，不重封存基线；若测试文件的语义或断言变了，应按测试设计改义处理。
3. **测试失败**：保留 `fail` 结果；不要为了变绿改弱断言/删除证据。若确属代码缺陷，让实现修复后重新运行并记录新的真实证据；若确属意图/oracle 错，按第 1 步重开确认。
4. **证据过期**（result 的版本落后）：重跑关联测试，更新结果中的 baseline/design 版本和证据引用；然后重算 gate-result。
5. **证据/测试漏洞**：若缺 P0 误读反查，补做错误变体测试或如实保留 BLOCKED；若 P1 接受风险，按第 5 节写豁免并重算。
6. **旧 gate-result 不一致**：不要手改 `gate-result.json`；运行 `evaluate_gate.py --write` 重新计算；若仍是 BLOCKED/FAIL，如实报告。

## 8. 常见校验错误

| 代码（示例） | 含义与处置 |
|---|---|
| `P0_INTENT_NOT_CONFIRMED` / `P0_ORACLE_MISSING` | P0 尚未由人确认或缺 oracle；回到 H1 补齐，不能自己改成 confirmed |
| `P0_QUESTION_UNRESOLVED` | P0 问题仍 open/deferred；请负责人回答并写决定 |
| `G1_NO_MISREAD` / `G1_NO_DISCRIMINATING_TEST` | 测试设计缺 P0 误读或区分性测试映射；补 `misreads` 与 `tests`，不是先读代码 |
| `TEST_TOOL_MISSING` / `UNKNOWN_TOOL_REF` | 已声明 `tools`，但测试没有 `tool_ids` 或引用了不存在的工具；补齐路由或撤掉无效引用 |
| `G1_NO_AVAILABLE_TOOL` | P0 区分性测试没有 `availability: available` 的工具；先解决工具缺口，不自行安装/授权 |
| `TOOL_UNAVAILABLE:<TOOL-ID>`（gate-result.reasons） | 已封存设计的工具不可用而证据却写 pass；重跑/换可用工具并重开版本，或如实保持 BLOCKED |
| `UNCONFIRMED_INTENT` / `UNCONFIRMED_ORACLE_SOURCE` | 测试/misread 引用了 proposed/open 意图；只能引用 confirmed 或把意图先确认 |
| `SEAL_HASH_MISMATCH` | 封存后 YAML 被改；重开版本并重新确认封存，勿手改 seal.json |
| `BASELINE_VERSION_MISMATCH` | test-design 仍对旧基线版本；更新其 baseline_version 并重封存 |
| `VERSION_MUST_INCREASE` / `ALREADY_SEALED` | 改义须递增版本；同版同内容不必重复封存 |
| `GATE_RESULT_MISMATCH` | gate-result 与封存/证据/豁免/规则不一致；重跑 evaluate_gate.py --write，不要手改 |
| `WAIVER_VERSION` / `P0_WAIVER_FORBIDDEN` | 豁免版本过期或试图豁免 P0；更新/移除，P0 必须验证 |

向用户汇报时至少给出：范围（change_id / 封存版本）、`merge` 与 `release` 两个 verdict、逐意图状态与阻断原因、未解决的 P0 问题、接受的 P1 豁免（如有）、仍未验证或未覆盖的范围。不要把“测试全部通过”当结论；把“在封存基线范围内有哪些证据、还缺什么”说清楚。
