from app.modules.evaluation.metrics import RetrievalCaseResult, summarize, supporting_rank


def test_retrieval_metrics_use_labeled_support_and_rank():
    assert supporting_rank(["irrelevant", "E42 means cache full"], "E42 means cache full") == 2
    assert supporting_rank(["irrelevant"], "E42 means cache full") is None
    report = summarize([
        RetrievalCaseResult("hit", 2, 10),
        RetrievalCaseResult("miss", None, 30),
    ], k=5)
    assert report["recall_at_k"] == 0.5
    assert report["mrr"] == 0.25
    assert report["mean_retrieval_ms"] == 20
