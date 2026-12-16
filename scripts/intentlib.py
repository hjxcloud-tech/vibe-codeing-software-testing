#!/usr/bin/env python3
"""Core data model, validation and gate evaluation for VIBE-CODEING 软件测试.

The module is deliberately deterministic and offline.  The only third-party
dependency is PyYAML.  It validates structure, provenance links, seals,
evidence freshness and verdict consistency; it does not judge whether a
natural-language oracle reflects the real business intent.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml


SCHEMA_VERSION = 1
POLICY = "vibe-codeing-software-testing-v0.1-default"

BASELINE_FILE = "intent-baseline.yaml"
DESIGN_FILE = "test-design.yaml"
EVIDENCE_FILE = "evidence.yaml"
WAIVERS_FILE = "waivers.yaml"
SEAL_FILE = "seal.json"
GATE_FILE = "gate-result.json"

INTENT_KINDS = {
    "outcome",
    "rule",
    "boundary",
    "data",
    "failure",
    "side_effect",
    "non_goal",
    "nfr",
    "compatibility",
    "protected_behavior",
}
PRIORITIES = ("P0", "P1", "P2")
INTENT_STATUSES = ("proposed", "confirmed", "open", "rejected", "superseded")
QUESTION_KINDS = {
    "ambiguous_term",
    "missing_oracle",
    "missing_boundary",
    "conflict",
    "missing_authority",
    "nfr_not_measurable",
}
QUESTION_STATUSES = ("open", "answered", "deferred", "rejected")
RESULT_STATUSES = ("pass", "fail", "not_run", "blocked", "invalid")
VARIANT_RESULTS = ("fail", "pass", "not_run")
ORACLE_FIELDS = ("observable", "expected", "tolerance", "window", "preconditions")
NFR_FIELDS = ("metric", "threshold", "method", "environment", "window")

_INTENT_ID_RE = re.compile(r"^INT-\d{3,}$")
_QUESTION_ID_RE = re.compile(r"^Q-\d{3,}$")
_DECISION_ID_RE = re.compile(r"^D-\d{3,}$")
_MISREAD_ID_RE = re.compile(r"^M-\d{3,}$")
_TEST_ID_RE = re.compile(r"^AC-\d{3,}$")
_TOOL_ID_RE = re.compile(r"^TOOL-\d{3,}$")
_SOURCE_ID_RE = re.compile(r"^SRC-\d{3,}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
TOOL_AVAILABILITY = ("available", "missing", "unauthorized", "not_checked")

Issue = dict[str, str]


def issue(code: str, path: str, message: str) -> Issue:
    return {"code": code, "path": path, "message": message}


def is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_positive_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 1


def _require_text(
    issues: list[Issue], obj: dict[str, Any], key: str, path: str, *, code: str = "MISSING_FIELD"
) -> str | None:
    value = obj.get(key)
    if not is_text(value):
        issues.append(issue(code, f"{path}.{key}", "必须为非空字符串"))
        return None
    return value.strip()


def _require_id(
    issues: list[Issue], value: Any, pattern: re.Pattern[str], path: str, label: str
) -> str | None:
    if not isinstance(value, str) or not pattern.fullmatch(value):
        issues.append(issue("INVALID_ID", path, f"{label} 不符合格式"))
        return None
    return value


def _require_string_list(
    issues: list[Issue],
    obj: dict[str, Any],
    key: str,
    path: str,
    *,
    nonempty: bool = True,
    code: str = "INVALID_LIST",
) -> list[str]:
    value = obj.get(key)
    if not isinstance(value, list):
        issues.append(issue(code, f"{path}.{key}", "必须为列表"))
        return []
    if nonempty and not value:
        issues.append(issue(code, f"{path}.{key}", "不得为空列表"))
    for idx, item in enumerate(value):
        if not is_text(item):
            issues.append(issue(code, f"{path}.{key}[{idx}]", "列表项必须为非空字符串"))
    return [v for v in value if isinstance(v, str)]


def read_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_text_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def write_json_lf(path: Path, data: Any) -> None:
    write_text_lf(path, json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def to_json_bytes(data: Any) -> bytes:
    return (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _read_yaml_rel(change_dir: Path, rel: str, issues: list[Issue]) -> dict[str, Any] | None:
    path = change_dir / rel
    if not path.is_file():
        issues.append(issue("MISSING_FILE", rel, "缺少文件"))
        return None
    try:
        loaded = read_yaml(path)
    except Exception as exc:  # YAML and I/O errors are both file-level diagnostics.
        issues.append(issue("YAML_ERROR", rel, f"YAML 解析失败：{exc}"))
        return None
    if not isinstance(loaded, dict):
        issues.append(issue("NOT_A_MAPPING", rel, "顶层必须为 YAML 映射"))
        return None
    return loaded


def _read_json_rel(change_dir: Path, rel: str, issues: list[Issue]) -> dict[str, Any] | None:
    path = change_dir / rel
    if not path.is_file():
        issues.append(issue("MISSING_FILE", rel, "缺少文件"))
        return None
    try:
        loaded = read_json(path)
    except Exception as exc:
        issues.append(issue("JSON_ERROR", rel, f"JSON 解析失败：{exc}"))
        return None
    if not isinstance(loaded, dict):
        issues.append(issue("NOT_A_MAPPING", rel, "顶层必须为 JSON 对象"))
        return None
    return loaded


def _validate_oracle(
    issues: list[Issue], oracle: Any, path: str, *, required: bool
) -> None:
    if oracle is None:
        if required:
            issues.append(issue("P0_ORACLE_MISSING", path, "P0 confirmed 意图必须有 oracle"))
        return
    if not isinstance(oracle, dict):
        issues.append(issue("ORACLE_INVALID", path, "oracle 必须为映射"))
        return
    for field in ORACLE_FIELDS:
        if not is_text(oracle.get(field)):
            issues.append(issue("ORACLE_INCOMPLETE", f"{path}.{field}", "oracle 字段必须为非空字符串"))
        elif field == "expected" and oracle.get("expected") == oracle.get("observable"):
            issues.append(issue("ORACLE_PSEUDO", f"{path}.expected", "expected 不能只是重复 observable"))


def validate_baseline(data: Any) -> list[Issue]:
    """Validate baseline content and G0 content conditions (seal checked elsewhere)."""
    issues: list[Issue] = []
    if not isinstance(data, dict):
        return [issue("NOT_A_MAPPING", "$", "intent-baseline.yaml 顶层必须为映射")]

    if data.get("schema_version") != SCHEMA_VERSION:
        issues.append(issue("SCHEMA_VERSION", "schema_version", "schema_version 必须为 1"))
    change_id = _require_text(issues, data, "change_id", "$")
    _require_text(issues, data, "title", "$")
    if not is_positive_int(data.get("baseline_version")):
        issues.append(issue("INVALID_VERSION", "baseline_version", "baseline_version 必须为正整数"))

    scope = data.get("scope")
    if not isinstance(scope, dict):
        issues.append(issue("MISSING_SCOPE", "scope", "scope 必须为映射"))
    else:
        _require_text(issues, scope, "summary", "scope")
        _require_string_list(issues, scope, "in_scope", "scope")
        _require_string_list(issues, scope, "out_of_scope", "scope", nonempty=False)

    sources_by_id: dict[str, dict[str, Any]] = {}
    sources = data.get("sources")
    if not isinstance(sources, list) or not sources:
        issues.append(issue("MISSING_SOURCES", "sources", "sources 必须为非空列表"))
    else:
        for idx, source in enumerate(sources):
            path = f"sources[{idx}]"
            if not isinstance(source, dict):
                issues.append(issue("INVALID_SOURCE", path, "来源必须为映射"))
                continue
            sid = _require_id(issues, source.get("id"), _SOURCE_ID_RE, f"{path}.id", "来源 ID")
            _require_text(issues, source, "path", path)
            _require_text(issues, source, "authority", path)
            if sid:
                if sid in sources_by_id:
                    issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复来源 {sid}"))
                else:
                    sources_by_id[sid] = source

    intents = data.get("intents")
    intent_ids: set[str] = set()
    intent_refs_to_check: list[tuple[int, list[str]]] = []
    confirmed_p0 = 0
    if not isinstance(intents, list) or not intents:
        issues.append(issue("MISSING_INTENTS", "intents", "intents 必须为非空列表"))
        intents = []

    for idx, intent in enumerate(intents):
        path = f"intents[{idx}]"
        if not isinstance(intent, dict):
            issues.append(issue("INVALID_INTENT", path, "意图必须为映射"))
            continue
        iid = _require_id(issues, intent.get("id"), _INTENT_ID_RE, f"{path}.id", "意图 ID")
        if iid:
            if iid in intent_ids:
                issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复意图 {iid}"))
            else:
                intent_ids.add(iid)
        _require_text(issues, intent, "statement", path)
        if intent.get("kind") not in INTENT_KINDS:
            issues.append(issue("INVALID_KIND", f"{path}.kind", "kind 不在允许枚举中"))
        priority = intent.get("priority")
        if priority not in PRIORITIES:
            issues.append(issue("INVALID_PRIORITY", f"{path}.priority", "priority 必须为 P0/P1/P2"))
        status = intent.get("status")
        if status not in INTENT_STATUSES:
            issues.append(issue("INVALID_STATUS", f"{path}.status", "意图 status 不在允许枚举中"))
        _require_text(issues, intent, "applicability", path)

        source = intent.get("source")
        if not isinstance(source, dict):
            issues.append(issue("MISSING_SOURCE", f"{path}.source", "source 必须为映射"))
        else:
            refs = source.get("refs")
            if not isinstance(refs, list) or not refs:
                issues.append(issue("SOURCE_REFS", f"{path}.source.refs", "refs 必须为非空列表"))
            else:
                for ridx, ref in enumerate(refs):
                    if ref not in sources_by_id:
                        issues.append(
                            issue("UNKNOWN_SOURCE_REF", f"{path}.source.refs[{ridx}]", f"未知来源 {ref}")
                        )
            _require_text(issues, source, "locator", f"{path}.source")
            _require_text(issues, source, "quote", f"{path}.source")

        confirmation = intent.get("confirmation")
        if status == "confirmed":
            if not isinstance(confirmation, dict):
                issues.append(issue("MISSING_CONFIRMATION", f"{path}.confirmation", "confirmed 必须有确认记录"))
            else:
                for field in ("by", "at", "basis"):
                    if not is_text(confirmation.get(field)):
                        issues.append(
                            issue("CONFIRMATION_INCOMPLETE", f"{path}.confirmation.{field}", "确认字段必须非空")
                        )

        _validate_oracle(
            issues,
            intent.get("oracle"),
            f"{path}.oracle",
            required=(status == "confirmed" and priority == "P0"),
        )
        if intent.get("kind") == "nfr" and status == "confirmed":
            nfr = intent.get("nfr")
            if not isinstance(nfr, dict):
                issues.append(issue("NFR_INCOMPLETE", f"{path}.nfr", "confirmed NFR 必须有 nfr 指标")
                )
            else:
                for field in NFR_FIELDS:
                    if not is_text(nfr.get(field)):
                        issues.append(issue("NFR_INCOMPLETE", f"{path}.nfr.{field}", "NFR 字段必须非空"))

        qrefs = intent.get("question_refs", [])
        if not isinstance(qrefs, list) or any(not isinstance(q, str) for q in qrefs):
            issues.append(issue("INVALID_REF_LIST", f"{path}.question_refs", "必须为问题 ID 列表"))
            qrefs = []
        if iid:
            intent_refs_to_check.append((idx, qrefs))
        if priority == "P0" and status == "confirmed":
            confirmed_p0 += 1
        elif priority == "P0" and status in ("proposed", "open"):
            issues.append(
                issue("P0_INTENT_NOT_CONFIRMED", f"{path}.status", "P0 意图必须由负责人确认为 confirmed")
            )

    if confirmed_p0 == 0:
        issues.append(issue("NO_CONFIRMED_P0", "intents", "至少需要一条 confirmed P0 意图"))

    questions = data.get("questions")
    question_ids: set[str] = set()
    question_refs_pending: list[tuple[int, list[str]]] = []
    question_decision_refs: dict[str, list[str]] = {}
    if not isinstance(questions, list):
        issues.append(issue("MISSING_QUESTIONS", "questions", "questions 必须为列表"))
        questions = []
    for idx, q in enumerate(questions):
        path = f"questions[{idx}]"
        if not isinstance(q, dict):
            issues.append(issue("INVALID_QUESTION", path, "问题必须为映射"))
            continue
        qid = _require_id(issues, q.get("id"), _QUESTION_ID_RE, f"{path}.id", "问题 ID")
        if qid:
            if qid in question_ids:
                issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复问题 {qid}"))
            else:
                question_ids.add(qid)
        q_intent_refs = q.get("intent_refs")
        if not isinstance(q_intent_refs, list) or not q_intent_refs:
            issues.append(issue("MISSING_INTENT_REFS", f"{path}.intent_refs", "问题必须关联意图"))
        else:
            question_refs_pending.append((idx, [x for x in q_intent_refs if isinstance(x, str)]))
        if q.get("kind") not in QUESTION_KINDS:
            issues.append(issue("INVALID_QUESTION_KIND", f"{path}.kind", "问题 kind 不在允许枚举中"))
        _require_text(issues, q, "question", path)
        _require_text(issues, q, "owner", path)
        if q.get("priority") not in PRIORITIES:
            issues.append(issue("INVALID_PRIORITY", f"{path}.priority", "priority 必须为 P0/P1/P2"))
        status = q.get("status")
        if status not in QUESTION_STATUSES:
            issues.append(issue("INVALID_STATUS", f"{path}.status", "问题 status 不在允许枚举中"))
        interpretations = q.get("interpretations")
        if not isinstance(interpretations, list) or len(interpretations) < 2:
            issues.append(
                issue("INTERPRETATIONS", f"{path}.interpretations", "至少需要两个可区分的解释")
            )
        else:
            for j, item in enumerate(interpretations):
                ipath = f"{path}.interpretations[{j}]"
                if not isinstance(item, dict):
                    issues.append(issue("INVALID_INTERPRETATION", ipath, "解释必须为映射"))
                    continue
                for field in ("label", "example", "consequence"):
                    if not is_text(item.get(field)):
                        issues.append(issue("INTERPRETATION_INCOMPLETE", f"{ipath}.{field}", "字段必须非空"))
        if "recommendation" in q and q.get("recommendation") is not None and not is_text(q.get("recommendation")):
            issues.append(issue("INVALID_RECOMMENDATION", f"{path}.recommendation", "建议必须为非空字符串"))
        if status == "answered":
            for field in ("answer", "answered_by", "answered_at"):
                if not is_text(q.get(field)):
                    issues.append(issue("ANSWER_INCOMPLETE", f"{path}.{field}", "已回答问题缺少字段"))
            drefs = q.get("decision_refs")
            if not isinstance(drefs, list) or not drefs:
                issues.append(issue("ANSWER_NO_DECISION", f"{path}.decision_refs", "已回答问题必须关联决定"))
            else:
                if qid:
                    question_decision_refs[qid] = [x for x in drefs if isinstance(x, str)]
        elif status in ("open", "deferred") and q.get("priority") == "P0":
            issues.append(issue("P0_QUESTION_UNRESOLVED", f"{path}.status", "P0 问题仍为 open/deferred"))

    decisions = data.get("decisions")
    decision_ids: set[str] = set()
    decision_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(decisions, list):
        issues.append(issue("MISSING_DECISIONS", "decisions", "decisions 必须为列表"))
        decisions = []
    for idx, dec in enumerate(decisions):
        path = f"decisions[{idx}]"
        if not isinstance(dec, dict):
            issues.append(issue("INVALID_DECISION", path, "决定必须为映射"))
            continue
        did = _require_id(issues, dec.get("id"), _DECISION_ID_RE, f"{path}.id", "决定 ID")
        if did:
            if did in decision_ids:
                issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复决定 {did}"))
            else:
                decision_ids.add(did)
                decision_by_id[did] = dec
        for field in ("decision", "decided_by", "decided_at", "basis"):
            if not is_text(dec.get(field)):
                issues.append(issue("DECISION_INCOMPLETE", f"{path}.{field}", "决定字段必须非空"))
        for field in ("question_refs", "affected_intents"):
            if not isinstance(dec.get(field), list) or not dec.get(field):
                issues.append(issue("DECISION_REFS", f"{path}.{field}", "必须为非空引用列表"))

    # Cross references are checked after all ID maps exist.
    for idx, qrefs in intent_refs_to_check:
        for ref in qrefs:
            if ref not in question_ids:
                issues.append(issue("UNKNOWN_QUESTION_REF", f"intents[{idx}].question_refs", f"未知问题 {ref}"))
    for idx, refs in question_refs_pending:
        for ref in refs:
            if ref not in intent_ids:
                issues.append(issue("UNKNOWN_INTENT_REF", f"questions[{idx}].intent_refs", f"未知意图 {ref}"))
    for qid, drefs in question_decision_refs.items():
        for ref in drefs:
            if ref not in decision_ids:
                issues.append(issue("UNKNOWN_DECISION_REF", f"questions[{qid}].decision_refs", f"未知决定 {ref}"))
            elif qid not in decision_by_id[ref].get("question_refs", []):
                issues.append(
                    issue("DECISION_LINK_MISMATCH", f"questions[{qid}].decision_refs", "决定未反向引用该问题")
                )
    for idx, dec in enumerate(decisions):
        if not isinstance(dec, dict):
            continue
        for field in ("question_refs", "affected_intents"):
            refs = dec.get(field)
            if not isinstance(refs, list):
                continue
            for ref in refs:
                if field == "question_refs" and ref not in question_ids:
                    issues.append(issue("UNKNOWN_QUESTION_REF", f"decisions[{idx}].{field}", f"未知问题 {ref}"))
                if field == "affected_intents" and ref not in intent_ids:
                    issues.append(issue("UNKNOWN_INTENT_REF", f"decisions[{idx}].{field}", f"未知意图 {ref}"))

    return issues


def validate_test_design(design: Any, baseline: dict[str, Any]) -> list[Issue]:
    """Validate test-design.yaml and G1 design completeness (seal checked elsewhere)."""
    issues: list[Issue] = []
    if not isinstance(design, dict):
        return [issue("NOT_A_MAPPING", "$", "test-design.yaml 顶层必须为映射")]
    if design.get("schema_version") != SCHEMA_VERSION:
        issues.append(issue("SCHEMA_VERSION", "schema_version", "schema_version 必须为 1"))
    if not is_text(design.get("change_id")) or design.get("change_id") != baseline.get("change_id"):
        issues.append(issue("CHANGE_ID_MISMATCH", "change_id", "change_id 必须与已封存基线一致"))
    if not is_positive_int(design.get("design_version")):
        issues.append(issue("INVALID_VERSION", "design_version", "design_version 必须为正整数"))
    if design.get("baseline_version") != baseline.get("baseline_version"):
        issues.append(issue("BASELINE_VERSION_MISMATCH", "baseline_version", "必须引用当前基线版本"))

    strategy = design.get("strategy")
    if not isinstance(strategy, dict):
        issues.append(issue("MISSING_STRATEGY", "strategy", "strategy 必须为映射"))
    else:
        _require_text(issues, strategy, "rationale", "strategy")
        _require_string_list(issues, strategy, "levels", "strategy")
    _require_string_list(issues, design, "data_strategy", "$")
    mock_strategy = design.get("mock_strategy")
    if not isinstance(mock_strategy, list):
        issues.append(issue("MISSING_MOCK_STRATEGY", "mock_strategy", "mock_strategy 必须为列表"))
        mock_strategy = []
    environment = design.get("environment")
    if not isinstance(environment, dict):
        issues.append(issue("MISSING_ENVIRONMENT", "environment", "environment 必须为映射"))
    else:
        _require_text(issues, environment, "runner", "environment")
        _require_text(issues, environment, "command", "environment")
        if not isinstance(environment.get("constraints", ""), str):
            issues.append(issue("INVALID_ENV_CONSTRAINTS", "environment.constraints", "必须为字符串"))

    # Optional v0.2 tool-routing record.  When present, every test must route
    # through declared tools; v0.1 artifacts without this key remain valid.
    tools_present = "tools" in design
    tool_by_id: dict[str, dict[str, Any]] = {}
    tools = design.get("tools")
    if tools_present:
        if not isinstance(tools, list):
            issues.append(issue("INVALID_TOOLS", "tools", "tools 必须为列表"))
            tools = []
        for idx, tool in enumerate(tools):
            path = f"tools[{idx}]"
            if not isinstance(tool, dict):
                issues.append(issue("INVALID_TOOL", path, "工具登记必须为映射"))
                continue
            tool_id = _require_id(issues, tool.get("id"), _TOOL_ID_RE, f"{path}.id", "工具 ID")
            if tool_id:
                if tool_id in tool_by_id:
                    issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复工具 {tool_id}"))
                else:
                    tool_by_id[tool_id] = tool
            for field in ("name", "purpose", "limits"):
                if not is_text(tool.get(field)):
                    issues.append(issue("TOOL_INCOMPLETE", f"{path}.{field}", "工具字段必须非空"))
            _require_string_list(issues, tool, "capabilities", path)
            if tool.get("availability") not in TOOL_AVAILABILITY:
                issues.append(
                    issue("INVALID_TOOL_AVAILABILITY", f"{path}.availability", "必须为 available/missing/unauthorized/not_checked")
                )
            if "version" in tool and tool.get("version") is not None and not isinstance(tool.get("version"), str):
                issues.append(issue("TOOL_INCOMPLETE", f"{path}.version", "version 必须为字符串"))

    intents_by_id = {
        i.get("id"): i for i in baseline.get("intents", []) if isinstance(i, dict) and i.get("id")
    }
    decisions_by_id = {
        d.get("id"): d for d in baseline.get("decisions", []) if isinstance(d, dict) and d.get("id")
    }

    misreads = design.get("misreads")
    misread_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(misreads, list):
        issues.append(issue("MISSING_MISREADS", "misreads", "misreads 必须为列表"))
        misreads = []
    for idx, misread in enumerate(misreads):
        path = f"misreads[{idx}]"
        if not isinstance(misread, dict):
            issues.append(issue("INVALID_MISREAD", path, "误读必须为映射"))
            continue
        mid = _require_id(issues, misread.get("id"), _MISREAD_ID_RE, f"{path}.id", "误读 ID")
        if mid:
            if mid in misread_by_id:
                issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复误读 {mid}"))
            else:
                misread_by_id[mid] = misread
        iid = misread.get("intent_id")
        if iid not in intents_by_id:
            issues.append(issue("UNKNOWN_INTENT_REF", f"{path}.intent_id", "误读必须引用现有意图"))
        elif intents_by_id[iid].get("status") != "confirmed":
            issues.append(issue("UNCONFIRMED_INTENT", f"{path}.intent_id", "只能为已确认意图定义误读"))
        _require_text(issues, misread, "description", path)
        _require_text(issues, misread, "why_plausible", path)
        case = misread.get("distinguishing_case")
        cpath = f"{path}.distinguishing_case"
        if not isinstance(case, dict):
            issues.append(issue("MISSING_DISTINGUISHING_CASE", cpath, "区分性案例必须为映射"))
        else:
            for field in ("case_id", "input", "expected_intent", "expected_misread"):
                if not is_text(case.get(field)):
                    issues.append(issue("CASE_INCOMPLETE", f"{cpath}.{field}", "区分性案例字段必须非空"))
            if "preconditions" in case and not isinstance(case.get("preconditions"), str):
                issues.append(issue("CASE_INCOMPLETE", f"{cpath}.preconditions", "必须为字符串"))
            if is_text(case.get("expected_intent")) and is_text(case.get("expected_misread")):
                if case.get("expected_intent").strip() == case.get("expected_misread").strip():
                    issues.append(issue("CASE_NOT_DISCRIMINATING", cpath, "意图预期与误读预期不能相同"))

    tests = design.get("tests")
    test_by_id: dict[str, dict[str, Any]] = {}
    if not isinstance(tests, list):
        issues.append(issue("MISSING_TESTS", "tests", "tests 必须为列表"))
        tests = []
    for idx, test in enumerate(tests):
        path = f"tests[{idx}]"
        if not isinstance(test, dict):
            issues.append(issue("INVALID_TEST", path, "测试必须为映射"))
            continue
        tid = _require_id(issues, test.get("id"), _TEST_ID_RE, f"{path}.id", "测试 ID")
        if tid:
            if tid in test_by_id:
                issues.append(issue("DUPLICATE_ID", f"{path}.id", f"重复测试 {tid}"))
            else:
                test_by_id[tid] = test
        _require_text(issues, test, "path", path)
        _require_text(issues, test, "level", path)
        t_intents = test.get("intent_ids")
        if not isinstance(t_intents, list) or not t_intents:
            issues.append(issue("TEST_INTENTS", f"{path}.intent_ids", "测试必须关联已确认意图"))
            t_intents = []
        else:
            for ref in t_intents:
                if ref not in intents_by_id:
                    issues.append(issue("UNKNOWN_INTENT_REF", f"{path}.intent_ids", f"未知意图 {ref}"))
                elif intents_by_id[ref].get("status") != "confirmed":
                    issues.append(issue("UNCONFIRMED_INTENT", f"{path}.intent_ids", "测试只能关联已确认意图"))
        t_misreads = test.get("misread_ids", [])
        if not isinstance(t_misreads, list):
            issues.append(issue("TEST_MISREADS", f"{path}.misread_ids", "misread_ids 必须为列表"))
            t_misreads = []
        for ref in t_misreads:
            if ref not in misread_by_id:
                issues.append(issue("UNKNOWN_MISREAD_REF", f"{path}.misread_ids", f"未知误读 {ref}"))
            elif misread_by_id[ref].get("intent_id") not in t_intents:
                issues.append(
                    issue("MISREAD_INTENT_MISMATCH", f"{path}.misread_ids", "误读对应意图未包含在该测试 intent_ids 中")
                )
        oracle_source = test.get("oracle_source")
        if not isinstance(oracle_source, list) or not oracle_source:
            issues.append(issue("ORACLE_SOURCE", f"{path}.oracle_source", "oracle_source 必须为非空引用列表"))
        else:
            linked_decision = False
            for ref in oracle_source:
                if ref in intents_by_id:
                    if intents_by_id[ref].get("status") != "confirmed":
                        issues.append(issue("UNCONFIRMED_ORACLE_SOURCE", f"{path}.oracle_source", "oracle 只能引用已确认意图"))
                elif ref in decisions_by_id:
                    dec = decisions_by_id[ref]
                    if not set(dec.get("affected_intents", [])) & set(t_intents):
                        issues.append(
                            issue("ORACLE_DECISION_NOT_LINKED", f"{path}.oracle_source", "决定未关联到该测试的意图")
                        )
                    linked_decision = True
                else:
                    issues.append(issue("UNKNOWN_ORACLE_SOURCE", f"{path}.oracle_source", f"未知 oracle 引用 {ref}"))
            if oracle_source and not any(ref in t_intents for ref in oracle_source) and not linked_decision:
                issues.append(
                    issue("ORACLE_SOURCE_NOT_FOR_TEST", f"{path}.oracle_source", "oracle 来源未覆盖该测试的意图")
                )
        tool_ids = test.get("tool_ids")
        if tools_present and (not isinstance(tool_ids, list) or not tool_ids):
            issues.append(
                issue("TEST_TOOL_MISSING", f"{path}.tool_ids", "登记 tools 时每个测试必须声明 tool_ids")
            )
        elif tool_ids is not None:
            if not isinstance(tool_ids, list):
                issues.append(issue("INVALID_TOOL_REFS", f"{path}.tool_ids", "tool_ids 必须为列表"))
            else:
                for ref in tool_ids:
                    if ref not in tool_by_id:
                        issues.append(issue("UNKNOWN_TOOL_REF", f"{path}.tool_ids", f"未知工具 {ref}"))

    for idx, mock in enumerate(mock_strategy):
        path = f"mock_strategy[{idx}]"
        if not isinstance(mock, dict):
            issues.append(issue("INVALID_MOCK", path, "mock 策略必须为映射"))
            continue
        for field in ("dependency", "isolated_behavior", "cannot_verify"):
            if not is_text(mock.get(field)):
                issues.append(issue("MOCK_INCOMPLETE", f"{path}.{field}", "mock 策略字段必须非空"))
        covered = mock.get("covered_by")
        if not isinstance(covered, list) or not covered:
            issues.append(issue("MOCK_COVERAGE", f"{path}.covered_by", "必须注明由哪些真实测试补证"))
        else:
            for ref in covered:
                if ref not in test_by_id:
                    issues.append(issue("UNKNOWN_TEST_REF", f"{path}.covered_by", f"未知测试 {ref}"))

    # G1: every confirmed P0 intent needs a misread and a linked discriminating test.
    for intent in baseline.get("intents", []):
        if not isinstance(intent, dict) or intent.get("status") != "confirmed" or intent.get("priority") != "P0":
            continue
        iid = intent.get("id")
        own_misreads = [m for m in misreads if isinstance(m, dict) and m.get("intent_id") == iid]
        if not own_misreads:
            issues.append(issue("G1_NO_MISREAD", "misreads", f"{iid} 缺少合理误读候选"))
            continue
        own_misread_ids = {m.get("id") for m in own_misreads}
        discriminating = [
            t
            for t in tests
            if isinstance(t, dict)
            and isinstance(t.get("intent_ids"), list)
            and isinstance(t.get("misread_ids"), list)
            and iid in t["intent_ids"]
            and set(t["misread_ids"]) & own_misread_ids
        ]
        if not discriminating:
            issues.append(issue("G1_NO_DISCRIMINATING_TEST", "tests", f"{iid} 缺少关联误读的区分性测试"))
        elif tools_present:
            has_available_tool = any(
                isinstance(t.get("tool_ids"), list)
                and any(
                    isinstance(tool_by_id.get(ref), dict)
                    and tool_by_id[ref].get("availability") == "available"
                    for ref in t.get("tool_ids", [])
                )
                for t in discriminating
                if isinstance(t, dict)
            )
            if not has_available_tool:
                issues.append(
                    issue("G1_NO_AVAILABLE_TOOL", "tools", f"{iid} 的区分性测试没有可用工具（availability=available）")
                )
    return issues


def validate_evidence(
    evidence: Any, baseline: dict[str, Any], design: dict[str, Any]
) -> list[Issue]:
    issues: list[Issue] = []
    if not isinstance(evidence, dict):
        return [issue("NOT_A_MAPPING", "$", "evidence.yaml 顶层必须为映射")]
    if evidence.get("schema_version") != SCHEMA_VERSION:
        issues.append(issue("SCHEMA_VERSION", "schema_version", "schema_version 必须为 1"))
    if evidence.get("change_id") != baseline.get("change_id"):
        issues.append(issue("CHANGE_ID_MISMATCH", "change_id", "必须与已封存基线一致"))

    misread_by_id = {
        m.get("id"): m for m in design.get("misreads", []) if isinstance(m, dict) and m.get("id")
    }
    test_by_id = {
        t.get("id"): t for t in design.get("tests", []) if isinstance(t, dict) and t.get("id")
    }

    discrimination = evidence.get("discrimination")
    if not isinstance(discrimination, list):
        issues.append(issue("MISSING_DISCRIMINATION_LIST", "discrimination", "discrimination 必须为列表"))
        discrimination = []
    for idx, item in enumerate(discrimination):
        path = f"discrimination[{idx}]"
        if not isinstance(item, dict):
            issues.append(issue("INVALID_DISCRIMINATION", path, "区分性证据必须为映射"))
            continue
        tid = item.get("test_id")
        mid = item.get("misread_id")
        if tid not in test_by_id:
            issues.append(issue("UNKNOWN_TEST_REF", f"{path}.test_id", "未知测试"))
            continue
        if mid not in misread_by_id:
            issues.append(issue("UNKNOWN_MISREAD_REF", f"{path}.misread_id", "未知误读"))
            continue
        if mid not in test_by_id[tid].get("misread_ids", []):
            issues.append(issue("DISCRIMINATION_TEST_LINK", path, "该测试未声明此误读"))
        if misread_by_id[mid].get("intent_id") not in test_by_id[tid].get("intent_ids", []):
            issues.append(issue("DISCRIMINATION_INTENT_LINK", path, "测试未关联该误读的意图"))
        _require_text(issues, item, "variant", path)
        if item.get("variant_result") not in VARIANT_RESULTS:
            issues.append(issue("INVALID_VARIANT_RESULT", f"{path}.variant_result", "必须为 fail/pass/not_run"))
        elif item.get("variant_result") in ("fail", "pass") and not is_text(item.get("evidence_ref")):
            issues.append(issue("DISCRIMINATION_EVIDENCE_REF", f"{path}.evidence_ref", "已运行的变体证据必须带引用"))
        if "note" in item and item.get("note") is not None and not isinstance(item.get("note"), str):
            issues.append(issue("INVALID_NOTE", f"{path}.note", "note 必须为字符串"))

    results = evidence.get("results")
    if not isinstance(results, list):
        issues.append(issue("MISSING_RESULTS_LIST", "results", "results 必须为列表"))
        results = []
    seen_results: set[str] = set()
    for idx, result in enumerate(results):
        path = f"results[{idx}]"
        if not isinstance(result, dict):
            issues.append(issue("INVALID_RESULT", path, "测试结果必须为映射"))
            continue
        tid = result.get("test_id")
        if tid not in test_by_id:
            issues.append(issue("UNKNOWN_TEST_REF", f"{path}.test_id", "未知测试"))
        if tid in seen_results:
            issues.append(issue("DUPLICATE_RESULT", f"{path}.test_id", f"测试 {tid} 有多条结果"))
        seen_results.add(tid if isinstance(tid, str) else "")
        status = result.get("status")
        if status not in RESULT_STATUSES:
            issues.append(issue("INVALID_RESULT_STATUS", f"{path}.status", "status 不在允许枚举中"))
        if not is_positive_int(result.get("baseline_version")):
            issues.append(issue("INVALID_RESULT_VERSION", f"{path}.baseline_version", "必须为正整数"))
        if not is_positive_int(result.get("design_version")):
            issues.append(issue("INVALID_RESULT_VERSION", f"{path}.design_version", "必须为正整数"))
        if status in ("pass", "fail"):
            for field in ("command", "code_revision", "executed_at", "evidence_ref"):
                if not is_text(result.get(field)):
                    issues.append(issue("RESULT_EVIDENCE_INCOMPLETE", f"{path}.{field}", "pass/fail 结果必须带实际证据"))
        elif "note" in result and result.get("note") is not None and not isinstance(result.get("note"), str):
            issues.append(issue("INVALID_NOTE", f"{path}.note", "note 必须为字符串"))
    return issues


def validate_waivers(
    waivers: Any, baseline: dict[str, Any], design: dict[str, Any]
) -> list[Issue]:
    issues: list[Issue] = []
    if not isinstance(waivers, dict):
        return [issue("NOT_A_MAPPING", "$", "waivers.yaml 顶层必须为映射")]
    if waivers.get("schema_version") != SCHEMA_VERSION:
        issues.append(issue("SCHEMA_VERSION", "schema_version", "schema_version 必须为 1"))
    if waivers.get("change_id") != baseline.get("change_id"):
        issues.append(issue("CHANGE_ID_MISMATCH", "change_id", "必须与已封存基线一致"))
    entries = waivers.get("waivers")
    if not isinstance(entries, list):
        issues.append(issue("MISSING_WAIVERS_LIST", "waivers", "waivers 必须为列表"))
        entries = []
    intents = {
        i.get("id"): i for i in baseline.get("intents", []) if isinstance(i, dict) and i.get("id")
    }
    seen: set[str] = set()
    for idx, entry in enumerate(entries):
        path = f"waivers[{idx}]"
        if not isinstance(entry, dict):
            issues.append(issue("INVALID_WAIVER", path, "豁免记录必须为映射"))
            continue
        iid = entry.get("intent_id")
        intent = intents.get(iid)
        if intent is None:
            issues.append(issue("UNKNOWN_INTENT_REF", f"{path}.intent_id", "未知意图"))
        else:
            if intent.get("priority") == "P0":
                issues.append(issue("P0_WAIVER_FORBIDDEN", f"{path}.intent_id", "P0 不得豁免"))
            elif intent.get("priority") != "P1":
                issues.append(issue("WAIVER_PRIORITY", f"{path}.intent_id", "默认策略仅接受 P1 豁免"))
            elif intent.get("status") != "confirmed":
                issues.append(issue("WAIVER_UNCONFIRMED", f"{path}.intent_id", "只能豁免已确认意图"))
        if iid in seen:
            issues.append(issue("DUPLICATE_WAIVER", f"{path}.intent_id", "同一意图只能有一条豁免"))
        if isinstance(iid, str):
            seen.add(iid)
        for field in ("accepted_by", "accepted_at", "reason"):
            if not is_text(entry.get(field)):
                issues.append(issue("WAIVER_INCOMPLETE", f"{path}.{field}", "豁免字段必须非空"))
        if entry.get("scope") != "release":
            issues.append(issue("WAIVER_SCOPE", f"{path}.scope", "默认策略只允许 release 范围豁免"))
        if entry.get("baseline_version") != baseline.get("baseline_version"):
            issues.append(issue("WAIVER_VERSION", f"{path}.baseline_version", "豁免必须引用当前基线版本"))
        if entry.get("design_version") != design.get("design_version"):
            issues.append(issue("WAIVER_VERSION", f"{path}.design_version", "豁免必须引用当前测试设计版本"))
    return issues


def _validate_active_record(
    issues: list[Issue],
    record: Any,
    path: str,
    *,
    change_dir: Path,
    expected_file: str,
    expected_version: Any,
    expected_hash: str,
    expected_baseline_version: Any = None,
) -> None:
    if not isinstance(record, dict):
        issues.append(issue("SEAL_MISSING", path, "缺少封存记录"))
        return
    if record.get("version") != expected_version:
        issues.append(issue("SEAL_VERSION_MISMATCH", f"{path}.version", "封存版本与当前文件不一致"))
    if record.get("file") != expected_file:
        issues.append(issue("SEAL_FILE_MISMATCH", f"{path}.file", "封存文件记录不一致"))
    if record.get("sha256") != expected_hash:
        issues.append(issue("SEAL_HASH_MISMATCH", f"{path}.sha256", "文件与封存哈希不一致，需重新确认封存"))
    if expected_baseline_version is not None and record.get("baseline_version") != expected_baseline_version:
        issues.append(issue("SEAL_BASELINE_VERSION_MISMATCH", f"{path}.baseline_version", "测试设计封存未对应当前基线版本"))
    for field in ("approved_by", "approved_at", "basis"):
        if not is_text(record.get(field)):
            issues.append(issue("SEAL_INCOMPLETE", f"{path}.{field}", "封存记录字段必须非空"))
    if isinstance(record.get("sha256"), str) and not _SHA256_RE.fullmatch(record["sha256"]):
        issues.append(issue("SEAL_HASH_FORMAT", f"{path}.sha256", "sha256 必须为 64 位小写十六进制"))


def validate_seal(
    seal: Any,
    change_dir: Path,
    baseline: dict[str, Any],
    design: dict[str, Any] | None = None,
) -> list[Issue]:
    issues: list[Issue] = []
    if not isinstance(seal, dict):
        return [issue("NOT_A_MAPPING", SEAL_FILE, "seal.json 顶层必须为对象")]
    if seal.get("schema_version") != SCHEMA_VERSION:
        issues.append(issue("SCHEMA_VERSION", "schema_version", "schema_version 必须为 1"))
    if seal.get("change_id") != baseline.get("change_id"):
        issues.append(issue("CHANGE_ID_MISMATCH", "change_id", "封存 change_id 与基线不一致"))
    baseline_path = change_dir / BASELINE_FILE
    baseline_hash = sha256_file(baseline_path) if baseline_path.is_file() else ""
    _validate_active_record(
        issues,
        seal.get("baseline"),
        "baseline",
        change_dir=change_dir,
        expected_file=BASELINE_FILE,
        expected_version=baseline.get("baseline_version"),
        expected_hash=baseline_hash,
    )
    if design is not None:
        design_path = change_dir / DESIGN_FILE
        design_hash = sha256_file(design_path) if design_path.is_file() else ""
        _validate_active_record(
            issues,
            seal.get("test_design"),
            "test_design",
            change_dir=change_dir,
            expected_file=DESIGN_FILE,
            expected_version=design.get("design_version"),
            expected_hash=design_hash,
            expected_baseline_version=baseline.get("baseline_version"),
        )
    return issues


def build_gate_result(
    baseline: dict[str, Any],
    design: dict[str, Any],
    evidence: dict[str, Any],
    waivers: dict[str, Any],
    *,
    evidence_sha256: str,
    waivers_sha256: str | None,
) -> dict[str, Any]:
    """Compute the deterministic gate-result JSON from already validated inputs."""
    baseline_version = baseline["baseline_version"]
    design_version = design["design_version"]
    waiver_by_intent = {
        w.get("intent_id"): w for w in waivers.get("waivers", []) if isinstance(w, dict)
    }
    test_by_id = {
        t.get("id"): t for t in design.get("tests", []) if isinstance(t, dict) and t.get("id")
    }
    misread_by_id = {
        m.get("id"): m for m in design.get("misreads", []) if isinstance(m, dict) and m.get("id")
    }
    tool_by_id = {
        t.get("id"): t for t in design.get("tools", []) if isinstance(t, dict) and t.get("id")
    }
    result_by_test = {
        r.get("test_id"): r for r in evidence.get("results", []) if isinstance(r, dict)
    }
    discrimination = evidence.get("discrimination", [])

    evaluated: list[dict[str, Any]] = []
    for intent in baseline.get("intents", []):
        if not isinstance(intent, dict) or intent.get("status") != "confirmed":
            continue
        iid = intent.get("id")
        priority = intent.get("priority")
        oracle = intent.get("oracle")
        oracle_ok = isinstance(oracle, dict) and all(is_text(oracle.get(field)) for field in ORACLE_FIELDS)
        tests = [
            t
            for t in design.get("tests", [])
            if isinstance(t, dict) and iid in t.get("intent_ids", [])
        ]
        test_ids = [t.get("id") for t in tests]
        reasons: list[str] = []
        if not tests:
            status = "unverified"
            reasons.append("NO_TEST")
        else:
            violated: list[str] = []
            unverified: list[str] = []
            for test in tests:
                tid = test.get("id")
                result = result_by_test.get(tid)
                if result is None:
                    unverified.append(f"NO_RESULT:{tid}")
                    continue
                if (
                    result.get("baseline_version") != baseline_version
                    or result.get("design_version") != design_version
                ):
                    unverified.append(f"STALE_RESULT_VERSION:{tid}")
                    continue
                rst = result.get("status")
                if rst == "pass":
                    missing_tools = [
                        ref
                        for ref in test.get("tool_ids", [])
                        if not isinstance(tool_by_id.get(ref), dict)
                        or tool_by_id[ref].get("availability") != "available"
                    ]
                    if missing_tools:
                        unverified.extend(f"TOOL_UNAVAILABLE:{ref}" for ref in missing_tools)
                    continue
                if rst == "fail":
                    violated.append(f"TEST_FAILED:{tid}")
                else:
                    unverified.append(f"RESULT_NOT_PASS:{tid}:{rst}")
            reasons.extend(violated)
            reasons.extend(unverified)
            if violated:
                status = "violated"
            elif unverified:
                status = "unverified"
            else:
                status = "verified"

        if status == "verified" and not oracle_ok:
            status = "unverified"
            reasons.append("MISSING_ORACLE")

        if status == "verified" and priority == "P0":
            has_discrimination = False
            for item in discrimination:
                if not isinstance(item, dict):
                    continue
                if item.get("variant_result") != "fail" or not is_text(item.get("evidence_ref")):
                    continue
                tid = item.get("test_id")
                mid = item.get("misread_id")
                test = test_by_id.get(tid)
                misread = misread_by_id.get(mid)
                if test is None or misread is None:
                    continue
                if (
                    misread.get("intent_id") == iid
                    and iid in test.get("intent_ids", [])
                    and mid in test.get("misread_ids", [])
                ):
                    has_discrimination = True
                    break
            if not has_discrimination:
                status = "unverified"
                reasons.append("MISSING_DISCRIMINATION_EVIDENCE")

        waiver = waiver_by_intent.get(iid) if priority == "P1" else None
        if status != "verified" and waiver is not None:
            status = "waived"
            reasons.append("WAIVED_BY_OWNER")

        applies_to = {"P0": ["merge", "release"], "P1": ["release"], "P2": []}.get(priority, [])
        evaluated.append(
            {
                "intent_id": iid,
                "priority": priority,
                "status": status,
                "applies_to": applies_to,
                "test_ids": test_ids,
                "reasons": list(dict.fromkeys(reasons)),
            }
        )

    def gate_for(priorities: tuple[str, ...]) -> dict[str, Any]:
        applicable = [item for item in evaluated if item["priority"] in priorities]
        violated_ids = [item["intent_id"] for item in applicable if item["status"] == "violated"]
        unverified_ids = [item["intent_id"] for item in applicable if item["status"] == "unverified"]
        waived_ids = [item["intent_id"] for item in applicable if item["status"] == "waived"]
        if violated_ids:
            verdict = "FAIL"
        elif unverified_ids:
            verdict = "BLOCKED"
        elif waived_ids:
            verdict = "CONDITIONAL"
        else:
            verdict = "PASS"
        return {
            "verdict": verdict,
            "applicable_intent_ids": [item["intent_id"] for item in applicable],
            "violated_intent_ids": violated_ids,
            "unverified_intent_ids": unverified_ids,
            "waived_intent_ids": waived_ids,
        }

    return {
        "schema_version": SCHEMA_VERSION,
        "change_id": baseline.get("change_id"),
        "policy": POLICY,
        "baseline_version": baseline_version,
        "design_version": design_version,
        "evidence_sha256": evidence_sha256,
        "waivers_sha256": waivers_sha256,
        "intents": evaluated,
        "waivers": waivers.get("waivers", []),
        "gates": {
            "merge": gate_for(("P0",)),
            "release": gate_for(("P0", "P1")),
        },
    }


def _empty_waivers() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "change_id": None, "waivers": []}


def inspect_change(change_dir: str | Path, stage: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load and validate a change directory.

    Returns (report, context).  report["ok"] means the requested stage is valid,
    not that a gate verdict is PASS.  For stage="gate", inspect report["verdicts"].
    """
    base = Path(change_dir)
    issues: list[Issue] = []
    if stage not in ("baseline", "design", "gate"):
        raise ValueError("stage must be baseline, design or gate")
    baseline = _read_yaml_rel(base, BASELINE_FILE, issues)
    ctx: dict[str, Any] = {
        "change_dir": base,
        "baseline": baseline,
        "design": None,
        "seal": None,
        "evidence": None,
        "waivers": None,
        "waivers_exists": False,
        "gate_result": None,
        "expected_gate_result": None,
    }
    def finish() -> tuple[dict[str, Any], dict[str, Any]]:
        report: dict[str, Any] = {
            "ok": not issues,
            "stage": stage,
            "change_dir": str(base),
            "errors": issues,
        }
        if baseline is not None:
            report["change_id"] = baseline.get("change_id")
            report["baseline_version"] = baseline.get("baseline_version")
        if ctx["design"] is not None:
            report["design_version"] = ctx["design"].get("design_version")
        if stage == "gate" and ctx["expected_gate_result"] is not None:
            report["verdicts"] = {
                name: value["verdict"] for name, value in ctx["expected_gate_result"]["gates"].items()
            }
        return report, ctx

    if baseline is None:
        return finish()
    issues.extend(validate_baseline(baseline))
    if issues:
        return finish()

    if stage in ("design", "gate"):
        ctx["design"] = _read_yaml_rel(base, DESIGN_FILE, issues)
        if ctx["design"] is None:
            return finish()
        issues.extend(validate_test_design(ctx["design"], baseline))
        if issues:
            return finish()

    ctx["seal"] = _read_json_rel(base, SEAL_FILE, issues)
    if ctx["seal"] is None:
        return finish()
    issues.extend(validate_seal(ctx["seal"], base, baseline, ctx["design"] if stage != "baseline" else None))
    if issues:
        return finish()

    if stage == "gate":
        ctx["evidence"] = _read_yaml_rel(base, EVIDENCE_FILE, issues)
        if ctx["evidence"] is None:
            return finish()
        issues.extend(validate_evidence(ctx["evidence"], baseline, ctx["design"]))
        if issues:
            return finish()

        if (base / WAIVERS_FILE).is_file():
            ctx["waivers"] = _read_yaml_rel(base, WAIVERS_FILE, issues)
            ctx["waivers_exists"] = True
        else:
            ctx["waivers"] = _empty_waivers()
            ctx["waivers"]["change_id"] = baseline.get("change_id")
        if ctx["waivers"] is None:
            return finish()
        issues.extend(validate_waivers(ctx["waivers"], baseline, ctx["design"]))
        if issues:
            return finish()

        ctx["gate_result"] = _read_json_rel(base, GATE_FILE, issues)
        if ctx["gate_result"] is None:
            return finish()
        expected = build_gate_result(
            baseline,
            ctx["design"],
            ctx["evidence"],
            ctx["waivers"],
            evidence_sha256=sha256_file(base / EVIDENCE_FILE),
            waivers_sha256=sha256_file(base / WAIVERS_FILE) if ctx["waivers_exists"] else None,
        )
        ctx["expected_gate_result"] = expected
        if ctx["gate_result"] != expected:
            issues.append(
                issue(
                    "GATE_RESULT_MISMATCH",
                    GATE_FILE,
                    "gate-result.json 与当前封存版本、证据、豁免或默认规则计算结果不一致；请重新运行 evaluate_gate.py --write",
                )
            )

    return finish()


