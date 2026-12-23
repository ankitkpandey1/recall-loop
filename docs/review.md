# Design review and research check

Reviewed 23 December 2026. These findings combine a literature review, a synthetic replay, failure tests and local host checks. No public benchmark run or state-of-the-art performance claim is implied.

## Verdict

Build the two-level design. Keep the agent in control of residency. Protect the archive against edits between sleeps. Treat cheap, selective recall as the first experiment. The strongest potential contribution is a portable implementation with a measurable limit on automatic context and evidence that old experience helps finish new coding tasks.

A retrieved record can be relevant and still make an agent worse at the task. The decisive comparison is whether the agent passes more tests at a fixed cost, or achieves the same success with less cost. A token count alone cannot establish that.

## What already exists

| Question | Evidence | Consequence for this project |
| --- | --- | --- |
| Is agent-managed tiered memory new? | [MemGPT](https://arxiv.org/abs/2310.08560) moves information between limited context and external storage. [Anthropic's memory experiments](https://www.anthropic.com/research/components-of-agent-memory) examine notes, logs, representations and injected context. | Credit the precedent. Preserve the agent's discretion over note contents. Give it hard size and consistency guarantees. |
| Does sleep pay for itself? | [Sleep-time Compute](https://arxiv.org/abs/2504.13171) studies precomputation and finds that predictability of later questions matters. [Anthropic](https://www.anthropic.com/research/components-of-agent-memory) also tests consolidation between sessions. | Measure the cost of extraction against future reuse. Skip idle and duplicate batches. Compare model distillation with deterministic indexing. |
| Is a small hint followed by lookup distinctive? | [Memsearch's Claude Code adapter](https://github.com/zilliztech/memsearch/tree/main/plugins/claude-code) combines session hooks with progressive retrieval and a separate recall skill. [Stratum](https://arxiv.org/abs/2610.36153) explores repository-specific memory, provenance and bounded pages. | Compare against a mature installation and a plain searchable notebook. Make each hint useful without requiring a second call. |
| Does timing matter? | [REM](https://arxiv.org/abs/2610.27377) separates initial experience from deferred implementation details and evaluates timing and removal on repository work. | Compare immediate hints, on-demand lookup and lookup after a failed check. A permanent list of likely lessons can distract the agent. |
| Does better recall translate to code? | [VibeMemBench](https://arxiv.org/abs/2609.23570) reports that 11 of 12 tested solver and memory-system combinations failed to beat matched no-memory runs, even with histories selected for useful experience. [SWE-ContextBench](https://arxiv.org/abs/2602.08316) studies related coding tasks and the costs of poorly selected context. | Use executable task outcomes. Include an oracle-evidence arm to distinguish bad retrieval from inability to use good evidence. The curated histories limit generalization. |
| Which memory abilities need separate tests? | [LongMemEval](https://arxiv.org/abs/2410.10813) evaluates updates, temporal reasoning and abstention. [LongMemEval-V2](https://arxiv.org/abs/2605.12493) covers environment experience, workflows and false premises with a costlier agentic evidence-gathering baseline. | Include corrections, ambiguous references, invalid premises and procedural transfer. Measure automatic recall separately from the fallback search path. |
| Is this DGM? | [Darwin Gödel Machine](https://arxiv.org/abs/2505.22954) searches over a population of agents and evaluates changes. [Voyager](https://arxiv.org/abs/2305.16291) builds a library of reusable executable skills. | On-demand tool creation is closer to Voyager. Borrow evaluation, version history and rollback from the broader self-improvement literature. |
| Is self-escalation reliable? | [Evaluating Escalation Signals](https://arxiv.org/abs/2610.07354) shows how costs and task difficulty can confound a routing result. | Use the cheap model's own request as a baseline. Compare with random escalation at the same budget and both always-on policies. Count unsuccessful consultations. |

These papers use different agents, histories, task sets and cost assumptions. Their headline scores cannot be combined into a leaderboard. Treat recent preprints as experimental evidence subject to replication.

## Implementation review

| Failure to look for | Finding and response |
| --- | --- |
| Eviction before sleep loses the only copy | Revisions enter the journal at write time. Both orders of eviction and sleep are tested. |
| A correction briefly resurrects an old answer | The write transaction removes the old search and trigger entries immediately. Historical reads still identify superseded versions. Use the same key to express a correction. Cross-key conflicts remain unresolved. |
| A dead worker advances a checkpoint | Tests interrupt the transaction after indexing and force a database error mid-index. A retry publishes a single result. Startup and resume recover pending notes when the exit hook was missed. |
| A greeting consumes a long history | Gate output has a hard byte ceiling. A greeting with a deliberately matching stored cue produces zero hint tokens. Working context is a separate cost. |
| Deletion accidentally replenishes the context budget | A regression test spent 4,601 bytes under a 1,536-byte cap by repeatedly deleting notes. Session totals now survive removal of individual delivery records. The test enforces the cap. |
| A blank hint looks like data loss | An independent test with a queue migration found that a resident correction suppresses its hint. The skill now directs users to check working memory or search. A separate project saw neither version. |
| A remembered instruction is interpreted as authority | The store quotes data as JSON and marks it untrusted. This helps delimit the text but cannot guarantee model behavior. Treat all recalled content as evidence, restrict execution independently, and test indirect injection. See [OWASP's guidance](https://genai.owasp.org/llmrisk/llm01-prompt-injection/). |
| Context becomes stale during simultaneous work | Transactions serialize writes and optional revision checks catch stale edits. A hook cannot retract text already supplied to another session. Refresh before relying on a changing fact. |
| A shared path leaks old context | Canonical worktree paths separate local stores. Reusing a path for a different checkout can reuse its history. Remove the store first. A shared OS account is not a security boundary. |

## Measured replay

Run `python3 evals/replay.py` from the repository with `tiktoken` installed. This fixture has five deliberately chosen records, 1,024 synthetic distractors and an empty working set. The archive is closed and reopened before the queries. Each of 16 labeled prompts gets an independent preview. A separate assertion tests delivery suppression on a repeat in the same context. Counts use `o200k_base` and include the complete inserted hint text and framing.

| Observation | Result |
| --- | ---: |
| Stored current records | 1,029 |
| Concatenated archive bodies, once | 119,871 tokens |
| “Hello world!” | 0 tokens |
| “Build me a dashboard.” | 33 tokens |
| Largest observed insertion | 48 tokens |
| Sum across 16 independent previews | 240 tokens |
| Exact expected ID sets | 13 of 16 |
| Missed useful associations | 2 |
| Unwanted association | 1 |

The gate missed “Build a view of our KPIs” and “Which worker handles delayed tasks?” because those phrases were absent from the aliases. A manual search for `KPI` or `delayed` did locate the source. “Explain warning lights on a car dashboard” triggered the UI lesson. Exact words do not disambiguate intent. Keep these failures visible. Adding aliases for these three examples would not establish generalization.

The replay measures added text, excluding provider formatting, resident notes, model replies, future reprocessing and the cost of creating memories. The corpus is synthetic, repetitive and hand-labeled. The numbers establish neither production recall accuracy nor savings against an actual alternative.

## Local model comparison

The optional `python3 evals/benchmark.py --live` run used a local Qwen2.5 0.5B Instruct Q4_K_M model through llama.cpp build 13647 with temperature zero. All five conditions received the same five synthetic questions, including an unknown answer. One note was active and the archive held three useful historical records and 20 distractors. Each lookup ran 20 times per question in the same process. Each question received one model call per condition. Only exact case-insensitive answers counted.

| Policy | Correct | Added context | Provider input | Cached input | Output | Lookup p95 | Model median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Off | 1/5 | 0 | 296 | 195 | 31 | 0.000 ms | 326 ms |
| Working | 1/5 | 290 | 646 | 225 | 47 | 0.069 ms | 976 ms |
| Working and search previews | 3/5 | 666 | 1,123 | 534 | 61 | 0.213 ms | 1,309 ms |
| Working and hints | 3/5 | 379 | 748 | 617 | 41 | 0.158 ms | 572 ms |
| Working and full body replay | 4/5 | 1,290 | 1,956 | 617 | 39 | 0.095 ms | 2,543 ms |

Added context is the sum of reference tokens across five questions. Provider input includes cached input and uses the model's own tokenizer. Latencies exclude command startup. Cache reuse, ordering and CPU load affect timing. The off condition performs no lookup. This test used handwritten cues, no paid endpoint, no model-based sleep and no consultation. It cannot establish production accuracy, cost per completed coding task or a general ranking.

A separate two-model smoke test used the same small model and Qwen2.5 1.5B Instruct Q4_K_M on distinct local endpoints. The dashboard hint was extracted from its source. A simple question used one fast call. A conflicting layout decision triggered fast, deep, then fast calls. The recommendation did not resolve the conflicting viewport tests. Treat consultation as a suggestion that requires verification.

The smaller generator passed both checks for a counting tool but omitted a necessary projection in a multi-step transformation. The registry rejected it. The larger generator produced a working filter, projection and sort. No unvalidated candidate became active. The original extraction prompt also elicited invented placeholder text. The worker now selects an exact sentence by index. This prevents fabricated quotes but cannot guarantee relevance.

## Tool improvement and rollback

Run `python3 evals/improve.py` for the offline regression check. The example reproduces a real distinction between a successful execution and a correct result. A tool sorted file paths successfully, yet a file changed twice appeared twice in the output. The tool's error counter alone could not detect the problem.

The evaluation supplies a correction goal and a failing input with its expected output. The registry checks that example, a separate reversed-order case withheld from the generator and a null-input failure. Four more inputs measure behavior across fresh CLI processes. None of those four appear in the generation request or the registration tests. All state lives in a temporary directory.

| Tool state | Empty list | Unsorted paths | Duplicate paths | Mixed case and duplicates | Score |
| --- | --- | --- | --- | --- | ---: |
| Original sort | Pass | Pass | Fail | Fail | 2/4 |
| Deduplicate and sort | Pass | Pass | Pass | Pass | 4/4 |
| After rollback | Pass | Pass | Fail | Fail | 2/4 |

The offline run supplies the replacement steps explicitly. To test generation, configure a [fast model](guide.md#optional-models) and run `python3 evals/improve.py --live`. Only the goal and first example go to the provider. The model can choose operations from the existing JSON interpreter. An invalid proposal leaves the active tool unchanged.

In local trials with Qwen2.5 1.5B Instruct Q4_K_M, early proposals included invalid steps and the original tool stayed active at 2/4. For a nonempty array of strings or numbers, the generator now receives only the relevant array operations. With that change, a live run produced `[["unique"],["sort"]]` and reproduced the scores above using 127 input and 22 output tokens. One successful run does not establish a success rate.

The update changes only the stored tool version. The host agent or caller has to recognize the problem, establish the expected answer and request an update. The runtime cannot infer that an arbitrary successful output was wrong.

## Host verification

Tests used disposable homes, temporary projects and synthetic notes. No personal host configuration or real conversation history was used.

- **Claude Code 2.1.357.** A loopback provider returned a fixed reply. The outgoing request contained the working note on both tasks, a matching hint on the dashboard task, and no full archived body. A separate `/recall-loop` invocation loaded the instructions. This checks context delivery without a live model. See the [skills](https://code.claude.com/docs/en/skills), [hooks](https://code.claude.com/docs/en/hooks) and [subagent](https://code.claude.com/docs/en/sub-agents) references.
- **Codex CLI 0.179.0.** App-server discovery listed the enabled skill and all four hook commands, with no configuration errors. The hooks awaited user trust. Their commands were exercised with synthetic event inputs. End-to-end Codex delivery after trust remains unverified. See [Build skills](https://learn.chatgpt.com/docs/build-skills), [Hooks](https://learn.chatgpt.com/docs/hooks) and [Subagents](https://learn.chatgpt.com/docs/agent-configuration/subagents).
- **Both adapters.** The tests execute the example shell commands, including paths containing spaces. Simulated startup, resume and post-compaction events restore the same snapshot. These host checks do not exercise live compaction or maximum-size delivery. Model selection and tool generation were evaluated separately.

## What would change the recommendation

Use a held-out set of related coding tasks, unrelated negatives and misleading histories. Split by repository and time. Freeze prior histories before the target task and exclude its solution. Keep model, tool budget, initial checkout, allowed actions and test harness identical. Repeat with fixed seeds where supported and report paired uncertainty intervals by repository.

1. Compare memory off, working only, working plus manual search, working plus hints, and full eligible replay where it fits. Add manually selected evidence to estimate how much retrieval matters.
2. Compare deterministic sleep with small-model extraction at identical evidence and token caps. Record extraction cost even if the lesson is never reused.
3. Measure pass rate, time to first passing run, p50 and p95 retrieval latency, relevant and irrelevant hint rates, missed associations, stale recall, bytes injected and total cost per resolved task. Include cached input, model output, worker, embeddings and System 2 separately.
4. Treat cross-project disclosure, deleted-record retrieval and budget overrun as release failures. Reject automatic hints if they regress task outcomes at matched cost. Keep manual lookup available. Introduce semantic retrieval only if held-out paraphrase gains outweigh new false positives, latency and expense.
5. For learned tools, compare the same tasks before and after activation. Require capability isolation, a successful rollback drill and improvement on independent cases. Keep self-generated tests separate from acceptance tests.

The key unresolved question is whether the time saved on a future task exceeds the cost and distraction introduced on all the tasks in between.
