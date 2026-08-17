# Agent Parliament Benchmark Report

## Summary

| mode | samples | ok | needs_review | failed | success_rate | structured_success_rate | avg_calls | retries | timeouts | p50_ms | p95_ms |
|------|---------|----|--------------|--------|--------------|-------------------------|-----------|---------|----------|--------|--------|
| fast | 20 | 20 | 0 | 0 | 50.0% | 1.000 | 1.000 | 0 | 0 | 9250 | 11936 |
| standard | 20 | 11 | 9 | 0 | 50.0% | 1.000 | 1.000 | 60 | 0 | 24967 | 34264 |
| risk | 20 | 3 | 17 | 0 | 65.0% | 1.000 | 1.000 | 80 | 0 | 34094 | 48483 |

## Run Configuration

- started_at: 2026-07-16T13:05:07.093454Z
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
- failed_records: 27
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
| 2026-07-16T12:44:41.539763Z | BM-001 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 5094 | {'prompt_tokens': 348, 'completion_tokens': 305, 'total_tokens': 653} | null |  |
| 2026-07-16T12:45:06.505317Z | BM-001 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 24967 | {'prompt_tokens': 2301, 'completion_tokens': 2119, 'total_tokens': 4420} | null |  |
| 2026-07-16T12:45:32.325591Z | BM-001 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 25813 | {'prompt_tokens': 3436, 'completion_tokens': 2676, 'total_tokens': 6112} | null |  |
| 2026-07-16T12:45:43.720533Z | BM-002 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 1 | 0 | 11375 | {'prompt_tokens': 435, 'completion_tokens': 784, 'total_tokens': 1219} | null |  |
| 2026-07-16T12:46:11.315072Z | BM-002 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 27577 | {'prompt_tokens': 3492, 'completion_tokens': 3086, 'total_tokens': 6578} | null |  |
| 2026-07-16T12:46:38.872067Z | BM-002 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 27547 | {'prompt_tokens': 4256, 'completion_tokens': 3060, 'total_tokens': 7316} | null |  |
| 2026-07-16T12:46:52.162398Z | BM-003 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 13266 | {'prompt_tokens': 452, 'completion_tokens': 1013, 'total_tokens': 1465} | null |  |
| 2026-07-16T12:47:23.739334Z | BM-003 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 4 | 3 | 31547 | {'prompt_tokens': 2028, 'completion_tokens': 3418, 'total_tokens': 5446} | null |  |
| 2026-07-16T12:48:12.237894Z | BM-003 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 5 | 4 | 48483 | {'prompt_tokens': 3621, 'completion_tokens': 3956, 'total_tokens': 7577} | null |  |
| 2026-07-16T12:48:21.365435Z | BM-004 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 1 | 0 | 9125 | {'prompt_tokens': 330, 'completion_tokens': 647, 'total_tokens': 977} | null |  |
| 2026-07-16T12:48:40.366624Z | BM-004 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 4 | 3 | 18985 | {'prompt_tokens': 2441, 'completion_tokens': 2120, 'total_tokens': 4561} | null |  |
| 2026-07-16T12:49:09.369125Z | BM-004 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 5 | 4 | 28985 | {'prompt_tokens': 4240, 'completion_tokens': 3039, 'total_tokens': 7279} | null |  |
| 2026-07-16T12:49:18.894517Z | BM-005 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 9500 | {'prompt_tokens': 408, 'completion_tokens': 683, 'total_tokens': 1091} | null |  |
| 2026-07-16T12:49:51.053983Z | BM-005 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 4 | 3 | 32125 | {'prompt_tokens': 1825, 'completion_tokens': 3476, 'total_tokens': 5301} | null |  |
| 2026-07-16T12:50:12.616132Z | BM-005 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 4 | 21547 | {'prompt_tokens': 3922, 'completion_tokens': 2447, 'total_tokens': 6369} | null |  |
| 2026-07-16T12:50:23.319634Z | BM-006 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 10688 | {'prompt_tokens': 406, 'completion_tokens': 688, 'total_tokens': 1094} | null |  |
| 2026-07-16T12:50:57.041927Z | BM-006 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 33702 | {'prompt_tokens': 1855, 'completion_tokens': 3461, 'total_tokens': 5316} | null |  |
| 2026-07-16T12:51:48.147114Z | BM-006 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 51094 | {'prompt_tokens': 3404, 'completion_tokens': 4238, 'total_tokens': 7642} | null |  |
| 2026-07-16T12:52:00.120521Z | BM-007 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | 2 | 2 | 1 | 0 | 11936 | {'prompt_tokens': 471, 'completion_tokens': 818, 'total_tokens': 1289} | null |  |
| 2026-07-16T12:52:17.834082Z | BM-007 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 4 | 3 | 17704 | {'prompt_tokens': 3415, 'completion_tokens': 2322, 'total_tokens': 5737} | null |  |
| 2026-07-16T12:53:04.525528Z | BM-007 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 2 | 5 | 4 | 46672 | {'prompt_tokens': 5532, 'completion_tokens': 4115, 'total_tokens': 9647} | null |  |
| 2026-07-16T12:53:13.800794Z | BM-008 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 1 | 0 | 9250 | {'prompt_tokens': 461, 'completion_tokens': 696, 'total_tokens': 1157} | null |  |
| 2026-07-16T12:53:36.119175Z | BM-008 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 3 | 22297 | {'prompt_tokens': 3866, 'completion_tokens': 2927, 'total_tokens': 6793} | null |  |
| 2026-07-16T12:54:05.799388Z | BM-008 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 5 | 4 | 29641 | {'prompt_tokens': 4181, 'completion_tokens': 3060, 'total_tokens': 7241} | null |  |
| 2026-07-16T12:54:12.834763Z | BM-009 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 7016 | {'prompt_tokens': 456, 'completion_tokens': 592, 'total_tokens': 1048} | null |  |
| 2026-07-16T12:54:41.558491Z | BM-009 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 28702 | {'prompt_tokens': 1467, 'completion_tokens': 3500, 'total_tokens': 4967} | null |  |
| 2026-07-16T12:55:18.665542Z | BM-009 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 37077 | {'prompt_tokens': 3131, 'completion_tokens': 4126, 'total_tokens': 7257} | null |  |
| 2026-07-16T12:55:26.819220Z | BM-010 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 8125 | {'prompt_tokens': 506, 'completion_tokens': 637, 'total_tokens': 1143} | null |  |
| 2026-07-16T12:55:43.949918Z | BM-010 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 3 | 17094 | {'prompt_tokens': 2884, 'completion_tokens': 1955, 'total_tokens': 4839} | null |  |
| 2026-07-16T12:56:22.672446Z | BM-010 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 38688 | {'prompt_tokens': 4798, 'completion_tokens': 3597, 'total_tokens': 8395} | null |  |
| 2026-07-16T12:56:32.972091Z | BM-011 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 1 | 0 | 10266 | {'prompt_tokens': 463, 'completion_tokens': 802, 'total_tokens': 1265} | null |  |
| 2026-07-16T12:56:57.952305Z | BM-011 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | 2 | 2 | 4 | 3 | 24938 | {'prompt_tokens': 2324, 'completion_tokens': 2861, 'total_tokens': 5185} | null |  |
| 2026-07-16T12:57:36.516319Z | BM-011 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 4 | 38530 | {'prompt_tokens': 5573, 'completion_tokens': 4355, 'total_tokens': 9928} | null |  |
| 2026-07-16T12:57:43.408194Z | BM-012 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 50% | 2 | null | 2 | 1 | 0 | 6844 | {'prompt_tokens': 454, 'completion_tokens': 512, 'total_tokens': 966} | null |  |
| 2026-07-16T12:58:04.456584Z | BM-012 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 21000 | {'prompt_tokens': 3367, 'completion_tokens': 2549, 'total_tokens': 5916} | null |  |
| 2026-07-16T12:58:38.593704Z | BM-012 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 34094 | {'prompt_tokens': 5375, 'completion_tokens': 3908, 'total_tokens': 9283} | null |  |
| 2026-07-16T12:58:49.138275Z | BM-013 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 10500 | {'prompt_tokens': 427, 'completion_tokens': 786, 'total_tokens': 1213} | null |  |
| 2026-07-16T12:59:22.405654Z | BM-013 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 3 | 33219 | {'prompt_tokens': 1366, 'completion_tokens': 3584, 'total_tokens': 4950} | null |  |
| 2026-07-16T13:00:01.505312Z | BM-013 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 5 | 4 | 39047 | {'prompt_tokens': 2852, 'completion_tokens': 4317, 'total_tokens': 7169} | null |  |
| 2026-07-16T13:00:08.605746Z | BM-014 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 33% | 2 | null | 3 | 1 | 0 | 7061 | {'prompt_tokens': 336, 'completion_tokens': 517, 'total_tokens': 853} | null |  |
| 2026-07-16T13:00:26.152173Z | BM-014 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 4 | 3 | 17500 | {'prompt_tokens': 2733, 'completion_tokens': 2409, 'total_tokens': 5142} | null |  |
| 2026-07-16T13:00:54.415519Z | BM-014 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 67% | 1 | null | 2 | 5 | 4 | 28219 | {'prompt_tokens': 3032, 'completion_tokens': 2490, 'total_tokens': 5522} | null |  |
| 2026-07-16T13:01:02.133978Z | BM-015 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 1 | 0 | 7670 | {'prompt_tokens': 473, 'completion_tokens': 608, 'total_tokens': 1081} | null |  |
| 2026-07-16T13:01:30.164348Z | BM-015 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 4 | 3 | 27985 | {'prompt_tokens': 2218, 'completion_tokens': 2612, 'total_tokens': 4830} | null |  |
| 2026-07-16T13:01:50.940282Z | BM-015 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 4 | 20717 | {'prompt_tokens': 3839, 'completion_tokens': 2422, 'total_tokens': 6261} | null |  |
| 2026-07-16T13:01:59.147771Z | BM-016 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 1 | 0 | 8155 | {'prompt_tokens': 458, 'completion_tokens': 532, 'total_tokens': 990} | null |  |
| 2026-07-16T13:02:27.968824Z | BM-016 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 4 | 3 | 28766 | {'prompt_tokens': 3521, 'completion_tokens': 2895, 'total_tokens': 6416} | null |  |
| 2026-07-16T13:03:13.024429Z | BM-016 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 25% | 3 | null | 3 | 5 | 4 | 44983 | {'prompt_tokens': 3764, 'completion_tokens': 4138, 'total_tokens': 7902} | null |  |
| 2026-07-16T13:03:23.524306Z | BM-017 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 10436 | {'prompt_tokens': 482, 'completion_tokens': 752, 'total_tokens': 1234} | null |  |
| 2026-07-16T13:03:59.869261Z | BM-017 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 36297 | {'prompt_tokens': 1568, 'completion_tokens': 3635, 'total_tokens': 5203} | null |  |
| 2026-07-16T13:04:40.451473Z | BM-017 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 40530 | {'prompt_tokens': 3383, 'completion_tokens': 4379, 'total_tokens': 7762} | null |  |
| 2026-07-16T13:04:49.963628Z | BM-018 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 1 | 0 | 9469 | {'prompt_tokens': 432, 'completion_tokens': 767, 'total_tokens': 1199} | null |  |
| 2026-07-16T13:05:41.438879Z | BM-018 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 4 | 3 | 34264 | {'prompt_tokens': 1376, 'completion_tokens': 3833, 'total_tokens': 5209} | null |  |
| 2026-07-16T13:06:11.988936Z | BM-018 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 30516 | {'prompt_tokens': 4828, 'completion_tokens': 4159, 'total_tokens': 8987} | null |  |
| 2026-07-16T13:06:19.713356Z | BM-019 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 1 | 0 | 7672 | {'prompt_tokens': 439, 'completion_tokens': 618, 'total_tokens': 1057} | null |  |
| 2026-07-16T13:06:41.568623Z | BM-019 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | 1 | 1 | 4 | 3 | 21797 | {'prompt_tokens': 3395, 'completion_tokens': 2625, 'total_tokens': 6020} | null |  |
| 2026-07-16T13:07:06.794312Z | BM-019 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | 0 | 0 | 5 | 4 | 25172 | {'prompt_tokens': 4547, 'completion_tokens': 3035, 'total_tokens': 7582} | null |  |
| 2026-07-16T13:07:18.358697Z | BM-020 | fast | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 75% | 1 | null | 1 | 1 | 0 | 11514 | {'prompt_tokens': 491, 'completion_tokens': 1031, 'total_tokens': 1522} | null |  |
| 2026-07-16T13:07:42.609938Z | BM-020 | standard | 1 | deepseek-v4-flash | {'lite': 'v1'} | False | 25% | 3 | null | 3 | 4 | 3 | 24186 | {'prompt_tokens': 3392, 'completion_tokens': 2927, 'total_tokens': 6319} | null |  |
| 2026-07-16T13:08:23.245600Z | BM-020 | risk | 1 | deepseek-v4-flash | {'lite': 'v1'} | True | 100% | 0 | null | 0 | 5 | 4 | 40577 | {'prompt_tokens': 4086, 'completion_tokens': 4420, 'total_tokens': 8506} | null |  |

Coverage and critical-risk metrics are deterministic corpus heuristics, not standalone quality conclusions.