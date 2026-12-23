"""Optional local CLI smoke test for Unix. Uses synthetic data and a loopback stub."""

import http.server
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check_codex(env, cwd):
    requests = [
        {
            "method": "initialize",
            "id": 1,
            "params": {
                "clientInfo": {"name": "recall_loop_test", "version": "0.1.0"},
                "capabilities": {"experimentalApi": True},
            },
        },
        {"method": "initialized", "params": {}},
        {"method": "skills/list", "id": 2, "params": {"cwds": [str(cwd)], "forceReload": True}},
        {"method": "hooks/list", "id": 3, "params": {"cwds": [str(cwd)]}},
    ]
    with subprocess.Popen(
        [shutil.which("codex"), "app-server", "--stdio"],
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as server:
        timeout = threading.Timer(30, server.kill)
        timeout.start()
        try:
            replies = {}
            for request in requests:
                server.stdin.write(json.dumps(request) + "\n")
                server.stdin.flush()
                if "id" in request:
                    for line in server.stdout:
                        msg = json.loads(line)
                        if msg.get("id") == request["id"]:
                            replies[msg["id"]] = msg["result"]
                            break
        finally:
            timeout.cancel()
            server.terminate()
    skills = replies[2]["data"][0]["skills"]
    assert any(s["name"] == "recall-loop" and s["enabled"] for s in skills)
    config = replies[3]["data"][0]
    assert not config["errors"]
    hooks = {h["eventName"] for h in config["hooks"] if "recall-loop" in h.get("command", "")}
    assert hooks == {"sessionStart", "userPromptSubmit", "sessionEnd", "stop"}
    print("Codex discovered the skill and four hooks. Trust settings unchanged.")


class Stub(http.server.BaseHTTPRequestHandler):
    """Capture only synthetic local requests and emit a fixed Messages stream."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        data = self.rfile.read(int(self.headers["content-length"]))
        message = {
            "id": "msg_local",
            "type": "message",
            "role": "assistant",
            "model": "claude-sonnet-4-6",
            "content": [],
            "stop_reason": None,
            "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 0},
        }
        if self.path.split("?")[0] == "/v1/messages":
            self.server.messages.append(data)
        events = [
            {"type": "message_start", "message": message},
            {
                "type": "content_block_start",
                "index": 0,
                "content_block": {"type": "text", "text": ""},
            },
            {
                "type": "content_block_delta",
                "index": 0,
                "delta": {"type": "text_delta", "text": "stub"},
            },
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                "usage": {"output_tokens": 1},
            },
            {"type": "message_stop"},
        ]
        output = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.send_header("content-length", str(len(output)))
        self.end_headers()
        self.wfile.write(output)


def check_claude(env, cwd):
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Stub) as stub:
        env = dict(
            env,
            ANTHROPIC_BASE_URL=f"http://127.0.0.1:{stub.server_port}",
            ANTHROPIC_API_KEY="local-placeholder",
            DISABLE_AUTOUPDATER="1",
            DISABLE_TELEMETRY="1",
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )
        threading.Thread(target=stub.serve_forever, daemon=True).start()
        try:
            for prompt in ("Build me a dashboard", "hello world", "/recall-loop resume my work"):
                stub.messages = []
                subprocess.run(
                    [
                        shutil.which("claude"),
                        "-p",
                        prompt,
                        "--model",
                        "sonnet",
                        "--no-session-persistence",
                        "--strict-mcp-config",
                        "--tools",
                        "Skill",
                    ],
                    cwd=cwd,
                    env=env,
                    text=True,
                    capture_output=True,
                    timeout=25,
                    check=True,
                )
                data = b"\n".join(stub.messages)
                assert b"recall-loop" in data and b"WorkingNote-K112" in data
                assert b"OnlyFullPage-B491" not in data
                assert (b"Takeaway-Q219" in data) == ("dashboard" in prompt)
                if prompt.startswith("/"):
                    assert b"Resolve the script" in data
        finally:
            stub.shutdown()
    print("Claude Code sent expected context to the stub and loaded the skill on demand.")


def check(home):
    cwd = home / "workspace"
    (cwd / ".git").mkdir(parents=True)
    env = {
        "HOME": str(home),
        "PATH": str(Path(sys.executable).parent) + ":/usr/local/bin:/usr/bin:/bin",
        "CODEX_HOME": str(home / ".codex"),
        "CLAUDE_CONFIG_DIR": str(home / ".claude"),
        "LANG": "C.UTF-8",
        "TERM": "dumb",
    }
    for folder in (".agents", ".claude"):
        shutil.copytree(ROOT / "skills/recall-loop", home / folder / "skills/recall-loop")
    (home / ".codex").mkdir()
    shutil.copy(ROOT / "examples/codex-hooks.json", home / ".codex/hooks.json")
    shutil.copy(ROOT / "examples/claude-hooks.json", home / ".claude/settings.json")

    def cli(*args, body=""):
        subprocess.run(
            [sys.executable, str(home / ".agents/skills/recall-loop/scripts/recall.py"), *args],
            input=body,
            text=True,
            cwd=cwd,
            env=env,
            check=True,
            capture_output=True,
        )

    cli("put", "layout", "--cue", "dashboard", "--hint", "Takeaway-Q219", body="OnlyFullPage-B491")
    cli("sleep")
    cli("evict", "layout")
    cli("put", "focus", body="WorkingNote-K112")
    for cmd, verify in (("codex", check_codex), ("claude", check_claude)):
        if shutil.which(cmd):
            verify(env, cwd)
        else:
            print(f"Skipped {cmd}, command unavailable")


if __name__ == "__main__":
    if os.name != "posix":
        sys.exit("The example shell hooks require a POSIX system")
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp))
