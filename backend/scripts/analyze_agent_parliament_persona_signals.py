"""只读统计脚本：汇总历史库中真实 Agent Parliament 样本的 PR5-0 埋点信号分布。

用法：
    cd backend
    python scripts/analyze_agent_parliament_persona_signals.py [数据库路径，默认 data/product_parliament.sqlite3]

只读 SQLite + JSON，不写数据库，不修改任何数据，无新增依赖（仅用标准库）。
"""
from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path

PR5_FIELDS = (
    "solver_similarity_signal",
    "solver_similarity_reason",
    "persona_diversity_candidate",
    "persona_diversity_reason",
)


def _load_agent_parliament_records(db_path: Path) -> list[dict]:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT id, created_at, structured_data FROM history_records WHERE type = 'product_decision'"
        ).fetchall()
    finally:
        conn.close()

    records = []
    for row in rows:
        try:
            sd = json.loads(row["structured_data"])
        except json.JSONDecodeError:
            continue
        if not isinstance(sd, dict) or sd.get("kind") != "agent_parliament":
            continue
        response = sd.get("response", {})
        if not isinstance(response, dict):
            continue
        records.append(
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "response": response,
            }
        )
    return records


def main() -> None:
    db_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/product_parliament.sqlite3")
    if not db_path.exists():
        print(f"数据库不存在：{db_path}")
        return

    records = _load_agent_parliament_records(db_path)
    total = len(records)
    with_pr5 = [r for r in records if all(f in r["response"].get("trace", {}) for f in PR5_FIELDS)]

    print(f"真实 Agent Parliament 样本总数: {total}")
    print(f"带 PR5-0 埋点字段样本数: {len(with_pr5)}")
    if records:
        created_ats = sorted(r["created_at"] for r in records)
        print(f"时间范围: {created_ats[0]} ~ {created_ats[-1]}")

    if not with_pr5:
        print("\n无带埋点字段的样本，无法进一步统计分布。")
        return

    similarity_counter = Counter()
    candidate_counter = Counter()
    disagreement_counter = Counter()
    sycophancy_counter = Counter()
    cross_similarity_by_candidate: dict[bool, Counter] = {True: Counter(), False: Counter()}

    for r in with_pr5:
        trace = r["response"]["trace"]
        debate = r["response"].get("debate_trace", {}) or {}
        critic = debate.get("critic", {}) or {}

        signal = trace.get("solver_similarity_signal")
        candidate = trace.get("persona_diversity_candidate")
        similarity_counter[signal] += 1
        candidate_counter[bool(candidate)] += 1
        cross_similarity_by_candidate[bool(candidate)][signal] += 1

        if "substantive_disagreement" in critic:
            disagreement_counter[bool(critic.get("substantive_disagreement"))] += 1
        if "sycophancy_flag" in critic:
            sycophancy_counter[critic.get("sycophancy_flag")] += 1

    print("\n--- similarity_signal 分布 ---")
    for signal in ("distinct", "close", "near_duplicate"):
        n = similarity_counter.get(signal, 0)
        print(f"  {signal}: {n} ({n / len(with_pr5):.0%})")

    print("\n--- persona_diversity_candidate 分布 ---")
    for flag in (True, False):
        n = candidate_counter.get(flag, 0)
        print(f"  {flag}: {n} ({n / len(with_pr5):.0%})")

    if disagreement_counter:
        print("\n--- critic.substantive_disagreement 分布（仅 parliament 模式有该字段）---")
        for flag, n in disagreement_counter.items():
            print(f"  {flag}: {n}")

    if sycophancy_counter:
        print("\n--- critic.sycophancy_flag 分布（仅 parliament 模式有该字段）---")
        for flag, n in sycophancy_counter.items():
            print(f"  {flag}: {n}")

    print("\n--- 交叉统计：persona_diversity_candidate x similarity_signal ---")
    for flag in (True, False):
        counter = cross_similarity_by_candidate[flag]
        print(f"  candidate={flag}: {dict(counter)}")

    print("\n--- 逐条样本 ---")
    for r in with_pr5:
        trace = r["response"]["trace"]
        print(
            f"  {r['id'][:8]}  {r['created_at']}  mode={trace.get('selected_mode')}  "
            f"similarity={trace.get('solver_similarity_signal')}  candidate={trace.get('persona_diversity_candidate')}"
        )


if __name__ == "__main__":
    main()
