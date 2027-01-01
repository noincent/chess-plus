"""Run with python -m chessplus from the v2 directory."""

import argparse
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

from .catalog import read_catalog
from .conversation import Reports
from .demo import seed
from .engine import replay, run, validate
from .language import parse
from .multilingual import detect_locale
from .presentation import amount
from .types import Clarify


def arguments():
    ap = argparse.ArgumentParser(prog="python -m chessplus", description="CHESS+ local analytics")
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser(
        "init", help="Create editable synthetic SQLite examples in a new folder"
    ).add_argument("folder", type=Path)
    sub.add_parser("check", help="Validate a trusted mapping and its reporting data").add_argument(
        "config", type=Path
    )
    ingest = sub.add_parser("import-csv", help="Create a new reporting database from a CSV export")
    ingest.add_argument("profile", type=Path)
    ingest.add_argument("csv_file", type=Path)
    ask = sub.add_parser("ask", help="Ask a question followed by optional refinements")
    ask.add_argument("questions", nargs="+")
    run = sub.add_parser("run", help="Apply a saved template to a compatible workspace")
    run.add_argument("file", type=Path)
    for parser in (ask, run):
        parser.add_argument(
            "--lang", choices=["en", "ru", "zh"], help="Display language (default: first question)"
        )
        parser.add_argument("--json", action="store_true", help="Print JSON lines")
        parser.add_argument("--workspace", help="Demo ID (default studio)")
        output = parser.add_mutually_exclusive_group()
        output.add_argument("--save", type=Path, help="Write the final receipt to a new file")
        output.add_argument(
            "--save-template", type=Path, help="Write a reusable report without result rows"
        )
    serve = sub.add_parser("serve", help="Start the localhost workbench")
    serve.add_argument("--port", type=int, default=8765)
    verify = sub.add_parser("replay", help="Recompile an exported receipt and compare results")
    verify.add_argument("file", type=Path)
    evaluate = sub.add_parser("evaluate", help="Run the demo regression scenarios")
    for parser in (ask, serve, verify, run):
        parser.add_argument(
            "--config", type=Path, help="Load one trusted TOML mapping instead of demos"
        )
    for parser in (ask, serve, evaluate):
        parser.add_argument(
            "--ollama", metavar="MODEL", help="Opt in to a trusted local Ollama daemon"
        )
    return ap.parse_args()


def main(args, tmp):
    if args.command == "init":
        for ws in seed(args.folder):
            print(ws.database.with_suffix(".toml"))
        return 0
    if args.command == "import-csv":
        from .csv_import import import_csv

        ws = import_csv(args.profile, args.csv_file)
        print(f"Created {ws.database.name} · {ws.title} · {ws.scope_label}")
        return 0
    if args.command == "check":
        ws = read_catalog(args.config)
        print(
            f"{ws.title} · {len(ws.metrics)} metrics · {len(ws.dimensions)} dimensions · {ws.scope_label}"
        )
        for question in ws.examples:
            validate(ws, parse(question, ws.vocab))
        print("Example questions parsed.")
        failures = 0
        for ref in ws.references.values():
            check = run(ws, ref.plan)["reference"]
            passed = check and check["matched"]
            print("MATCH" if passed else "CHECK FAILED", ref.plan.period, ref.metric, ref.group)
            if not passed:
                failures += 1
        return int(bool(failures))
    planner = parse
    if getattr(args, "ollama", None):
        from .ollama import OllamaPlanner

        planner = OllamaPlanner(args.ollama)
    if args.command == "evaluate":
        from .evaluation import evaluate

        result = evaluate(planner)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return int(result["passed"] != result["total"])
    workspaces = [read_catalog(args.config)] if args.config else seed(tmp / "example")
    reports = Reports(
        workspaces, planner, "rules" if planner is parse else "model", not args.config
    )
    if args.command == "serve":
        try:
            import uvicorn

            from .web import make_app
        except ImportError:
            raise ValueError("Install the web dependencies from requirements-web.txt.") from None
        if not 1 <= args.port <= 65535:
            raise ValueError("Invalid port")
        uvicorn.run(make_app(reports), host="127.0.0.1", port=args.port, access_log=False)
        return 0
    if args.command in ("replay", "run"):
        if args.file.stat().st_size > 1_000_000:
            raise ValueError("Input file exceeds 1 MB")
        payload = json.loads(args.file.read_text(encoding="utf-8"))
    if args.command == "replay":
        receipt = payload
        if not isinstance(receipt, dict) or not isinstance(receipt.get("workspace"), str):
            raise ValueError("Invalid receipt")
        ws = reports.spaces.get(receipt["workspace"])
        if ws is None:
            raise ValueError("Select the original workspace using --config")
        matches, report = replay(ws, receipt)
        print("MATCH" if matches else "CHANGED", report["trace_id"], report["answer"])
        return int(not matches)
    key = args.workspace or workspaces[0].id
    if key not in reports.spaces:
        raise ValueError(f"Choose one of {', '.join(reports.spaces)}")
    lang = args.lang or (detect_locale(args.questions[0]) if args.command == "ask" else "en")
    parent = None
    for question in getattr(args, "questions", [None]):
        if question is None:
            report = reports.apply_template(key, payload, lang)
        else:
            report = reports.ask(key, question, parent, lang)
        parent = report.pop("session")
        view = report.get("display", report)
        if args.json:
            print(json.dumps(report, ensure_ascii=False))
        elif report["status"] == "clarify":
            print(view["message"], *view["suggestions"], sep="\n  ")
        else:
            print(f"\n{view['question']}\n{view['answer']} [{report['trace_id']}]")
            if review := view["reference"]:
                print(review["description"])
            previous_label = {"en": "previous", "ru": "ранее", "zh": "上期"}[lang]
            unit = view["metric"]["unit"]
            for row in view["rows"]:
                previous = ""
                if row["previous"] is not None:
                    previous = f" ({previous_label} {amount(row['previous'], unit, lang)})"
                print(f"  {row['label']}  {amount(row['value'], unit, lang)}{previous}")
        if report["status"] == "clarify":
            return 2
    if dest := args.save or args.save_template:
        report.pop("display", None)
        template = report.pop("template")
        data = report if args.save else template
        with dest.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    try:
        with tempfile.TemporaryDirectory(prefix="chess-") as folder:
            code = main(arguments(), Path(folder))
    except (ValueError, OSError, sqlite3.Error, Clarify, ArithmeticError, RecursionError) as exc:
        print(f"CHESS+: {exc}", file=sys.stderr)
        code = 2
    sys.exit(code)