def check_stage(change_dir: str | Path, stage: str) -> dict[str, Any]:
    report, _ctx = inspect_change(change_dir, stage)
    return report


def _new_seal(change_id: str) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "change_id": change_id,
        "baseline": None,
        "test_design": None,
        "history": [],
    }


def _load_existing_seal(base: Path, change_id: Any, issues: list[Issue]) -> dict[str, Any]:
    seal_path = base / SEAL_FILE
    if not seal_path.is_file():
        return _new_seal(change_id)
    seal = _read_json_rel(base, SEAL_FILE, issues)
    if seal is None:
        return _new_seal(change_id)
    if not isinstance(seal, dict) or seal.get("schema_version") != SCHEMA_VERSION:
        issues.append(issue("SEAL_INVALID", SEAL_FILE, "现有 seal.json 结构或 schema_version 无效"))
        return _new_seal(change_id)
    if seal.get("change_id") != change_id:
        issues.append(issue("SEAL_CHANGE_ID_MISMATCH", SEAL_FILE, "现有 seal.json change_id 不一致"))
        return _new_seal(change_id)
    if not isinstance(seal.get("history"), list):
        seal["history"] = []
    return seal


def seal_baseline(
    change_dir: str | Path, *, approved_by: str, basis: str, approved_at: str | None = None
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    base = Path(change_dir)
    issues: list[Issue] = []
    baseline = _read_yaml_rel(base, BASELINE_FILE, issues)
    if baseline is not None:
        issues.extend(validate_baseline(baseline))
    if not is_text(approved_by):
        issues.append(issue("APPROVER_REQUIRED", "--approved-by", "必须提供确认人"))
    if not is_text(basis):
        issues.append(issue("BASIS_REQUIRED", "--basis", "必须提供确认依据"))
    if baseline is None or issues:
        return {"ok": False, "stage": "baseline", "errors": issues}, None

    seal = _load_existing_seal(base, baseline.get("change_id"), issues)
    if issues:
        return {"ok": False, "stage": "baseline", "errors": issues}, None
    timestamp = approved_at or now_iso()
    version = baseline["baseline_version"]
    digest = sha256_file(base / BASELINE_FILE)
    record = {
        "stage": "baseline",
        "version": version,
        "file": BASELINE_FILE,
        "sha256": digest,
        "approved_by": approved_by.strip(),
        "approved_at": timestamp,
        "basis": basis.strip(),
    }
    old = seal.get("baseline")
    if isinstance(old, dict):
        same_hash = old.get("sha256") == digest
        same_version = old.get("version") == version
        if same_hash and same_version:
            return {
                "ok": False,
                "stage": "baseline",
                "errors": [issue("ALREADY_SEALED", SEAL_FILE, "当前基线版本与哈希已封存，无需重复封存")],
            }, None
        if isinstance(old.get("version"), int) and version < old["version"]:
            return {
                "ok": False,
                "stage": "baseline",
                "errors": [issue("VERSION_MUST_INCREASE", "baseline_version", "重新封存必须递增 baseline_version")],
            }, None
        if not same_hash and same_version:
            return {
                "ok": False,
                "stage": "baseline",
                "errors": [issue("VERSION_MUST_INCREASE", "baseline_version", "改动基线后必须递增 baseline_version")],
            }, None
        # A new baseline version invalidates the old test-design seal.
        seal["test_design"] = None
    seal["baseline"] = {k: v for k, v in record.items() if k != "stage"}
    seal["history"].append(record)
    write_json_lf(base / SEAL_FILE, seal)
    return {
        "ok": True,
        "stage": "baseline",
        "change_id": baseline.get("change_id"),
        "record": record,
        "invalidated_test_design": isinstance(old, dict),
    }, seal


def seal_test_design(
    change_dir: str | Path, *, approved_by: str, basis: str, approved_at: str | None = None
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    base = Path(change_dir)
    issues: list[Issue] = []
    baseline_report, baseline_ctx = inspect_change(base, "baseline")
    if not baseline_report.get("ok"):
        return {
            "ok": False,
            "stage": "test_design",
            "errors": baseline_report.get("errors", []),
        }, None
    baseline = baseline_ctx["baseline"]
    design = _read_yaml_rel(base, DESIGN_FILE, issues)
    if design is not None:
        issues.extend(validate_test_design(design, baseline))
    if not is_text(approved_by):
        issues.append(issue("APPROVER_REQUIRED", "--approved-by", "必须提供确认人"))
    if not is_text(basis):
        issues.append(issue("BASIS_REQUIRED", "--basis", "必须提供确认依据"))
    if design is None or issues:
        return {"ok": False, "stage": "test_design", "errors": issues}, None
    seal = _load_existing_seal(base, baseline.get("change_id"), issues)
    if issues:
        return {"ok": False, "stage": "test_design", "errors": issues}, None
    timestamp = approved_at or now_iso()
    version = design["design_version"]
    digest = sha256_file(base / DESIGN_FILE)
    record = {
        "stage": "test_design",
        "version": version,
        "file": DESIGN_FILE,
        "sha256": digest,
        "baseline_version": baseline["baseline_version"],
        "approved_by": approved_by.strip(),
        "approved_at": timestamp,
        "basis": basis.strip(),
    }
    old = seal.get("test_design")
    if isinstance(old, dict):
        same_hash = old.get("sha256") == digest
        same_version = old.get("version") == version
        same_baseline = old.get("baseline_version") == baseline["baseline_version"]
        if same_hash and same_version and same_baseline:
            return {
                "ok": False,
                "stage": "test_design",
                "errors": [issue("ALREADY_SEALED", SEAL_FILE, "当前测试设计版本与哈希已封存，无需重复封存")],
            }, None
        if not same_hash and same_version:
            return {
                "ok": False,
                "stage": "test_design",
                "errors": [issue("VERSION_MUST_INCREASE", "design_version", "改动测试设计后必须递增 design_version")],
            }, None
        if isinstance(old.get("version"), int) and version < old["version"]:
            return {
                "ok": False,
                "stage": "test_design",
                "errors": [issue("VERSION_MUST_INCREASE", "design_version", "重新封存必须递增 design_version")],
            }, None
    seal["test_design"] = {k: v for k, v in record.items() if k != "stage"}
    seal["history"].append(record)
    write_json_lf(base / SEAL_FILE, seal)
    return {
        "ok": True,
        "stage": "test_design",
        "change_id": baseline.get("change_id"),
        "record": record,
    }, seal


def load_sealed_context(change_dir: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Validate baseline+test design seals and return report/context for gate prep."""
    report, ctx = inspect_change(change_dir, "design")
    return report, ctx


def evaluate_gate_file(change_dir: str | Path) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Compute gate-result from sealed design plus evidence and optional waivers."""
    base = Path(change_dir)
    design_report, ctx = inspect_change(base, "design")
    if not design_report.get("ok"):
        return {"ok": False, "stage": "gate", "errors": design_report.get("errors", [])}, None
    baseline = ctx["baseline"]
    design = ctx["design"]
    issues: list[Issue] = []
    evidence = _read_yaml_rel(base, EVIDENCE_FILE, issues)
    if evidence is None:
        return {"ok": False, "stage": "gate", "errors": issues}, None
    issues.extend(validate_evidence(evidence, baseline, design))
    waivers: dict[str, Any] | None = None
    waivers_exists = (base / WAIVERS_FILE).is_file()
    if waivers_exists:
        waivers = _read_yaml_rel(base, WAIVERS_FILE, issues)
    else:
        waivers = _empty_waivers()
        waivers["change_id"] = baseline.get("change_id")
    if waivers is not None:
        issues.extend(validate_waivers(waivers, baseline, design))
    if issues or waivers is None:
        return {"ok": False, "stage": "gate", "errors": issues}, None
    result = build_gate_result(
        baseline,
        design,
        evidence,
        waivers,
        evidence_sha256=sha256_file(base / EVIDENCE_FILE),
        waivers_sha256=sha256_file(base / WAIVERS_FILE) if waivers_exists else None,
    )
    return {"ok": True, "stage": "gate", "result": result}, result
