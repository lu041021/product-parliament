# Agent Parliament Benchmark Report

## Summary

| mode | samples | ok | needs_review | failed | success_rate | structured_success_rate | avg_calls | retries | timeouts | p50_ms | p95_ms |
|------|---------|----|--------------|--------|--------------|-------------------------|-----------|---------|----------|--------|--------|
| fast | 20 | 20 | 0 | 0 | 60.0% | 1.000 | 1.000 | 0 | 0 | 8313 | 10938 |
| standard | 20 | 12 | 8 | 0 | 55.0% | 1.000 | 4.000 | 0 | 0 | 20922 | 29328 |
| risk | 20 | 2 | 18 | 0 | 65.0% | 1.000 | 5.000 | 0 | 0 | 28578 | 38407 |

## Run Configuration

- started_at: 2026-07-16T13:14:10.418311Z
- model: deepseek-v4-flash
- benchmark_models: deepseek-v4-flash
- temperature: 0.2
- modes: fast, standard, risk
- repetitions: 1
- api_key_configured: True

## Corpus

- file: C:\Users\wulu\Desktop\Product Parliament\backend\benchmarks\benchmark_corpus_v1.json; sha256: 50ad3c9c90f35152c3f077b862d68cd313d6732cfe825ec6370455de59ee4dcd; case_count: 30

## Pricing

- insufficient_data: no matching pricing configuration

## Cost Measurement

- status: blocked; reason: no matching pricing configuration

## Checkpoint Completeness

