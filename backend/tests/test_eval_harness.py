"""Tests for the expanded Table 5.1 evaluation harness & scikit-learn risk baseline."""

from tests.conftest import client_for


def test_eval_harness_runs_all_table_5_1_metrics():
    client = client_for("admin@test.local")
    res = client.post("/api/eval/run")
    assert res.status_code == 200, res.text
    data = res.json()
    metrics = data["metrics"]

    assert metrics["field_extraction"]["f1_score"] >= 0.8
    assert metrics["conflict_detection"]["f1_score"] >= 0.8
    assert metrics["consistency_ablation"]["f1_gain"] >= 0.0
    assert metrics["claim_verification"]["macro_f1"] >= 0.6
    assert metrics["retrieval"]["recall_at_3"] >= 0.8
    assert metrics["graph_patterns"]["f1_score"] >= 0.8

    rb = metrics["risk_baseline"]
    assert 0.5 <= rb["roc_auc"] <= 1.0
    assert 0.5 <= rb["pr_auc"] <= 1.0
    assert 0.0 <= rb["brier_score"] <= 1.0

    lat = metrics["latency_ms"]
    assert lat["p50"] >= 0.0
    assert lat["p95"] >= lat["p50"]
    assert "synthetic" in data["disclaimer"].lower()
