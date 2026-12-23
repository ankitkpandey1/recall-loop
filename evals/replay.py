"""Deterministic synthetic replay. Run from the repo with tiktoken installed."""

import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skills/recall-loop/scripts"))

from memory import MAX_HINT_BYTES, size, tokens  # noqa: E402
from recall import transaction  # noqa: E402

DASHBOARD = "Build me a dashboard."
GREETING = "Hello world!"

# Expected keys are set before querying. Include polysemy, paraphrase and noise.
CASES = [
    (GREETING, []),
    (DASHBOARD, ["dashboard"]),
    ("Please check the metrics page", ["dashboard"]),
    ("DASHBOARD layout on mobile", ["dashboard"]),
    ("Set up background jobs", ["queue"]),
    ("Check the retry policy", ["queue"]),
    ("Review dashboard and background jobs", ["dashboard", "queue"]),
    ("Build a view of our KPIs", ["dashboard"]),
    ("Which worker handles delayed tasks?", ["queue"]),
    ("Explain warning lights on a car dashboard", []),
    ("Thanks", []),
    ("Run tests", []),
    ("Summarize the last commit", []),
    ("Review theme tokens", []),
    ("Can we deploy?", []),
    ("What's the queueing delay?", []),
]


def seed(m):
    records = [
        (
            "dashboard",
            "Use GridShell for the KPI view. Start with fixtures and test narrow screens.",
            ["dashboard", "metrics page"],
            "Use GridShell with fixtures. Test narrow screens.",
        ),
        (
            "queue",
            "Boreal handles delayed tasks. Disable the old retry policy.",
            ["background jobs", "retry policy"],
            "Use Boreal with retries disabled.",
        ),
        ("welcome", "Old welcome page", ["hello world"], "Archived greeting."),
        ("light", "Theme alpha", ["theme tokens"], "Light palette."),
        ("dark", "Theme beta", ["theme tokens"], "Dark palette."),
    ]
    for i in range(1024):
        body = f"Component {i}. " + (
            "Keep API responses paginated. Verify the continuation cursor after each retry. " * 8
        )
        records.append((f"component{i}", body, [f"component{i}"], f"Component {i} uses paging."))
    ids = {}
    for key, body, cues, hint in records:
        note_id = m.put(key, body, cues=cues, hint=hint)["id"]
        ids[note_id] = key
        m.evict(key)
    m.sleep()
    return ids


def evaluate(m, ids):
    archive = "\n".join(
        row[0]
        for row in m.db.execute("SELECT body FROM notes WHERE archived AND current ORDER BY id")
    )
    count = tokens(archive)
    assert count > 100_000 and m.working() == ""
    rows, mistakes = [], []
    for prompt, expected in CASES:
        block = m.hint(prompt)
        actual = sorted(ids[json.loads(line)["id"]] for line in block.splitlines()[1:])
        assert size(block) <= MAX_HINT_BYTES and len(actual) <= 2
        rows.append(
            {
                "prompt": prompt,
                "expected": expected,
                "actual": actual,
                "tokens": tokens(block),
                "bytes": size(block),
            }
        )
        if actual != expected:
            mistakes.append(prompt)
    assert not rows[0]["tokens"] and rows[1]["actual"] == ["dashboard"]
    # Simulate the same two requests in a single context, including delivery state.
    assert m.hint(DASHBOARD, "fresh") and not m.hint(DASHBOARD, "fresh")
    assert m.search("KPI")[0]["key"] == "dashboard"
    assert m.search("delayed")[0]["key"] == "queue"
    return {
        "archived_records": len(ids),
        "body_replay_tokens": count,
        "working_tokens": tokens(m.working()),
        "cases": len(rows),
        "exact_matches": len(rows) - len(mistakes),
        "max_insert_tokens": max(r["tokens"] for r in rows),
        "sum_insert_tokens": sum(r["tokens"] for r in rows),
        "mismatches": mistakes,
        "results": rows,
    }


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "memory.sqlite3"
        with transaction(db, True) as memory:
            keys = seed(memory)
        with transaction(db, True) as memory:
            print(json.dumps(evaluate(memory, keys), indent=2))
