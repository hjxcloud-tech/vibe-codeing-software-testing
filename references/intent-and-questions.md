# 意图基线与问题决策

本参考用于第 0–2 步：把来源材料变成**有权源、可证伪、经确认**的意图基线。产物为 `docs/intent/<change-id>/intent-baseline.yaml`，再由脚本渲染 `intent-ledger.md` 与 `questions.md`。

## 1. 权源规则

- 只有两类内容可写成 `confirmed`：权威文档中明确、可定位的条款；或人类负责人对某个具体问题的回答/决定。
- AI 从常识、类似产品、现有代码、旧测试推测出的内容，一律先写 `proposed` 或写成 `open` 问题。
- 代码和现有测试只反映“现在怎么做”，不是“应该怎么做”。封存前不读实现来推导预期。已有实现审计也先从设计/需求材料建立基线。
- 多份权威材料矛盾时，记 `conflict` 问题并交给负责人，不按“通常做法”或文档新旧自行排序。
- 确认记录保存确认人、时间和依据，但本工具不做密码学身份认证；不要代替他人或编造批准记录。

## 2. 取证分类

除功能外，逐一检查是否遗漏：结果、规则、边界、数据语义、失败语义、副作用、禁止行为、NFR、兼容性、需保留的既有行为。对每一条只写成一条可判断的义务；复合条件拆成多条 `INT-*`。纯范围排除项放 `scope.out_of_scope`，不冒充可观测的硬断言。

## 3. `intent-baseline.yaml` 结构

顶层必须包含：`schema_version: 1`、`change_id`、`title`、`baseline_version`、`scope`、`sources`、`intents`、`questions`、`decisions`。字段模板见技能仓库 `templates/intent-baseline.yaml`。

### 3.1 scope 与 sources

```yaml
scope:
  summary: "本次改变的外部行为"
  in_scope: ["范围内的行为"]
  out_of_scope: ["明确不做的行为"]
sources:
  - id: SRC-001
    path: docs/pricing-design.md
    title: 价格设计 v1.0
    authority: approved-design      # 如 approved-design / approved-requirement / contract / human-decision / policy
    revision: "1.0"
```

每个意图的 `source.refs` 必须引用一个 `SRC-*`；`locator` 与 `quote` 必须给出可回查的位置和原文摘录。

### 3.2 意图条目与状态

```yaml
intents:
  - id: INT-001
    statement: "订单金额严格大于 100 元时按 9 折；等于 100 元时原价。"
    kind: boundary        # outcome|rule|boundary|data|failure|side_effect|non_goal|nfr|compatibility|protected_behavior
    priority: P0          # P0|P1|P2，优先级由负责人确认
    status: confirmed     # proposed|confirmed|open|rejected|superseded
    source:
      refs: [SRC-001]
      locator: "§2.1"
      quote: "订单金额严格大于 100 元时，按 9 折计算；等于 100 元时不打折。"
    confirmation:
      by: "产品负责人"
      at: "2026-12-16T09:00:00+08:00"
      basis: "设计 v1.0 已批准"
    applicability: "单一订单且无其他优惠"
    oracle:
      observable: "计价接口返回的应付金额"
      expected: "100.00 元订单应付 100.00 元；101.00 元订单应付 90.90 元"
      tolerance: "精确到分，无容差"
      window: "同步调用返回时"
      preconditions: "无其他折扣或优惠券"
    nfr: null
    question_refs: []
```

- 合法状态变化：`proposed → confirmed / open / rejected`；`open → confirmed / rejected`；`confirmed → superseded`（只能经封存后的改义流程）。
- `confirmed` 必须有 `confirmation.by / at / basis`；`proposed` 或 `open` 不填确认，也不能作为阻断依据。
- P0 意图必须 `confirmed` 且 oracle 完整；否则基线门 G0 不通过。至少需要一条 confirmed P0。
- `kind: nfr` 且 `confirmed` 时必须同时有完整 `nfr`：`metric`、`threshold`、`method`、`environment`、`window`。任一缺失即 `NFR_INCOMPLETE`。
- 删除或重编号不是改义方式。作废项保留原 ID 并标 `superseded`（可在说明字段记录替代者），不要悄悄删除。

## 4. 问题与决定

问题写在 `questions`，回答不能直接散落在备注里。只有负责人回答后，才把回答写成决定并更新意图。一个问题至少包含两个带具体输入/场景和可观测后果的解释；`recommendation` 只能是“建议（待确认）”。

```yaml
questions:
  - id: Q-001
    intent_refs: [INT-001]
    kind: missing_boundary     # ambiguous_term|missing_oracle|missing_boundary|conflict|missing_authority|nfr_not_measurable
    question: "订单金额恰好为 100 元时是否享受 9 折？"
    interpretations:
      - label: "A"
        example: "100.00 元订单也打 9 折，应付 90.00 元"
        consequence: "AC-001 的 100 元用例应断言 90.00 元"
      - label: "B"
        example: "100.00 元订单不打折，应付 100.00 元"
        consequence: "AC-001 的 100 元用例应断言 100.00 元"
    priority: P0
    owner: "产品负责人"
    status: answered          # open|answered|deferred|rejected
    answer: "B"
    answered_by: "产品负责人"
    answered_at: "2026-12-16T09:10:00+08:00"
    decision_refs: [D-001]
decisions:
  - id: D-001
    question_refs: [Q-001]
    decision: "仅订单金额严格大于 100 元时享受 9 折；100 元原价。"
    decided_by: "产品负责人"
    decided_at: "2026-12-16T09:10:00+08:00"
    basis: "2026-12-16 需求评审问答"
    affected_intents: [INT-001]
```

规则：

- `answered` 的问题必须带 `answer`、`answered_by`、`answered_at`、`decision_refs`；每个决定必须反向列出该问题。
- 问题的 `intent_refs`、决定的 `affected_intents` 必须指向现有意图 ID。
- `priority: P0` 的问题若 `status` 为 `open` 或 `deferred`，G0 不通过（`P0_QUESTION_UNRESOLVED`）。
- `rejected` 只能表示负责人明确拒绝该问题/认为其不成立；不是“没时间回答”的别名。
- 回答后再检视受影响的意图 `status`、`confirmation`、`oracle`：必要时从 `open` 改为 `confirmed`，补全 oracle，把 `question_refs` 挂在意图上。

## 5. 停止条件与确认点

遇到以下情况，不进入测试设计：

- 没有权威输入，或没有能回答 P0 问题的人类负责人；
- P0 问题未答、P0 规则冲突未决；
- P0 意图仍为 `proposed`/`open`，或缺可观测 oracle；
- NFR 缺指标、阈值、测量方法、测量环境或窗口。

确认点 H1：负责人确认范围、优先级、问题答案与 oracle 后，由**人**明确同意封存。之后运行：

```text
python <技能路径>/scripts/seal.py <change-dir> baseline --approved-by "<确认人>" --basis "<批准文档版本/问答记录>" --at "<ISO 时间，可省>"
python <技能路径>/scripts/render_views.py <change-dir>
python <技能路径>/scripts/intent_check.py <change-dir> --stage baseline
```

`seal.py` 先验证 G0 内容并在通过后写入 `seal.json`（含 baseline 版本、SHA-256、确认人、时间和 history）。不要让 `intent_check.py --stage baseline` 在封存前一定成功；它检查的是已封存状态。封存后改了基线，需递增 `baseline_version` 并重新封存；脚本会清空当前 `test_design` 封存，必须重做/重封存测试设计。
