# Same-model Provider Auth Preflight

## Status

`provider_auth_blocked`

Formal run `360d2665b8d34770a43836ea40d38853` remains blocked at `82/360`. The remaining record count is `278`.

## 401 Root Cause

The current process has no temporary `LLM_*` environment variables. Because dotenv loading uses `override=False`, a process without those variables falls back to the repository `.env`, which is configured for `api.deepseek.com/v1` and `deepseek-v4-flash`. That configuration is not the target `www.right.codes/codex/v1` and `gpt-5.4-mini`, so it was not used to retry the target provider.

The previous target-provider direct validation used the known temporary credential (`****73c5`) and reached `www.right.codes`. The existing client constructed `/codex/v1/chat/completions` exactly once and sent the standard `Bearer` authorization scheme. The provider returned HTTP `401` in `389 ms`.

- provider: `www.right.codes`
- base URL path: `/codex/v1`
- model: `gpt-5.4-mini`
- api_key_configured: `true` for that temporary validation
- api_key_masked: `****73c5`
- status: `401`
- error classification: `http_401`
- redacted error: `Upstream HTTP error: 401; provider rejected authentication`

No URL duplication, missing header construction, or code-level authentication bug was found. The exact provider-side subtype cannot be distinguished from the redacted response: the credential may be invalid, expired, or not authorized for this provider/model. Automatic credential replacement is not allowed.

## Preflight Decision

The fail-fast gate stopped after `direct`. `fast`, `standard`, and `risk` were not called. No four-mode preflight passed, so the formal run must not be resumed.

The same base client/authentication path is used for direct, fast, standard, and risk in this same-model benchmark. No product history was written.

## Safety State

- `.env` modified: `false`
- checkpoint modified: `false`
- previous 11-record partial run reused: `false`
- default mode: `direct`
- safe to resume: `false`
- temporary credential persisted: `false`

After a provider-confirmed credential is supplied through the existing temporary environment mechanism, repeat the direct authentication check and then the serial four-mode preflight. Do not use the repository DeepSeek credential for this run.
