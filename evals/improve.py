"""Reproduce a tool correction across fresh CLI processes in a temporary project."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

CLI = Path(__file__).resolve().parents[1] / "skills/recall-loop/scripts/recall.py"
# These cases are never passed to the generator or used to approve registration.
CASES = [
    ([], []),
    (["z.py", "a.py"], ["a.py", "z.py"]),
    (["lib/io.py", "lib/io.py"], ["lib/io.py"]),
    (["b", "A", "b", "a", "A"], ["A", "a", "b"]),
]


def evaluate(project, live):
    def tool(action, data=None):
        # Exercise the same storage and versioning a later agent session would use.
        result = subprocess.run(
            [sys.executable, str(CLI), "tool", action, "paths"],
            input=json.dumps(data),
            text=True,
            capture_output=True,
            cwd=project,
            env=dict(os.environ, RECALL_LOOP_HOME=str(project / "state")),
        )
        if result.returncode:
            raise ValueError(result.stderr.strip())
        return json.loads(result.stdout)

    def score():
        return sum(tool("run", items)["output"] == expected for items, expected in CASES)

    tool(
        "create",
        {
            "goal": "Sort file paths alphabetically",
            "example": {"input": ["two", "one"], "output": ["one", "two"]},
            "test": {"input": ["b.txt", "a.txt"], "output": ["a.txt", "b.txt"]},
            "steps": [["sort"]],
        },
    )
    before = score()
    example = {"input": ["a.py", "a.py", "b.py"], "output": ["a.py", "b.py"]}
    observed = tool("run", example["input"])["output"]
    if observed == example["output"]:
        raise RuntimeError("Baseline did not reproduce the duplicate-path failure")

    correction = {
        "goal": "Remove duplicates from an array of file paths and sort the paths alphabetically",
        "example": example,
        "test": {"input": ["z", "d", "z"], "output": ["d", "z"]},
    }
    if not live:
        correction["steps"] = [["unique"], ["sort"]]
    try:
        candidate = tool("update", correction)
    except ValueError as exc:
        if score() != before:
            raise RuntimeError("The failed update changed the baseline") from exc
        raise SystemExit(
            f"Update rejected. Baseline preserved at {before}/{len(CASES)}. {exc}"
        ) from exc
    after = score()
    restored = tool("rollback")
    rollback = score()
    report = dict(
        mode="model" if live else "scripted",
        cases=len(CASES),
        before=before,
        after=after,
        rollback=rollback,
        steps=candidate["steps"],
    )
    if live:
        report["usage"] = candidate["usage"]
    print(json.dumps(report))
    if not (before < after == len(CASES) and rollback == before and restored["version"] == 1):
        raise RuntimeError("Improvement or rollback check failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live", action="store_true", help="Ask the configured fast model for one candidate"
    )
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        evaluate(Path(tmp), args.live)
