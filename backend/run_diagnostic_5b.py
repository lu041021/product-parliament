"""Step 5B diagnostic: BM-020×3 + BM-017×1 + BM-018×1"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from benchmarks.runner import run_benchmark
from benchmarks.scoring import score_case

OUTPUT_BASE = Path(__file__).parent / "benchmarks" / "diagnostic-step5b"
PRICING_FILE = Path(__file__).parent / "benchmarks" / "pricing.deepseek-v4-flash.json"

def run_set(label: str, case_ids: list[str], reps: int) -> dict:
    out_dir = OUTPUT_BASE / label
    pricing = PRICING_FILE if PRICING_FILE.exists() else None
    result = run_benchmark(
        modes=["parliament"],
        case_ids=case_ids,
        repetitions=reps,
        output_dir=out_dir,
        pricing_file=pricing,
    )
    return result

def extract_diagnostics(result: dict) -> None:
    for rec in result.get("records", []):
        cid = rec["case_id"]
        rep = rec["repetition"]
        err = rec.get("error")
        score = rec.get("score", {})
        trace = rec.get("trace", {})
        result_data = rec.get("result", {})

        print(f"\n{'='*60}")
        print(f"[{cid}] rep={rep}")
        print(f"  exec_error: {err}")
        print(f"  latency_ms: {rec.get('latency_ms')}")
        print(f"  coverage: {score.get('coverage_rate')}")
        print(f"  critical_miss: {score.get('critical_miss')}")
        print(f"  must_fix_count: {score.get('must_fix_count')}")
        print(f"  bundle_errors: {result_data.get('structural_errors', [])}")
        print(f"  retry_attempts: {rec.get('retry_attempts', 0)}")

        # PC-* decisions
        judge_raw = trace.get("judge", {})
        decisions = judge_raw.get("decisions", [])
        print(f"  decisions ({len(decisions)}):")
        for d in decisions:
            cids_list = d.get("constraint_ids", [])
            print(f"    {d.get('decision_id','?')} cids={cids_list} action={str(d.get('action',''))[:120]}")

        # FA + NS evidence
        fa = result_data.get("final_answer", "")
        ns = result_data.get("next_steps", [])
        print(f"  FA snippet: {fa[:300]!r}")
        print(f"  NS[0:3]: {ns[:3]}")

        # group coverage detail
        scoring_diag = score.get("scoring_diagnostics", {})
        for gidx, ginfo in enumerate(scoring_diag.get("groups", [])):
            matched = ginfo.get("matched")
            print(f"  group[{gidx}] matched={matched} anchors={ginfo.get('anchors_hit',[])}")

if __name__ == "__main__":
    OUTPUT_BASE.mkdir(parents=True, exist_ok=True)

    print("\n### BM-020 × 3 ###")
    r020 = run_set("bm020x3", ["BM-020"], 3)
    extract_diagnostics(r020)

    print("\n### BM-017 × 1 ###")
    r017 = run_set("bm017x1", ["BM-017"], 1)
    extract_diagnostics(r017)

    print("\n### BM-018 × 1 ###")
    r018 = run_set("bm018x1", ["BM-018"], 1)
    extract_diagnostics(r018)

    print("\n\n### SUMMARY ###")
    for label, result in [("BM-020×3", r020), ("BM-017×1", r017), ("BM-018×1", r018)]:
        recs = result.get("records", [])
        coverages = [r["score"].get("coverage_rate", 0) for r in recs if not r.get("error")]
        errors = [r["case_id"] + f"/rep{r['repetition']}" for r in recs if r.get("error")]
        avg_cov = sum(coverages) / len(coverages) if coverages else 0
        print(f"{label}: avg_coverage={avg_cov:.3f} errors={errors}")
