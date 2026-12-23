# Optional runtime commands

Use the same script and project directory as the memory commands. Send material only to a provider authorized for this project. Never print credentials. For an unavailable provider, use local evidence and disclose remaining uncertainty.

## Consultation

Use `consult` for one unresolved decision after conflicting evidence or repeated failed checks. Pipe one JSON object with five non-empty strings. The deeper model receives only this brief. Test the recommendation locally. Do not delegate recursively.

```json
{"question":"Which layout handles the narrow viewport?","constraints":"Keep tab order","evidence":"The second column overflows","attempts":"Reduced the gap","check":"Render at 360px"}
```

For an explicit request to use the inexpensive model first, pipe the question to `ask`. This sends the working set and matching hint too. The model may request one deeper consultation. A warning indicates a provisional answer.

## New tools

Search `tool list TERM` and `search TERM` first. For a missing transformation, pipe a specification like the following to `tool create NAME`. Pick two independent examples with known outputs. Keep fixtures synthetic. Include steps for local creation or omit steps for configured model generation. Only the goal and first example go to the generator.

```json
{
  "goal":"List failed jobs by name",
  "example":{"input":[{"name":"lint","ok":false}],"output":["lint"]},
  "test":{"input":[{"name":"z","ok":false},{"name":"a","ok":false},{"name":"b","ok":true}],"output":["a","z"]},
  "steps":[["where","ok",false],["pluck","name"],["sort"]]
}
```

Allowed operations are `get` on an object and `where`, `pluck`, `unique`, `sort`, `sum` and `count` on arrays. No file, shell or network operations. Pipe JSON to `tool run NAME` and check the output on the real task.

When a tool gives a wrong result, reproduce it with a small example. Use the verified expected answer as `example.output` and preserve a separate regression case in `test`. Pipe the revised specification to `tool update NAME`. If generation fails, supply explicit steps when you can verify them. Rerun the task. Use `tool rollback NAME` to restore the predecessor or `tool disable NAME` after a regression.
