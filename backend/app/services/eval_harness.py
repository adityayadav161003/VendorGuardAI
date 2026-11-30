"""
Evaluation Harness for Automated Quality Benchmarking.

Evaluates all metrics defined in Report Table 5.1 & Synopsis §8 / §17.2:
  1. Field Extraction (GSTIN, PAN, CIN, IFSC) -> Precision, Recall, F1.
  2. Cross-Document Conflict Detection -> Precision, Recall, F1 + Rule-Only vs Normalized Ablation.
  3. Claim Verification -> Per-class P/R/F1, Macro-F1, and 3x3 Confusion Matrix.
  4. Evidence Retrieval -> Recall@1, Recall@3, Recall@5.
  5. Graph Pattern Detection -> Precision, Recall, F1 on planted anomalous vs clean subgraphs.
  6. Risk Baseline (scikit-learn) -> ROC-AUC, PR-AUC, Brier calibration on synthetic-disjoint split.
  7. Latency -> p50, p95, mean (ms).

Mandatory Disclaimer:
  Synthetic benchmark results do not prove or guarantee real-world fraud detection performance.
"""

import time
from typing import Dict, Any, List, Tuple
from sqlalchemy.orm import Session

from app.models.entities import EvalBenchmarkRun
from app.services.consistency import consistency_service
from app.services.claim_verifier import claim_verifier_service
from app.services.evidence_store import evidence_store
from app.services.graph_engine import GraphIntelligenceEngine
from app.services.risk_baseline import evaluate_risk_baseline

BENCHMARK_DISCLAIMER = (
    "DISCLAIMER: Benchmark metrics are calculated against synthetic fixtures in controlled "
    "evaluation scenarios. Synthetic results demonstrate algorithm consistency but do not "
    "prove or guarantee real-world fraud detection or document tampering performance."
)

# 1. Labelled synthetic extraction fixtures
SYNTHETIC_EXTRACTION_FIXTURES = [
    {
        "text": "Company Name: Apex Supplies\nGSTIN: 27AABCA1234A1Z5\nPAN: AABCA1234A\nCIN: U12345DL2018PTC123456\nAmount: INR 50,000",
        "expected": {"GSTIN": "27AABCA1234A1Z5", "PAN": "AABCA1234A", "CIN": "U12345DL2018PTC123456"},
    },
    {
        "text": "Vendor: BlueStar Metals\nGSTIN: 07BBDDE9999K1Z2\nPAN: BBDDE9999K\nIFSC: HDFC0001234\nAmount: Rs. 1,20,000",
        "expected": {"GSTIN": "07BBDDE9999K1Z2", "PAN": "BBDDE9999K", "IFSC": "HDFC0001234"},
    },
    {
        "text": "Informal letter with no statutory fields. Just friendly greeting.",
        "expected": {},
    },
    {
        "text": "Supplier: Zenith Logistics\nPAN: CCEEF8888P\nGSTIN: 29CCEEF8888P1Z8\nExpiry: 2028-12-31",
        "expected": {"PAN": "CCEEF8888P", "GSTIN": "29CCEEF8888P1Z8"},
    },
    {
        "text": "Cancelled Cheque\nIFSC: SBIN0004567\nPAN: DDEEF7777M\nCIN: L67890MH2015PLC654321",
        "expected": {"IFSC": "SBIN0004567", "PAN": "DDEEF7777M", "CIN": "L67890MH2015PLC654321"},
    },
]

