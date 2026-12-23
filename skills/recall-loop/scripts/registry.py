"""Project tools are bounded JSON transformations with no host capabilities."""

import json
import re

from memory import pack, size, transaction
from models import complete

PLAN = """Build a JSON pipeline to satisfy the goal. Return {"steps":[["count"]]} to count elements. Use {"steps":[["where","status","failed"],["pluck","name"],["sort"]]} for sorted names of failed records. Other valid steps include ["sum"], ["unique"], ["get", "key"]. Use only needed steps."""


def transform(steps, value):
    if not isinstance(steps, list) or not 1 <= len(steps) <= 8 or size(pack(steps)) > 2048:
        raise ValueError("Expected 1 to 8 JSON steps within 2048 bytes")
    for step in steps:
        if not isinstance(step, list):
            raise ValueError("Invalid step")
        match step, value:
            case ["get", str(field)], dict():
                value = value[field]
            case ["where", str(field), expected], list():
                value = [row for row in value if row[field] == expected]
            case ["pluck", str(field)], list():
                value = [row[field] for row in value]
            case ["sort"], list():
                value = sorted(value)
            case ["unique"], list():
                value = list(dict.fromkeys(value))
            case ["count"], list():
                value = len(value)
            case ["sum"], list():
                value = sum(value)
            case _:
                raise ValueError("Unsupported operation or input type")
    return value


def candidate(spec, usage):
    if not isinstance(spec, dict) or set(spec) - {"goal", "example", "test", "steps"}:
        raise ValueError("Expected goal, example, test and optionally steps")
    goal, example, test = spec["goal"], spec["example"], spec["test"]
    if not isinstance(goal, str) or not goal.strip() or len(goal) > 200:
        raise ValueError("Supply a short tool goal")
    if not all(
        isinstance(case, dict) and set(case) == {"input", "output"} for case in (example, test)
    ):
        raise ValueError("Each case needs input and output")
    if example["input"] == test["input"]:
        raise ValueError("Use distinct example and test inputs")
    steps = spec.get("steps")
    if "steps" not in spec:
        steps = complete("FAST", PLAN, dict(goal=goal, example=example), usage).get("steps")
    for case in (example, test):
        if json.dumps(
            transform(steps, case["input"]), sort_keys=True, allow_nan=False
        ) != json.dumps(case["output"], sort_keys=True, allow_nan=False):
            raise ValueError("Candidate failed an acceptance case")
    try:
        transform(steps, None)
    except ValueError:
        return goal, pack(steps)
    raise ValueError("Tool must reject null input")


def tool(path, action, name, data, usage):
    if action == "list":
        with transaction(path, False) as m:
            return [
                dict(row)
                for row in m.db.execute(
                    """SELECT name,version,enabled,goal,calls,failed FROM tools
                   WHERE instr(lower(name||' '||goal),lower(?)) ORDER BY name,version DESC LIMIT 20""",
                    (name or "",),
                )
            ]
    if not name or not re.fullmatch("[a-z][a-z0-9_-]{0,47}", name):
        raise ValueError("Provide a lowercase tool name")
    if action in {"create", "update"}:
        with transaction(path, False) as m:
            latest, previous = m.db.execute(
                "SELECT max(version),max(CASE WHEN enabled THEN version END) FROM tools WHERE name=?",
                (name,),
            ).fetchone()
        if latest and action == "create":
            return dict(name=name, version=previous, existing=True, enabled=previous is not None)
        if not latest and action == "update":
            raise ValueError("No tool to update")
        goal, steps = candidate(data, usage)
    with transaction(path, True) as m:
        db = m.db
        active = db.execute("SELECT * FROM tools WHERE name=? AND enabled", (name,)).fetchone()
        if action in {"create", "update"}:
            if previous != (active["version"] if active else None):
                raise ValueError("Tool changed during validation. Check the active version")
            db.execute("UPDATE tools SET enabled=0 WHERE name=?", (name,))
            db.execute(
                "INSERT INTO tools(name,version,goal,steps,previous,enabled) VALUES (?,?,?,?,?,1)",
                (name, (latest or 0) + 1, goal, steps, previous),
            )
            return dict(name=name, version=(latest or 0) + 1, steps=json.loads(steps))
        if not active:
            raise ValueError("No active tool")
        if action == "run":
            try:
                result = {"output": transform(json.loads(active["steps"]), data)}
            except (TypeError, KeyError, ValueError, OverflowError):
                result = {"error": "Unsupported input for this tool"}
            db.execute(
                "UPDATE tools SET calls=calls+1,failed=failed+? WHERE name=? AND enabled",
                (int("error" in result), name),
            )
            return result
        if action == "rollback" and active["previous"] is None:
            raise ValueError("No earlier version")
        db.execute("UPDATE tools SET enabled=0 WHERE name=?", (name,))
        if action == "rollback":
            version = active["previous"]
            db.execute("UPDATE tools SET enabled=1 WHERE name=? AND version=?", (name, version))
            return dict(name=name, version=version)
        return dict(name=name, enabled=False)
