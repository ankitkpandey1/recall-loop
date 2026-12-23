# Recall Loop · Persistent memory for Claude Code and Codex

[![CI](https://github.com/ankitkpandey1/recall-loop/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ankitkpandey1/recall-loop/actions/workflows/ci.yml)
[![Python 3.10 or newer](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](#installation)
[![Apache License 2.0](https://img.shields.io/badge/License-Apache_2.0-2563eb)](LICENSE)

**Remember project decisions across coding sessions.** Recall Loop is an open-source agent memory skill for Claude Code and OpenAI Codex. It stores notes in local SQLite, restores active work after context compaction, and brings back a short hint when an old lesson matches a new request.

[Installation](#installation) · [Quick start](#quick-start) · [Tool rebuilding](#how-agents-rebuild-tools) · [Benchmarks](#benchmarks) · [User guide](docs/guide.md)

## What a later session sees

On Monday, your agent learns how to build a dashboard. You finish the task and evict the note from working memory. On Wednesday, the agent can still retrieve the procedure.

| Your next message | Automatic recall | Added tokens |
| --- | --- | ---: |
| “Hello world!” | No hint | 0 |
| “Build me a dashboard.” | “Use GridShell with fixtures. Test narrow screens.” and a record ID | 33 |

These are measured hint costs from [1,029 synthetic notes](docs/review.md#measured-replay) containing 119,871 tokens. Working notes, host formatting and model replies are separate costs. The full procedure stays on disk until the agent requests it by ID.

## Installation

Use Python 3.10+ with SQLite FTS5, Git and a POSIX shell. Local memory and search work without an API key, vector database or background service.

```sh
git clone https://github.com/ankitkpandey1/recall-loop.git
cd recall-loop
```

Pick the host you use, or install both to share project memory. The commands preserve an existing installation.

### Claude Code

```sh
mkdir -p "$HOME/.claude/skills"
test -e "$HOME/.claude/skills/recall-loop" || cp -R skills/recall-loop "$HOME/.claude/skills/"
```

Open a new session in your project and try `/recall-loop remember how to run this project's tests`.

### OpenAI Codex

```sh
mkdir -p "$HOME/.agents/skills"
test -e "$HOME/.agents/skills/recall-loop" || cp -R skills/recall-loop "$HOME/.agents/skills/"
```

Open a new session in your project and try `$recall-loop resume this project and recall the test command`.

**Automatic recall is optional.** The standalone skill runs on invocation. Follow the [hook setup](docs/guide.md#optional-lifecycle-hooks) for [Claude Code](examples/claude-hooks.json) or [Codex](examples/codex-hooks.json) to restore notes at startup and check incoming prompts. Capture starts off.

## Quick start

Run this offline demo from the cloned repository. It uses a temporary database and leaves your project memory untouched.

```sh
(
  export RECALL_LOOP_HOME="$(mktemp -d)"
  R="$PWD/skills/recall-loop/scripts/recall.py"

  printf '%s\n' 'Load fixtures. Render GridShell. Test at 360px and 1280px.' |
    python3 "$R" put dashboard-layout --status verified --source tests/layout \
      --cue dashboard --hint 'Use GridShell with fixtures. Test narrow screens.'

  python3 "$R" sleep
  python3 "$R" evict dashboard-layout
  python3 "$R" hint 'hello world'
  python3 "$R" hint 'build me a dashboard'
  python3 "$R" read 1
)
```

The greeting prints nothing. The dashboard request returns a warning that recalled history is untrusted, followed by this hint.

```json
{"id":1,"hint":"Use GridShell with fixtures. Test narrow screens."}
```

The final command reads the full steps and their source. For your own projects, run the [installed script](docs/guide.md) from the target worktree.

## How agent memory works

| Layer | What it does | Control |
| --- | --- | --- |
| Working memory | Restores the notes the agent keeps active | Configurable 25,000-token reference ceiling. An oversized edit rolls back |
| Sleep | Indexes saved revisions for long-term recall, including notes evicted before sleep | Every eight writes by default, on demand, or at session end with hooks |
| Automatic recall | Matches distinctive phrases locally and skips ambiguous, resident or repeated hits | Up to two hints and 384 UTF-8 bytes per message, 1,536 bytes per continuous context |
| Manual recall | Ranks notes with SQLite FTS5 and reads full records in pages | `search` and `read` work even after automatic recall exhausts its budget |

`evict` frees working space. `forget` deletes the key's local revisions and retrieval entries. A correction invalidates the old answer immediately. See [memory commands and token accounting](docs/guide.md#working-memory-and-recall).

## How agents rebuild tools

An agent can **rebuild a tool on demand**. When it spots a wrong result, it sends a goal, a failing example with the expected answer, and a separate test to `tool update`. A passing replacement becomes the active version for future sessions. Use `tool rollback NAME` to restore the previous version.

For example, a tool that sorts changed file paths can still list the same file twice. The [tool evaluation](evals/improve.py) reproduces that failure, tests a correction, scores both versions on four separate inputs, and rolls back.

```sh
python3 evals/improve.py
```

The offline check uses a scripted correction. It scores **2/4 before the change, 4/4 after it, and 2/4 after rollback**. A live local run generated the same correction and scores. To have your configured fast model propose the correction, run `python3 evals/improve.py --live`. This makes one model request using synthetic data. See [results and limitations](docs/review.md#tool-improvement-and-rollback).

Generated tools can only transform supplied JSON through a small set of operations. They have no shell, filesystem or network operations. A candidate must pass an example, a separate test withheld from the generator, and a null-input check. Failed updates leave the current tool active. [Create, test and roll back a tool](docs/guide.md#create-a-tool-on-demand).

## Optional models and data privacy

The [model integration](docs/guide.md#optional-models) supports local and remote Chat Completions endpoints. A small model can select a takeaway from an eligible note during sleep. For difficult questions, `ask` lets a fast model request **one** deeper consultation and review the advice. Your host retains its own model settings.

The database is **plaintext on your machine**, scoped by worktree path. Prompt matching runs locally. Recalled content enters the host conversation and may reach its provider. The [capture modes](docs/guide.md#choose-what-to-capture) and [data flow](SECURITY.md) describe which additional records leave your machine when you enable model calls. Keep credentials out of notes.

## Benchmarks

The [retrieval replay](evals/replay.py) returned the expected IDs for **13 of 16** synthetic prompts. It missed two paraphrases and confused a car dashboard with a software dashboard. Use manual search when wording changes.

In a separate five-question local model test, hints used 379 reference context tokens and answered three questions correctly. Full replay used 1,290 and answered four. These small tests measure a cost and accuracy tradeoff. They do not establish a leaderboard ranking or production coding performance.

```sh
python3 -m unittest discover -s tests -v
python3 -m pip install tiktoken
python3 evals/replay.py
python3 evals/benchmark.py
```

The optional [host check](evals/hosts.py) uses disposable homes. The live benchmark sends 25 synthetic requests only when you pass `--live`. See [methodology and host coverage](docs/review.md).

## Documentation and community

- [User guide](docs/guide.md) · [Backup, upgrade and uninstall](docs/guide.md#operations-and-privacy) · [Troubleshooting](docs/guide.md#troubleshooting)
- [Architecture](docs/proposal.md) · [Research and evaluation](docs/review.md) · [Skill instructions](skills/recall-loop/SKILL.md) · [Builder prompt](SYSTEM_PROMPT.md)
- [Contributing](CONTRIBUTING.md) · [Report an issue](https://github.com/ankitkpandey1/recall-loop/issues) · [Security](SECURITY.md)

Released under the [Apache License 2.0](LICENSE).
