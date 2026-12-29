"""Check allocation claims offline against saved public evidence."""

import argparse
import json
import sys
from pathlib import Path

from .benchmark import benchmark
from .challenge import challenge, passed
from .contract import answers, evidence, issues, notes, read_claims
from .replay import replay


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    render = commands.add_parser("replay", help="print what the saved figures support")
    render.add_argument(
        "--raw", type=Path, help="also rebuild the evidence from the five saved HTML files"
    )
    commands.add_parser("challenge", help="run the checker on its planted errors")
    bench = commands.add_parser("benchmark", help="check both series and all annual rankings")
    bench.add_argument("--cases", action="store_true", help="print each claim and verdict")
    check = commands.add_parser("check", help="check a JSON array of claims")
    check.add_argument("file", type=Path)
    args = parser.parse_args(argv)
    try:
        data = evidence(getattr(args, "raw", None))
        if args.command == "replay":
            print(replay(data), end="")
            return 0
        if args.command == "challenge":
            result = challenge(data)
            print(json.dumps(result, indent=2))
            return int(not passed(result))
        if args.command == "benchmark":
            result = benchmark(data, args.cases)
            print(json.dumps(result, indent=2))
            return int(bool(result["failures"]))
        claims = read_claims(args.file.read_text(encoding="utf-8-sig"))
        reference = answers(data)
        report = {
            "checked": len(claims),
            "findings": issues(claims, reference),
            "notes": notes(claims, reference),
        }
        print(json.dumps(report, indent=2))
        return int(bool(report["findings"]))
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Cannot verify: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
