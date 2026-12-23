# Recall Loop

[![CI](https://github.com/ankitkpandey1/recall-loop/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ankitkpandey1/recall-loop/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)

A local memory skill for **Claude Code and Codex**. Keep the current project in a bounded working set. Archive what the agent learns during sleep. Give the next task a short, relevant takeaway and an ID for the full record.

[Quick start](#quick-start) · [Installation](#install-the-skill) · [Hooks](#optional-lifecycle-hooks) · [Models](#optional-models) · [Tools](#create-a-tool-on-demand) · [Verification](#verification) · [Design](docs/proposal.md)

A dashboard procedure can leave working memory on Monday and still help on Wednesday. In a synthetic archive of 1,029 notes, “build me a dashboard” added **33 tokens** and “hello world” added **zero**. These are incremental hint costs. Resident notes still occupy context.

| Capability | Default behavior | Optional behavior |
| --- | --- | --- |
| Working memory | Agent edits and evicts notes within a 25,000-token reference limit | Restore on session start, resume and compaction |
| Sleep | Index after eight writes or on demand | Let a small model select a supported takeaway and trigger phrases |
| Recall | Full-text search and paged reads | Up to two hints per incoming prompt |
| Reasoning | Continue in the host agent | Ask a fast model to decide whether to consult a deeper one |
| Tools | Run tested, versioned JSON transformations | Generate a candidate from a goal and an example |

The runtime uses Python and SQLite. There is no required server, API key or background daemon. Capture starts off. A host controls its own model, context and hook permissions.

## Quick start

Use Python 3.10+ with SQLite FTS5, Git and a POSIX shell. The examples target local Linux and macOS environments. Access to the repository is required while it is private.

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

This example uses a temporary store. Sleep preserves the working note. Eviction removes its resident copy. The greeting prints nothing. The dashboard query prints a warning about untrusted history followed by this record.

```json
{"id":1,"hint":"Use GridShell with fixtures. Test narrow screens."}
```

The final command retrieves the complete procedure. The same sequence also works with eviction before sleep because the write and its journal entry commit together.

## Install the skill

From the checkout, copy the skill into either or both personal skills directories. These commands leave existing installations intact.

```sh
# Codex
mkdir -p "$HOME/.agents/skills"
test -e "$HOME/.agents/skills/recall-loop" || cp -R skills/recall-loop "$HOME/.agents/skills/"

# Claude Code
mkdir -p "$HOME/.claude/skills"
test -e "$HOME/.claude/skills/recall-loop" || cp -R skills/recall-loop "$HOME/.claude/skills/"
```

Open the target project in a new local session. Try `$recall-loop remember the test command for this project` in [Codex](https://learn.chatgpt.com/docs/build-skills) or `/recall-loop resume this project` in [Claude Code](https://code.claude.com/docs/en/skills). Without hooks, the skill runs on invocation.

For direct use, set `R` to the installed script path, for example `R="$HOME/.agents/skills/recall-loop/scripts/recall.py"`. **Run from the project you want to remember.** Both installations share one database for the same canonical Git worktree. Outside Git, the current directory defines the scope.

## Working memory and recall

All commands below follow `python3 "$R"`. A write reads UTF-8 text on standard input. Results are JSON except for the rendered context, hints and path. A silent hint means no automatic insertion.

| Command | Effect |
| --- | --- |
| `path` | Show the database location without creating it |
| `status` or `status --exact` | Show limits, working size, pending indexing, extraction queue, quarantine and reported sleep usage |
| `configure --budget 25000 --batch 8` | Set per-project reference tokens and pending-write threshold |
| `put KEY --status STATE --source REF` | Save an active revision with a stable key, numeric ID and UTC timestamp |
| `working` | Render the active snapshot once |
| `sleep` | Archive pending revisions and attempt one eligible extraction batch |
| `hint 'query'` | Preview automatic recall without spending a session allowance |
| `search 'terms'` | Return up to five ranked previews from the current archived revisions |
| `read ID` or `read ID --offset N` | Read up to 2,000 body characters. Continue with `next_offset`. Check `current` on old revisions |
| `evict KEY` | Remove a note from the working set while retaining history |
| `forget KEY` | Delete all local revisions for this key, their indexes and queued extraction jobs |

Use a lowercase key up to 64 characters. Add `--cue 'metrics page' --cue dashboard --hint 'Use GridShell.'` for automatic recall. Cues match one to three normalized whole words. Supply at most eight. A hint may occupy up to 200 UTF-8 bytes including JSON quotes. Omit these flags for manual lookup, or explicitly select `--learn` for model extraction.

For a correction, use the same key and supply the full replacement, including any desired cues. `--expected ID` rejects a concurrent change. `--expected 0` requires a new key. Stale revisions leave search immediately. A write over budget rolls back. Choose what to shorten or evict. Superseded revisions remain readable by ID until forgotten.

### Token accounting

The cap includes the working header, metadata and JSON escaping. Small writes use UTF-8 length as a conservative upper bound. Larger writes and `status --exact` need [tiktoken](https://github.com/openai/tiktoken) with the `o200k_base` vocabulary. A missing tokenizer blocks writes that require exact measurement. A host may count differently.

For exact counting, install into the Python environment used by the skill. First use may download vocabulary data. Warm the cache before going offline.

```sh
python3 -m pip install tiktoken
python3 -c 'import tiktoken; tiktoken.get_encoding("o200k_base")'
```

Automatic recall considers the first 4,096 prompt characters and 96 words. It skips greetings, ambiguous phrases, resident IDs and already delivered IDs. Hints have a combined **384-byte per-message** cap and a **1,536-byte per-context** allowance including framing. Session start resets delivery history. Deleting a note cannot refund context already spent. Manual search and reads remain available.

## Optional lifecycle hooks

Review the sample for each host. Merge its event arrays into the existing `hooks` object. Preserve existing commands and settings. The examples assume the personal installation paths above. Use absolute interpreter paths if the host uses a different Python environment.

| Host | Example | User configuration |
| --- | --- | --- |
| Codex | [codex-hooks.json](examples/codex-hooks.json) | `$CODEX_HOME/hooks.json` or `~/.codex/hooks.json` |
| Claude Code | [claude-hooks.json](examples/claude-hooks.json) | `~/.claude/settings.json` |

Restart and inspect `/hooks`. Codex requires review and trust before user hooks run. The Codex example sets `additionalContextLimit` to zero only for restoration so the script's own limit governs that block. Reduce the project budget if context is tight. See the [Codex hooks](https://learn.chatgpt.com/docs/hooks) and [Claude Code hooks](https://code.claude.com/docs/en/hooks) references.

| Event | Behavior |
| --- | --- |
| `SessionStart` | Restore the working snapshot, including after compaction. Startup and resume also finish pending indexing |
| `UserPromptSubmit` | Perform a local phrase lookup and inject eligible hints. Omit for manual recall |
| `Stop` | In the background, optionally capture the final assistant message and process one eligible learning batch |
| `SessionEnd` | Finish local indexing. Outstanding model work can resume on a later stop or manual sleep |

A host can cancel background work or omit events on abrupt exit. Explicit writes are durable. A canceled hook may miss an uncaptured message. Hooks cannot retract text already in a conversation or guarantee that a model retains every note.

### Choose what to capture

Capture is per project. Set it from the target directory with `python3 "$R" configure --capture MODE`.

| Mode | What gets saved |
| --- | --- |
| `off` | Only explicit writes. This is the default |
| `local` | Eligible final assistant messages become searchable records outside the working set |
| `learn` | Those messages also become eligible for extraction by the configured fast model |

The Stop hook ignores messages shorter than 24 trimmed characters or longer than 4,096 characters, exact duplicates and some common credential patterns. This filter can miss sensitive material. Enable capture only for suitable projects. Changing to `off` or `local` cancels queued automatic extractions. Existing records remain. A request already sent cannot be recalled. The hooks never read transcript files or persist incoming user prompts.

## Optional models

Use a provider that supports [Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create), JSON object output and `max_completion_tokens`. Set variables in the environment inherited by the CLI or host. No provider is selected implicitly.

```sh
# Example for a local server that serves both model IDs
export RECALL_BASE_URL=http://127.0.0.1:8080/v1
export RECALL_FAST_MODEL=your-fast-model-id
export RECALL_DEEP_MODEL=your-deep-model-id
```

Use the base URL ending in `/v1` if required by your provider. The client appends `/chat/completions`. Remote endpoints require HTTPS. Plain HTTP is limited to loopback. Supply an optional `RECALL_API_KEY` via the environment or a secret manager. For a separate deeper provider, set `RECALL_DEEP_BASE_URL` and optionally `RECALL_DEEP_API_KEY`. The primary key is never forwarded to a separate URL.

| Operation | Data sent | Call limit per invocation |
| --- | --- | --- |
| `sleep` with eligible jobs | IDs and candidate sentences from up to six notes | One fast call |
| `ask` | Question, current working snapshot and eligible hint text | One fast call, optionally one deep consultation and one fast review |
| `consult` | Only the five-field brief | One deep call |
| `tool create` or `tool update` without steps | Goal and first example | One fast call |
| Manual indexing, hint lookup, search, reads, tool execution | None | Zero |

A batch-triggering write or a Stop hook can also process a sleep batch. Each model request has a 20-second socket timeout and requests at most 768 completion tokens. Serialized requests are capped at 128 KiB for the fast model and 8 KiB for the deeper model. The CLI reports provider token counts when available. `status` summarizes sleep requests and how many reported usage. Apply a spending limit at the provider for a monetary ceiling.

### Model-assisted sleep

```sh
printf '%s\n' 'Dashboard screens use GridShell. Verify the mobile breakpoint.' |
  python3 "$R" put dashboard-procedure --learn --source layout-test
python3 "$R" sleep
python3 "$R" status
```

The local archive commits first. No database lock is held during inference. The worker can select a short sentence from the first 1,200 characters and up to four phrases from that sentence. Code verifies IDs and sentence indexes against the source. It discards unsupported cues and requires at least one verified phrase. A changed or deleted revision cannot be restored by a late response. Unselected notes stay searchable. There is no automatic rewriting of the working body.

Offline jobs remain queued. Failed requests can be retried after a 50-second lease on a later worker invocation. Three failed attempts or an unsupported selection cause quarantine. Inspect the source and fix the provider before running `sleep --retry` to requeue eligible quarantined jobs. A single call processes at most one batch.

### System 1 and System 2

```sh
printf '%s\n' 'Which layout fits our dashboard?' | python3 "$R" ask

python3 "$R" consult <<'JSON'
{
  "question": "Which layout should we test next?",
  "constraints": "Keep keyboard navigation intact",
  "evidence": "The second column overflows on mobile",
  "attempts": "Reduced the gap without success",
  "check": "Render at 360px and verify tab order"
}
JSON
```

`ask` starts with the fast model. It decides whether to request advice. The deeper model gets the question, a bounded provisional answer, supporting evidence and a check. The fast model reviews its recommendation. There is no separate classifier or recursive delegation. A `warning` means the result is provisional.

A host agent can use `consult` directly for a specific decision. Model output is advice. Verify it before taking an action. These commands cannot change the parent Claude Code or Codex model.

## Create a tool on demand

An agent can register a reusable transformation when it encounters a missing capability. Search for an existing tool first. This example works offline.

```sh
python3 "$R" tool list failed
python3 "$R" tool create failed-jobs <<'JSON'
{
  "goal": "List failed jobs in alphabetical order",
  "example": {"input":[{"name":"lint","ok":false}],"output":["lint"]},
  "test": {"input":[{"name":"z","ok":false},{"name":"b","ok":true},{"name":"a","ok":false}],"output":["a","z"]},
  "steps": [["where","ok",false],["pluck","name"],["sort"]]
}
JSON
printf '%s\n' '[{"name":"lint","ok":false},{"name":"build","ok":true}]' |
  python3 "$R" tool run failed-jobs
```

The example returns `{"output":["lint"]}`. **Omit `steps` to generate the tool with the fast model.** The second test case is withheld from the generator. Activation requires a distinct second input, both expected outputs and rejection of a null input. A candidate that fails leaves the previous version intact.

A tool can contain up to eight steps and 2,048 serialized bytes. It can `get` a field from an object, or use `where`, `pluck`, `sort`, `unique`, `sum` and `count` on arrays. These are data operations with no shell, filesystem, credentials or network access. Tool input and specifications are limited to 64 KiB. Start with synthetic examples and test the result on the intended task.

| Command | Effect |
| --- | --- |
| `tool list [TERM]` | Show up to 20 matching versions, goals, activation states and success or failure counters |
| `tool create NAME` | Validate a new specification from stdin. An existing name is preserved |
| `tool run NAME` | Transform JSON from stdin |
| `tool update NAME` | Register a tested replacement and retain its predecessor |
| `tool rollback NAME` | Restore the predecessor of the active version |
| `tool disable NAME` | Stop future runs. A tested update can reactivate the tool |

## Operations and privacy

The default store is plaintext SQLite under `~/.local/state/recall-loop`. Set `RECALL_LOOP_HOME` to an absolute, private, writable directory to relocate it. Set the same location for both hosts if they should share state. A path identifies a project. Moving the checkout changes its scope. Reusing a path for an unrelated checkout can expose previous notes.

- **Back up** by closing active sessions, locating the file with `python3 "$R" path`, and copying it to protected storage. Keep it outside source control. Restore to the path reported in the target project with owner-only permissions.
- **Upgrade** by backing up first, updating the checkout and replacing each installed skill directory with the new copy. Review hook changes before restarting. Opening a version 1 database upgrades it transactionally to version 2. To downgrade, restore the matching code and backup together.
- **Remove** by deleting the added hook entries and installed skill directories. Locate databases before removing the scripts. Delete the desired project database separately after closing sessions. Logical deletion cannot erase external backups, host history or previously delivered text.
- **Protect data** by keeping secrets out of notes, cues, examples and model input. Any context returned to a host can reach its model provider. Treat recalled text as untrusted evidence. A shared OS account does not isolate users. See [security guidance](SECURITY.md).

### Troubleshooting

| Symptom | Check |
| --- | --- |
| No hint | Check `working`, `status`, `sleep`, then `search`. Resident notes, shared cues and exhausted allowances suppress insertion |
| Empty project after switching hosts | Compare `path`, the working directory, the state location and write permissions |
| Hooks are silent | Inspect `/hooks`, trust, interpreter paths and the host environment. A project without a database has nothing to restore |
| Extraction stays queued | Check the fast model, URL, JSON support and lease. Inspect `status` for quarantined records |
| Large write rejected | Shorten or evict notes, or install the reference tokenizer in the Python environment the script uses |
| `no such module: fts5` | Use a Python build with SQLite FTS5 enabled |

## Verification

From the checkout, run the following commands with synthetic data.

```sh
python3 -m unittest discover -s tests -v
python3 evals/replay.py
python3 evals/benchmark.py
python3 evals/hosts.py
```

The unit suite runs without a provider. Exact token tests, replay and the benchmark require `tiktoken`. The optional host check uses temporary homes, discovers Codex hooks and exercises Claude Code against a loopback stub. It leaves personal settings unchanged.

Run `python3 evals/benchmark.py --live` only to send **25 synthetic requests** to the configured fast model. In one local five-question comparison, hints cost 379 reference context tokens and scored 3/5. Full replay used 1,290 and scored 4/5. The longer context helped on one question. These results are a smoke test. See the [measurements and limits](docs/review.md#local-model-comparison) before drawing conclusions about production performance.

## Project

- [Architecture](docs/proposal.md) and [system prompt for the builder](SYSTEM_PROMPT.md)
- [Research review, failure cases and evaluation plan](docs/review.md)
- [Skill instructions](skills/recall-loop/SKILL.md) and [contributor guide](CONTRIBUTING.md)

Licensed under [Apache License 2.0](LICENSE).
