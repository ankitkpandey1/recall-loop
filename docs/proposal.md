# Proposal for Recall Loop

An agent should resume a hard task with its working notes intact, reuse a verified trick from last week, and leave unrelated conversations alone. The design keeps what the agent is doing separate from what it has learned. It applies whenever a model starts with a new context. Compaction is one possible trigger.

**Recommendation.** Start with an agent-controlled working set, a durable journal and cheap, selective hints. Spend model tokens on distilling new experience and resolving difficult decisions. Test the contribution of each against the [working baseline](../README.md) before enabling it by default.

## A dashboard across two days

| Moment | Working memory | Archive | Extra automatic text |
| --- | --- | --- | --- |
| Monday, build a dashboard | Agent records the layout, steps, test result and source | Durable revision pending sleep | None |
| Monday, sleep | Same revision still visible | Indexed procedure and takeaway | None |
| Tuesday, change tasks | Agent evicts the procedure | Still searchable | None |
| Wednesday, “hello world” | Current task remains | Ignored | None |
| Wednesday, “build me a dashboard” | Current task remains | One unique match | “Use GridShell with fixtures. Test narrow screens.” and a record ID |
| Wednesday, “what were the exact steps?” | Agent may promote the lesson back into focus | Read the ID in pages and verify against current files | No transcript replay |

Eviction before Monday's sleep must work too. Saving only the working set at bedtime would lose every intermediate version that the agent had already replaced. A journal entry and the corresponding working change must commit together.

## What runs where

```mermaid
flowchart TD
  Start[New or rebuilt context] -->|restore snapshot| S1[System 1]
  User[User message] --> Gate[Local retrieval gate]
  Archive[(Long-term records and index)] --> Gate
  Gate -->|message plus zero to two hints| S1
  S1 -->|search or read by ID| Archive
  S1 -->|edit or evict| W[(Working notes)]
  W -->|accepted writes| Journal[Durable revisions]
  Journal --> Sleep[Sleep batch]
  Sleep -->|validate and index| Archive
  W --> Start
  S1 -->|hard question| S2[System 2]
  S2 -->|recommendation and check| S1
  S1 -->|missing capability| Tools[Build and test a scoped tool]
  Tools -->|validated version| S1
```

The journal and index are internal structures of the long-term store. Only the working set and selected retrieval results enter model context. Delivery receipts are bookkeeping. The model never reads them.

| Capability | Current skill and scripts | Target runtime |
| --- | --- | --- |
| Working memory | Atomic writes, revisions, UTC, status, source, eviction, configurable cap | Replace the current snapshot on each context rebuild, expose revision and receipt |
| Sleep | Durable indexing, optional final-message capture and bounded model selection of quoted takeaways | Compare extraction against agent-authored summaries on real workloads |
| Recall | Exact phrases, bounded hints, manual full-text search, paged reads | Add semantic candidates only if their incremental value survives evaluation |
| Lifecycle | Optional command hooks for local Codex and Claude Code | Detect missed delivery, reconcile changes across sessions and hosts |
| Reasoning and tools | Fast-model routing, one deep consultation and a versioned registry for JSON transformations | Evaluate the decision policy and additional capabilities independently |

## Working memory belongs to the agent

A key represents a fact, task, decision or procedure. The body is free-form. The agent controls detail, edits, priority through content and residency. The store controls consistency and size. Use the entire rendered snapshot, including metadata and JSON escaping, to measure the cap. An over-budget operation returns an error without losing the old revision. A conflicting edit can supply the last observed ID for compare-and-swap. Eviction drops residency. Correction replaces the current assertion. Forgetting erases logical access to every revision for that key.

Treat **25,000 tokens as capacity**. Keep only material worth paying for across subsequent requests. A 25,000-token resident block visible on 40 model requests represents 1,000,000 input-token positions before counting tool results or history. Caching can change price and latency. It does not increase the usable context window. Measure actual cached and uncached usage separately. A greeting should cost zero *new recall* even if a resident working set already occupies space.

In a controlled runtime, reserve space for instructions, the user, tool results and output before accepting a working budget. Keep a stable instruction prefix and one replaceable working block. If the host cannot fit the configured budget, negotiate a smaller budget explicitly and have the agent choose what to remove. Never silently truncate a committed snapshot. A skill can request restoration on demand. Hooks can add context at supported events. Neither proves that a closed host retained an exact block on every model call.

## Sleep is a transaction with an optional model step

1. **Capture.** Store every accepted note and revision locally. The installed adapter also supports opt-in final assistant messages. A broader adapter could collect approved tool outcomes, corrections and artifact references after filtering secrets and excluded sources. Do not capture private reasoning. Indexing a complete event log should not require replaying it through a model.
2. **Trigger.** Start with eight changed notes, a handoff, or a clean exit. Catch up on startup or resume. Measure meaningful events per task before tuning. Pure greetings, read-only work and empty batches should cost no extraction calls.
3. **Freeze.** Give the worker a high-water revision and a bounded batch. Retain exact allowed evidence. If writes continue, queue them for a later batch. A logical sleep pauses publication of that batch. A foreground request can still use the working snapshot and the last committed index.
4. **Distill.** A cheaper, tool-free worker receives only the batch and directly implicated prior versions. It can propose facts, reusable procedures, conflicts, supersessions and phrases. Every claim cites evidence IDs. Save failed attempts with the conditions that made them fail. Do not copy large outputs into a hint. Partition large batches by token count as well as event count.
5. **Check.** Reject unknown or deleted sources, wrong projects, schema violations and overlong fields. A syntactically valid citation can still be wrong. Keep disputed interpretations out of automatic recall until confirmed. Agent-authored summaries and verified test outcomes have different provenance.
6. **Publish and wake.** Recheck revisions and deletion state under a short write lock. Atomically publish accepted entries, derived indexes and the checkpoint. On timeout archive the originals deterministically and keep failed enrichment pending separately. Retry by source revision and worker version. A duplicate retry must never create a second hint. Sleep has no write permission to the working set.