# 2. Labelled synthetic cross-document conflict fixtures
SYNTHETIC_CONFLICT_FIXTURES = [
    {
        "doc_a": {"GSTIN": "27AABCA1234A1Z5", "PAN": "AABCA1234A", "LEGAL_NAME": "Apex Supplies Ltd"},
        "doc_b": {"GSTIN": "27AABCA1234A1Z5", "PAN": "ZZZZA9999A", "ACCOUNT_HOLDER": "Apex Supplies Ltd"},
        "expected_conflict": True,
    },
    {
        "doc_a": {"GSTIN": "07BBDDE9999K1Z2", "PAN": "BBDDE9999K", "LEGAL_NAME": "BlueStar Metals"},
        "doc_b": {"GSTIN": "07BBDDE9999K1Z2", "PAN": "BBDDE9999K", "ACCOUNT_HOLDER": "BlueStar Metals"},
        "expected_conflict": False,
    },
    {
        "doc_a": {"GSTIN": "29CCEEF8888P1Z8", "PAN": "CCEEF8888P", "LEGAL_NAME": "Zenith Logistics"},
        "doc_b": {"GSTIN": "29CCEEF8888P1Z8", "PAN": "CCEEF8888P", "ACCOUNT_HOLDER": "Wrong Account Holder"},
        "expected_conflict": True,
    },
    {
        "doc_a": {"GSTIN": "27AABCA1234A1Z5", "PAN": "AABCA1234A", "LEGAL_NAME": "Veridian Packaging Pvt. Ltd."},
        "doc_b": {"GSTIN": "27AABCA1234A1Z5", "PAN": "AABCA1234A", "ACCOUNT_HOLDER": "VERIDIAN PACKAGING PRIVATE LIMITED"},
        "expected_conflict": False,
    },
    {
        "doc_a": {"GSTIN": "27AABCA1234A1Z5", "PAN": "AABCA1234A", "LEGAL_NAME": "Sunder Textiles"},
        "doc_b": {"GSTIN": "27AABCA1234A1Z5", "PAN": "AABCA1234A", "ACCOUNT_HOLDER": "Ramesh Enterprises"},
        "expected_conflict": True,
    },
]

# 3. Labelled synthetic claim verification fixtures
SYNTHETIC_CLAIM_FIXTURES = [
    {
        "claim": "GSTIN 27AABCA1234A1Z5 is verified on file.",
        "evidence": [{"snippet": "Registration verified: GSTIN 27AABCA1234A1Z5"}],
        "expected_label": "SUPPORTED",
    },
    {
        "claim": "The company has 0 years of operating history.",
        "evidence": [{"snippet": "Incorporated in 2010 with 15 years in operation."}],
        "expected_label": "CONTRADICTED",
    },
    {
        "claim": "The director has won national business awards.",
        "evidence": [{"snippet": "Only tax filing certificate attached."}],
        "expected_label": "INSUFFICIENT_EVIDENCE",
    },
    {
        "claim": "PAN matches the tax filing records.",
        "evidence": [{"snippet": "PAN AABCA1234A confirmed."}],
        "expected_label": "SUPPORTED",
    },
    {
        "claim": "ISO 9001 certificate is currently valid and active.",
        "evidence": [{"snippet": "ISO 9001 certificate expired on 2023-05-01 and is no longer valid."}],
        "expected_label": "CONTRADICTED",
    },
    {
        "claim": "Annual turnover exceeded INR 50 crore in FY2025.",
        "evidence": [{"snippet": "Cancelled cheque with IFSC HDFC0001234."}],
        "expected_label": "INSUFFICIENT_EVIDENCE",
    },
]

