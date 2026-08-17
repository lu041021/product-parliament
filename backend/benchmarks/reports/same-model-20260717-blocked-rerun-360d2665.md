# Same-Model Benchmark Blocked Partial Run

- report_status: `blocked_partial`
- run_id: `360d2665b8d34770a43836ea40d38853`
- model: `gpt-5.4-mini`
- provider: `www.right.codes/codex/v1`
- planned records: `360`
- terminal records: `82`
- unexecuted records: `278`
- active records: `0`
- human_evaluation: `pending`

## Blocker

The runner stopped after three consecutive provider read timeouts. The checkpoint has no active record and remains resumable. No automatic retry loop continued after the stop condition.

## Partial Execution

| metric | value |
|--------|------:|
| success | 55 |
| needs_review | 19 |
| failed | 8 |
| timeout classifications | 6 |
| JSON/schema classifications | 2 |
| total provider calls | 221 |
| total tokens | 303735 |
| partial estimated cost | $0.288843 |

These values describe partial execution only and are not a product comparison.

## Decision

`cost_measurement: blocked`, `decision_gate: insufficient_data`, and the default remains `direct`. Agent Parliament is not declared superior. The previous 11-record partial run was not reused or mixed into this run.

Resume only after the provider timeout condition is resolved and the exact benchmark configuration remains unchanged. Generate the full report and anonymous blind review only after all 360 records reach terminal status.
