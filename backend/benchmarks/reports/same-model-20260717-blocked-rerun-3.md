# Same-model Benchmark Rerun 3: Blocked

## Summary

- status: `blocked_partial`
- run_id: `360d2665b8d34770a43836ea40d38853`
- preflight: passed
- completed: `142/360`
- new records in this resume: `60`
- remaining: `218`
- success: `89`
- needs_review: `38`
- failed: `15`
- active records: `0`
- interrupted records: `0`
- human evaluation: `pending`

## Stop Reason

The run stopped after three consecutive external timeout failures at the original 60-second timeout:

1. `BM-012:standard:2` — judge
2. `BM-012:standard:3` — judge
3. `BM-012:risk:1` — verifier

No 401, 402, 403, or 429 was observed during the resumed records. The safety circuit opened as required. No additional retry was started.

## Usage

- total calls: `386`
- total tokens: `546210`
- partial estimated cost: `$0.5142705`
- cost measurement: blocked for a complete comparison because 11 records lack cost data
- timeout records: `11`
- JSON/schema failures: `4`

## Integrity

The original 82 terminal records were retained. The earlier 11-record partial run was not reused. All 142 records belong to the requested run id and config hash. The checkpoint has no active or interrupted record and remains available for a future, explicitly approved resume after provider stability is confirmed.

No complete product conclusion is allowed. `direct` remains the default mode.