# 4. Labelled synthetic retrieval fixtures (Recall@k)
SYNTHETIC_RETRIEVAL_FIXTURES = [
    {
        "query": "What is the bank account holder and IFSC code?",
        "relevant_id": "ev-bank",
        "pool": [
            {"evidence_id": "ev-gst", "title": "GST Certificate", "snippet": "GSTIN 27AABCA1234A1Z5 registered in Maharashtra."},
            {"evidence_id": "ev-iso", "title": "ISO 9001", "snippet": "ISO 9001:2015 valid until 2028-12-31."},
            {"evidence_id": "ev-bank", "title": "Cancelled Cheque", "snippet": "Bank account holder Apex Supplies, IFSC HDFC0001234."},
            {"evidence_id": "ev-dir", "title": "Board Resolution", "snippet": "Director Rajesh Sharma DIN 01234567."},
        ],
    },
    {
        "query": "When does the ISO certificate expire?",
        "relevant_id": "ev-iso",
        "pool": [
            {"evidence_id": "ev-gst", "title": "GST Certificate", "snippet": "GSTIN 07BBDDE9999K1Z2 active."},
            {"evidence_id": "ev-bank", "title": "Bank Statement", "snippet": "IFSC SBIN0004567 account active."},
            {"evidence_id": "ev-iso", "title": "ISO Certificate", "snippet": "ISO 9001 certification expiry date 2024-03-31."},
            {"evidence_id": "ev-pan", "title": "PAN Card", "snippet": "PAN BBDDE9999K issued."},
        ],
    },
    {
        "query": "Who are the directors of the company?",
        "relevant_id": "ev-dir",
        "pool": [
            {"evidence_id": "ev-pan", "title": "PAN Card", "snippet": "PAN CCEEF8888P."},
            {"evidence_id": "ev-dir", "title": "MCA Filing", "snippet": "Director Priya Nair (DIN 07654321) appointed in 2019."},
            {"evidence_id": "ev-gst", "title": "GST Certificate", "snippet": "GSTIN 29CCEEF8888P1Z8."},
        ],
    },
]

# 5. Planted graph pattern fixtures (Precision / Recall)
SYNTHETIC_GRAPH_FIXTURES = [
    {
        "name": "Clean Supplier A",
        "supplier_id": "g-clean-1",
        "directors": [{"name": "Anil Kapoor", "din": "00112233", "other_companies": []}],
        "address": "Plot 12, Sector 4, Noida",
        "bank_account": {"account_number": "111122223333", "bank_name": "HDFC", "holder_name": "Clean Supplier A"},
        "expected_anomaly": False,
    },
    {
        "name": "Planted Shared-Director Ring",
        "supplier_id": "g-ring-1",
        "directors": [{"name": "Vikram Mehta", "din": "09887766", "other_companies": ["Shell Corp X", "Shell Corp Y"]}],
        "address": "Suite 5, MG Road, Mumbai",
        "bank_account": {"account_number": "444455556666", "bank_name": "ICICI", "holder_name": "Planted Ring"},
        "expected_anomaly": True,
    },
    {
        "name": "Planted Related-Entity Link",
        "supplier_id": "g-bank-1",
        "directors": [{"name": "Suresh Raina", "din": "05554433", "other_companies": ["Omega Imports"]}],
        "address": "Room 2, Industrial Area, Delhi",
        "bank_account": {"account_number": "999988887777", "bank_name": "SBI", "holder_name": "Suresh Raina"},
        "expected_anomaly": True,
    },
    {
        "name": "Clean Supplier B",
        "supplier_id": "g-clean-2",
        "directors": [{"name": "Meera Joshi", "din": "02223344", "other_companies": []}],
        "address": "88 Park Street, Kolkata",
        "bank_account": {"account_number": "777766665555", "bank_name": "Axis", "holder_name": "Clean Supplier B"},
        "expected_anomaly": False,
    },
]


def _prf1(tp: int, fp: int, fn: int) -> Tuple[float, float, float]:
    prec = round(tp / (tp + fp) if (tp + fp) > 0 else 1.0, 3)
    rec = round(tp / (tp + fn) if (tp + fn) > 0 else 1.0, 3)
    f1 = round(2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0, 3)
    return prec, rec, f1


