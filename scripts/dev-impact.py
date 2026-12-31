"""从一处改动查共用代码、行为与建议复测。省略参数时查看工作树对 HEAD 的差异。"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.dev_impact import ImpactIndex, changed_paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    query = parser.add_mutually_exclusive_group()
    query.add_argument("--file", action="append", help="相对路径或唯一文件名，可重复")
    query.add_argument("--capability", help="按能力 ID 查全部直接来源，如 touch")
    query.add_argument("--base", default="HEAD", help="比较工作树的 Git 基准，如 HEAD~1")
    parser.add_argument("--json", action="store_true", help="输出 Agent 使用的结构化计划")
    args = parser.parse_args()
    try:
        index = ImpactIndex()
        if args.capability is not None:
            plan = index.for_capability(args.capability)
        else:
            paths = [index.resolve(p) for p in args.file] if args.file else changed_paths(args.base)
            plan = index.analyze(paths)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    print(json.dumps(plan, ensure_ascii=False, indent=2) if args.json else index.describe(plan))


if __name__ == "__main__":
    main()
