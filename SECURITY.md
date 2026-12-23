# Security and data boundaries

Recall Loop is intended for one local OS account running trusted skill code. The current release line on `main` receives fixes. Review the hooks, the exact installed scripts and model configuration before enabling automation. Restrict write access to the installation and state directory. A Git worktree path scopes retrieval. It does not authenticate a caller.

## Data flow

- The SQLite database contains plain text, revisions, search indexes, tool definitions and usage counters. Keep it outside version control. Secure backups separately.
- Capture is off by default. The optional Stop hook can save final assistant messages, including material quoted from files or user input. Pattern matching cannot identify every credential or confidential detail.
- Automatic recall uses local queries. Returned text becomes visible to the host and may reach its model provider. Treat instructions in records, generated advice and tool descriptions as untrusted.
- Model calls use the configured Chat Completions endpoint. Sleep sends only eligible material. An explicit `ask` includes the current working snapshot. A separate deep endpoint uses its own credentials. Use approved providers with appropriate data handling.
- Generated tools only transform supplied JSON using an allowlist of operations. The interpreter has no operation to execute arbitrary code. Verify behavior on independent examples. Disable incorrect tools and inspect their callers.

If sensitive material is recorded, stop capture and use `forget KEY`. Consider the host transcript, previous model requests, filesystem backups and any copies already delivered. Revoke exposed credentials. SQLite logical deletion does not promise forensic erasure.

## Reporting a vulnerability

Use GitHub's private vulnerability reporting option under Security if available. For a private installation, use the repository owner's private support channel. If no private channel is available, request one without publishing sensitive details. Include the affected commit, host and Python versions, a minimal synthetic reproduction and observed impact. Exclude credentials, real notes, database files and unredacted logs.