def _percentile(values: List[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 3)


class EvaluationHarness:
    def _eval_extraction(self, latencies_ms: List[float]) -> Dict[str, Any]:
        from app.services.document_ai import document_ai_service

        tp = fp = fn = 0
        target_types = {"GSTIN", "PAN", "CIN", "IFSC"}
        for sample in SYNTHETIC_EXTRACTION_FIXTURES:
            t0 = time.perf_counter()
            extracted = document_ai_service.extract_entities(sample["text"])
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            found_map = {e["type"]: e["value"] for e in extracted if e["type"] in target_types}
            for exp_type, exp_val in sample["expected"].items():
                if found_map.get(exp_type) == exp_val:
                    tp += 1
                else:
                    fn += 1
            for f_type in found_map:
                if f_type not in sample["expected"]:
                    fp += 1
        p, r, f1 = _prf1(tp, fp, fn)
        return {"precision": p, "recall": r, "f1_score": f1, "sample_count": len(SYNTHETIC_EXTRACTION_FIXTURES)}

    def _eval_conflicts_and_ablation(self, latencies_ms: List[float]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        c_tp = c_fp = c_fn = 0
        raw_tp = raw_fp = raw_fn = 0
        for item in SYNTHETIC_CONFLICT_FIXTURES:
            entities = [
                {"entity_type": k, "entity_value": v, "document_name": "DocA.pdf", "page_number": 1}
                for k, v in item["doc_a"].items()
            ] + [
                {"entity_type": k, "entity_value": v, "document_name": "DocB.pdf", "page_number": 1}
                for k, v in item["doc_b"].items()
            ]
            t0 = time.perf_counter()
            findings = consistency_service.check_entity_conflicts_across_documents(entities)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            detected = len(findings) > 0
            if item["expected_conflict"] and detected:
                c_tp += 1
            elif item["expected_conflict"] and not detected:
                c_fn += 1
            elif not item["expected_conflict"] and detected:
                c_fp += 1

            # Rule-only ablation: exact unnormalized string comparison on LEGAL_NAME vs ACCOUNT_HOLDER
            raw_mismatch = (
                item["doc_a"].get("LEGAL_NAME", "") != item["doc_b"].get("ACCOUNT_HOLDER", "")
                or item["doc_a"].get("PAN") != item["doc_b"].get("PAN")
            )
            if item["expected_conflict"] and raw_mismatch:
                raw_tp += 1
            elif item["expected_conflict"] and not raw_mismatch:
                raw_fn += 1
            elif not item["expected_conflict"] and raw_mismatch:
                raw_fp += 1

        p, r, f1 = _prf1(c_tp, c_fp, c_fn)
        rp, rr, rf1 = _prf1(raw_tp, raw_fp, raw_fn)
        return (
            {"precision": p, "recall": r, "f1_score": f1, "sample_count": len(SYNTHETIC_CONFLICT_FIXTURES)},
            {
                "rule_only_exact": {"precision": rp, "recall": rr, "f1_score": rf1},
                "normalized_entity_resolution": {"precision": p, "recall": r, "f1_score": f1},
                "f1_gain": round(f1 - rf1, 3),
            },
        )

    def _eval_claims(self, latencies_ms: List[float]) -> Dict[str, Any]:
        classes = ["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"]
        cm = {act: {pred: 0 for pred in classes} for act in classes}
        for item in SYNTHETIC_CLAIM_FIXTURES:
            t0 = time.perf_counter()
            pred = claim_verifier_service.verify_claim(item["claim"], item["evidence"])
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            pred_label = pred["label"] if pred["label"] in classes else "INSUFFICIENT_EVIDENCE"
            cm[item["expected_label"]][pred_label] += 1

        per_class = {}
        f1_sum = 0.0
        for cls in classes:
            tp = cm[cls][cls]
            fp = sum(cm[other][cls] for other in classes if other != cls)
            fn = sum(cm[cls][other] for other in classes if other != cls)
            p, r, f1 = _prf1(tp, fp, fn)
            per_class[cls] = {"precision": p, "recall": r, "f1": f1}
            f1_sum += f1
        return {
            "confusion_matrix": cm,
            "per_class": per_class,
            "macro_f1": round(f1_sum / len(classes), 3),
            "sample_count": len(SYNTHETIC_CLAIM_FIXTURES),
        }

    def _eval_retrieval(self, latencies_ms: List[float]) -> Dict[str, Any]:
        hits_at = {1: 0, 3: 0, 5: 0}
        for item in SYNTHETIC_RETRIEVAL_FIXTURES:
            t0 = time.perf_counter()
            results = evidence_store.retrieve_evidence(item["query"], item["pool"], k=5)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            ids = [ev.get("evidence_id") for _, ev in results]
            for k in hits_at:
                if item["relevant_id"] in ids[:k]:
                    hits_at[k] += 1
        n = len(SYNTHETIC_RETRIEVAL_FIXTURES)
        return {
            "recall_at_1": round(hits_at[1] / n, 3),
            "recall_at_3": round(hits_at[3] / n, 3),
            "recall_at_5": round(hits_at[5] / n, 3),
            "sample_count": n,
        }

    def _eval_graph_patterns(self, latencies_ms: List[float]) -> Dict[str, Any]:
        engine = GraphIntelligenceEngine()
        tp = fp = fn = 0
        for item in SYNTHETIC_GRAPH_FIXTURES:
            t0 = time.perf_counter()
            graph = engine.build_supplier_subgraph(item)
            latencies_ms.append((time.perf_counter() - t0) * 1000.0)
            detected = len(graph.get("summary", {}).get("network_signals", [])) > 0
            if item["expected_anomaly"] and detected:
                tp += 1
            elif item["expected_anomaly"] and not detected:
                fn += 1
            elif not item["expected_anomaly"] and detected:
                fp += 1
        p, r, f1 = _prf1(tp, fp, fn)
        return {"precision": p, "recall": r, "f1_score": f1, "sample_count": len(SYNTHETIC_GRAPH_FIXTURES)}

    def run_benchmark(self, db: Session) -> Dict[str, Any]:
        """Runs the full Table 5.1 benchmark suite across all pipeline modules."""
        latencies_ms: List[float] = []

        extraction = self._eval_extraction(latencies_ms)
        conflicts, ablation = self._eval_conflicts_and_ablation(latencies_ms)
        claims = self._eval_claims(latencies_ms)
        retrieval = self._eval_retrieval(latencies_ms)
        graph = self._eval_graph_patterns(latencies_ms)
        risk_baseline = evaluate_risk_baseline()

        overall_metrics = {
            "field_extraction": extraction,
            "conflict_detection": conflicts,
            "consistency_ablation": ablation,
            "claim_verification": claims,
            "retrieval": retrieval,
            "graph_patterns": graph,
            "risk_baseline": risk_baseline,
            "latency_ms": {
                "p50": _percentile(latencies_ms, 50),
                "p95": _percentile(latencies_ms, 95),
                "mean": round(sum(latencies_ms) / len(latencies_ms), 3) if latencies_ms else 0.0,
                "operations_measured": len(latencies_ms),
            },
        }

        total_samples = (
            len(SYNTHETIC_EXTRACTION_FIXTURES)
            + len(SYNTHETIC_CONFLICT_FIXTURES)
            + len(SYNTHETIC_CLAIM_FIXTURES)
            + len(SYNTHETIC_RETRIEVAL_FIXTURES)
            + len(SYNTHETIC_GRAPH_FIXTURES)
        )
        run_record = EvalBenchmarkRun(
            run_type="SYNTHETIC_BENCHMARK",
            metrics=overall_metrics,
            sample_count=total_samples,
            disclaimer=BENCHMARK_DISCLAIMER,
        )
        db.add(run_record)
        db.commit()
        db.refresh(run_record)

        return {
            "run_id": run_record.run_id,
            "metrics": overall_metrics,
            "sample_count": run_record.sample_count,
            "disclaimer": BENCHMARK_DISCLAIMER,
            "executed_at": run_record.created_at.isoformat(),
        }


eval_harness = EvaluationHarness()
