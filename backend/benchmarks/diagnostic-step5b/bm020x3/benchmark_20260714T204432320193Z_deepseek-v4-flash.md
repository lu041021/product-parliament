# Agent Parliament Benchmark Report

## Summary

| mode | samples | success_rate | avg_coverage | required_miss | critical_miss_rate | execution_errors | unmeasurable_cost_samples | attempts | retries | p50_ms | p95_ms | avg_tokens | avg_cost |
|------|---------|--------------|--------------|---------------|--------------------|------------------|--------------------------|----------|---------|--------|--------|------------|----------|
| parliament | 3 | 0.0% | 75.0% | 3 | null | 0 | 0 | 20 | 2 | 125046 | 149592 | 33333.000 | 0.007 |

## Run Configuration

- started_at: 2026-07-14T20:38:21.728695Z
- model: deepseek-v4-flash
- temperature: 0.2
- modes: parliament
- repetitions: 3
- api_key_configured: True

## Corpus

- file: C:\Users\wulu\Desktop\Product Parliament\backend\benchmarks\corpus.json; sha256: 78b88edadc30c845b6cf533f2a4657a83e9c6a97158a7fcd7e726e83bc814eb6; case_count: 20

## Pricing

- currency: USD; effective_date: 2026-07-12; source: https://api-docs.deepseek.com/quick_start/pricing (retrieved 2026-07-12; input uses the published cache-miss rate)

## Cost Measurement

- status: available; reason: all attempts have token usage and estimated cost

## Checkpoint Completeness

- status: complete
- completed_records: 3
- failed_records: 3
- unfinished_records: 0
- gate_eligible: True

## Relative To Direct

- insufficient_data: direct baseline was not run

## Thresholds

- coverage_improvement: insufficient_data (actual=null)
- critical_risk_miss_rate: insufficient_data (actual=null)
- p95_latency: insufficient_data (actual=null)
- cost_multiple: insufficient_data (actual=null)

## Phase 2 Gate

- decision: blocked
- blockers: coverage_improvement, critical_risk_miss_rate, p95_latency, cost_multiple

## Parliament Versus Direct

### Parliament Improved

- none or insufficient paired data

### Parliament No Additional Benefit

- none or insufficient paired data

### 最值得用来调 PR-E 路由阈值的 case

- none

## Details

| timestamp | case_id | mode | repetition | model | prompt_version | success | coverage | required_miss | critical_miss | must_fix | attempts | retries | latency_ms | token_usage | estimated_cost | error |
|-----------|---------|------|------------|-------|----------------|---------|----------|---------------|---------------|----------|----------|---------|------------|-------------|----------------|-------|
| 2026-07-14T20:40:26.788632Z | BM-020 | parliament | 1 | deepseek-v4-flash | {'planner': 'v2.3.0', 'solver_conservative': 'v2.1.0', 'solver_ambitious': 'v2.1.0', 'critic': 'v2.1.0', 'judge': 'v2.8.0', 'verifier': 'v2.3.0'} | False | 75% | 1 | null | 1 | 7 | 1 | 125046 | {'prompt_tokens': 20473, 'completion_tokens': 13428, 'total_tokens': 33901} | 0.007 |  |
| 2026-07-14T20:42:02.699196Z | BM-020 | parliament | 2 | deepseek-v4-flash | {'planner': 'v2.3.0', 'solver_conservative': 'v2.1.0', 'solver_ambitious': 'v2.1.0', 'critic': 'v2.1.0', 'judge': 'v2.8.0', 'verifier': 'v2.3.0'} | False | 75% | 1 | null | 1 | 6 | 0 | 95889 | {'prompt_tokens': 16241, 'completion_tokens': 10554, 'total_tokens': 26795} | 0.005 |  |
| 2026-07-14T20:44:32.313912Z | BM-020 | parliament | 3 | deepseek-v4-flash | {'planner': 'v2.3.0', 'solver_conservative': 'v2.1.0', 'solver_ambitious': 'v2.1.0', 'critic': 'v2.1.0', 'judge': 'v2.8.0', 'verifier': 'v2.3.0'} | False | 75% | 1 | null | 1 | 7 | 1 | 149592 | {'prompt_tokens': 21476, 'completion_tokens': 17827, 'total_tokens': 39303} | 0.008 |  |

Coverage and critical-risk metrics are deterministic corpus heuristics, not standalone quality conclusions.