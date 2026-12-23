"""Exercise the installed CLI with a disposable provider and two project scopes."""

import http.server
import json
import sqlite3
import subprocess
import threading
from contextlib import closing
from pathlib import Path

from test_hooks import Project


class Provider(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        call = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.calls.append(call)
        if not self.server.answers:
            self.send_error(503)
            return
        answer = self.server.answers.pop(0)
        if callable(answer):
            answer = answer()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(
            json.dumps(
                dict(
                    choices=[{"message": {"content": json.dumps(answer)}}],
                    usage={"prompt_tokens": 10, "completion_tokens": 3},
                )
            ).encode()
        )


class AgentTest(Project):
    def setUp(self):
        super().setUp()
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Provider)
        self.calls = server.calls = []
        self.answers = server.answers = []
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.env.update(
            RECALL_BASE_URL=f"http://127.0.0.1:{server.server_port}/v1",
            RECALL_FAST_MODEL="cheap",
            RECALL_DEEP_MODEL="deep",
        )

    def run_json(self, *args, data=None):
        return json.loads(self.cli(*args, body=json.dumps(data) if data is not None else ""))

    def test_capture_consent_batch_and_exact_evidence(self):
        text = "The dashboard uses GridShell. Check narrow screens."
        self.cli("configure", "--batch", "1")
        self.hook("codex", "Stop", last_assistant_message=text)
        self.assertEqual(self.run_json("search", "GridShell"), [])
        self.cli("configure", "--capture", "learn")
        self.hook(
            "codex", "Stop", last_assistant_message="password=unsafe should never be captured"
        )
        self.assertFalse(self.calls)
        self.answers.append(
            {"notes": [{"id": 1, "index": 0, "cues": ["dashboard", "screens", "fabricated"]}]}
        )
        for _ in range(2):
            self.hook("claude", "Stop", last_assistant_message=text)
        self.assertFalse(self.cli("working"))
        self.assertEqual(len(self.calls), 1)
        note = self.run_json("read", "1")
        self.assertEqual(note["body"], text)
        self.assertEqual(note["cues"], ["dashboard"])
        self.assertIn("uses GridShell", self.cli("hint", "dashboard"))
        self.assertEqual(self.run_json("search", "unsafe"), [])

    def test_stale_reply_cannot_resurrect_correction_or_deletion(self):
        for key in ("erase", "edit"):
            self.cli("put", key, "--learn", body="Use GridShell for dashboard layouts.")

        def race():
            self.cli("forget", "erase")
            self.cli("put", "edit", body="New layout")
            return {"notes": [dict(id=n, index=0, cues=["dashboard"]) for n in (1, 2)]}

        self.answers.append(race)
        self.assertEqual(self.run_json("sleep")["learned"], 0)
        self.assertFalse(self.cli("hint", "dashboard"))
        self.assertEqual(self.run_json("search", "GridShell"), [])
        self.assertIn("New layout", self.cli("working"))

    def test_unavailable_then_invalid_then_valid(self):
        self.cli("put", "ui", "--learn", body="A useful dashboard lesson.")
        before = self.cli("working")
        self.assertEqual(self.run_json("sleep")["worker"], "deferred")
        self.assertTrue(self.run_json("search", "lesson"))
        self.cli("sleep")
        self.assertEqual(len(self.calls), 1)
        with closing(sqlite3.connect(self.cli("path"))) as db, db:
            db.execute("UPDATE learning SET lease=0")
        self.answers.extend(
            [
                {"notes": [dict(id=1, index=0, cues=["fake"])]},
                {"notes": [dict(id=1, index=0, cues=["dashboard"])]},
            ]
        )
        self.assertEqual(self.run_json("sleep")["rejected"], 1)
        self.assertEqual(self.run_json("status")["quarantined"], 1)
        self.assertEqual(self.run_json("sleep", "--retry")["learned"], 1)
        self.assertEqual(self.cli("working"), before)
        self.cli("sleep")
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(
            self.run_json("status")["sleep_usage"], dict(runs=3, reported=2, input=20, output=6)
        )

    def test_routing_is_bounded_and_transcript_free(self):
        self.cli("put", "other", body="irrelevant-work")
        self.answers.extend(
            [
                {"answer": "simple"},
                {"answer": "tentative", "consult": True},
                dict(recommendation="A", assumptions="mobile", check="test"),
                {"answer": "final", "consult": True},
            ]
        )
        self.assertEqual(json.loads(self.cli("ask", body="Hello"))["answer"], "simple")
        result = json.loads(self.cli("ask", body="Pick a grid"))
        self.assertEqual(result["answer"], "final")
        self.assertEqual([c["model"] for c in self.calls], ["cheap", "cheap", "deep", "cheap"])
        brief = json.loads(self.calls[2]["messages"][1]["content"])
        self.assertEqual(brief["question"], "Pick a grid")
        self.assertEqual(brief["attempts"], "tentative")
        self.assertNotIn("irrelevant-work", str(self.calls[2]))
        self.assertEqual(len(result["usage"]), 3)
        self.answers.append({"answer": "fallback", "consult": True})
        self.env.pop("RECALL_DEEP_MODEL")
        self.assertIn("warning", json.loads(self.cli("ask", body="Pick a grid")))

    def test_generated_tool_is_held_out_versioned_and_revocable(self):
        task = dict(
            goal="sort",
            example=dict(input=[2, 1], output=[1, 2]),
            test=dict(input=[99, 3], output=[3, 99]),
        )
        self.answers.append({"steps": [["sort"]]})
        self.run_json("tool", "create", "rank", data=task)
        self.assertNotIn("99", self.calls[0]["messages"][1]["content"])
        self.run_json("tool", "create", "rank", data=task)
        self.assertEqual(len(self.calls), 1)
        for bad in (
            dict(steps=[["shell", "id"]]),
            dict(steps=[["sort"]], test=dict(input=[1], output=[])),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_json("tool", "update", "rank", data=task | bad)
        self.run_json("tool", "update", "rank", data=task | dict(steps=[["unique"], ["sort"]]))
        self.assertEqual(self.run_json("tool", "run", "rank", data=[2, 2]), {"output": [2]})
        self.run_json("tool", "rollback", "rank")
        self.assertEqual(self.run_json("tool", "run", "rank", data=[2, 2]), {"output": [2, 2]})
        # Updating after rollback must preserve the last working ancestor.
        self.run_json("tool", "update", "rank", data=task | dict(steps=[["sort"]]))
        self.assertEqual(self.run_json("tool", "rollback", "rank")["version"], 1)
        self.run_json("tool", "disable", "rank")
        with self.assertRaises(subprocess.CalledProcessError):
            self.run_json("tool", "run", "rank", data=[1])
        self.assertEqual(self.cli("tool", "list", cwd=self.other), "[]")

    def test_original_schema_migrates_without_losing_search(self):
        self.save()
        self.cli("sleep")
        path = Path(self.cli("path"))
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(
                "DROP TABLE learning; DROP TABLE tools; DROP TABLE capture; PRAGMA user_version=1;"
            )
        self.assertEqual(self.run_json("status")["capture"], "off")
        self.assertEqual(self.run_json("search", "GridShell")[0]["key"], "grid")