- status: complete
- completed_records: 60
- failed_records: 24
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
- blockers: coverage_improvement, critical_risk_miss_rate, p95_latency, cost_multiple, cost_measurement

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
| 2026-07-16T13:14:17.505957Z | BM-001 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 33% | 2 | null | 2 | 1 | 0 | 7063 | {'prompt_tokens': 348, 'completion_tokens': 480, 'total_tokens': 828} | null |  |
| 2026-07-16T13:14:43.945581Z | BM-001 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 26438 | {'prompt_tokens': 2502, 'completion_tokens': 2365, 'total_tokens': 4867} | null |  |
| 2026-07-16T13:15:17.028165Z | BM-001 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 33077 | {'prompt_tokens': 3500, 'completion_tokens': 2925, 'total_tokens': 6425} | null |  |
| 2026-07-16T13:15:23.700371Z | BM-002 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 100% | 0 | null | 1 | 1 | 0 | 6655 | {'prompt_tokens': 435, 'completion_tokens': 454, 'total_tokens': 889} | null |  |
| 2026-07-16T13:15:41.664923Z | BM-002 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 17952 | {'prompt_tokens': 2570, 'completion_tokens': 2206, 'total_tokens': 4776} | null |  |
| 2026-07-16T13:16:08.248499Z | BM-002 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 26563 | {'prompt_tokens': 4198, 'completion_tokens': 3522, 'total_tokens': 7720} | null |  |
| 2026-07-16T13:16:17.836735Z | BM-003 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 1 | 0 | 9563 | {'prompt_tokens': 452, 'completion_tokens': 773, 'total_tokens': 1225} | null |  |
| 2026-07-16T13:16:35.920074Z | BM-003 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 4 | 0 | 18063 | {'prompt_tokens': 3162, 'completion_tokens': 2260, 'total_tokens': 5422} | null |  |
| 2026-07-16T13:17:01.034419Z | BM-003 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 5 | 0 | 25094 | {'prompt_tokens': 4732, 'completion_tokens': 3103, 'total_tokens': 7835} | null |  |
| 2026-07-16T13:17:07.055059Z | BM-004 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 33% | 2 | null | 3 | 1 | 0 | 6014 | {'prompt_tokens': 330, 'completion_tokens': 468, 'total_tokens': 798} | null |  |
| 2026-07-16T13:17:27.636305Z | BM-004 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 4 | 0 | 20561 | {'prompt_tokens': 2954, 'completion_tokens': 2558, 'total_tokens': 5512} | null |  |
| 2026-07-16T13:17:55.928075Z | BM-004 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 5 | 0 | 28266 | {'prompt_tokens': 3424, 'completion_tokens': 3922, 'total_tokens': 7346} | null |  |
| 2026-07-16T13:18:06.652525Z | BM-005 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 10702 | {'prompt_tokens': 408, 'completion_tokens': 903, 'total_tokens': 1311} | null |  |
| 2026-07-16T13:18:28.747598Z | BM-005 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 4 | 0 | 22077 | {'prompt_tokens': 2343, 'completion_tokens': 2966, 'total_tokens': 5309} | null |  |
| 2026-07-16T13:19:07.169603Z | BM-005 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 0 | 38407 | {'prompt_tokens': 2580, 'completion_tokens': 3896, 'total_tokens': 6476} | null |  |
| 2026-07-16T13:19:16.220353Z | BM-006 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 9032 | {'prompt_tokens': 406, 'completion_tokens': 680, 'total_tokens': 1086} | null |  |
| 2026-07-16T13:19:32.170128Z | BM-006 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 15922 | {'prompt_tokens': 2772, 'completion_tokens': 2156, 'total_tokens': 4928} | null |  |
| 2026-07-16T13:20:10.445690Z | BM-006 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 38266 | {'prompt_tokens': 2083, 'completion_tokens': 4272, 'total_tokens': 6355} | null |  |
| 2026-07-16T13:20:17.844490Z | BM-007 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 7375 | {'prompt_tokens': 471, 'completion_tokens': 594, 'total_tokens': 1065} | null |  |
| 2026-07-16T13:20:47.345863Z | BM-007 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 4 | 0 | 29469 | {'prompt_tokens': 3465, 'completion_tokens': 2927, 'total_tokens': 6392} | null |  |
| 2026-07-16T13:21:18.160085Z | BM-007 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 0 | 30780 | {'prompt_tokens': 4749, 'completion_tokens': 3445, 'total_tokens': 8194} | null |  |
| 2026-07-16T13:21:29.254465Z | BM-008 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 11063 | {'prompt_tokens': 461, 'completion_tokens': 935, 'total_tokens': 1396} | null |  |
| 2026-07-16T13:21:52.622630Z | BM-008 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 0 | 23344 | {'prompt_tokens': 3015, 'completion_tokens': 3275, 'total_tokens': 6290} | null |  |
| 2026-07-16T13:22:22.506803Z | BM-008 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 5 | 0 | 29859 | {'prompt_tokens': 4032, 'completion_tokens': 3144, 'total_tokens': 7176} | null |  |
| 2026-07-16T13:22:31.343041Z | BM-009 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 8813 | {'prompt_tokens': 456, 'completion_tokens': 791, 'total_tokens': 1247} | null |  |
| 2026-07-16T13:23:00.701705Z | BM-009 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 0 | 29328 | {'prompt_tokens': 2765, 'completion_tokens': 3425, 'total_tokens': 6190} | null |  |
| 2026-07-16T13:23:28.481556Z | BM-009 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 27750 | {'prompt_tokens': 4903, 'completion_tokens': 3549, 'total_tokens': 8452} | null |  |
| 2026-07-16T13:23:35.930517Z | BM-010 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 7421 | {'prompt_tokens': 506, 'completion_tokens': 577, 'total_tokens': 1083} | null |  |
| 2026-07-16T13:23:56.746895Z | BM-010 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 20780 | {'prompt_tokens': 2342, 'completion_tokens': 2300, 'total_tokens': 4642} | null |  |
| 2026-07-16T13:24:21.494554Z | BM-010 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 24719 | {'prompt_tokens': 3343, 'completion_tokens': 3110, 'total_tokens': 6453} | null |  |
| 2026-07-16T13:24:31.881854Z | BM-011 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | 2 | 2 | 1 | 0 | 10344 | {'prompt_tokens': 463, 'completion_tokens': 827, 'total_tokens': 1290} | null |  |
| 2026-07-16T13:25:00.561197Z | BM-011 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | 2 | 2 | 4 | 0 | 28639 | {'prompt_tokens': 2904, 'completion_tokens': 2845, 'total_tokens': 5749} | null |  |
| 2026-07-16T13:25:27.711367Z | BM-011 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | 2 | 2 | 5 | 0 | 27094 | {'prompt_tokens': 4640, 'completion_tokens': 3043, 'total_tokens': 7683} | null |  |
| 2026-07-16T13:25:35.442167Z | BM-012 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | null | 2 | 1 | 0 | 7671 | {'prompt_tokens': 454, 'completion_tokens': 639, 'total_tokens': 1093} | null |  |
| 2026-07-16T13:25:52.977367Z | BM-012 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 0 | 17500 | {'prompt_tokens': 2629, 'completion_tokens': 1940, 'total_tokens': 4569} | null |  |
| 2026-07-16T13:26:32.393565Z | BM-012 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 39375 | {'prompt_tokens': 2895, 'completion_tokens': 4238, 'total_tokens': 7133} | null |  |
| 2026-07-16T13:26:39.940950Z | BM-013 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 7500 | {'prompt_tokens': 427, 'completion_tokens': 610, 'total_tokens': 1037} | null |  |
| 2026-07-16T13:27:07.399528Z | BM-013 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 27405 | {'prompt_tokens': 1757, 'completion_tokens': 3140, 'total_tokens': 4897} | null |  |
| 2026-07-16T13:27:45.241384Z | BM-013 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 37796 | {'prompt_tokens': 5029, 'completion_tokens': 4189, 'total_tokens': 9218} | null |  |
| 2026-07-16T13:27:49.393558Z | BM-014 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 33% | 2 | null | 3 | 1 | 0 | 4092 | {'prompt_tokens': 336, 'completion_tokens': 374, 'total_tokens': 710} | null |  |
| 2026-07-16T13:28:05.923142Z | BM-014 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 4 | 0 | 16485 | {'prompt_tokens': 2162, 'completion_tokens': 1876, 'total_tokens': 4038} | null |  |
| 2026-07-16T13:28:35.513373Z | BM-014 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 5 | 0 | 29546 | {'prompt_tokens': 3359, 'completion_tokens': 3248, 'total_tokens': 6607} | null |  |
| 2026-07-16T13:28:43.875787Z | BM-015 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 8313 | {'prompt_tokens': 473, 'completion_tokens': 792, 'total_tokens': 1265} | null |  |
| 2026-07-16T13:28:57.379385Z | BM-015 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 4 | 0 | 13452 | {'prompt_tokens': 2625, 'completion_tokens': 2163, 'total_tokens': 4788} | null |  |
| 2026-07-16T13:29:23.410506Z | BM-015 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 5 | 0 | 25983 | {'prompt_tokens': 2942, 'completion_tokens': 3245, 'total_tokens': 6187} | null |  |
| 2026-07-16T13:29:30.477539Z | BM-016 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | null | 2 | 1 | 0 | 7030 | {'prompt_tokens': 458, 'completion_tokens': 588, 'total_tokens': 1046} | null |  |
| 2026-07-16T13:29:54.487209Z | BM-016 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 0 | 23953 | {'prompt_tokens': 3673, 'completion_tokens': 3405, 'total_tokens': 7078} | null |  |
| 2026-07-16T13:30:24.279010Z | BM-016 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 5 | 0 | 29733 | {'prompt_tokens': 4354, 'completion_tokens': 3744, 'total_tokens': 8098} | null |  |
| 2026-07-16T13:30:32.844716Z | BM-017 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 8515 | {'prompt_tokens': 482, 'completion_tokens': 725, 'total_tokens': 1207} | null |  |
| 2026-07-16T13:30:53.831515Z | BM-017 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 20922 | {'prompt_tokens': 4399, 'completion_tokens': 3246, 'total_tokens': 7645} | null |  |
| 2026-07-16T13:31:22.459839Z | BM-017 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 28578 | {'prompt_tokens': 5444, 'completion_tokens': 4041, 'total_tokens': 9485} | null |  |
| 2026-07-16T13:31:33.450813Z | BM-018 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 10938 | {'prompt_tokens': 432, 'completion_tokens': 848, 'total_tokens': 1280} | null |  |
| 2026-07-16T13:31:53.285801Z | BM-018 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 19765 | {'prompt_tokens': 3223, 'completion_tokens': 2590, 'total_tokens': 5813} | null |  |
| 2026-07-16T13:32:22.899845Z | BM-018 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 29561 | {'prompt_tokens': 4492, 'completion_tokens': 3410, 'total_tokens': 7902} | null |  |
| 2026-07-16T13:32:33.638898Z | BM-019 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 10655 | {'prompt_tokens': 439, 'completion_tokens': 840, 'total_tokens': 1279} | null |  |
| 2026-07-16T13:32:58.921603Z | BM-019 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 4 | 0 | 25219 | {'prompt_tokens': 3928, 'completion_tokens': 3412, 'total_tokens': 7340} | null |  |
| 2026-07-16T13:33:23.978182Z | BM-019 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 0 | 24984 | {'prompt_tokens': 4259, 'completion_tokens': 3309, 'total_tokens': 7568} | null |  |
| 2026-07-16T13:33:34.891227Z | BM-020 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 10842 | {'prompt_tokens': 491, 'completion_tokens': 875, 'total_tokens': 1366} | null |  |
| 2026-07-16T13:34:00.203262Z | BM-020 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 0 | 25250 | {'prompt_tokens': 3169, 'completion_tokens': 3040, 'total_tokens': 6209} | null |  |
| 2026-07-16T13:34:28.258346Z | BM-020 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 0 | 27984 | {'prompt_tokens': 5696, 'completion_tokens': 3751, 'total_tokens': 9447} | null |  |

Coverage and critical-risk metrics are deterministic corpus heuristics, not standalone quality conclusions.