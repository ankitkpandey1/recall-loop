#!/usr/bin/env python3
"""Skill CLI and optional local Claude Code / Codex hook adapter."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

from memory import pack, transaction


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


def hook(event: dict) -> dict:
    kind = event["hook_event_name"]
    if kind not in {"SessionStart", "UserPromptSubmit", "SessionEnd", "Stop"}:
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
        elif kind == "Stop":
            from sleep import enrich, sensitive

            text = event.get("last_assistant_message")
            mode = memory.capture
            if (
                mode != "off"
                and isinstance(text, str)
                and len(text) <= 4096
                and len(text.strip()) >= 24
                and not sensitive(text)
            ):
                key = "turn-" + hashlib.sha256(text.encode()).hexdigest()[:32]
                if not memory.db.execute("SELECT 1 FROM notes WHERE key=?", (key,)).fetchone():
                    memory.put(
                        key,
                        text,
                        status="observed",
                        source="assistant-turn",
                        active=False,
                        learn=mode == "learn",
                    )
            context = ""
        else:
            context = memory.hint(event["prompt"], session)
    if kind == "Stop" and os.getenv("RECALL_FAST_MODEL"):
        enrich(path, [])
    if not context:
        return {}
    return {"hookSpecificOutput": {"hookEventName": kind, "additionalContext": context}}


def parse():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("path", help="Print the project database location without creating it")
    actions.add_parser("working", help="Render the complete resident snapshot")
    sleep = actions.add_parser("sleep", help="Archive pending notes and process one learning batch")
    sleep.add_argument("--retry", action="store_true", help="Retry quarantined extractions")
    actions.add_parser("ask", help="Ask System 1 on stdin with at most one deep consultation")
    actions.add_parser("consult", help="Send a bounded JSON brief directly to System 2")
    tool = actions.add_parser("tool", help="Manage a project-local JSON tool")
    tool.add_argument(
        "operation", choices=["create", "update", "run", "list", "disable", "rollback"]
    )
    tool.add_argument("name", nargs="?")
    actions.add_parser("hook", help="Process one lifecycle event on standard input")
    status = actions.add_parser("status", help="Inspect local usage and limits")
    status.add_argument("--exact", action="store_true", help="Count o200k_base tokens")
    configure = actions.add_parser("configure", help="Set per-project limits")
    configure.add_argument("--budget", type=int, help="Working token limit")
    configure.add_argument("--batch", type=int, help="Pending writes before sleep")
    configure.add_argument(
        "--capture", choices=["off", "local", "learn"], help="Final assistant messages only"
    )
    put = actions.add_parser("put", help="Save or revise a note from standard input")
    put.add_argument("key")
    put.add_argument(
        "--learn", action="store_true", help="Allow the sleep worker to extract a takeaway"
    )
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
    path = database(Path.cwd())
    usage = []
    if args.action in {"ask", "consult", "tool"}:
        from models import ask, consult
        from registry import tool

        raw = ""
        if args.action != "tool" or args.operation in {"create", "update", "run"}:
            raw = sys.stdin.buffer.read(65537)
            if not raw.strip() or len(raw) > 65536:
                raise ValueError("Expected 1 to 65536 bytes on stdin")
        if args.action == "tool":
            result = tool(path, args.operation, args.name, json.loads(raw) if raw else None, usage)
        elif args.action == "consult":
            result = consult(json.loads(raw), usage)
        else:
            question = raw.decode().strip()
            with transaction(path, False) as memory:
                working, hint = memory.working(), memory.hint(question)
            result = ask(question, working, hint, usage)
        if usage:
            result["usage"] = usage
        if isinstance(result, dict) and "error" in result:
            raise ValueError(result["error"])
        return pack(result)

    body = ""
    if args.action == "put":
        raw = sys.stdin.buffer.read(1_048_577)
        if len(raw) > 1_048_576:
            raise ValueError("Note exceeds 1 MiB. Split or shorten the text")
        body = raw.decode().rstrip("\n")
    if args.action == "put" and args.learn:
        from sleep import sensitive

        if sensitive(body):
            raise ValueError("Remove sensitive material before learning")
    write = args.action in {"configure", "put", "evict", "forget", "sleep"}
    with transaction(path, write) as memory:
        match args.action:
            case "working":
                return memory.working()
            case "status":
                return pack(memory.status(args.exact))
            case "configure":
                return pack(memory.configure(args.budget, args.batch, args.capture))
            case "put":
                result = memory.put(
                    args.key,
                    body,
                    status=args.status,
                    source=args.source,
                    hint=args.hint,
                    cues=args.cue,
                    expected=args.expected,
                    learn=args.learn,
                )
            case "sleep":
                result = {"archived": memory.sleep()}
            case "evict":
                memory.evict(args.key)
                return pack({"evicted": args.key})
            case "forget":
                return pack({"deleted": memory.forget(args.key)})
            case "hint":
                return memory.hint(args.query)
            case "search":
                return pack(memory.search(args.query))
            case "read":
                return pack(memory.read(args.id, args.offset))
    if memory.slept:
        from sleep import enrich

        result.update(enrich(path, usage, getattr(args, "retry", False)))
        if usage:
            result["usage"] = usage
    return pack(result)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        output = run(parse())
        if output:
            print(output)
    except (KeyError, TypeError, RecursionError):
        sys.exit("recall-loop failed. Check JSON input type and required fields.")
    except (ValueError, OSError, sqlite3.Error, OverflowError) as exc:
        sys.exit(f"recall-loop failed. {exc}")