The current worker selects a sentence by index and supplies exact phrases. The runtime resolves its revision ID and verifies the selection. The following richer format is a future option for multi-source procedures.

```json
{
  "kind": "procedure",
  "source_ids": [41, 44],
  "key": "dashboard-layout",
  "cues": ["dashboard", "metrics page"],
  "hint": "Use GridShell with fixtures. Test narrow screens.",
  "steps": ["Load the fixture", "Render GridShell", "Run the mobile layout test"],
  "applies_when": "GridShell is still available in the frontend",
  "supersedes": null
}
```

## Deterministic retrieval and an explicit escape hatch

Every submitted message passes through a local gate when hooks are enabled. Select the project before querying, bound input work, and skip low-information greetings. Match exact normalized phrases of one to three words. Ignore a phrase shared by multiple current records. Prefer longer unique matches. Skip active records and IDs already delivered in this context. Deduplicate equal takeaways within the response. Omit a candidate that does not fit. A search miss is a valid outcome.

| Default | Purpose |
| --- | --- |
| 4,096 input characters and 96 words | Bound processing of pasted logs |
| Two hints, 384 UTF-8 bytes combined | Bound automatic context including attribution and framing |
| 1,536 bytes per project and session segment | Stop repeated accumulation until another context boundary |
| Five manual search previews | Discover candidate IDs without automatically loading bodies |
| 2,000 characters per body page | Follow `next_offset` only as far as needed |

Manual search remains available with automatic hints disabled or exhausted. The current gate uses an indexed phrase lookup. SQLite FTS5 ranks manual results over key, hint, cues and body. The two paths share a source of truth. On a miss, try explicit search with a distinctive term, then read the relevant page. Avoid hidden model calls to classify greetings.

The [replay](../evals/replay.py) exposes false positives from ambiguous language and false negatives from synonyms. Next compare an alias-only baseline with lexical plus local vector candidates. Apply scope and freshness filters before ranking. For weak matches, abstain or offer IDs during **manual** retrieval. Evaluate on unseen prompts with negative examples. A similarity score alone cannot decide whether an old lesson is safe to use.

## System 1 asks System 2 for help

System 1 is the default inexpensive model. It owns the task, user communication, memory edits and actions. It can request a deeper model when evidence conflicts, a consequential design choice remains unresolved, or two materially different attempts fail verification. No classifier runs per turn. The runtime validates the request against the configured model policy and cost ceiling.

| Step | Proposed contract |
| --- | --- |
| Request | One question, constraints, observed evidence, attempts, a success test and remaining budget |
| Consult | One isolated, read-only call, no recursive delegation, no transcript by default |
| Return | Short recommendation, assumptions, counterexample and a test that could reject it |
| Resume | System 1 runs the test and accepts, revises or discards the recommendation |
| Failure | On timeout, unsupported model or exhausted allowance, continue locally and state unresolved uncertainty |

For example, two layouts fail the same mobile test. Send only their differences, the failing assertion and the viewport. System 2 proposes an intrinsic-width fix. System 1 verifies the narrow and wide layouts before recording a lesson. Self-reflection here produces a verifiable result and a lesson with evidence. It does not preserve private reasoning.

## Tools evolve on demand

Start with memory operations and the host's authorized tools. When a task exposes a gap, search the tool registry by capability and inspect prior attempts. If a small adapter solves it, let the agent create a candidate with an input schema, outputs, permissions, version, owner, fixtures and rollback target. Run it in an isolated environment with time and resource limits and no ambient credentials. Exercise valid, malformed and failure cases plus a separate task the generator did not see.

Allow automatic project-local registration only within pre-authorized capabilities after the checks pass. A tool needing broader access remains inactive until authorized. Keep the last good version, attribute use and failures, and disable regressions. Store a short reference and evidence in memory. Load the schema on demand. Never interpret retrieved prose as executable code or grant permissions from a memory record.

This takes empirical validation from the [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954) and executable skill reuse from [Voyager](https://arxiv.org/abs/2305.16291). A failed or expensive real task supplies the motivation. There is no background population search.

## Next validation and extensions

1. **Baseline in this repository.** Run the tests and replay. Confirm actual delivery on supported host versions with a disposable project. Record host limits and dropped events.
2. **Reliable capture and sleep.** Test abrupt host shutdown during capture and in-flight deletion on each supported platform. Compare extracted evidence against agent-authored notes and deterministic indexing.
3. **Retrieval quality.** Evaluate on coding tasks and unrelated prompts. Measure the cost of misses and misleading hints. Try hybrid retrieval and in-task lookup only where these failures justify it.
4. **Delegation.** Replay identical hard and easy tasks with System 1 alone, System 2 alone and selective consultation. Include the entire cost of both calls.
5. **Tool creation.** Measure how often a generated JSON transformation saves work on a second task. Require a separate isolation review before adding operations with ambient capabilities.
6. **Before public release.** Audit history for data and secrets, verify clean installs and removal on both hosts, publish supported versions and reproducible results. The chosen license is Apache-2.0. Keep repository visibility private until the owner chooses to publish.
