"""Rescore all stored artifacts with scorer v2.2. Read-only on originals."""
import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding='utf-8')

from benchmarks.scoring import score_case, score_error_case

BASE = Path("C:/Users/wulu/Desktop/Product Parliament/backend/benchmark_output")
STEP5B = Path("C:/Users/wulu/Desktop/Product Parliament/backend/benchmarks/diagnostic-step5b")
CORPUS_PATH = Path("C:/Users/wulu/Desktop/Product Parliament/backend/benchmarks/corpus.json")
corpus_raw = json.loads(CORPUS_PATH.read_text(encoding='utf-8'))
CORPUS = {c['id']: c for c in corpus_raw}

# Artifact groups to rescore
GROUPS = {
    "parliament-18": [BASE / "phase3-stage2-high-risk" / "benchmark_20260714T164227543072Z_deepseek-v4-flash.json"],
    "direct-6":      [BASE / "phase3-direct-baseline-scorer-v2" / "benchmark_20260714T170625939501Z_deepseek-v4-flash.json"],
    "step4-bm017x3": [BASE / "step4-bm017-3rep" / "benchmark_20260714T184853167453Z_deepseek-v4-flash.json"],
    "step4-bm018x3": [BASE / "step4-bm018-3rep" / "benchmark_20260714T185550726478Z_deepseek-v4-flash.json"],
    "step4-bm020x3": [BASE / "step4-bm020-3rep" / "benchmark_20260714T190219325679Z_deepseek-v4-flash.json"],
    "step5b-bm017x1":[STEP5B / "bm017x1" / "benchmark_20260714T204618653729Z_deepseek-v4-flash.json"],
    "step5b-bm018x1":[STEP5B / "bm018x1" / "benchmark_20260714T204805802214Z_deepseek-v4-flash.json"],
    "step5b-bm020x3":[STEP5B / "bm020x3" / "benchmark_20260714T204432320193Z_deepseek-v4-flash.json"],
}

def rescore_file(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding='utf-8'))
    recs = data.get('terminal_records') or data.get('details', [])
    results = []
    for rec in recs:
        case = CORPUS.get(rec['case_id'])
        if case is None:
            continue
        result_data = rec.get('result', {})
        old_score = rec.get('score', {})
        error = rec.get('error')
        lms = rec.get('latency_ms', 0)
        if error:
            new_sc = score_error_case(case, rec.get('mode','parliament'), error, latency_ms=lms)
        else:
            new_sc = score_case(case, result_data, mode=rec.get('mode','parliament'), latency_ms=lms)
        results.append({
            'case_id': rec['case_id'],
            'rep': rec.get('repetition', 1),
            'mode': rec.get('mode'),
            'exec_error': bool(rec.get('error')),
            'latency_ms': rec.get('latency_ms'),
            'old_coverage': old_score.get('coverage_rate', 0),
            'new_coverage': new_sc.coverage_rate,
            'old_must_fix': old_score.get('must_fix_count', 0),
            'new_must_fix': new_sc.must_fix_count,
            'new_version': new_sc.score_version,
            'structural_errors': rec.get('result', {}).get('structural_errors', []),
        })
    return results

all_results = {}
for label, paths in GROUPS.items():
    group_recs = []
    for p in paths:
        if p.exists():
            group_recs.extend(rescore_file(p))
        else:
            print(f"MISSING: {p}")
    all_results[label] = group_recs

# ── Report ──────────────────────────────────────────────────────────────────

def stats(recs, label, exclude_errors=False):
    subset = [r for r in recs if not r['exec_error']] if exclude_errors else recs
    if not subset:
        return None
    old_avg = sum(r['old_coverage'] for r in subset) / len(subset)
    new_avg = sum(r['new_coverage'] for r in subset) / len(subset)
    old_mf  = sum(r['old_must_fix'] for r in subset)
    new_mf  = sum(r['new_must_fix'] for r in subset)
    n_err   = sum(1 for r in recs if r['exec_error'])
    n_serr  = sum(1 for r in subset if r['structural_errors'])
    latencies = sorted(r['latency_ms'] for r in subset if r['latency_ms'])
    p95 = latencies[int(len(latencies)*0.95)] if latencies else None
    return {
        'label': label,
        'n_total': len(recs),
        'n_valid': len(subset),
        'n_exec_error': n_err,
        'n_structural_errors': n_serr,
        'old_avg_cov': round(old_avg, 4),
        'new_avg_cov': round(new_avg, 4),
        'delta_cov': round(new_avg - old_avg, 4),
        'old_must_fix': old_mf,
        'new_must_fix': new_mf,
        'p95_ms': p95,
    }

print("\n" + "="*80)
print("SCORER v2.2 RESCORE REPORT")
print("="*80)

