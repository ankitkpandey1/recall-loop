"""Compare five memory policies on identical synthetic project questions."""

import argparse
import json
import sys
import tempfile
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/recall-loop/scripts"))
from memory import pack, tokens, transaction  # noqa: E402
from models import complete  # noqa: E402

# key, evidence, question, expected response
CASES = [
    (
        "dashboard",
        "Dashboard widgets use FjordPanel.",
        "Which widget renders our dashboard?",
        "FjordPanel",
    ),
    ("worker", "The worker queue is Juniper.", "Which queue handles worker jobs?", "Juniper"),
    ("theme", "The default theme is Dawn.", "What is our default theme?", "Dawn"),
    ("branch", "The current branch is release7.", "What is the current branch?", "release7"),
    ("billing", "", "Which billing vendor do we use?", "unknown"),
]


def context(m, mode, query):
    if mode == "off":
        return ""
    parts = [m.working()]
    if mode == "search":
        parts.extend(pack(row) for row in m.search(query))
    if mode == "hints":
        parts.append(m.hint(query))
    if mode == "replay":
        parts.extend(
            r[0]
            for r in m.db.execute(
                "SELECT body FROM notes WHERE archived AND current AND NOT active ORDER BY id"
            )
        )
    return "\n".join(filter(None, parts))


def compare(m, mode, live):
    times, usage, correct, total, latencies = [], [], 0, 0, []
    for _, _, question, expected in CASES:
        for _ in range(20):
            start = perf_counter()
            block = context(m, mode, question)
            times.append(1000 * (perf_counter() - start))
        total += tokens(block)
        if live:
            start = perf_counter()
            reply = complete(
                "FAST",
                "Use the project facts. Return only the requested name "
                'in "answer". If absent return "unknown".',
                dict(question=question, facts=block),
                usage,
            )
            latencies.append(1000 * (perf_counter() - start))
            correct += str(reply.get("answer", "")).strip().casefold() == expected.casefold()
    result = dict(
        mode=mode,
        context_tokens=total,
        lookup_p50_ms=round(median(times), 3),
        lookup_p95_ms=round(sorted(times)[94], 3),
    )
    if live:
        result.update(correct=correct, cases=len(CASES), model_median_ms=round(median(latencies)))
        for name in ("input", "cached", "output"):
            data = [call[name] for call in usage]
            result[name] = sum(data) if all(type(x) is int for x in data) else None
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Send 25 synthetic questions to the configured fast model",
    )
    args = parser.parse_args()
    with (
        tempfile.TemporaryDirectory() as tmp,
        transaction(Path(tmp) / "bench.sqlite3", True) as memory,
    ):
        for i in range(20):
            key = f"module{i}"
            memory.put(key, f"Module {i} uses infrastructure profile Indigo{i}.")
            memory.evict(key)
        for key, text, _, _ in CASES:
            if text:
                memory.put(key, text, hint=text, cues=[key])
                if key != "branch":
                    memory.evict(key)
        memory.sleep()
        for mode in ("off", "working", "search", "hints", "replay"):
            print(json.dumps(compare(memory, mode, args.live)), flush=True)
