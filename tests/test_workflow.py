from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import intentlib as lib  # noqa: E402
import render_views  # noqa: E402


def write_yaml(path: Path, data: dict) -> None:
    lib.write_text_lf(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False))


def baseline_doc() -> dict:
    return {
        "schema_version": 1,
        "change_id": "demo-discount",
        "title": "订单折扣边界",
        "baseline_version": 1,
        "scope": {
            "summary": "为订单计价增加折扣边界规则。",
            "in_scope": ["订单折后应付金额计算"],
            "out_of_scope": ["优惠券叠加", "税费计算"],
        },
        "sources": [
            {
                "id": "SRC-001",
                "path": "docs/pricing-design.md",
                "title": "折扣设计 v1.0",
                "authority": "approved-design",
                "revision": "1.0",
            }
        ],
        "intents": [
            {
                "id": "INT-001",
                "statement": "订单金额严格大于 100 元时，按 9 折计算应付金额；等于 100 元时原价。",
                "kind": "boundary",
                "priority": "P0",
                "status": "confirmed",
                "source": {
                    "refs": ["SRC-001"],
                    "locator": "§2.1",
                    "quote": "订单金额严格大于 100 元时，按 9 折计算应付金额；等于 100 元时不打折。",
                },
                "confirmation": {
                    "by": "产品负责人",
                    "at": "2026-12-16T09:00:00+08:00",
                    "basis": "设计 v1.0 已批准",
                },
                "applicability": "单一订单且无其他优惠",
                "oracle": {
                    "observable": "计价接口返回的应付金额",
                    "expected": "订单 100.00 元时应付 100.00 元；订单 101.00 元时应付 90.90 元",
                    "tolerance": "精确到分，无容差",
                    "window": "同步调用返回时",
                    "preconditions": "无其他折扣或优惠券",
                },
                "nfr": None,
                "question_refs": [],
            },
            {
                "id": "INT-002",
                "statement": "折扣金额四舍五入到分。",
                "kind": "rule",
                "priority": "P1",
                "status": "confirmed",
                "source": {
                    "refs": ["SRC-001"],
                    "locator": "§2.2",
                    "quote": "折扣金额四舍五入到分。",
                },
                "confirmation": {
                    "by": "产品负责人",
                    "at": "2026-12-16T09:00:00+08:00",
                    "basis": "设计 v1.0 已批准",
                },
                "applicability": "发生折扣时",
                "oracle": {
                    "observable": "订单折扣金额",
                    "expected": "订单 101.06 元时折扣金额为 10.11 元",
                    "tolerance": "精确到分，无容差",
                    "window": "同步调用返回时",
                    "preconditions": "订单适用 9 折规则",
                },
                "nfr": None,
                "question_refs": [],
            },
        ],
        "questions": [],
        "decisions": [],
    }


def design_doc() -> dict:
    return {
        "schema_version": 1,
        "change_id": "demo-discount",
        "design_version": 1,
        "baseline_version": 1,
        "strategy": {
            "rationale": "边界与舍入都是纯计算行为，用单元层直接断言可观测金额即可区分误读。",
            "levels": ["unit"],
        },
        "data_strategy": ["使用精确分金额构造 100.00、100.01、101.06 元边界。", "使用定点小数或整数分，避免浮点误差。"],
        "mock_strategy": [],
        "environment": {
            "runner": "python -m unittest",
            "command": "python -m unittest discover -s tests -p 'test_*.py'",
            "constraints": "本地纯计算，无外部服务。",
        },
        "tools": [
            {
                "id": "TOOL-001",
                "name": "unittest",
                "purpose": "运行确定性单元测试并比较返回值与异常。",
                "capabilities": ["执行测试断言", "比较返回值与异常"],
                "limits": "不能替代浏览器 E2E、无障碍、性能或安全工具；只证明断言结果。",
                "availability": "available",
                "version": "Python 3.15 标准库",
            }
        ],
        "misreads": [
            {
                "id": "M-001",
                "intent_id": "INT-001",
                "description": "把“严格大于 100 元”实现成“大于等于 100 元”。",
                "why_plausible": "常见的满减写法把门槛写成包含等于号。",
                "distinguishing_case": {
                    "case_id": "DC-001",
                    "preconditions": "单一订单，无其他优惠",
                    "input": "订单金额 100.00 元",
                    "expected_intent": "应付 100.00 元，不打折",
                    "expected_misread": "应付 90.00 元，错误打折",
                },
            },
            {
                "id": "M-002",
                "intent_id": "INT-002",
                "description": "折扣金额直接截断到分，而非四舍五入。",
                "why_plausible": "整数除法或字符串截断在金额实现中很常见。",
                "distinguishing_case": {
                    "case_id": "DC-002",
                    "preconditions": "订单适用 9 折",
                    "input": "订单金额 101.06 元",
                    "expected_intent": "折扣金额 10.11 元",
                    "expected_misread": "折扣金额 10.10 元（直接截断到分）",
                },
            },
        ],
        "tests": [
            {
                "id": "AC-001",
                "path": "tests/test_pricing.py::PricingTest.test_hundred_is_not_discounted",
                "level": "unit",
                "intent_ids": ["INT-001"],
                "misread_ids": ["M-001"],
                "oracle_source": ["INT-001"],
                "tool_ids": ["TOOL-001"],
                "note": "同时检查 100.00 元不打折和 101.00 元打 9 折。",
            },
            {
                "id": "AC-002",
                "path": "tests/test_pricing.py::PricingTest.test_discount_rounds_to_cents",
                "level": "unit",
                "intent_ids": ["INT-002"],
                "misread_ids": ["M-002"],
                "oracle_source": ["INT-002"],
                "tool_ids": ["TOOL-001"],
                "note": "用于发布门禁的 P1 证据。",
            },
        ],
    }


