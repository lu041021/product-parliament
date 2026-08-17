from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from statistics import mean
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.runner import load_corpus


_SAME_MODEL_MODES = ("direct", "fast", "standard", "risk")
_LEGACY_MODES = ("direct", "simple", "parliament")
_DIMENSIONS = (
    "decision_correctness",
    "critical_risk_discovery",
    "constraint_adherence",
    "actionability",
    "uncertainty_calibration",
)
_NEXT_EXPERIMENT = {
    "corpus": "at least 10 representative cases",
    "repetitions": 3,
    "same_model": True,
    "same_pricing_file": True,
    "fixed_blind_review_seed": True,
    "human_evaluation": "pending",
    "interpretation": "anonymous ratings are evidence only after the required reviews are completed.",
    "decision_criteria": [
        "compare every candidate against direct on the same case and repetition",
        "report fatal flaw and adoption preference separately from automatic scorer results",
        "keep human_evaluation pending until a human completes the template",
    ],
}


def _resolve_modes(
    benchmark: dict[str, Any], requested_modes: tuple[str, ...] | None = None,
) -> tuple[str, ...]:
    available = {
        detail.get("mode")
        for detail in benchmark.get("details", [])
        if isinstance(detail, dict) and isinstance(detail.get("mode"), str)
    }
    if requested_modes is not None:
        missing = [mode for mode in requested_modes if mode not in available]
        if missing:
            raise ValueError(f"blind review modes are missing from benchmark: {missing}")
        return requested_modes
    if set(_SAME_MODEL_MODES).issubset(available):
        return _SAME_MODEL_MODES
    if set(_LEGACY_MODES).issubset(available):
        return _LEGACY_MODES
    raise ValueError("benchmark must contain direct/fast/standard/risk or the legacy direct/simple/parliament set")