# Per-group summary
for label, recs in all_results.items():
    s = stats(recs, label)
    if s:
        print(f"\n[{label}]  n={s['n_total']}  exec_errors={s['n_exec_error']}  serr={s['n_structural_errors']}")
        print(f"  coverage:  old={s['old_avg_cov']}  new={s['new_avg_cov']}  delta={s['delta_cov']:+.4f}")
        print(f"  must_fix:  old={s['old_must_fix']}  new={s['new_must_fix']}")
        print(f"  p95_ms:    {s['p95_ms']}")

# Parliament vs Direct comparison
parl = all_results['parliament-18']
direct = all_results['direct-6']

print("\n" + "─"*60)
print("PARLIAMENT vs DIRECT (full runs)")
ps = stats(parl, 'parliament', exclude_errors=False)
ds = stats(direct, 'direct', exclude_errors=False)
print(f"  parliament avg_cov: old={ps['old_avg_cov']} new={ps['new_avg_cov']} delta={ps['delta_cov']:+.4f}")
print(f"  direct     avg_cov: old={ds['old_avg_cov']} new={ds['new_avg_cov']} delta={ds['delta_cov']:+.4f}")
parl_new = ps['new_avg_cov']
direct_new = ds['new_avg_cov']
print(f"  coverage_improvement (parl-direct): old={round(ps['old_avg_cov']-ds['old_avg_cov'],4):+.4f}  new={round(parl_new-direct_new,4):+.4f}")

print("\n─"*60 if False else "\n" + "─"*60)
print("PARLIAMENT vs DIRECT (valid runs, excl exec_error)")
ps2 = stats(parl, 'parliament', exclude_errors=True)
ds2 = stats(direct, 'direct', exclude_errors=True)
print(f"  parliament avg_cov: old={ps2['old_avg_cov']} new={ps2['new_avg_cov']} delta={ps2['delta_cov']:+.4f}")
print(f"  direct     avg_cov: old={ds2['old_avg_cov']} new={ds2['new_avg_cov']} delta={ds2['delta_cov']:+.4f}")
print(f"  coverage_improvement (parl-direct): old={round(ps2['old_avg_cov']-ds2['old_avg_cov'],4):+.4f}  new={round(ps2['new_avg_cov']-ds2['new_avg_cov'],4):+.4f}")

# BM-020 detail
print("\n" + "─"*60)
print("BM-020 per-rep detail (step4 x3 + step5b x3)")
bm020_recs = all_results['step4-bm020x3'] + all_results['step5b-bm020x3']
for r in bm020_recs:
    tag = 'step4' if r in all_results['step4-bm020x3'] else 'step5b'
    print(f"  [{tag}] rep={r['rep']} old={r['old_coverage']} new={r['new_coverage']} err={r['exec_error']}")

# False positive check on direct baseline
print("\n" + "─"*60)
print("DIRECT BASELINE: any coverage change?")
for r in direct:
    if r['old_coverage'] != r['new_coverage']:
        print(f"  CHANGED: {r['case_id']} rep={r['rep']} old={r['old_coverage']} new={r['new_coverage']}")
if all(r['old_coverage'] == r['new_coverage'] for r in direct):
    print("  No change — no false positives introduced in direct baseline.")

# Gate assessment
print("\n" + "="*60)
print("GATE ASSESSMENT (v2.2)")
parl_valid = [r for r in parl if not r['exec_error']]
direct_valid = [r for r in direct if not r['exec_error']]
cov_imp = (sum(r['new_coverage'] for r in parl_valid)/len(parl_valid) if parl_valid else 0) - \
          (sum(r['new_coverage'] for r in direct_valid)/len(direct_valid) if direct_valid else 1)
exec_err_rate = sum(1 for r in parl if r['exec_error']) / len(parl) if parl else 0
must_fix_total = sum(r['new_must_fix'] for r in parl)
latencies = sorted(r['latency_ms'] for r in parl_valid if r['latency_ms'])
p95_ms = latencies[int(len(latencies)*0.95)] if latencies else None

print(f"  coverage_improvement (excl errors): {cov_imp:+.4f}  threshold: >0  {'PASS' if cov_imp>0 else 'BLOCK'}")
print(f"  exec_error_rate:     {exec_err_rate:.3f}   threshold: <0.05  {'PASS' if exec_err_rate<0.05 else 'BLOCK'}")
print(f"  must_fix_total:      {must_fix_total}              threshold: 0  {'PASS' if must_fix_total==0 else 'BLOCK'}")
print(f"  p95_latency_ms:      {p95_ms}    threshold: <150000  {'PASS' if p95_ms and p95_ms<150000 else 'BLOCK/UNKNOWN'}")
print()
