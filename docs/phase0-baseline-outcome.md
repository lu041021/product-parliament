# Phase 0 Baseline Outcome

## Formal Status

**English:** `Phase 0 baseline established; legacy sequential Parliament failed acceptance; Phase 2/3 remediation authorized.`

**中文：**Phase 0 测量基线已经建立；旧的顺序执行 Parliament 未通过验收；Phase 2/3 已获授权作为整改工作继续。

| Item | Status |
| --- | --- |
| Phase 0 measurement infrastructure | Complete |
| Phase 0 legacy architecture quality gate | Failed |
| Phase 0 baseline | Frozen |
| Phase 2/3 remediation | Authorized |
| Phase 4 | Complete |

“基线已建立”不表示“Phase 0 Gate 已通过”。旧顺序 Parliament 的 Gate 保持失败，直到完成整改并以新的、可比的 benchmark campaign 验收。

## Fixed Configuration

| Setting | Value |
| --- | --- |
| Model | `deepseek-v4-flash` |
| Provider | DeepSeek |
| Temperature | `0.2` |
| Repetitions | `3` |
| Debate rounds | `1` |
| Corpus SHA256 | `78b88edadc30c845b6cf533f2a4657a83e9c6a97158a7fcd7e726e83bc814eb6` |
| Pricing effective date | `2026-07-12` |
| Evaluated modes | `direct`, `simple`, `compare`, `parliament`, `auto` |

## Frozen Phase 0E Runs

The following are the formal Phase 0E artifacts. They are historical evidence and remain immutable.

| Run | Artifact |
| --- | --- |
| Direct | [JSON](../backend/benchmark_output/phase0e_calibration_direct_20260713T182912Z/benchmark_20260713T183148974357Z_deepseek-v4-flash.json), [Markdown](../backend/benchmark_output/phase0e_calibration_direct_20260713T182912Z/benchmark_20260713T183148974357Z_deepseek-v4-flash.md) |
| Parliament 01 | [JSON](../backend/benchmark_output/phase0e_calibration_parliament_01_20260713T183304Z/benchmark_20260713T184348124825Z_deepseek-v4-flash.json), [Markdown](../backend/benchmark_output/phase0e_calibration_parliament_01_20260713T183304Z/benchmark_20260713T184348124825Z_deepseek-v4-flash.md) |
| Parliament 02 | [JSON](../backend/benchmark_output/phase0e_calibration_parliament_02_20260713T184812Z/benchmark_20260713T185939796328Z_deepseek-v4-flash.json), [Markdown](../backend/benchmark_output/phase0e_calibration_parliament_02_20260713T184812Z/benchmark_20260713T185939796328Z_deepseek-v4-flash.md) |
| Parliament 03 | [JSON](../backend/benchmark_output/phase0e_calibration_parliament_03_20260713T190025Z/benchmark_20260713T191019970209Z_deepseek-v4-flash.json), [Markdown](../backend/benchmark_output/phase0e_calibration_parliament_03_20260713T190025Z/benchmark_20260713T191019970209Z_deepseek-v4-flash.md) |

| Metric | Direct | Sequential Parliament |
| --- | ---: | ---: |
| Required coverage | 65/72 = 90.28% | 67/72 = 93.06% |
| Critical miss | 7/72 = 9.72% | 5/72 = 6.94% |
| P50 / P95 latency | 7422 / 13203ms | 97140 / 159405ms |
| Total cost | $0.00385672 | $0.05912676 |
| Cost multiple | n/a | 15.33x direct |
| Usage completeness | n/a | 100% |
| Execution error / timeout / validation error | n/a | 0 / 0 / 0 |

- Absolute coverage delta: **+2.78pp**.
- Headroom capture: **28.57%**.

## Scoring-Version Boundary

1. The formal Phase 0E artifacts used the previous scoring semantics.
2. Scorer v2 was implemented later. It allows coverage evidence only from `final_answer` and `next_steps`, supports Chinese synonyms, and excludes negative statements and `rejected_alternatives`.
3. Phase 0E coverage and critical-miss values are frozen historical baseline values. They must not be combined directly with future scorer v2 results.
4. After Phase 2/3, direct and parliament must both be rerun with scorer v2 to form a new comparable campaign.
5. Historical artifacts remain permanently preserved; no score is replayed into or written back to their JSON or Markdown files.

## Why The Legacy Architecture Failed

1. The two Solvers execute sequentially, causing Parliament P95 latency to exceed 150 seconds.
2. Planner, Solver, and Judge rely on free-text handoff, so critical constraints can be lost before the final decision.
3. Mandatory six-role Parliament requires roughly six LLM calls and costs about 15x direct.
4. The original absolute +10pp coverage gate has a ceiling problem when direct coverage is already about 90%.
5. `Parliament cost <=3x direct` conflicts with the fixed six-role, same-model topology.
6. Continued prompt tuning against BM-007/BM-019 creates benchmark-overfitting risk.
7. The observed failures are architecture evidence. The legacy architecture is not required to pass its Gate before remediation can start.

## Remediation Decision

1. Stop case-specific prompt tuning for the legacy sequential architecture.
2. Phase 2 is redefined as Phase 0 latency remediation: parallelize only the two dependency-free Solvers and preserve role semantics.
3. Phase 3 is redefined as Phase 0 quality and provenance remediation: add `claims`, `assumptions`, `tradeoffs`, `risks`, stable IDs, Judge citation chains, and Verifier source validation.
4. The legacy Phase 0 Gate remains failed until Phase 2/3 complete.
5. Phase 2/3 completion starts a new benchmark campaign.
6. New artifacts are stored alongside the frozen baseline; they never replace it.

## Acceptance After Remediation

### Mandatory Parliament For High Risk

- Usage completeness = 100%.
- Execution error rate = 0.
- Critical miss <=5%.
- Parliament coverage > direct.
- Headroom capture >=50%.
- P95 <=150000ms.
- Structured citation completeness = 100%.

### Product Auto Mode

- Use the complete corpus.
- Average cost <=3x direct.
- Critical miss no higher than direct.
- Execution error rate = 0.
- Low-risk work prefers direct/simple.
- Only high-risk work enters parliament.

`<=3x` applies to product `auto` mode. Fixed mandatory six-role Parliament continues to record cost completely, but its cost multiple is an observation rather than an acceptance requirement.

## Prohibited Actions

- Do not delete historical artifacts.
- Do not modify historical JSON or Markdown.
- Do not mix scorer v1 and scorer v2 results.
- Do not replace failed samples with successful retries.
- Do not change the corpus to pass a Gate.
- Do not add business-specific branches for individual benchmark cases.

## Required Order

1. Freeze the Phase 0 baseline outcome.
2. Phase 2 dual-Solver parallelization.
3. Phase 3 structured argumentation and stable citations.
4. Critic-context A/B test.
5. Auto-mode cost governance.
6. New scorer v2 benchmark campaign.
7. Independent holdout acceptance.

## Key Commits

| Commit | Purpose |
| --- | --- |
| `f10b54f2` | Attempt usage and failure scoring |
| `c605d206` | Verifier timeout and score replay |
| `bf140f67` | Verifier remaining-budget behavior |
| `03527f2f` | Scorer v2 |
| `6a299ebd` | Planner constraint handoff |
| `26d3d8aa` | Solver brevity |
| `2f51ef0a` | Benchmark checkpoint/resume |
| `a25ccd68` | Planner JSON retry |
| `53f91c42` | Judge JSON token-truncation fix |
| `13f5c610` | Constraint dispositions |
