#!/usr/bin/env python3
"""Compute merge/release verdicts from sealed design, evidence and waivers."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from intentlib import GATE_FILE, evaluate_gate_file, write_json_lf


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按默认规则计算 merge/release 裁决。")
    parser.add_argument("change_dir", help="变更目录")
    parser.add_argument(
        "--write",
        action="store_true",
        help="把计算结果写入 gate-result.json；不加则只输出到标准输出",
    )
    args = parser.parse_args(argv)
    report, result = evaluate_gate_file(args.change_dir)
    if not report.get("ok") or result is None:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1
    if args.write:
        path = Path(args.change_dir) / GATE_FILE
        write_json_lf(path, result)
        print(
            json.dumps(
                {
                    "ok": True,
                    "stage": "gate",
                    "written": str(path),
                    "verdicts": {
                        name: value["verdict"] for name, value in result["gates"].items()
                    },
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
