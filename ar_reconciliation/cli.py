from __future__ import annotations

import argparse
import asyncio
import csv
import json
import subprocess
from pathlib import Path
from typing import Any

from ar_reconciliation.config import settings
from ar_reconciliation.database import SessionLocal, init_db
from ar_reconciliation.engine import WorkflowEngine


def read_csv(path: Path) -> list[dict[str, Any]]:
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def print_json(value: Any) -> None:
    print(json.dumps(value, indent=2, default=str))


async def import_csv(path: Path, failure_probability: float | None) -> None:
    init_db()
    records = read_csv(path)
    engine = WorkflowEngine(SessionLocal, failure_probability=failure_probability)
    result = await engine.submit_batch(records)
    print_json(result)


def download_kaggle(dataset: str, output: Path) -> None:
    output.mkdir(parents=True, exist_ok=True)
    command = [
        "kaggle",
        "datasets",
        "download",
        "-d",
        dataset,
        "-p",
        str(output),
        "--unzip",
    ]
    subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="AR reconciliation workflow engine")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create database tables")

    run_sample = sub.add_parser("run-sample", help="Process the bundled sample dataset")
    run_sample.add_argument("--failure-probability", type=float, default=0.0)

    import_parser = sub.add_parser("import-csv", help="Process records from a CSV file")
    import_parser.add_argument("path", type=Path)
    import_parser.add_argument("--failure-probability", type=float, default=0.0)

    download_parser = sub.add_parser("download-kaggle", help="Download and unzip the Kaggle dataset")
    download_parser.add_argument("--dataset", default=settings.kaggle_dataset)
    download_parser.add_argument("--output", type=Path, default=Path("data/raw"))

    sub.add_parser("summary", help="Show workflow status and decision counts")

    args = parser.parse_args()

    if args.command == "init-db":
        init_db()
        print("database initialized")
    elif args.command == "run-sample":
        asyncio.run(import_csv(Path("data/sample_ar_records.csv"), args.failure_probability))
    elif args.command == "import-csv":
        asyncio.run(import_csv(args.path, args.failure_probability))
    elif args.command == "download-kaggle":
        download_kaggle(args.dataset, args.output)
        print(f"downloaded {args.dataset} to {args.output}")
    elif args.command == "summary":
        init_db()
        engine = WorkflowEngine(SessionLocal)
        print_json(engine.summary())


if __name__ == "__main__":
    main()

