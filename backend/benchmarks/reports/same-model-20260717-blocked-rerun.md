# Same-Model Benchmark Blocked Rerun

- report_status: `blocked_rerun`
- model: `gpt-5.4-mini`
- provider: `www.right.codes/codex/v1`
- planned records: `360` (`30 cases x 4 modes x 3 repetitions`)
- previous partial run reused: `false`
- human_evaluation: `pending`

## Preflight

- backend health: HTTP 200
- provider models: HTTP 200
- target model visible: `true`
- balance endpoint: HTTP 403
- balance status: `unknown`
- formal run: blocked

The provider and model are reachable, but the account balance cannot be independently verified. The formal experiment was not started and no security gate was bypassed.

## Smoke

The four-mode BM-001 smoke completed with 11 provider calls and complete token usage/pricing data:

| mode | calls | total tokens | estimated cost | latency ms | status |
|------|------:|-------------:|---------------:|-----------:|--------|
| direct | 1 | 346 | $0.0004698 | 4640 | success |
| fast | 1 | 783 | $0.0008979 | 18906 | needs_review |
| standard | 4 | 5549 | $0.0049542 | 31234 | success |
| risk | 5 | 7808 | $0.0067434 | 43343 | success |

Smoke evidence confirms provider/model reachability only. It is not a product conclusion.

## Decision

`cost_measurement: blocked` for the formal experiment because no complete 360-record run exists. `human_evaluation: pending`. The default mode remains `direct`; Agent Parliament is not declared superior.

The prior 11-record partial run remains preserved and was not mixed into this rerun. The full report can proceed after the account balance is confirmed.
