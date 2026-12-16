#!/usr/bin/env python3
"""Render human-readable Markdown views from canonical YAML artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from intentlib import (
    BASELINE_FILE,
    DESIGN_FILE,
    read_yaml,
    write_text_lf,
)

VIEW_LEDGER = "intent-ledger.md"
VIEW_QUESTIONS = "questions.md"
VIEW_DESIGN = "test-design.md"


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    text = str(value).strip()
    if not text:
        return "—"
    return text.replace("|", "\\|").replace("\n", "<br>")


def _code(value: Any) -> str:
    return f"`{value}`" if value not in (None, "") else "—"


def _join(values: Any) -> str:
    if isinstance(values, list):
        return "、".join(str(v) for v in values) if values else "—"
    return _cell(values)


def _bullets(values: Any) -> list[str]:
    if not isinstance(values, list) or not values:
        return ["- （无）"]
    return [f"- {v}" for v in values]


def _banner(source: str) -> list[str]:
    return [
        f"> 本文件由 `scripts/render_views.py` 根据 `{source}` 生成。",
        "> 需要修改时请改 YAML，再重新渲染；手工改动会被 `render_views.py --check` 判为漂移。",
        "",
    ]


def render_baseline_md(baseline: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 意图台账：{baseline.get('title', '')}")
    lines.append("")
    lines.extend(_banner(BASELINE_FILE))
    lines.append(
        f"- change_id：`{baseline.get('change_id', '')}`；baseline_version：`{baseline.get('baseline_version', '')}`"
    )
    lines.append("")

    scope = baseline.get("scope", {})
    lines.append("## 范围")
    lines.append("")
    lines.append(f"- 摘要：{scope.get('summary', '')}")
    lines.append("- 范围内：")
    lines.extend("  " + item for item in _bullets(scope.get("in_scope")))
    lines.append("- 范围外：")
    lines.extend("  " + item for item in _bullets(scope.get("out_of_scope")))
    lines.append("")

    lines.append("## 来源与权威")
    lines.append("")
    lines.append("| ID | 路径 | 标题 | 权威性质 | 修订 |")
    lines.append("|---|---|---|---|---|")
    for source in baseline.get("sources", []):
        lines.append(
            "| {id} | {path} | {title} | {authority} | {revision} |".format(
                id=_cell(source.get("id")),
                path=_cell(source.get("path")),
                title=_cell(source.get("title")),
                authority=_cell(source.get("authority")),
                revision=_cell(source.get("revision")),
            )
        )
    lines.append("")

    intents = [i for i in baseline.get("intents", []) if isinstance(i, dict)]
    lines.append("## 意图总览")
    lines.append("")
    lines.append("| ID | 优先级 | 状态 | 类型 | 意图 | 确认 |")
    lines.append("|---|---|---|---|---|---|")
    for intent in intents:
        confirmation = intent.get("confirmation") or {}
        confirmed_by = "—"
        if confirmation:
            confirmed_by = f"{confirmation.get('by', '')} / {confirmation.get('at', '')}"
        lines.append(
            "| {id} | {priority} | {status} | {kind} | {statement} | {confirmed} |".format(
                id=_cell(intent.get("id")),
                priority=_cell(intent.get("priority")),
                status=_code(intent.get("status")),
                kind=_cell(intent.get("kind")),
                statement=_cell(intent.get("statement")),
                confirmed=_cell(confirmed_by),
            )
        )
    lines.append("")

    lines.append("## 意图明细")
    lines.append("")
    for intent in intents:
        lines.append(
            f"### {intent.get('id', '')} · {intent.get('priority', '')} · {intent.get('status', '')}"
        )
        lines.append("")
        lines.append(f"**意图**：{intent.get('statement', '')}")
        lines.append("")
        source = intent.get("source", {})
        refs = _join(source.get("refs", []))
        lines.append(
            f"- 来源：{refs}；位置：{source.get('locator', '—')}；原文：“{source.get('quote', '—')}”"
        )
        lines.append(f"- 适用：{intent.get('applicability', '—')}")
        confirmation = intent.get("confirmation")
        if confirmation:
            lines.append(
                f"- 确认：{confirmation.get('by', '—')}，{confirmation.get('at', '—')}；依据：{confirmation.get('basis', '—')}"
            )
        else:
            lines.append("- 确认：未确认")
        oracle = intent.get("oracle")
        if isinstance(oracle, dict):
            lines.append("- Oracle：")
            lines.append(f"  - 可观测对象：{oracle.get('observable', '—')}")
            lines.append(f"  - 期望关系：{oracle.get('expected', '—')}")
            lines.append(f"  - 容差：{oracle.get('tolerance', '—')}")
            lines.append(f"  - 观测窗口：{oracle.get('window', '—')}")
            lines.append(f"  - 前置条件：{oracle.get('preconditions', '—')}")
        else:
            lines.append("- Oracle：未定义")
        nfr = intent.get("nfr")
        if isinstance(nfr, dict):
            lines.append(
                "- NFR：指标 {metric}；阈值 {threshold}；方法 {method}；环境 {environment}；窗口 {window}".format(
                    metric=nfr.get("metric", "—"),
                    threshold=nfr.get("threshold", "—"),
                    method=nfr.get("method", "—"),
                    environment=nfr.get("environment", "—"),
                    window=nfr.get("window", "—"),
                )
            )
        if intent.get("question_refs"):
            lines.append(f"- 关联问题：{_join(intent.get('question_refs'))}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_questions_md(baseline: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 意图问题与决定：{baseline.get('change_id', '')}")
    lines.append("")
    lines.extend(_banner(BASELINE_FILE))
    questions = [q for q in baseline.get("questions", []) if isinstance(q, dict)]
    open_questions = [q for q in questions if q.get("status") in ("open", "deferred")]
    closed_questions = [q for q in questions if q.get("status") not in ("open", "deferred")]

    def render_question(q: dict[str, Any]) -> None:
        lines.append(
            f"### {q.get('id', '')} · {q.get('priority', '')} · {q.get('status', '')} · {q.get('kind', '')}"
        )
        lines.append("")
        lines.append(f"**问题**：{q.get('question', '')}")
        lines.append("")
        lines.append(
            "- 关联意图：{ints}；负责人：{owner}".format(
                ints=_join(q.get("intent_refs", [])), owner=q.get("owner", "—")
            )
        )
        interpretations = q.get("interpretations", [])
        if isinstance(interpretations, list) and interpretations:
            lines.append("- 可能解释：")
            for item in interpretations:
                if not isinstance(item, dict):
                    continue
                lines.append(
                    "  - **{label}**：{example}；后果：{consequence}".format(
                        label=item.get("label", "—"),
                        example=item.get("example", "—"),
                        consequence=item.get("consequence", "—"),
                    )
                )
        if q.get("recommendation"):
            lines.append(f"- 建议（待确认）：{q.get('recommendation')}")
        if q.get("status") == "answered":
            lines.append(f"- 回答：{q.get('answer', '—')}")
            lines.append(f"- 回答人 / 时间：{q.get('answered_by', '—')} / {q.get('answered_at', '—')}")
            lines.append(f"- 决定：{_join(q.get('decision_refs', []))}")
        lines.append("")

    lines.append("## 待决问题")
    lines.append("")
    priority_rank = {"P0": 0, "P1": 1, "P2": 2}
    open_questions.sort(key=lambda q: (priority_rank.get(q.get("priority"), 9), str(q.get("id"))))
    if not open_questions:
        lines.append("（无）")
        lines.append("")
    else:
        for q in open_questions:
            render_question(q)

    lines.append("## 已回答或已关闭的问题")
    lines.append("")
    if not closed_questions:
        lines.append("（无）")
        lines.append("")
    else:
        for q in closed_questions:
            render_question(q)

    lines.append("## 决定记录")
    lines.append("")
    decisions = [d for d in baseline.get("decisions", []) if isinstance(d, dict)]
    if not decisions:
        lines.append("（无）")
        lines.append("")
    else:
        for decision in decisions:
            lines.append(f"### {decision.get('id', '')}")
            lines.append("")
            lines.append(f"- 决定：{decision.get('decision', '')}")
            lines.append(f"- 回答问题：{_join(decision.get('question_refs', []))}")
            lines.append(f"- 影响意图：{_join(decision.get('affected_intents', []))}")
            lines.append(
                f"- 决定人 / 时间：{decision.get('decided_by', '—')} / {decision.get('decided_at', '—')}"
            )
            lines.append(f"- 依据：{decision.get('basis', '—')}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_test_design_md(design: dict[str, Any], baseline: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"# 测试设计：{baseline.get('change_id', '')}")
    lines.append("")
    lines.extend(_banner(DESIGN_FILE))
    lines.append(
        f"- baseline_version：`{design.get('baseline_version', '')}`；design_version：`{design.get('design_version', '')}`"
    )
    lines.append("")

    strategy = design.get("strategy", {})
    lines.append("## 策略")
    lines.append("")
    lines.append(f"- 理由：{strategy.get('rationale', '—')}")
    lines.append(f"- 测试层：{_join(strategy.get('levels', []))}")
    lines.append("")
    lines.append("## 数据策略")
    lines.append("")
    lines.extend(_bullets(design.get("data_strategy")))
    lines.append("")
    lines.append("## Mock 与环境")
    lines.append("")
    mocks = [m for m in design.get("mock_strategy", []) if isinstance(m, dict)]
    if mocks:
        lines.append("| 依赖 | 隔离的行为 | 不能验证 | 由哪些真实测试补证 |")
        lines.append("|---|---|---|---|")
        for mock in mocks:
            lines.append(
                "| {dep} | {isolated} | {cannot} | {covered} |".format(
                    dep=_cell(mock.get("dependency")),
                    isolated=_cell(mock.get("isolated_behavior")),
                    cannot=_cell(mock.get("cannot_verify")),
                    covered=_join(mock.get("covered_by", [])),
                )
            )
    else:
        lines.append("无 mock 策略。")
    lines.append("")
    environment = design.get("environment", {})
    lines.append(f"- 测试入口：{environment.get('runner', '—')}")
    lines.append(f"- 运行命令：`{environment.get('command', '—')}`")
    if environment.get("constraints"):
        lines.append(f"- 环境限制：{environment.get('constraints')}")
    lines.append("")

    tools = [t for t in design.get("tools", []) if isinstance(t, dict)] if isinstance(design.get("tools"), list) else []
    lines.append("## 工具路由与能力限制")
    lines.append("")
    if tools:
        lines.append("| ID | 工具 | 用途 | 能力 | 限制 | 可用性 | 版本 |")
        lines.append("|---|---|---|---|---|---|---|")
        for tool in tools:
            lines.append(
                "| {id} | {name} | {purpose} | {caps} | {limits} | {availability} | {version} |".format(
                    id=_cell(tool.get("id")),
                    name=_cell(tool.get("name")),
                    purpose=_cell(tool.get("purpose")),
                    caps=_cell(_join(tool.get("capabilities", []))),
                    limits=_cell(tool.get("limits")),
                    availability=_cell(tool.get("availability")),
                    version=_cell(tool.get("version")),
                )
            )
    else:
        lines.append("（未登记工具计划；v0.1 兼容模式。v0.2 新设计应在 `test-design.yaml` 增加 `tools` 并在测试上用 `tool_ids` 关联。）")
    lines.append("")

    baseline_intents = [i for i in baseline.get("intents", []) if isinstance(i, dict)]
    tests = [t for t in design.get("tests", []) if isinstance(t, dict)]
    misreads = [m for m in design.get("misreads", []) if isinstance(m, dict)]

    lines.append("## 覆盖与追踪矩阵")
    lines.append("")
    lines.append("| 意图 | 优先级 | 已映射测试 | 误读候选 | 测试 oracle 来源 |")
    lines.append("|---|---|---|---|---|")
    for intent in baseline_intents:
        if intent.get("status") != "confirmed":
            continue
        iid = intent.get("id")
        own_tests = [t for t in tests if iid in t.get("intent_ids", [])]
        own_misreads = [m for m in misreads if m.get("intent_id") == iid]
        test_ids = [t.get("id") for t in own_tests]
        misread_ids = [m.get("id") for m in own_misreads]
        source_ids: list[str] = []
        for test in own_tests:
            for source in test.get("oracle_source", []):
                if source not in source_ids:
                    source_ids.append(source)
        lines.append(
            "| {iid} | {priority} | {tests} | {misreads} | {sources} |".format(
                iid=_cell(iid),
                priority=_cell(intent.get("priority")),
                tests=_cell(_join(test_ids)),
                misreads=_cell(_join(misread_ids)),
                sources=_cell(_join(source_ids)),
            )
        )
    lines.append("")

    lines.append("## 误读候选与区分性案例")
    lines.append("")
    if not misreads:
        lines.append("（无）")
        lines.append("")
    else:
        for misread in misreads:
            lines.append(f"### {misread.get('id', '')} → {misread.get('intent_id', '')}")
            lines.append("")
            lines.append(f"- 误读：{misread.get('description', '')}")
            lines.append(f"- 为何合理：{misread.get('why_plausible', '')}")
            case = misread.get("distinguishing_case", {})
            lines.append(f"- 区分性案例 `{case.get('case_id', '—')}`：")
            if case.get("preconditions"):
                lines.append(f"  - 前置条件：{case.get('preconditions')}")
            lines.append(f"  - 输入：{case.get('input', '—')}")
            lines.append(f"  - 按意图：{case.get('expected_intent', '—')}")
            lines.append(f"  - 按误读：{case.get('expected_misread', '—')}")
            lines.append("")

    lines.append("## 验收测试映射")
    lines.append("")
    if not tests:
        lines.append("（无）")
        lines.append("")
    else:
        for test in tests:
            lines.append(f"### {test.get('id', '')} · {test.get('level', '')}")
            lines.append("")
            lines.append(f"- 位置：`{test.get('path', '—')}`")
            lines.append(f"- 关联意图：{_join(test.get('intent_ids', []))}")
            lines.append(f"- 针对误读：{_join(test.get('misread_ids', []))}")
            lines.append(f"- Oracle 来源：{_join(test.get('oracle_source', []))}")
            if test.get("tool_ids"):
                lines.append(f"- 工具：{_join(test.get('tool_ids', []))}")
            if test.get("note"):
                lines.append(f"- 备注：{test.get('note')}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_views(change_dir: str | Path) -> dict[str, str]:
    base = Path(change_dir)
    baseline = read_yaml(base / BASELINE_FILE)
    if not isinstance(baseline, dict):
        raise ValueError("intent-baseline.yaml 顶层必须为映射")
    views = {
        VIEW_LEDGER: render_baseline_md(baseline),
        VIEW_QUESTIONS: render_questions_md(baseline),
    }
    design_path = base / DESIGN_FILE
    if design_path.is_file():
        design = read_yaml(design_path)
        if not isinstance(design, dict):
            raise ValueError("test-design.yaml 顶层必须为映射")
        views[VIEW_DESIGN] = render_test_design_md(design, baseline)
    return views


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 YAML 渲染 Markdown 审阅视图，或检查漂移。")
    parser.add_argument("change_dir", help="变更目录")
    parser.add_argument("--check", action="store_true", help="只检查现有视图与渲染结果是否一致")
    args = parser.parse_args(argv)
    base = Path(args.change_dir)
    try:
        views = build_views(base)
    except Exception as exc:
        print(json.dumps({"ok": False, "mode": "check" if args.check else "write", "error": str(exc)}, ensure_ascii=False, indent=2))
        return 1
    if args.check:
        drift: list[str] = []
        for name, expected in views.items():
            path = base / name
            actual = path.read_text(encoding="utf-8") if path.is_file() else None
            if actual != expected:
                drift.append(name)
        report = {"ok": not drift, "mode": "check", "drift": drift, "checked": sorted(views)}
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if not drift else 1
    for name, content in views.items():
        write_text_lf(base / name, content)
    report = {"ok": True, "mode": "write", "written": sorted(views)}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
