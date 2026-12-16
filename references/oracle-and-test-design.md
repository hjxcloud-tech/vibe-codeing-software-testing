# Oracle、误读与区分性测试

本参考用于第 3–5 步：从**已封存基线**设计 oracle 与验收测试，随后才用实现做机械接线。`test-design.yaml` 在读取实现前封存；实际运行与变体反查写 `evidence.yaml`，不回写进已封存设计。

## 1. 两条不可越过的边界

1. 设计 oracle、误读与测试预期时，只读已封存的 `intent-baseline.yaml` 与经确认的原文/示例。不得先去读实现或跑当前代码，再把它的输出写回预期。工具选择不得改变 oracle；工具只是观察手段，详见 `references/tool-routing.md`。
2. 只有确认 `test-design.yaml` 并运行 `seal.py ... test-design` 后，才能读实现做导入、选择器、fixture、adapter 等接线。接线中发现新的业务问题：写入 `open` 问题/基线变更，重新确认，不能就地改预期。

阶段隔离首先是流程纪律。v0.1 不提供形式化沙箱；如果实现已经存在，仍按此顺序。通过新上下文或独立子代理执行第 3–4 步可减少锚定，但不能声称具备强制隔离。

## 2. Oracle 写法

每个 P0 confirmed 意图在基线中必须已有一个完整 oracle，含：

| 字段 | 写什么 | 反例 |
|---|---|---|
| `observable` | 从哪里观察：返回值、状态、数据库记录、事件、指标 | “系统正确” |
| `expected` | 期望关系或具体例子，含足够边界值 | “结果合理” |
| `tolerance` | 精确相等、允许误差、比较口径 | 留空，或数值场景不写误差 |
| `window` | 何时观察：同步响应、提交后、重试后、某时间窗内 | “最终” |
| `preconditions` | 构造测试必须满足的前置状态 | 留空绕过状态条件 |

NFR 另需完整 `nfr`：`metric`、`threshold`、`method`、`environment`、`window`。没有测量方法或环境就写问题单，不能写成“性能良好”。对非确定性的时间、并发或外部依赖，在数据与环境策略里控制时间、种子、隔离与重试口径，不要用宽松断言掩盖未定义行为。

## 3. 误读候选：先问“会怎样合理地做错”

每个 P0 confirmed 意图至少一个 `M-*`。优先从常见误读中选：

- 比较边界：`>` 与 `>=`、包含与不包含、上下界方向；
- 默认与空值：空结果/报错/默认值混淆，零值与缺失混淆；
- 顺序与去重：首次/最优匹配、稳定排序、重复项处理；
- 失败语义：部分成功、原子回滚、重试幂等、超时；
- 数据语义：单位、舍入、时区、精度、大小写、空白；
- 角色与权限：可见性、越权、不可见字段泄露；
- 副作用与禁止行为：是否修改输入、是否发送通知、是否写审计；
- 兼容与保留行为：旧数据、旧接口、迁移与回滚。

`distinguishing_case` 必须让意图与误读产生不同可观测结果，并写出两边分别是什么。只有“实现不对”没有具体输入和结果的不算。模板：

```yaml
misreads:
  - id: M-001
    intent_id: INT-001
    description: "把严格大于 100 元实现为大于等于 100 元。"
    why_plausible: "满减活动常见写法把门槛写成包含等于号。"
    distinguishing_case:
      case_id: DC-001
      preconditions: "单一订单，无其他优惠"
      input: "订单金额 100.00 元"
      expected_intent: "应付 100.00 元，不打折"
      expected_misread: "应付 90.00 元，错误打折"
```

可以列多个误读；G1 只强制每个 P0 至少有一个并与测试建立有效映射。多列但无测试覆盖的误读不会增加证据。

## 4. `test-design.yaml` 结构

模板见 `templates/test-design.yaml`；顶层必须有：`schema_version: 1`、`change_id`、`design_version`、`baseline_version`、`strategy`、`data_strategy`、`mock_strategy`、`environment`、`misreads`、`tests`。v0.2 可选增加 `tools`（新设计应登记，见 `references/tool-routing.md`）。

- `strategy.rationale` 说明为何选择这些层与类型；`strategy.levels` 写实际使用的层，如 `unit`、`integration`、`contract`、`e2e`、`property`。
- `data_strategy` 写边界值、夹具、状态构造、隔离与时间/随机性控制。
- `environment` 写 `runner`、`command`、`constraints`；`command` 是实际运行入口，需与证据中的命令一致。
- `tools`（v0.2，可选）登记实际打算使用的工具：`id`（`TOOL-*`）、`name`、`purpose`、`capabilities`、`limits`、`availability`（`available`/`missing`/`unauthorized`/`not_checked`）、`version`。若填写 `tools`，每个测试必须用 `tool_ids` 关联；P0 区分性测试至少有一个 `available` 工具。工具通过不等于意图实现，`oracle_source` 不变。
- `mock_strategy` 为列表，可为空。非空时每条必须写明 `dependency`、`isolated_behavior`、`cannot_verify`、`covered_by`（对应 `AC-*` 列表）。mock 隔离掉的行为不能仅由 mock 调用断言证明；要由列出的真实测试补证。

测试映射：

```yaml
tests:
  - id: AC-001
    path: tests/test_pricing.py::PricingTest.test_hundred_is_not_discounted
    level: unit
    intent_ids: [INT-001]
    misread_ids: [M-001]
    oracle_source: [INT-001]    # 只能是 confirmed 的 INT-* 或确实影响该测试意图的 D-*
    tool_ids: [TOOL-001]        # 对应 tools[].id；工具不进入 oracle_source
    note: "同时检查 100.00 元不打折和 101.00 元打 9 折。"
```

