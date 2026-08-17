# Agent Parliament Benchmark Report

## Summary

| mode | samples | success_rate | avg_coverage | required_miss | critical_miss_rate | execution_errors | unmeasurable_cost_samples | attempts | retries | p50_ms | p95_ms | avg_tokens | avg_cost |
|------|---------|--------------|--------------|---------------|--------------------|------------------|--------------------------|----------|---------|--------|--------|------------|----------|
| parliament | 1 | 100.0% | 100.0% | 0 | null | 0 | 0 | 6 | 0 | 107125 | 107125 | 26140.000 | 0.005 |

## Run Configuration

- started_at: 2026-07-14T20:46:18.657729Z
- model: deepseek-v4-flash
- temperature: 0.2
- modes: parliament
- repetitions: 1
- api_key_configured: True

## Corpus

- file: C:\Users\wulu\Desktop\Product Parliament\backend\benchmarks\corpus.json; sha256: 78b88edadc30c845b6cf533f2a4657a83e9c6a97158a7fcd7e726e83bc814eb6; case_count: 20

## Pricing

- currency: USD; effective_date: 2026-07-12; source: https://api-docs.deepseek.com/quick_start/pricing (retrieved 2026-07-12; input uses the published cache-miss rate)

## Cost Measurement

- status: available; reason: all attempts have token usage and estimated cost

## Checkpoint Completeness

- status: complete
- completed_records: 1
- failed_records: 0
- unfinished_records: 0
- gate_eligible: True

## Relative To Direct

- insufficient_data: direct baseline was not run

## Thresholds

- coverage_improvement: insufficient_data (actual=null)
- critical_risk_miss_rate: insufficient_data (actual=null)
- p95_latency: pass (actual=107125)
- cost_multiple: insufficient_data (actual=null)

## Phase 2 Gate

- decision: blocked
- blockers: coverage_improvement, critical_risk_miss_rate, cost_multiple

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
| 2026-07-14T20:48:05.797216Z | BM-018 | parliament | 1 | deepseek-v4-flash | {'planner': 'v2.3.0', 'solver_conservative': 'v2.1.0', 'solver_ambitious': 'v2.1.0', 'critic': 'v2.1.0', 'judge': 'v2.8.0', 'verifier': 'v2.3.0'} | True | 100% | 0 | null | 0 | 6 | 0 | 107125 | {'prompt_tokens': 14855, 'completion_tokens': 11285, 'total_tokens': 26140} | 0.005 |  |

Coverage and critical-risk metrics are deterministic corpus heuristics, not standalone quality conclusions.