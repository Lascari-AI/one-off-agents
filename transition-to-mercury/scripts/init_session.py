#!/usr/bin/env python3
import argparse
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="Initialize a bank transition session.")
    parser.add_argument("--session", required=True)
    args = parser.parse_args()

    session = Path(args.session)
    source = session / "source-statements"
    working = session / "working"
    output = session / "output"

    source.mkdir(parents=True, exist_ok=True)
    working.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)

    template = Path("references/intake-template.md")
    intake = working / "intake.md"
    if not intake.exists():
        shutil.copyfile(template, intake)

    print(f"Initialized bank transition session: {session}")
    print(f"Drop statements into: {source}")
    print(f"Intake file: {intake}")


if __name__ == "__main__":
    main()
