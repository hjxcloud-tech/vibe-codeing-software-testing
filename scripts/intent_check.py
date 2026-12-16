#!/usr/bin/env python3
"""Validate a VIBE-CODEING change directory at baseline, design or gate stage.

Exit code 0 means the requested stage is structurally and logically valid.
For --stage gate it does NOT by itself mean a PASS verdict; read "verdicts".
"""

from __future__ import annotations

import argparse
import json
import sys

from intentlib import check_stage


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="校验意图验收变更目录（默认输出 JSON 诊断）。"
    )
    parser.add_argument("change_dir", help="含 intent-baseline.yaml 等文件的变更目录")
    parser.add_argument(
        "--stage",
        required=True,
        choices=("baseline", "design", "gate"),
        help="baseline=基线已封存且满足 G0；design=测试设计已封存且满足 G1；gate=裁决文件与当前封存/证据一致",
    )
    args = parser.parse_args(argv)
    report = check_stage(args.change_dir, args.stage)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
