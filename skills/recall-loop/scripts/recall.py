#!/usr/bin/env python3
"""Skill CLI and optional local Claude Code / Codex hook adapter."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from contextlib import closing, contextmanager
from pathlib import Path

from memory import Memory, connect, pack


def project(path: Path) -> Path:
    path = path.resolve(strict=True)
    for parent in (path, *path.parents):
        if (parent / ".git").exists():
            return parent
    return path


def database(path: Path) -> Path:
    home = Path(os.environ.get("RECALL_LOOP_HOME", "~/.local/state/recall-loop")).expanduser()
    if not home.is_absolute():
        raise ValueError("RECALL_LOOP_HOME must be an absolute path")
    scope = hashlib.sha256(os.fsencode(project(path))).hexdigest()
    return home / f"{scope}.sqlite3"


@contextmanager
def transaction(path: Path, write: bool):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield Memory(db)


def hook(event: dict) -> dict:
    kind = event["hook_event_name"]
    if kind not in {"SessionStart", "UserPromptSubmit", "SessionEnd"}:
        return {}
    cwd, session = Path(event["cwd"]), event["session_id"]
    if not cwd.is_absolute() or not isinstance(session, str) or not session:
        raise ValueError("Missing hook scope")
    path = database(cwd)
    if not path.exists():
        return {}
    with transaction(path, True) as memory:
        if kind == "SessionStart":
            # A killed host may have missed SessionEnd. Catch up before recall.
            if event.get("source") in {"startup", "resume"}:
                memory.sleep()
            memory.reset(session)
            context = memory.working()
        elif kind == "SessionEnd":
            memory.sleep()
            return {}
        else:
            context = memory.hint(event["prompt"], session)
    if not context:
        return {}
    return {"hookSpecificOutput": {"hookEventName": kind, "additionalContext": context}}


def parse():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("path", help="Print the project database location without creating it")
    actions.add_parser("working", help="Render the complete resident snapshot")
    actions.add_parser("sleep", help="Index pending notes without changing working memory")
    actions.add_parser("hook", help="Process one lifecycle event on standard input")
    status = actions.add_parser("status", help="Inspect local usage and limits")
    status.add_argument("--exact", action="store_true", help="Count o200k_base tokens")
    configure = actions.add_parser("configure", help="Set per-project limits")
    configure.add_argument("--budget", type=int, help="Working token limit")
    configure.add_argument("--batch", type=int, help="Pending writes before sleep")
    put = actions.add_parser("put", help="Save or revise a note from standard input")
    put.add_argument("key")
    put.add_argument("--status", default="open")
    put.add_argument("--source", default="agent")
    put.add_argument("--hint", default="", help="Short self-contained takeaway")
    put.add_argument("--cue", action="append", default=[], help="Exact trigger phrase, repeatable")
    put.add_argument("--expected", type=int, help="Require this revision id, 0 for create only")
    for name, help_text in (
        ("evict", "Remove only from working memory"),
        ("forget", "Delete all revisions from this local store"),
    ):
        actions.add_parser(name, help=help_text).add_argument("key")
    for name, help_text in (
        ("search", "Search archived notes"),
        ("hint", "Preview automatic recall without recording delivery"),
    ):
        actions.add_parser(name, help=help_text).add_argument("query")
    read = actions.add_parser("read", help="Fetch a note by id, including historical revisions")
    read.add_argument("id", type=int)
    read.add_argument("--offset", type=int, default=0)
    return parser.parse_args()


def run(args):
    if args.action == "path":
        return str(database(Path.cwd()))
    if args.action == "hook":
        try:
            return pack(hook(json.load(sys.stdin)))
        except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, AttributeError):
            print("Recall Loop skipped a hook. Check project access and status.", file=sys.stderr)
            return "{}"
    body = sys.stdin.read().rstrip("\n") if args.action == "put" else ""
    write = args.action in {"configure", "put", "evict", "forget", "sleep"}
    with transaction(database(Path.cwd()), write) as memory:
        match args.action:
            case "working":
                return memory.working()
            case "status":
                return pack(memory.status(args.exact))
            case "configure":
                return pack(memory.configure(args.budget, args.batch))
            case "put":
                return pack(
                    memory.put(
                        args.key,
                        body,
                        status=args.status,
                        source=args.source,
                        hint=args.hint,
                        cues=args.cue,
                        expected=args.expected,
                    )
                )
            case "evict":
                memory.evict(args.key)
                return pack({"evicted": args.key})
            case "forget":
                return pack({"deleted": memory.forget(args.key)})
            case "sleep":
                return pack({"archived": memory.sleep()})
            case "hint":
                return memory.hint(args.query)
            case "search":
                return pack(memory.search(args.query))
            case "read":
                return pack(memory.read(args.id, args.offset))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        output = run(parse())
        if output:
            print(output)
    except (ValueError, OSError, sqlite3.Error, OverflowError) as exc:
        sys.exit(f"recall-loop failed. {exc}")
