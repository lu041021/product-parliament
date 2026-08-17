# Provider Auth Preflight Rerun 3

## Result

- preflight: passed
- provider: `www.right.codes`
- model: `gpt-5.4-mini`
- base URL path: `/codex/v1`
- API key: `****a656`
- config hash: `730ce9ed2814bbefa434e32c2ee6fe7e21e42b1ea3f559a566d98bba8f31adf2`
- corpus hash: `50ad3c9c90f35152c3f077b862d68cd313d6732cfe825ec6370455de59ee4dcd`
- product history written: `false`

The serial preflight used `BM-001` with direct, fast, standard, and risk. All four reached terminal status. There were 11 provider calls, no authentication error, no timeout, no JSON parse failure, and no unclassified failure. Standard and risk role calls authenticated successfully.

| mode | status | calls | tokens | estimated cost |
|---|---|---:|---:|---:|
| direct | success | 1 | 331 | 0.0004428 |
| fast | success | 1 | 687 | 0.0007251 |
| standard | needs_review | 4 | 4942 | 0.0042771 |
| risk | success | 5 | 8022 | 0.0070341 |

## Resume Result

The formal checkpoint was resumed with the original run id. The 82 existing records were reused and 60 new terminal records were added, reaching `142/360`.

The run stopped after three consecutive timeout failures:

- `BM-012:standard:2` — judge
- `BM-012:standard:3` — judge
- `BM-012:risk:1` — verifier

Current status is `blocked_partial`; 218 records remain. The checkpoint has no active or interrupted record. A future resume is possible after provider stability is re-established and a new preflight passes; no automatic retry was started.