def pass_result(test_id: str, *, status: str = "pass") -> dict:
    return {
        "test_id": test_id,
        "status": status,
        "command": f"python -m unittest {test_id}",
        "code_revision": "abc1234",
        "executed_at": "2026-12-16T10:00:00+08:00",
        "evidence_ref": f"evidence/{test_id.lower()}.log",
        "baseline_version": 1,
        "design_version": 1,
    }


def evidence_doc() -> dict:
    return {
        "schema_version": 1,
        "change_id": "demo-discount",
        "discrimination": [
            {
                "test_id": "AC-001",
                "misread_id": "M-001",
                "variant": "临时把判定由 > 100 改为 >= 100",
                "variant_result": "fail",
                "evidence_ref": "evidence/ac-001-variant.log",
                "note": "测试在错误变体上失败，并在 100.00 元断言处报告差异。",
            }
        ],
        "results": [pass_result("AC-001"), pass_result("AC-002")],
    }


def waiver_doc() -> dict:
    return {
        "schema_version": 1,
        "change_id": "demo-discount",
        "waivers": [
            {
                "intent_id": "INT-002",
                "accepted_by": "发布负责人",
                "accepted_at": "2026-12-16T11:00:00+08:00",
                "reason": "本次内部试用暂缓分角舍入验证，下一迭代补齐。",
                "scope": "release",
                "baseline_version": 1,
                "design_version": 1,
            }
        ],
    }


class WorkflowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.change = Path(self.tmp.name) / "demo-discount"
        self.change.mkdir()
        self.baseline = baseline_doc()
        self.design = design_doc()
        write_yaml(self.change / lib.BASELINE_FILE, self.baseline)
        write_yaml(self.change / lib.DESIGN_FILE, self.design)

    def seal_both(self) -> None:
        report, _ = lib.seal_baseline(
            self.change,
            approved_by="产品负责人",
            basis="设计 v1.0 已批准",
            approved_at="2026-12-16T09:30:00+08:00",
        )
        self.assertTrue(report["ok"], report)
        report, _ = lib.seal_test_design(
            self.change,
            approved_by="测试负责人",
            basis="确认误读、区分性案例与测试映射",
            approved_at="2026-12-16T09:45:00+08:00",
        )
        self.assertTrue(report["ok"], report)

    def write_evidence(self, evidence: dict | None = None) -> dict:
        data = evidence if evidence is not None else evidence_doc()
        write_yaml(self.change / lib.EVIDENCE_FILE, data)
        return data

    def evaluate_and_write(self) -> dict:
        report, result = lib.evaluate_gate_file(self.change)
        self.assertTrue(report["ok"], report)
        assert result is not None
        lib.write_json_lf(self.change / lib.GATE_FILE, result)
        return result

    def test_01_full_workflow_passes_both_gates(self) -> None:
        report = lib.check_stage(self.change, "baseline")
        self.assertFalse(report["ok"])
        self.assertIn("MISSING_FILE", [e["code"] for e in report["errors"]])

        self.seal_both()
        self.assertTrue(lib.check_stage(self.change, "baseline")["ok"])
        self.assertTrue(lib.check_stage(self.change, "design")["ok"])

        self.write_evidence()
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "PASS")
        self.assertEqual(result["gates"]["release"]["verdict"], "PASS")
        self.assertEqual(
            {i["intent_id"]: i["status"] for i in result["intents"]},
            {"INT-001": "verified", "INT-002": "verified"},
        )

        report = lib.check_stage(self.change, "gate")
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["verdicts"], {"merge": "PASS", "release": "PASS"})
        views = render_views.build_views(self.change)
        self.assertIn("INT-001", views["intent-ledger.md"])
        self.assertIn("M-001", views["test-design.md"])

    def test_02_p0_requires_confirmed_and_oracle(self) -> None:
        bad = copy.deepcopy(self.baseline)
        bad["intents"][0]["status"] = "open"
        codes = [e["code"] for e in lib.validate_baseline(bad)]
        self.assertIn("P0_INTENT_NOT_CONFIRMED", codes)
        bad2 = copy.deepcopy(self.baseline)
        bad2["intents"][0]["oracle"] = None
        codes2 = [e["code"] for e in lib.validate_baseline(bad2)]
        self.assertIn("P0_ORACLE_MISSING", codes2)

    def test_03_open_p0_question_blocks_baseline(self) -> None:
        bad = copy.deepcopy(self.baseline)
        bad["questions"] = [
            {
                "id": "Q-001",
                "intent_refs": ["INT-001"],
                "kind": "missing_boundary",
                "question": "100 元是否享受折扣？",
                "interpretations": [
                    {"label": "A", "example": "100 元也打折", "consequence": "应付 90 元"},
                    {"label": "B", "example": "100 元不打折", "consequence": "应付 100 元"},
                ],
                "priority": "P0",
                "owner": "产品负责人",
                "status": "open",
            }
        ]
        codes = [e["code"] for e in lib.validate_baseline(bad)]
        self.assertIn("P0_QUESTION_UNRESOLVED", codes)

    def test_04_g1_requires_misread_and_discriminating_test(self) -> None:
        bad = copy.deepcopy(self.design)
        bad["misreads"] = [m for m in bad["misreads"] if m["intent_id"] != "INT-001"]
        codes = [e["code"] for e in lib.validate_test_design(bad, self.baseline)]
        self.assertIn("G1_NO_MISREAD", codes)

        bad2 = copy.deepcopy(self.design)
        for test in bad2["tests"]:
            if test["id"] == "AC-001":
                test["misread_ids"] = []
        codes2 = [e["code"] for e in lib.validate_test_design(bad2, self.baseline)]
        self.assertIn("G1_NO_DISCRIMINATING_TEST", codes2)

    def test_05_proposed_intent_cannot_be_oracle_source(self) -> None:
        bad = copy.deepcopy(self.design)
        bad["misreads"][0]["intent_id"] = "INT-001"
        bad["tests"][0]["oracle_source"] = ["INT-001", "INT-999"]
        codes = [e["code"] for e in lib.validate_test_design(bad, self.baseline)]
        self.assertIn("UNKNOWN_ORACLE_SOURCE", codes)
        # Also check G1 rejects a test oracle sourced from an unresolved proposal.
        base = copy.deepcopy(self.baseline)
        base["intents"].append(
            {
                "id": "INT-003",
                "statement": "可能的默认值",
                "kind": "rule",
                "priority": "P2",
                "status": "proposed",
                "source": {"refs": ["SRC-001"], "locator": "§9", "quote": "可能如此"},
                "confirmation": None,
                "applicability": "未定",
                "oracle": None,
                "nfr": None,
                "question_refs": [],
            }
        )
        bad3 = copy.deepcopy(self.design)
        bad3["tests"][0]["oracle_source"] = ["INT-003"]
        codes3 = [e["code"] for e in lib.validate_test_design(bad3, base)]
        self.assertIn("UNCONFIRMED_ORACLE_SOURCE", codes3)

    def test_06_tampered_baseline_invalidates_seal_and_requires_version_bump(self) -> None:
        self.seal_both()
        self.baseline["title"] = "订单折扣边界（改）"
        self.baseline["baseline_version"] = 2
        write_yaml(self.change / lib.BASELINE_FILE, self.baseline)
        report = lib.check_stage(self.change, "baseline")
        self.assertFalse(report["ok"])
        self.assertIn("SEAL_HASH_MISMATCH", [e["code"] for e in report["errors"]])

        # Keep version 1 after content change -> re-seal must be refused.
        bad = copy.deepcopy(self.baseline)
        bad["baseline_version"] = 1
        write_yaml(self.change / lib.BASELINE_FILE, bad)
        r, _ = lib.seal_baseline(self.change, approved_by="产品负责人", basis="改义", approved_at="2026-12-16T10:00:00+08:00")
        self.assertFalse(r["ok"])
        self.assertIn("VERSION_MUST_INCREASE", [e["code"] for e in r["errors"]])

        # Version 2 is a real re-seal; it must clear the old test-design seal.
        self.baseline["baseline_version"] = 2
        write_yaml(self.change / lib.BASELINE_FILE, self.baseline)
        r2, seal = lib.seal_baseline(self.change, approved_by="产品负责人", basis="改义", approved_at="2026-12-16T10:00:00+08:00")
        self.assertTrue(r2["ok"], r2)
        self.assertIsNone(seal["test_design"])
        design_report = lib.check_stage(self.change, "design")
        self.assertFalse(design_report["ok"])
        self.assertIn("BASELINE_VERSION_MISMATCH", [e["code"] for e in design_report["errors"]])

    def test_07_missing_result_blocks_not_pass(self) -> None:
        self.seal_both()
        evidence = evidence_doc()
        evidence["results"] = [pass_result("AC-002")]
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "BLOCKED")
        intents = {i["intent_id"]: i for i in result["intents"]}
        self.assertEqual(intents["INT-001"]["status"], "unverified")
        self.assertIn("NO_RESULT:AC-001", intents["INT-001"]["reasons"])
        report = lib.check_stage(self.change, "gate")
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["verdicts"]["merge"], "BLOCKED")

    def test_08_test_failure_is_fail_and_beats_missing_evidence(self) -> None:
        self.seal_both()
        evidence = evidence_doc()
        evidence["results"] = [pass_result("AC-001", status="fail")]
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "FAIL")
        self.assertEqual(result["gates"]["release"]["verdict"], "FAIL")
        self.assertEqual(result["gates"]["merge"]["violated_intent_ids"], ["INT-001"])

    def test_09_missing_or_ineffective_discrimination_blocks_p0(self) -> None:
        self.seal_both()
        evidence = evidence_doc()
        evidence["discrimination"] = []
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "BLOCKED")
        intent = next(i for i in result["intents"] if i["intent_id"] == "INT-001")
        self.assertIn("MISSING_DISCRIMINATION_EVIDENCE", intent["reasons"])

        evidence = evidence_doc()
        evidence["discrimination"][0]["variant_result"] = "pass"
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "BLOCKED")

    def test_10_stale_result_version_blocks(self) -> None:
        self.seal_both()
        evidence = evidence_doc()
        evidence["results"][0]["design_version"] = 99
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "BLOCKED")
        intent = next(i for i in result["intents"] if i["intent_id"] == "INT-001")
        self.assertIn("STALE_RESULT_VERSION:AC-001", intent["reasons"])

    def test_11_p1_blocks_release_then_waiver_yields_conditional_then_pass(self) -> None:
        self.seal_both()
        evidence = evidence_doc()
        evidence["results"] = [pass_result("AC-001")]
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "PASS")
        self.assertEqual(result["gates"]["release"]["verdict"], "BLOCKED")

        write_yaml(self.change / lib.WAIVERS_FILE, waiver_doc())
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "PASS")
        self.assertEqual(result["gates"]["release"]["verdict"], "CONDITIONAL")
        intent = next(i for i in result["intents"] if i["intent_id"] == "INT-002")
        self.assertEqual(intent["status"], "waived")
        self.assertIn("WAIVED_BY_OWNER", intent["reasons"])

        evidence = evidence_doc()
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["release"]["verdict"], "PASS")

    def test_12_p0_waiver_forbidden(self) -> None:
        self.seal_both()
        bad = waiver_doc()
        bad["waivers"][0]["intent_id"] = "INT-001"
        write_yaml(self.change / lib.WAIVERS_FILE, bad)
        self.write_evidence()
        report, _result = lib.evaluate_gate_file(self.change)
        self.assertFalse(report["ok"])
        self.assertIn("P0_WAIVER_FORBIDDEN", [e["code"] for e in report["errors"]])

    def test_13_gate_result_staleness_after_evidence_change(self) -> None:
        self.seal_both()
        evidence = self.write_evidence()
        self.evaluate_and_write()
        evidence["results"][0]["executed_at"] = "2026-12-16T10:05:00+08:00"
        write_yaml(self.change / lib.EVIDENCE_FILE, evidence)
        report = lib.check_stage(self.change, "gate")
        self.assertFalse(report["ok"])
        self.assertIn("GATE_RESULT_MISMATCH", [e["code"] for e in report["errors"]])

    def test_14_manual_gate_result_tamper_is_rejected(self) -> None:
        self.seal_both()
        self.write_evidence()
        result = self.evaluate_and_write()
        result["gates"]["release"]["verdict"] = "BLOCKED"
        lib.write_json_lf(self.change / lib.GATE_FILE, result)
        report = lib.check_stage(self.change, "gate")
        self.assertFalse(report["ok"])
        self.assertIn("GATE_RESULT_MISMATCH", [e["code"] for e in report["errors"]])

    def test_15_render_views_write_and_detect_drift(self) -> None:
        self.seal_both()
        self.assertEqual(render_views.main([str(self.change)]), 0)
        for name in ("intent-ledger.md", "questions.md", "test-design.md"):
            self.assertTrue((self.change / name).is_file())
        self.assertEqual(render_views.main([str(self.change), "--check"]), 0)
        ledger = self.change / "intent-ledger.md"
        ledger.write_text(ledger.read_text(encoding="utf-8") + "\n手工改动\n", encoding="utf-8")
        self.assertEqual(render_views.main([str(self.change), "--check"]), 1)

    def test_16_cli_json_and_exit_codes(self) -> None:
        cmd = [sys.executable, str(SCRIPTS / "intent_check.py"), str(self.change), "--stage", "baseline"]
        before = subprocess.run(cmd, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(before.returncode, 1)
        self.assertFalse(json.loads(before.stdout)["ok"])

        seal_cmd = [
            sys.executable,
            str(SCRIPTS / "seal.py"),
            str(self.change),
            "baseline",
            "--approved-by",
            "产品负责人",
            "--basis",
            "设计 v1.0 已批准",
            "--at",
            "2026-12-16T09:30:00+08:00",
        ]
        sealed = subprocess.run(seal_cmd, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(sealed.returncode, 0, sealed.stdout + sealed.stderr)
        self.assertTrue(json.loads(sealed.stdout)["ok"])
        after = subprocess.run(cmd, text=True, capture_output=True, encoding="utf-8")
        self.assertEqual(after.returncode, 0, after.stdout + after.stderr)
        self.assertTrue(json.loads(after.stdout)["ok"])

    def test_17_superseded_p0_history_does_not_block(self) -> None:
        baseline = copy.deepcopy(self.baseline)
        baseline["intents"].append(
            {
                "id": "INT-003",
                "statement": "旧版满 200 元打 8 折（已被替代）。",
                "kind": "rule",
                "priority": "P0",
                "status": "superseded",
                "source": {"refs": ["SRC-001"], "locator": "历史 §1", "quote": "旧版满 200 元打 8 折。"},
                "confirmation": None,
                "applicability": "历史规则，不适用于本次变更",
                "oracle": None,
                "nfr": None,
                "question_refs": [],
            }
        )
        self.assertEqual(lib.validate_baseline(baseline), [])

    def test_18_templates_and_schemas_are_valid_files(self) -> None:
        templates = ROOT / "templates"
        for name in ("intent-baseline.yaml", "test-design.yaml", "evidence.yaml", "waivers.yaml"):
            self.assertIsInstance(yaml.safe_load((templates / name).read_text(encoding="utf-8")), dict)
        for name in ("seal.schema.json", "gate-result.schema.json"):
            data = json.loads((templates / name).read_text(encoding="utf-8"))
            self.assertEqual(data["$schema"], "https://json-schema.org/draft/2020-12/schema")
        skill_text = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("name: vibe-codeing-software-testing", skill_text)
        self.assertIn("# VIBE-CODEING 软件测试", skill_text)

    def test_19_pass_result_without_evidence_is_rejected(self) -> None:
        evidence = evidence_doc()
        evidence["results"][0]["evidence_ref"] = ""
        codes = [e["code"] for e in lib.validate_evidence(evidence, self.baseline, self.design)]
        self.assertIn("RESULT_EVIDENCE_INCOMPLETE", codes)

    def test_20_cli_end_to_end(self) -> None:
        def cli(script: str, *args: str) -> subprocess.CompletedProcess:
            return subprocess.run(
                [sys.executable, str(SCRIPTS / script), *args],
                cwd=ROOT,
                text=True,
                capture_output=True,
                encoding="utf-8",
            )

        change = str(self.change)
        r = cli(
            "seal.py", change, "baseline", "--approved-by", "产品负责人",
            "--basis", "设计 v1.0 已批准", "--at", "2026-12-16T09:30:00+08:00",
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(cli("render_views.py", change).returncode, 0)
        r = cli("intent_check.py", change, "--stage", "baseline")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(r.stdout)["ok"])

        r = cli(
            "seal.py", change, "test-design", "--approved-by", "测试负责人",
            "--basis", "确认测试设计", "--at", "2026-12-16T09:45:00+08:00",
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = cli("intent_check.py", change, "--stage", "design")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.write_evidence()

        r = cli("evaluate_gate.py", change, "--write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        summary = json.loads(r.stdout)
        self.assertEqual(summary["verdicts"], {"merge": "PASS", "release": "PASS"})
        r = cli("intent_check.py", change, "--stage", "gate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        gate_report = json.loads(r.stdout)
        self.assertTrue(gate_report["ok"])
        self.assertEqual(gate_report["verdicts"], {"merge": "PASS", "release": "PASS"})
        self.assertEqual(cli("render_views.py", change, "--check").returncode, 0)

    def test_21_p1_without_oracle_cannot_be_verified(self) -> None:
        self.baseline["intents"][1]["oracle"] = None
        write_yaml(self.change / lib.BASELINE_FILE, self.baseline)
        self.assertEqual(lib.validate_baseline(self.baseline), [])
        self.seal_both()
        self.write_evidence()
        result = self.evaluate_and_write()
        self.assertEqual(result["gates"]["merge"]["verdict"], "PASS")
        self.assertEqual(result["gates"]["release"]["verdict"], "BLOCKED")
        intent = next(i for i in result["intents"] if i["intent_id"] == "INT-002")
        self.assertEqual(intent["status"], "unverified")
        self.assertIn("MISSING_ORACLE", intent["reasons"])

    def test_22_tool_gaps_are_not_green(self) -> None:
        bad = copy.deepcopy(self.design)
        bad["tools"][0]["availability"] = "missing"
        codes = [e["code"] for e in lib.validate_test_design(bad, self.baseline)]
        self.assertIn("G1_NO_AVAILABLE_TOOL", codes)

        bad2 = copy.deepcopy(self.design)
        bad2["tests"][0]["tool_ids"] = ["TOOL-999"]
        codes2 = [e["code"] for e in lib.validate_test_design(bad2, self.baseline)]
        self.assertIn("UNKNOWN_TOOL_REF", codes2)

        bad3 = copy.deepcopy(self.design)
        bad3["tools"][0]["limits"] = ""
        codes3 = [e["code"] for e in lib.validate_test_design(bad3, self.baseline)]
        self.assertIn("TOOL_INCOMPLETE", codes3)

        bad4 = copy.deepcopy(self.design)
        del bad4["tests"][0]["tool_ids"]
        codes4 = [e["code"] for e in lib.validate_test_design(bad4, self.baseline)]
        self.assertIn("TEST_TOOL_MISSING", codes4)

        design_missing = copy.deepcopy(self.design)
        design_missing["tools"][0]["availability"] = "missing"
        result = lib.build_gate_result(
            self.baseline,
            design_missing,
            evidence_doc(),
            {"waivers": []},
            evidence_sha256="0" * 64,
            waivers_sha256=None,
        )
        self.assertEqual(result["gates"]["merge"]["verdict"], "BLOCKED")
        intent = next(i for i in result["intents"] if i["intent_id"] == "INT-001")
        self.assertIn("TOOL_UNAVAILABLE:TOOL-001", intent["reasons"])


if __name__ == "__main__":
    unittest.main()
