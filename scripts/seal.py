#!/usr/bin/env python3
"""Freeze a validated baseline or test-design version into seal.json."""

from __future__ import annotations

import argparse
import json
import sys

from intentlib import seal_baseline, seal_test_design


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="封存已确认的基线或测试设计。")
    parser.add_argument("change_dir", help="变更目录")
    parser.add_argument("stage", choices=("baseline", "test-design"), help="要封存的阶段")
    parser.add_argument("--approved-by", required=True, help="确认人（姓名或角色）")
    parser.add_argument("--basis", required=True, help="确认依据，如批准文档版本或问答记录")
    parser.add_argument("--at", default=None, help="确认时间（ISO 8601）；默认当前本地时间")
    args = parser.parse_args(argv)
    if args.stage == "baseline":
        report, _ = seal_baseline(
            args.change_dir,
            approved_by=args.approved_by,
            basis=args.basis,
            approved_at=args.at,
        )
    else:
        report, _ = seal_test_design(
            args.change_dir,
            approved_by=args.approved_by,
            basis=args.basis,
            approved_at=args.at,
        )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