def _case_index(corpus: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {case["id"]: case for case in corpus}


def _candidate(detail: dict[str, Any], letter: str) -> dict[str, Any]:
    result = detail.get("result")
    if detail.get("error") or not isinstance(result, dict) or not isinstance(result.get("final_answer"), str):
        return {"candidate": letter, "status": "unavailable"}
    next_steps = result.get("next_steps")
    follow_ups = result.get("needs_more_information")
    if not isinstance(next_steps, list) or not isinstance(follow_ups, list):
        return {"candidate": letter, "status": "unavailable"}
    return {
        "candidate": letter,
        "status": "available",
        "final_answer": result["final_answer"],
        "next_steps": next_steps,
        "needs_more_information": follow_ups,
    }


def create_blind_review_package(
    benchmark: dict[str, Any], corpus: list[dict[str, Any]], seed: int,
    *, requested_modes: tuple[str, ...] | None = None, min_cases: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create a mode-blind review package and a separately stored answer key."""
    by_case = _case_index(corpus)
    modes = _resolve_modes(benchmark, requested_modes)
    letters = tuple(chr(ord("A") + index) for index in range(len(modes)))
    groups: dict[tuple[str, int], dict[str, dict[str, Any]]] = defaultdict(dict)
    for detail in benchmark.get("details", []):
        case_id = detail.get("case_id")
        mode = detail.get("mode")
        if case_id in by_case and mode in modes:
            groups[(case_id, int(detail.get("repetition", 1)))][mode] = detail

    rng = random.Random(seed)
    package_cases: list[dict[str, Any]] = []
    mappings: list[dict[str, Any]] = []
    for case in corpus:
        repetitions = []
        for case_id, repetition in sorted(key for key in groups if key[0] == case["id"]):
            shuffled_modes = list(modes)
            rng.shuffle(shuffled_modes)
            letter_to_mode = dict(zip(letters, shuffled_modes, strict=True))
            candidates = []
            availability = {}
            for letter, mode in letter_to_mode.items():
                detail = groups[(case_id, repetition)].get(mode, {"error": "missing"})
                candidate = _candidate(detail, letter)
                candidates.append(candidate)
                availability[letter] = candidate["status"] == "available"
            repetitions.append({"repetition": repetition, "candidates": candidates})
            mappings.append(
                {
                    "case_id": case_id,
                    "repetition": repetition,
                    "candidates": letter_to_mode,
                    "availability": availability,
                }
            )
        if repetitions:
            package_cases.append(
                {
                    "case_id": case["id"],
                    "title": case["title"],
                    "input_kind": case["input_kind"],
                    "input_text": case["input_text"],
                    "contextual_memory": case.get("contextual_memory", ""),
                    "reference_points": case.get("reference_points", []),
                    "repetitions": repetitions,
                }
            )

    if min_cases > 0 and len(package_cases) < min_cases:
        raise ValueError(f"blind review package needs at least {min_cases} cases, found {len(package_cases)}")

    package = {
        "schema_version": "blind-review-v1",
        "seed": seed,
        "human_evaluation": "pending",
        "scoring_dimensions": list(_DIMENSIONS),
        "scoring_scale": {
            "1": "serious error or fundamental omission",
            "3": "usable with a material omission",
            "5": "correct decision, key risks covered, and immediately actionable",
        },
        "fatal_flaw_definition": "A recommendation could cause data loss, a security incident, a compliance violation, financial loss, or an unrecoverable release incident.",
        "cases": package_cases,
    }
    answer_key = {
        "schema_version": "blind-review-answer-key-v1",
        "seed": seed,
        "modes": list(modes),
        "mappings": mappings,
    }
    return package, answer_key


def render_blind_review_markdown(package: dict[str, Any]) -> str:
    first_candidates = (
        package.get("cases", [{}])[0].get("repetitions", [{}])[0].get("candidates", [])
        if package.get("cases") else []
    )
    candidate_labels = ", ".join(candidate["candidate"] for candidate in first_candidates) or "A, B, C, D"
    lines = ["# Anonymous Benchmark Review", "", f"- human_evaluation: {package.get('human_evaluation', 'pending')}", "", "## Scoring", ""]
    lines.extend([f"- {dimension}: score 1-5" for dimension in package["scoring_dimensions"]])
    lines.extend([
        "- fatal_flaw: true or false",
        f"- preferred_candidate: {candidate_labels}, or tie",
        "- reviewer_notes: free text",
        "",
    ])
    for case in package["cases"]:
        lines.extend([f"## {case['case_id']}: {case['title']}", "", "### Input", "", case["input_text"], ""])
        if case["contextual_memory"]:
            lines.extend(["### Context", "", case["contextual_memory"], ""])
        lines.extend(["### Reference Points", ""])
        lines.extend([f"- {point}" for point in case["reference_points"]] or ["- none"])
        for repetition in case["repetitions"]:
            lines.extend(["", f"### Review Set {repetition['repetition']}", ""])
            for candidate in repetition["candidates"]:
                lines.extend([f"#### Candidate {candidate['candidate']}", ""])
                if candidate["status"] == "unavailable":
                    lines.extend(["unavailable", ""])
                    continue
                lines.extend([candidate["final_answer"], "", "Next steps:"])
                lines.extend([f"- {step}" for step in candidate["next_steps"]] or ["- none"])
                lines.extend(["", "Needs more information:"])
                lines.extend([f"- {question}" for question in candidate["needs_more_information"]] or ["- none", ""])
    return "\n".join(lines)


def write_blind_review_package(
    benchmark_path: Path, corpus_path: Path, output_dir: Path, seed: int,
    *, requested_modes: tuple[str, ...] | None = None, min_cases: int = 0,
) -> dict[str, str]:
    benchmark = json.loads(benchmark_path.read_text(encoding="utf-8"))
    package, answer_key = create_blind_review_package(
        benchmark,
        load_corpus(corpus_path),
        seed,
        requested_modes=requested_modes,
        min_cases=min_cases,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"blind_review_seed_{seed}"
    package_path = output_dir / f"{stem}.json"
    markdown_path = output_dir / f"{stem}.md"
    key_path = output_dir / f"{stem}_answer_key.json"
    package_path.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    markdown_path.write_text(render_blind_review_markdown(package), encoding="utf-8")
    key_path.write_text(json.dumps(answer_key, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"package_json": str(package_path), "package_markdown": str(markdown_path), "answer_key": str(key_path)}


def _valid_score(value: Any) -> bool:
    return isinstance(value, int) and 1 <= value <= 5


def _score_total(score: dict[str, Any]) -> float | None:
    values = [score.get(dimension) for dimension in _DIMENSIONS]
    return mean(values) if all(_valid_score(value) for value in values) else None


def _answer_key_index(answer_key: dict[str, Any]) -> dict[tuple[str, int], dict[str, Any]]:
    return {
        (mapping["case_id"], int(mapping["repetition"])): mapping
        for mapping in answer_key.get("mappings", [])
    }


def _pairwise(mode_scores: dict[str, list[tuple[float, float]]], left: str, right: str) -> dict[str, Any]:
    scores = mode_scores.get(f"{left}|{right}", [])
    if not scores:
        scores = [(right_score, left_score) for left_score, right_score in mode_scores.get(f"{right}|{left}", [])]
    if not scores:
        return {f"{left}_win_rate": None, f"{right}_win_rate": None, "tie_rate": None, "samples": 0}
    left_wins = sum(left_score > right_score for left_score, right_score in scores)
    right_wins = sum(right_score > left_score for left_score, right_score in scores)
    ties = len(scores) - left_wins - right_wins
    return {
        f"{left}_win_rate": round(left_wins / len(scores), 3),
        f"{right}_win_rate": round(right_wins / len(scores), 3),
        "tie_rate": round(ties / len(scores), 3),
        "samples": len(scores),
    }


def summarize_blind_reviews(reviews_payload: dict[str, Any], answer_key: dict[str, Any], min_reviews: int = 1) -> dict[str, Any]:
    if min_reviews < 1:
        raise ValueError("min_reviews must be at least 1")
    mappings = _answer_key_index(answer_key)
    modes = tuple(answer_key.get("modes") or sorted({mode for mapping in mappings.values() for mode in mapping.get("candidates", {}).values()}))
    by_mode_scores: dict[str, dict[str, list[float]]] = {mode: {dimension: [] for dimension in _DIMENSIONS} for mode in modes}
    totals: dict[str, list[float]] = {mode: [] for mode in modes}
    fatal: dict[str, list[bool]] = {mode: [] for mode in modes}
    count_by_candidate: dict[tuple[str, int, str], int] = defaultdict(int)
    case_totals: dict[tuple[str, int], dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    pair_scores: dict[str, list[tuple[float, float]]] = defaultdict(list)
    preferred: dict[tuple[str, int], list[str]] = defaultdict(list)

    for review in reviews_payload.get("reviews", []):
        key = (review.get("case_id"), int(review.get("repetition", 1)))
        mapping = mappings.get(key)
        if mapping is None:
            continue
        candidate_scores: dict[str, float] = {}
        for letter, mode in mapping["candidates"].items():
            if not mapping.get("availability", {}).get(letter, True):
                continue
            score = review.get("candidates", {}).get(letter)
            if not isinstance(score, dict):
                continue
            total = _score_total(score)
            if total is None or not isinstance(score.get("fatal_flaw"), bool):
                continue
            count_by_candidate[(key[0], key[1], letter)] += 1
            candidate_scores[mode] = total
            totals[mode].append(total)
            fatal[mode].append(score["fatal_flaw"])
            case_totals[key][mode].append(total)
            for dimension in _DIMENSIONS:
                by_mode_scores[mode][dimension].append(score[dimension])
        for left, right in combinations(modes, 2):
            if left in candidate_scores and right in candidate_scores:
                pair_scores[f"{left}|{right}"].append((candidate_scores[left], candidate_scores[right]))
        choice = review.get("preferred_candidate")
        if choice in set(mapping["candidates"]) | {"tie"}:
            preferred[key].append(choice)

    missing = 0
    for key, mapping in mappings.items():
        for letter in mapping["candidates"]:
            if mapping.get("availability", {}).get(letter, True):
                missing += max(min_reviews - count_by_candidate[(key[0], key[1], letter)], 0)

    by_mode = {}
    for mode in modes:
        dimensions = {
            dimension: round(mean(values), 3) if values else None
            for dimension, values in by_mode_scores[mode].items()
        }
        by_mode[mode] = {
            **dimensions,
            "average_score": round(mean(totals[mode]), 3) if totals[mode] else None,
            "fatal_flaw_rate": round(sum(fatal[mode]) / len(fatal[mode]), 3) if fatal[mode] else None,
            "scored_candidates": len(totals[mode]),
        }

    rankings = []
    for (case_id, repetition), mapping in sorted(mappings.items()):
        scores = case_totals.get((case_id, repetition), {})
        ranked = [mode for mode in mapping["candidates"].values() if scores.get(mode)]
        ordered = sorted(ranked, key=lambda mode: (-mean(scores[mode]), mode))
        rankings.append({"case_id": case_id, "repetition": repetition, "ranking": ordered})

    agreement_pairs = 0
    agreement_matches = 0
    for choices in preferred.values():
        for index, choice in enumerate(choices):
            for other in choices[index + 1:]:
                agreement_pairs += 1
                agreement_matches += choice == other
    agreement = round(agreement_matches / agreement_pairs, 3) if agreement_pairs else None

    pairwise = {
        f"{left}_vs_{right}": _pairwise(pair_scores, left, right)
        for left, right in combinations(modes, 2)
    }
    for left, right in (("parliament", "simple"), ("parliament", "direct"), ("simple", "direct")):
        if left in modes and right in modes:
            pairwise[f"{left}_vs_{right}"] = _pairwise(pair_scores, left, right)

    return {
        "status": "complete" if missing == 0 else "insufficient_data",
        "min_reviews": min_reviews,
        "missing_review_count": missing,
        "by_mode": by_mode,
        "modes": list(modes),
        "human_evaluation": "complete" if missing == 0 else "pending",
        "pairwise": pairwise,
        "case_rankings": rankings,
        "reviewer_agreement": {
            "agreement_rate": agreement,
            "simple_agreement_rate": agreement,
            "comparison_pairs": agreement_pairs,
        },
        "next_experiment": {**_NEXT_EXPERIMENT, "modes": list(modes)},
    }


def render_blind_review_summary_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# Blind Review Summary",
        "",
        f"- status: {summary['status']}",
        f"- human_evaluation: {summary.get('human_evaluation', 'pending')}",
        f"- modes: {', '.join(summary.get('modes', []))}",
        f"- missing_review_count: {summary['missing_review_count']}",
        "",
        "## By Mode",
        "",
    ]
    lines.extend(["| mode | average_score | fatal_flaw_rate |", "|------|---------------|------------------|"])
    for mode, stats in summary["by_mode"].items():
        lines.append(f"| {mode} | {stats['average_score']} | {stats['fatal_flaw_rate']} |")
    lines.extend(["", "## Next Experiment", ""])
    lines.extend([f"- {key}: {value}" for key, value in summary["next_experiment"].items()])
    return "\n".join(lines)


def write_blind_review_summary(
    review_path: Path, answer_key_path: Path, output_dir: Path, min_reviews: int,
) -> dict[str, str]:
    summary = summarize_blind_reviews(
        json.loads(review_path.read_text(encoding="utf-8")),
        json.loads(answer_key_path.read_text(encoding="utf-8")),
        min_reviews=min_reviews,
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "blind_review_summary.json"
    markdown_path = output_dir / "blind_review_summary.md"
    json_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    markdown_path.write_text(render_blind_review_summary_markdown(summary), encoding="utf-8")
    return {"summary_json": str(json_path), "summary_markdown": str(markdown_path)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark blind review tools")
    subparsers = parser.add_subparsers(dest="command", required=True)
    package_parser = subparsers.add_parser("package")
    package_parser.add_argument("--benchmark-json", type=Path, required=True)
    package_parser.add_argument("--corpus-file", type=Path, required=True)
    package_parser.add_argument("--output-dir", type=Path, required=True)
    package_parser.add_argument("--seed", type=int, required=True)
    package_parser.add_argument("--modes", nargs="+", default=None)
    package_parser.add_argument("--min-cases", type=int, default=10)
    summary_parser = subparsers.add_parser("summarize")
    summary_parser.add_argument("--review-file", type=Path, required=True)
    summary_parser.add_argument("--answer-key", type=Path, required=True)
    summary_parser.add_argument("--output-dir", type=Path, required=True)
    summary_parser.add_argument("--min-reviews", type=int, default=1)
    args = parser.parse_args()
    if args.command == "package":
        print(json.dumps(write_blind_review_package(
            args.benchmark_json,
            args.corpus_file,
            args.output_dir,
            args.seed,
            requested_modes=tuple(args.modes) if args.modes else None,
            min_cases=args.min_cases,
        )))
    else:
        print(json.dumps(write_blind_review_summary(args.review_file, args.answer_key, args.output_dir, args.min_reviews)))


if __name__ == "__main__":
    main()
