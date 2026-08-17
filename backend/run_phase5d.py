"""Phase 5D: 6 high-risk cases × 3 reps with current implementation."""
import json, sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')

from benchmarks.runner import run_benchmark
from benchmarks.scoring import score_case

OUTPUT_DIR = Path("benchmark_output/phase5d-current-v2.2")
PRICING_FILE = Path("benchmarks/pricing.deepseek-v4-flash.json")
CASE_IDS = ["BM-015", "BM-016", "BM-017", "BM-018", "BM-019", "BM-020"]

if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pricing = PRICING_FILE if PRICING_FILE.exists() else None

    print(f"Running Phase 5D: {CASE_IDS} × 3 reps")
    result = run_benchmark(
        modes=["parliament"],
        case_ids=CASE_IDS,
        repetitions=3,
        output_dir=OUTPUT_DIR,
        pricing_file=pricing,
    )
    print("Done.")
