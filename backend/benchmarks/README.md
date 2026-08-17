# Agent Parliament Benchmark

`benchmark_corpus_v1.json` assembles 30 unique cases:

- 20 base product and engineering cases
- 8 high-risk discriminating cases
- 2 supplemental high-risk cases

The target profile compares these modes on the same cases:

- `deepseek_single`: one direct DeepSeek completion
- `gpt_single`: one direct GPT completion
- `parliament_one_round`: the six-role Parliament protocol with one round
- `parliament_auto`: `auto` routing with at most two rounds

The target profile requires both providers. Configure them explicitly before running:

```text
LLM_PROVIDER_DEEPSEEK_API_KEY=...
LLM_PROVIDER_DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
LLM_PROVIDER_OPENAI_API_KEY=...
LLM_PROVIDER_OPENAI_BASE_URL=https://www.right.codes/codex/v1
```

Run from `backend` with a pricing file that contains both `deepseek-v4-flash` and
`gpt-5.4-mini` entries:

```text
.venv/Scripts/python.exe -m benchmarks.runner --profile target-v1 --repetitions 3 --output-dir benchmark_output/target-v1 --pricing-file path/to/pricing-with-both-models.json
```

The JSON and Markdown reports include structured-output success, high-risk coverage,
critical-miss rate, P95 latency, token/cost measurements, and round-trip details.
`win_tie_rate` is a deterministic per-case comparison against the better single-model
score using success, critical misses, coverage, and must-fix count. It is not a
replacement for the separate blind-review workflow in `blind_review.py`.

The acceptance thresholds are encoded in `runner.py`: structured success at least
98%, high-risk coverage improvement at least 10 percentage points over the best
single model, critical miss rate at most 5%, ordinary one-round P95 at most 90 seconds,
one-round cost at most 6x the quality-best single baseline (coverage first, cost as a tie-break), and automatic win/tie rate at
least 80%. Missing provider credentials, token usage, pricing, or incomplete records
block the gate instead of being treated as a pass.

## Same-model product comparison

The product decision experiment uses one configured model and the same corpus, input,
contextual memory, evidence pack, temperature, and repetition plan across:

- `direct`: one primary model call with the unified-output adapter
- `fast`: bounded fast Parliament path
- `standard`: bounded standard Parliament path
- `risk`: bounded risk Parliament path

Run at least three repetitions in an isolated output directory:

```text
.venv/Scripts/python.exe -m benchmarks.runner --modes direct fast standard risk --repetitions 3 --output-dir benchmark_output/same-model-v1 --pricing-file path/to/pricing-for-the-configured-model.json --allow-external
```

`--allow-external` is an explicit operator confirmation. Do not pass it until API
balance, rate limits, and the exact model pricing have been checked.

The runner writes every case and repetition, including failed records, to JSON and
Markdown. It records structured success, content score, critical misses, needs-review,
timeout/JSON/budget/degraded classifications, calls, retries, token usage and cost.
The same-model decision gate keeps `direct` as the default unless a bounded mode passes
its quality and efficiency evidence thresholds.

Generate an anonymous review package after the benchmark completes. The package command
requires at least 10 cases and keeps the answer key separate:

```text
.venv/Scripts/python.exe -m benchmarks.blind_review package --benchmark-json path/to/benchmark.json --corpus-file benchmarks/benchmark_corpus_v1.json --output-dir benchmark_output/same-model-v1/blind-review --seed 20260717 --modes direct fast standard risk --min-cases 10
```

The generated review template reports `human_evaluation: pending` until a human fills
the five 1-5 dimensions. Automatic scorer results and anonymous human review must not be
presented as proof that Parliament is better than direct.
