# Recall Loop

Project memory for Claude Code and Codex. Keep active notes in context, archive experience during sleep, and bring back a small hint when it fits the next task.

**[System prompt for the builder](SYSTEM_PROMPT.md)** · [Architecture proposal](docs/proposal.md) · [Research and design review](docs/review.md) · [Installable skill](skills/recall-loop/SKILL.md)

The build prompt is self-contained. Give it to an engineering agent working on this repository. The much shorter `SKILL.md` is for the agent that uses the memory system.

## What works today

The local prototype journals explicit notes, enforces a configurable working budget, indexes pending writes in SQLite and offers both automatic hints and full lookup. It needs no model key. The optional hooks restore notes on session start and deliver matching hints on user prompts.

**Still proposed** are automatic capture of eligible work events, a small-model sleep worker, System 1 delegating to System 2, and creation of tested tools on demand. The prototype uses deterministic sleep and agent-written takeaways. It cannot force a host to retain every working note on every model call.

In a [synthetic replay](docs/review.md#measured-replay) with 119,871 tokens of archived text, a greeting added **0 hint tokens** and a dashboard request added **33**. The phrase matcher missed two paraphrases and confused a car dashboard with a software dashboard.

## Try it in an isolated store

Use Python 3.10+ with SQLite FTS5 on a POSIX system. From a fresh clone, run the following commands. The subshell keeps demo state separate from normal use.

```sh
git clone https://github.com/ankitkpandey1/recall-loop.git
cd recall-loop
R="$PWD/skills/recall-loop/scripts/recall.py"
(
  export RECALL_LOOP_HOME="$(mktemp -d)"
  printf '%s\n' 'Load fixtures. Render GridShell. Test at 360px and 1280px.' |
    python3 "$R" put dashboard-layout --status verified --source tests/layout \
      --cue dashboard --hint 'Use GridShell with fixtures. Test narrow screens.'
  python3 "$R" sleep
  python3 "$R" working
  python3 "$R" evict dashboard-layout
  python3 "$R" hint 'hello world'
  python3 "$R" hint 'build me a dashboard'
  python3 "$R" search GridShell
  python3 "$R" read 1
)
```

Sleep leaves the note in working memory. Eviction makes the archived hint eligible. The greeting prints nothing. The dashboard request returns a short takeaway with ID 1. The final command returns the steps and source.

## Install the skill

Copy the skill from the checkout to the personal skills directory for each host you want. These commands preserve an existing installation. The repository currently requires GitHub access.

```sh
# Codex
mkdir -p "$HOME/.agents/skills"
test -e "$HOME/.agents/skills/recall-loop" || cp -R skills/recall-loop "$HOME/.agents/skills/"

# Claude Code
mkdir -p "$HOME/.claude/skills"
test -e "$HOME/.claude/skills/recall-loop" || cp -R skills/recall-loop "$HOME/.claude/skills/"
```

Start a new local session in the project. Try `$recall-loop remember the test command for this project` in [Codex](https://learn.chatgpt.com/docs/build-skills) or `/recall-loop resume this project` in [Claude Code](https://code.claude.com/docs/en/skills). The standalone skill works on invocation.

### Optional automatic recall

Review the example for your host. Merge only the desired entries into the existing `hooks` object, preserving other settings. Installing this skill never changes host configuration.

| Local host | Example | Destination |
| --- | --- | --- |
| Codex | [codex-hooks.json](examples/codex-hooks.json) | `$CODEX_HOME/hooks.json` or `~/.codex/hooks.json` |
| Claude Code | [claude-hooks.json](examples/claude-hooks.json) | `~/.claude/settings.json` |

Restart the host and inspect `/hooks`. In Codex, review and trust the commands before they run. The Codex example sets `additionalContextLimit` to zero **only for session restoration** so the script's own cap governs that block. Otherwise large output can become a preview. Keep a smaller working budget if the target context is constrained. See [Codex hooks](https://learn.chatgpt.com/docs/hooks) and [Claude Code hooks](https://code.claude.com/docs/en/hooks).

- `SessionStart` restores the active snapshot, including after compaction. Startup and resume also finish pending indexing.
- `UserPromptSubmit` returns up to two hints, 384 UTF-8 bytes combined. It skips resident and already delivered IDs. The cumulative delivery budget is 1,536 bytes between session starts. Omit this hook for manual recall.
- `SessionEnd` indexes pending notes. Explicit `sleep` and automatic batching also work without hooks. An abrupt exit may skip the exit event.

### Limits and data

Run the script from the **target project**. The default limit is 25,000 reference tokens, counting the rendered working block. For small snapshots, byte length proves the block fits. Larger snapshots and `status --exact` require [tiktoken](https://github.com/openai/tiktoken) and its `o200k_base` vocabulary. Without it, writes requiring an exact count fail safely. This reference count can differ from the host tokenizer.

To enable exact counting, install the package into the Python environment used by the skill and warm its vocabulary cache before going offline. First use may download vocabulary data.

```sh
python3 -m pip install tiktoken
python3 -c 'import tiktoken; tiktoken.get_encoding("o200k_base")'
```

Use `configure --budget 25000 --batch 8` to set the per-project working cap and sleep interval. `status` reports usage and pending writes. For a correction, write the same key with `--expected ID`. Supply the whole replacement including any cues. `evict KEY` retains history. `forget KEY` removes all local revisions and search entries for that key.

Notes live in plaintext SQLite under `~/.local/state/recall-loop` or an absolute `RECALL_LOOP_HOME`. Run `path` to locate the database. The two hosts share it for the same canonical Git worktree path. Outside Git the current directory defines the scope. Use a writable state location allowed by the host. The scripts do not persist incoming prompts or read transcripts. Recalled content enters the host's conversation. Keep secrets out.

To uninstall, remove the added hook entries and the installed skill folders. To remove local data, close sessions and remove the database reported by `path` for each project. Logical deletion cannot retract previously delivered text or erase external backups.

## Verify

```sh
python3 -m unittest discover -s tests -v
python3 evals/replay.py
python3 evals/hosts.py
```

The replay requires `tiktoken`. The optional host check uses installed CLIs in temporary homes. It checks Codex discovery and gives Claude Code a local stub provider. See [verification limits and the next experiments](docs/review.md#host-verification).
