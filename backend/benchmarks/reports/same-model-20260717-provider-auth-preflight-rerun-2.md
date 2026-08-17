# Provider Auth Preflight Rerun 2: Blocked

## Result

Status: `provider_auth_blocked`

The current process has no configured temporary target-provider variables. The expected configuration is:

- provider: `www.right.codes`
- model: `gpt-5.4-mini`
- base URL path: `/codex/v1`
- `api_key_configured`: `false`
- `api_key_masked`: `unavailable`

The repository `.env` was not used as a fallback. No provider request was made.

## Preflight

The four-mode preflight did not start. `direct`, `fast`, `standard`, and `risk` were not executed; provider calls and product history writes were both `0`.

Failure classification: `temporary_credentials_not_available`.

## Formal Run

- run_id: `360d2665b8d34770a43836ea40d38853`
- checkpoint: `backend/benchmark_output/same-model-20260717-full-gpt54/.checkpoint.json`
- completed: `82/360`
- remaining: `278`
- active record: `false`
- interrupted records: `0`
- previous 11-record partial run reused: `false`
- checkpoint modified: `false`
- safe to resume: `false`
- default mode: `direct`

The prior `same-model-20260717-provider-auth-preflight-rerun.json/md` reports were preserved and not overwritten. Inject the repaired target credential into the current process, then repeat configuration validation and the serial four-mode preflight before any resume.
