# Same-Model Agent Parliament Evaluation

- report_status: `blocked_partial`
- human_evaluation: `pending`
- checkpoint_commit: `320cdd8c7dcbbd9b19ea22d98ab703f51e08ad9`

## Purpose

Compare `direct`, `fast`, `standard`, and `risk` on the same model, corpus, contextual memory, project evidence, temperature, and repetition plan.

## Audit

- corpus: `backend/benchmarks/benchmark_corpus_v1.json`
- corpus SHA-256: `50ad3c9c90f35152c3f077b862d68cd313d6732cfe825ec6370455de59ee4dcd`
- cases: 30
- high-risk cases: 16
- planned repetitions: 3
- planned samples: 360
- configured model: `deepseek-v4-flash`
- provider host: `api.deepseek.com`
- temperature: `0.2`
- direct prompt version: `benchmark-direct-v2`
- Agent Parliament prompt versions: planner `v2.3.0`, solvers `v2.1.0`, critic `v2.1.0`, judge `v2.15.0`, verifier `v2.4.0`

## Blocker

The first attempted run loaded a dotenv-configured provider and was stopped after the command timeout. It completed only 11 of 360 planned records, made 28 provider calls, consumed 32,003 reported tokens, and had an estimated partial cost of `$0.006776`. The process has exited and the partial checkpoint was not resumed.

The partial data is not decision-grade. Therefore no final structured success, quality, required-constraint coverage, critical miss rate, p50/p95 latency, calls, retries, tokens, estimated cost, cost multiple, or mode routing conclusion is reported.

`cost_measurement: blocked` because the four-mode experiment is incomplete, even though partial token usage and pricing were available.

The decision gate is `insufficient_data`; `direct` is only the conservative fallback default until evidence exists.

## Local Evidence

- Benchmark harness tests: passed.
- Direct baseline uses one primary call and the unified-output adapter.
- Four modes receive the same input kind, input text, contextual memory, and project evidence.
- Failed samples are retained in statistics when an experiment runs.
- Cost is explicitly blocked when token usage or pricing is incomplete.
- A future external run must pass the explicit `--allow-external` confirmation gate.

## Blind Review

The standardized anonymous template is [same-model-20260717-blind-review-template.md](same-model-20260717-blind-review-template.md). It is intentionally marked `human_evaluation: pending`; it is not evidence of product superiority.

## Required Next Run

```text
.venv/Scripts/python.exe -m benchmarks.runner --modes direct fast standard risk --repetitions 3 --output-dir benchmark_output/same-model-v1 --pricing-file path/to/pricing-for-the-configured-model.json --allow-external
.venv/Scripts/python.exe -m benchmarks.blind_review package --benchmark-json path/to/benchmark.json --corpus-file benchmarks/benchmark_corpus_v1.json --output-dir benchmark_output/same-model-v1/blind-review --seed 20260717 --modes direct fast standard risk --min-cases 10
```
