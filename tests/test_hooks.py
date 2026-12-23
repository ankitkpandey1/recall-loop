"""Run the actual example commands from two clean, isolated skill installs."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Project(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="recall loop ")
        self.addCleanup(temp.cleanup)
        home = Path(temp.name)
        self.state = home / "state"
        self.project = home / "project"
        (self.project / ".git").mkdir(parents=True)
        self.nested = self.project / "web"
        self.nested.mkdir()
        self.other = home / "other"
        self.other.mkdir()
        self.env = dict(
            os.environ,
            HOME=str(home),
            RECALL_LOOP_HOME=str(self.state),
            PATH=str(Path(sys.executable).parent) + os.pathsep + os.environ["PATH"],
        )
        for key in list(self.env):
            if key.startswith("RECALL_") and key != "RECALL_LOOP_HOME":
                self.env.pop(key)
        self.hooks = {}
        for host, folder in (("codex", ".agents"), ("claude", ".claude")):
            target = home / folder / "skills/recall-loop"
            shutil.copytree(ROOT / "skills/recall-loop", target)
            hooks = ROOT / f"examples/{host}-hooks.json"
            self.hooks[host] = json.loads(hooks.read_text())["hooks"]
        self.script = home / ".agents/skills/recall-loop/scripts/recall.py"

    def cli(self, *args, body="", cwd=None):
        return subprocess.run(
            [sys.executable, str(self.script), *args],
            input=body,
            text=True,
            capture_output=True,
            cwd=cwd or self.nested,
            env=self.env,
            check=True,
        ).stdout.strip()

    def hook(self, host, event, cwd=None, **fields):
        payload = dict(
            hook_event_name=event, session_id=host + "-test", cwd=str(cwd or self.project), **fields
        )
        cmd = self.hooks[host][event][0]["hooks"][0]["command"]
        result = subprocess.run(
            ["sh", "-c", cmd],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            env=self.env,
            cwd=self.other,
            check=True,
        )
        self.assertEqual(result.stderr, "")
        msg = json.loads(result.stdout)
        if not msg:
            return ""
        output = msg["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], event)
        return output["additionalContext"]

    def save(self, key="grid"):
        self.cli(
            "put",
            key,
            "--cue",
            "dashboard",
            "--hint",
            "Use GridShell",
            body="Full steps for layout tests.",
        )


class HookTest(Project):
    def test_install_restore_and_cross_host_recall(self):
        self.save()
        snapshot = self.cli("working")
        self.assertIn("Full steps", snapshot)
        for host in self.hooks:
            for source in ("startup", "compact", "resume"):
                self.assertEqual(self.hook(host, "SessionStart", source=source), snapshot)
        self.cli("evict", "grid")
        for host in self.hooks:
            query = dict(prompt="build a dashboard")
            self.assertFalse(self.hook(host, "UserPromptSubmit", prompt="hello world"))
            self.assertFalse(self.hook(host, "UserPromptSubmit", cwd=self.other, **query))
            hint = self.hook(host, "UserPromptSubmit", **query)
            self.assertIn("GridShell", hint)
            self.assertNotIn("Full steps", hint)
            self.assertFalse(self.hook(host, "UserPromptSubmit", **query))
            self.assertFalse(self.hook(host, "SessionStart", source="compact"))
            self.assertEqual(self.hook(host, "UserPromptSubmit", **query), hint)

    def test_session_end_flush_and_missed_exit_recovery(self):
        for host, trigger in (("claude", "SessionEnd"), ("codex", "SessionStart")):
            self.save()
            self.cli("evict", "grid")
            self.assertFalse(self.cli("hint", "dashboard"))
            self.assertFalse(self.hook(host, trigger, source="startup"))
            self.assertTrue(self.cli("hint", "dashboard"))
            self.cli("forget", "grid")

    def test_empty_or_malformed_hooks_add_no_context_or_state(self):
        for host in self.hooks:
            self.assertFalse(self.hook(host, "SessionStart", source="startup"))
            self.assertFalse(self.hook(host, "UserPromptSubmit", prompt="hello"))
        for data in ("bad json", "[]", "{}", '{"hook_event_name":"unknown"}'):
            self.assertEqual(json.loads(self.cli("hook", body=data)), {})
        self.assertFalse(self.state.exists())

    def test_show_path_without_creating_data(self):
        target = self.cli("path")
        self.assertEqual(target, self.cli("path", cwd=self.project))
        self.assertNotEqual(target, self.cli("path", cwd=self.other))
        self.assertFalse(self.state.exists())
        self.save()
        self.assertTrue(Path(target).is_file())

    def test_search_data_private_and_projects_separate(self):
        self.save()
        self.assertEqual(self.cli("working", cwd=self.other), "")
        self.assertEqual(len(list(self.state.glob("*.sqlite3"))), 2)
        if os.name == "posix":
            for path in [self.state, *self.state.iterdir()]:
                self.assertFalse(path.stat().st_mode & 0o077)
        self.assertFalse(list(self.project.rglob("*.sqlite3")))