约束：

- `AC-*`、`M-*`、`INT-*` 在各自命名空间内唯一；`M-*.intent_id` 与 `AC-*.intent_ids` 只能指向 `confirmed` 意图。
- 若测试写了 `misread_ids`，每个误读的 `intent_id` 必须在该测试的 `intent_ids` 中。
- `oracle_source` 不得是文件名、实现、快照、旧测试或自由文本；只填已确认意图 ID 与相关决定 ID。`D-*` 的 `affected_intents` 必须与该测试的意图相交。
- 若声明了 `tools`，所有测试都要有合法 `tool_ids`；工具缺失、未授权或未检查时相关测试证据不能算 `verified`（`evaluate_gate.py` 报 `TOOL_UNAVAILABLE`）。工具缺口如何降级、如何记录见 `references/tool-routing.md`。
- 每个 P0 confirmed 意图：至少一个 `M-*`；至少一条测试同时关联该意图与它的一条误读。否则 `intent_check --stage design` / `seal.py test-design` 报 G1 错误（`G1_NO_MISREAD`、`G1_NO_DISCRIMINATING_TEST`）。
- P1 的测试映射可选，但不验证会令发布门 `BLOCKED`，除非负责人做合规 P1 豁免。
- 写测试时才创建/接入最小 fixture 与运行配置。默认不生成整套框架；不改生产代码。测试文件头或注释记录 `INT-*`、`AC-*` 便于追踪。

## 5. 证据：`evidence.yaml` 不是测试设计的一部分

封存 `test-design.yaml` 时不能包含运行结果，否则“封存后写证据”会破坏哈希。运行结果与反查证据单独写入 `evidence.yaml`，它没有封存哈希，但 `gate-result.json` 会记录它的 SHA-256；证据或豁免变化后必须重算 gate-result，旧裁决随之失效。

### 5.1 区分性证据（test-the-test）

对每个 P0 意图至少找一条满足以下条件的证据：

1. 存在 `AC-*` 同时关联该意图与某个 `M-*`；
2. 在隔离副本上注入与误读一致的错误实现或错误变体（不污染生产代码/不提交）；
3. 运行该测试，测试应当**失败**，并指出预期差异；
4. 在 `discrimination` 记录 `test_id`、`misread_id`、`variant`、`variant_result: fail`、`evidence_ref`。

```yaml
discrimination:
  - test_id: AC-001
    misread_id: M-001
    variant: "临时把判定由 > 100 改为 >= 100（仅隔离副本）"
    variant_result: fail       # fail=测试抓住了误读；pass=没抓住；not_run=未验证
    evidence_ref: evidence/ac-001-variant.log
    note: "测试在 100.00 元边界断言失败。"
```

`variant_result: fail` 是期望的“测试在错误变体上失败”。`pass` 表示测试没抓住错误变体，不能算区分性证据；`not_run` 也不算。没有真实运行证据时，P0 不能 verified。

### 5.2 实际测试结果

```yaml
results:
  - test_id: AC-001
    status: pass              # pass|fail|not_run|blocked|invalid
    command: "python -m unittest tests.test_pricing.PricingTest.test_hundred_is_not_discounted"
    code_revision: "git:abc1234"
    executed_at: "2026-12-16T10:00:00+08:00"
    evidence_ref: evidence/ac-001.log
    baseline_version: 1
    design_version: 1
```

- 每个 `AC-*` 至多一条当前结果；多条请只保留最新当前证据。
- `pass`/`fail` 必须带真实命令、代码版本、执行时间、证据引用；证据可以是本地日志路径或外部 CI 记录引用，不强制复制大日志。
- `not_run`、`blocked`、`invalid` 均为 unverified；绝非通过。
- `baseline_version`、`design_version` 必须等于当前已封存版本；不相等就是过期证据，门禁按 `STALE_RESULT_VERSION` 处理为 unverified，不进入 PASS。
- 使用 mock 时，确保 `covered_by` 的真实测试也实际执行；mock 调用次数、日志出现、仅 200 状态等不能替代行为断言。

## 6. 常见反模式

| 反模式 | 为什么不算证据 |
|---|---|
| 先跑实现再填预期，或自动写入当前快照 | 把现状当意图，测试只能重复实现 |
| 只断言不抛错/状态码 200/日志出现 | 没验证业务可观测结果 |
| 只断言 mock 被调用、mock 返回预设值 | 验证了测试替身，未验证真实行为 |
| 用与实现相同的算法算期望值 | oracle 不独立，同错同过 |
| P0 只写 happy path，没有边界或误读案例 | 可能通过公开测试却违背真实意图 |
| 测试文件写了 `skip` 仍记 pass | 没运行不是通过；门禁应 BLOCKED |
| 改弱断言、删失败测试或改证据版本来让门禁变绿 | 改义必须先重开并重新确认，不可静默发生 |

## 7. 封存与下一步

确认点 H2：负责人确认 oracle、误读、区分性案例、测试映射与数据/环境策略后，运行：

```text
python <技能路径>/scripts/seal.py <change-dir> test-design --approved-by "<确认人>" --basis "<确认依据>" --at "<ISO 时间，可省>"
python <技能路径>/scripts/render_views.py <change-dir>
python <技能路径>/scripts/intent_check.py <change-dir> --stage design
```

`design_version` 与 `baseline_version` 是不同版本；基线改义后，即使测试设计文本不变，也要更新其 `baseline_version`、递增 `design_version` 并重新封存。门的计算与证据要求见 [[07 coding project/vibe-codeing-software-testing/references/gate-and-evidence|gate-and-evidence]]。
