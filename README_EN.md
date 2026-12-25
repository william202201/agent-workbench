[中文](README.md) | **English**

# Agent Workbench

An inspectable AI ticket-triage workbench built around fictional support tickets. The agent can search tickets, inspect details, and propose status changes—while every actual write requires explicit, independent human approval.

[![CI](https://github.com/william202201/agent-workbench/actions/workflows/ci.yml/badge.svg)](https://github.com/william202201/agent-workbench/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)

![Application Screenshot](docs/demo.jpg)

*Personal learning and portfolio project built with AI-assisted development. All sample tickets (`T-101`–`T-104`) and scenarios are fictional.*

## Quick Start

Requires Python 3.11+ with **zero third-party runtime dependencies**. Clone the repository and run directly from the project root:

```bash
git clone https://github.com/william202201/agent-workbench.git
cd agent-workbench
python -m agent_workbench serve
```

Open http://127.0.0.1:8012 in your browser. Offline mode is enabled by default—no API key or model cost required. Click **"启动任务" (Start Run)**, then approve or reject the resulting status-change proposal.

## Key Features

- **Strict 3-Tool Allowlist:** `search_tickets`, `get_ticket`, and `propose_status` (the agent must read a ticket before proposing a status change).
- **Multi-Turn Responses API Loop:** Preserves reasoning and output items across tool-calling turns.
- **Execution Guardrails:** Enforces budgets of at most 6 model turns and 8 tool calls per run, with deduplicated caching for repeated identical tool calls.
- **Durable SQLite Audit Trail:** Persists every run, tool call argument/result, latency, token usage, and human decision.
- **Safe Human Approval Flow:** Supports approve/reject decisions, 1-hour proposal expiration, optimistic concurrency control (`version` check), and protection against duplicate approvals.

In **offline mode**, a deterministic scripted provider (`DemoProvider`) exercises the same tool executor without calling an LLM—it reads a ticket and stages an `in_progress` proposal when the prompt includes keywords such as `triage`, `in_progress`, `处理`, or `更新`. In **live mode**, the LLM chooses tools dynamically. The model has no approval tool and cannot mutate tickets directly; approvals occur strictly outside the agent loop via the web UI or CLI.

## CLI Demo

Four sample tickets (`T-101` through `T-104`) are seeded automatically on first run:

```bash
# Include `triage` or `in_progress` in offline mode to trigger a status-change proposal
python -m agent_workbench run "Read T-101 and triage it to in_progress"

# Copy `proposal_id` from the JSON output; omit --approve to reject
python -m agent_workbench decide PROPOSAL_ID --approve

# Copy `run_id` from the output to inspect the durable trace
python -m agent_workbench inspect RUN_ID
```

Pass `--db /path/to/demo.sqlite3` before any subcommand to use a custom SQLite database file. The web server listens on localhost (`127.0.0.1`) only.

## Live Model Mode (OpenAI Responses API)

Set environment variables in the **server shell** (`.env.example` is a template only; `.env` files are not auto-loaded):

```bash
export OPENAI_API_KEY="your-api-key"
export OPENAI_MODEL="a-model-you-have-access-to"
python -m agent_workbench serve --live
```

The model must support Responses API function calling. Never commit API keys to Git. Live mode sends the user prompt and retrieved ticket contents to OpenAI and may incur API charges. Requests set `store=false` (this does not equate to vendor-wide zero data retention). Failed HTTP requests are not retried automatically to prevent duplicate charges or unintended actions.

API references: [Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses) and [Function Calling](https://developers.openai.com/api/docs/guides/function-calling). Current verification covers offline execution and mocked API contract tests; **live OpenAI calls have not been verified with a real API key**.

## Testing & Design Docs

```bash
python -m unittest discover -s tests -v
```

All **20 unit and integration tests** pass locally on Python 3.13 (including loopback HTTP server tests). GitHub Actions runs on Python 3.11 and 3.13.

- [Architecture & Trade-offs](docs/architecture.md)
- [Verification Notes](docs/verification.md)
- [Walkthrough & Design Decisions](docs/walkthrough.md)

## Scope & Future Work

Runs execute synchronously for short triage workflows; background job queues, streaming responses, crash-resumable runs, and production RBAC are not implemented. A run interrupted by an unexpected process crash may remain in `running` state, preventing its proposals from being approved. Approving a proposal does not automatically resume the model conversation. Final model summaries can still be inaccurate—always treat the database state and approval log as the source of truth.

The built-in HTTP server is for local development only (no authentication, rate limiting, or production gateway). Marking ticket content as untrusted data mitigates but cannot completely eliminate prompt injection. The UI renders text safely without raw HTML injection, and the server validates `Host`, `Origin`, and JSON payload size.

Suggested next steps: add a restartable task queue, role-based access control, and behavioral evaluations measuring task success rate, approval-bypass attempts, and API cost.

## License

MIT License. Reproducible bug reports and improvements are welcome.
