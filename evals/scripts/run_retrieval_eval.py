"""Evaluate hybrid retrieval against a user-approved golden dataset.

Operational warning: pipeline initialization may rewrite the selected collection
on corpus drift. The default eval collection is isolated from ``resume``, and the
script refuses that production collection name. Still use a non-production
Qdrant target through EVAL_QDRANT_URL/EVAL_QDRANT_API_KEY and confirm the
approved dataset before running. The app's normal Qdrant credentials are never
used by this script.

Usage:
    python evals/scripts/run_retrieval_eval.py --k 4

Reads from:  evals/datasets/retrieval_golden_v1.jsonl
Writes to:   evals/results/retrieval_run_YYYY-MM-DD_HHMMSS.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
EVALS_DIR = SCRIPT_DIR.parent
REPO_ROOT = EVALS_DIR.parent
BACKEND_DIR = REPO_ROOT / "backend"
DATASETS_DIR = EVALS_DIR / "datasets"
RESULTS_DIR = EVALS_DIR / "results"

sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from rag import build_corpus, initialize_rag_pipeline  # noqa: E402

VECTOR_SCORE_THRESHOLD = 0.30
DEFAULT_EVAL_COLLECTION = "resume_eval_retrieval"
PRODUCTION_COLLECTION = "resume"


def validate_eval_collection(collection_name: str) -> str:
    """Reject empty or production collection names before any client is created."""
    normalized = collection_name.strip()
    if not normalized:
        raise ValueError("Eval collection name cannot be empty.")
    if normalized == PRODUCTION_COLLECTION:
        raise ValueError(
            f"Refusing to run retrieval evals against production collection "
            f"{PRODUCTION_COLLECTION!r}."
        )
    if not normalized.startswith("resume_eval_"):
        raise ValueError("Eval collection name must start with 'resume_eval_'.")
    return normalized


def load_dataset(dataset_path: Path, corpus_titles: set[str]) -> list[dict[str, Any]]:
    """Load JSONL cases and reject titles that do not exist in the current corpus."""
    cases: list[dict[str, Any]] = []
    with dataset_path.open(encoding="utf-8") as dataset_file:
        for line_number, line in enumerate(dataset_file, 1):
            if not line.strip():
                continue
            case = json.loads(line)
            required_fields = {"id", "query", "expected_titles", "category"}
            missing_fields = required_fields - case.keys()
            if missing_fields:
                missing = ", ".join(sorted(missing_fields))
                raise ValueError(f"{dataset_path}:{line_number} missing fields: {missing}")
            unknown_titles = set(case["expected_titles"]) - corpus_titles
            if unknown_titles:
                unknown = ", ".join(sorted(unknown_titles))
                raise ValueError(
                    f"{dataset_path}:{line_number} contains unknown expected titles: {unknown}"
                )
            cases.append(case)
    if not cases:
        raise ValueError(f"Dataset contains no cases: {dataset_path}")
    return cases


def score_case(expected_titles: list[str], retrieved_titles: list[str]) -> dict[str, float | bool]:
    """Calculate hit, recall, and reciprocal rank for one retrieval case."""
    expected = set(expected_titles)
    relevant_retrieved = expected.intersection(retrieved_titles)
    first_relevant_rank = next(
        (rank for rank, title in enumerate(retrieved_titles, 1) if title in expected),
        None,
    )
    return {
        "hit": bool(relevant_retrieved),
        "recall": len(relevant_retrieved) / len(expected) if expected else 0.0,
        "reciprocal_rank": 1 / first_relevant_rank if first_relevant_rank else 0.0,
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, float | int]:
    """Aggregate retrieval metrics for a result group."""
    count = len(results)
    return {
        "queries": count,
        "hit_rate": sum(bool(result["hit"]) for result in results) / count,
        "recall": sum(float(result["recall"]) for result in results) / count,
        "mrr": sum(float(result["reciprocal_rank"]) for result in results) / count,
    }


def print_summary(results: list[dict[str, Any]], output_path: Path, k: int) -> None:
    """Print overall metrics, category breakdown, and retrieval misses."""
    overall = summarize(results)
    print("\nRETRIEVAL EVAL COMPLETE")
    print(f"Queries:      {overall['queries']}")
    print(f"Hit-rate@{k}: {overall['hit_rate']:.3f}")
    print(f"Recall@{k}:   {overall['recall']:.3f}")
    all_notes = sum(result["hit_all_notes"] for result in results) / len(results)
    print(f"Hit-rate, all notes Claude gets: {all_notes:.3f}")
    print(f"MRR:          {overall['mrr']:.3f}")

    by_category: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for result in results:
        by_category[result["category"]].append(result)

    print("\nPer-category")
    for category in sorted(by_category):
        metrics = summarize(by_category[category])
        print(
            f"  {category}: n={metrics['queries']} "
            f"hit@{k}={metrics['hit_rate']:.3f} "
            f"recall@{k}={metrics['recall']:.3f} mrr={metrics['mrr']:.3f}"
        )

    misses = [result for result in results if not result["hit"]]
    print(f"\nMisses ({len(misses)})")
    for result in misses:
        print(f"  [{result['id']}] {result['query']}")
        print(f"    expected:  {result['expected_titles']}")
        print(f"    retrieved: {result['retrieved_titles']}")
    print(f"\nResults: {output_path}")


def run_retrieval_eval(
    dataset_path: Path,
    output_path: Path,
    k: int,
    collection_name: str = DEFAULT_EVAL_COLLECTION,
) -> None:
    """Run the configured retriever and write one scored JSON object per query."""
    collection_name = validate_eval_collection(collection_name)
    settings = get_settings()
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is required for retrieval eval query embeddings.")
    if not settings.eval_qdrant_url:
        raise RuntimeError(
            "EVAL_QDRANT_URL is required; retrieval evals never use the app's QDRANT_URL."
        )
    eval_qdrant_url = settings.eval_qdrant_url.strip().rstrip("/")
    production_qdrant_url = (settings.qdrant_url or "").strip().rstrip("/")
    if production_qdrant_url and eval_qdrant_url == production_qdrant_url:
        raise RuntimeError("EVAL_QDRANT_URL must differ from the app's QDRANT_URL.")
    if eval_qdrant_url.startswith("https://") and not settings.eval_qdrant_api_key:
        raise RuntimeError("EVAL_QDRANT_API_KEY is required for an HTTPS eval target.")

    resume_path = settings.data_dir / "resume.json"
    projects_dir = settings.data_dir / "projects"
    corpus = build_corpus(resume_path, projects_dir)
    cases = load_dataset(dataset_path, {chunk.title for chunk in corpus})
    pipeline = initialize_rag_pipeline(
        openai_api_key=settings.openai_api_key,
        resume_path=resume_path,
        projects_dir=projects_dir,
        qdrant_url=eval_qdrant_url,
        qdrant_api_key=settings.eval_qdrant_api_key,
        collection_name=collection_name,
    )

    print(f"Loaded {len(cases)} approved cases from {dataset_path.name}")
    print(f"Using isolated collection {collection_name!r}")
    print(f"Writing incremental results to {output_path.name}")

    results: list[dict[str, Any]] = []
    for index, case in enumerate(cases, 1):
        retrieved = pipeline.search(
            case["query"],
            limit=k,
            score_threshold=VECTOR_SCORE_THRESHOLD,
        )
        retrieved_titles = [result["title"] for result in retrieved]
        # search can add its best keyword match after the first k. The @k numbers
        # leave it out, so they compare with older runs.
        metrics = score_case(case["expected_titles"], retrieved_titles[:k])
        result = {
            "id": case["id"],
            "query": case["query"],
            "category": case["category"],
            "expected_titles": case["expected_titles"],
            "retrieved_titles": retrieved_titles,
            **metrics,
            "hit_all_notes": score_case(case["expected_titles"], retrieved_titles)["hit"],
        }
        results.append(result)
        with output_path.open("a", encoding="utf-8") as output_file:
            output_file.write(json.dumps(result) + "\n")
        status = "hit" if result["hit"] else "MISS"
        print(f"[{index}/{len(cases)}] {status:4s} | {case['query'][:70]}")

    print_summary(results, output_path, k)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate Resume Assistant retrieval")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DATASETS_DIR / "retrieval_golden_v1.jsonl",
        help="Path to the user-approved retrieval golden dataset",
    )
    parser.add_argument("--k", type=int, default=4, help="Number of retrieved chunks to score")
    parser.add_argument(
        "--collection",
        default=DEFAULT_EVAL_COLLECTION,
        help=f"Isolated eval collection (default: {DEFAULT_EVAL_COLLECTION})",
    )
    parser.add_argument("--output", type=Path, help="Optional results JSONL path")
    args = parser.parse_args()
    if args.k < 1:
        parser.error("--k must be at least 1")
    return args


if __name__ == "__main__":
    cli_args = parse_args()
    try:
        collection = validate_eval_collection(cli_args.collection)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if not cli_args.dataset.exists():
        raise SystemExit(f"Dataset not found: {cli_args.dataset}")
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    result_path = cli_args.output or RESULTS_DIR / f"retrieval_run_{timestamp}.jsonl"
    if result_path.exists():
        raise SystemExit(f"Refusing to append to existing results file: {result_path}")
    run_retrieval_eval(cli_args.dataset, result_path, cli_args.k, collection)
