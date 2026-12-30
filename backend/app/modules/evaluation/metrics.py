"""Deterministic retrieval metrics over human-labeled supporting quotes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class RetrievalCaseResult:
    case_id: str
    rank: int | None
    duration_ms: float


def supporting_rank(chunks: list[str], gold_quote: str) -> int | None:
    quote = " ".join(gold_quote.lower().split())
    if not quote:
        raise ValueError("A gold supporting quote is required")
    for rank, chunk in enumerate(chunks, start=1):
        if quote in " ".join(chunk.lower().split()):
            return rank
    return None


def summarize(results: list[RetrievalCaseResult], k: int) -> dict:
    if k <= 0:
        raise ValueError("k must be positive")
    total = len(results)
    return {
        "cases": total,
        "k": k,
        "recall_at_k": sum(result.rank is not None and result.rank <= k for result in results) / total if total else None,
        "mrr": sum(1 / result.rank for result in results if result.rank is not None) / total if total else None,
        "mean_retrieval_ms": sum(result.duration_ms for result in results) / total if total else None,
    }
