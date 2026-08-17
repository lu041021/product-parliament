# Same-model Provider Preflight: Blocked

## Result

- status: `blocked`
- provider: `www.right.codes` (`/codex/v1`)
- model: `gpt-5.4-mini`
- temperature: `0.2`
- timeout: `60` seconds
- concurrency: `1`
- retry policy: network timeout `1`, HTTP 429 `1`, JSON parse `1`, non-retryable HTTP `0`
- product history written: `false`

## Preflight Failure

The preflight used case `BM-001` and attempted the modes serially. The first request, `direct` / role `direct`, returned HTTP `401`.

- error classification: `http_401`
- failure stage: `direct`
- failure role: `direct`
- status code: `401`
- first byte latency: `389 ms`
- total latency: `389 ms`
- token usage: unavailable
- estimated cost: unavailable
- retries: `0`
- provider transient failure suspected: `false`

The preflight stopped immediately under the non-retryable authentication failure gate. `fast`, `standard`, and `risk` were not called.

## Formal Run

- run_id: `360d2665b8d34770a43836ea40d38853`
- planned: `360`
- completed terminal records: `82`
- unexecuted: `278`
- success: `55`
- needs_review: `19`
- failed: `8`
- previous 11-record partial run reused: `false`
- checkpoint active record: `false`
- checkpoint interrupted records: `0`

The formal run remains `blocked_partial`. This preflight result was not mixed into the formal run or its checkpoint.

## Resume Decision

It is not safe to resume the formal run now. A future resume is allowed only after the provider authorization issue is corrected and the same four-mode serial preflight passes with the same provider, model, temperature, timeout, retry policy, and concurrency. The existing checkpoint also has an audit gap because it does not persist `timeout_seconds`, `retry_policy`, or `concurrency`; that gap must be resolved before resuming without silently changing semantics.

No product conclusion is permitted. `direct` remains the default mode and human evaluation remains `pending`.

## Security

- `.env` modified: `false`
- API key or Authorization header persisted: `false`
- full request URL persisted: `false`
