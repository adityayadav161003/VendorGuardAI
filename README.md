---
title: VendorGuard AI
emoji: 🛡️
colorFrom: blue
colorTo: indigo
sdk: gradio
app_file: app.py
pinned: false
---

# VendorGuard AI 🛡️

> **Evidence-Grounded Supplier Verification, Predictive Risk Intelligence & AI Reliability Platform**  
> *"Verify the Supplier. Verify the Evidence. Verify the AI."*

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React%20%2B%20Vite-cyan.svg)](https://vitejs.dev/)
[![License](https://img.shields.io/badge/License-Academic%20Evaluation-orange.svg)]()

---

## 📌 Academic Project Details

* **Project Title:** VendorGuard AI – Evidence-Grounded Supplier Verification, Predictive Risk Intelligence & AI Reliability Platform
* **Official Problem Statement:** AI-Powered B2B Supplier Verification and Predictive Trust Scoring Engine
* **Candidate:** **Aditya Yadav** (Roll No: 2315510016)
* **Program:** B.Tech (AI & ML), 4th Year / Final Year
* **Institute:** GLA University, Mathura
* **Academic Year:** 2026–2027

---

## 🎯 Executive Overview

Businesses onboarding unfamiliar B2B suppliers must review a myriad of documents (GST Certificate, PAN Card, Certificate of Incorporation, Bank Details/Cancelled Cheques, Invoices, and ISO Certifications) and cross-check them against external sources. 

Traditional reviews suffer from:
1. **Siloed & Inconsistent Verification:** Document fraud, name mismatches across bank and tax records, shell companies, and overlapping directorships often go unnoticed.
2. **AI Hallucination in Enterprise Procurement:** Generic LLM-based summarization often hallucinates credentials, invents compliance status, or makes unsupported statements.

**VendorGuard AI** is a decision-support platform designed to automate document ingestion, extract key identifiers with exact source provenance, detect cross-document discrepancies, construct an entity relationship knowledge graph to detect shell networks, and perform **claim-level verification (FEVER-style NLI)** on AI-generated summaries.

---

## 🏛️ System Architecture

VendorGuard AI operates through six interconnected layers:

```
  [1. Data Ingestion] 
     │ Upload GST, PAN, CIN, Bank Statements, Invoices, ISO Certificates
     ▼
  [2. Document Intelligence]
     │ OCR parsing, regex/layout field extraction, confidence scoring & source snippet provenance
     ▼
  [3. Consistency & Normalization]
     │ Cross-document entity matching, bank-name mismatch, PAN-in-GSTIN check, certificate expiry
     ▼
  [4. Knowledge & Evidence Store]
     │ Relational metadata + passage indexing with timestamps and source document IDs
     ▼
  [5. Multi-Vector Risk Engine & Graph Intelligence]
     │ 6-vector risk scoring (Identity, Document, Financial, Operational, Network, Reputation)
     │ NetworkX graph intelligence: shared directors, shell ring & cycle detection
     ▼
  [6. AI Reliability & Reasoning Agent]
     │ Claim-level verification: Supported, Contradicted, or Insufficient Evidence
     │ Evidence-grounded conversational analyst with inline citation badges
     ▼
  [7. Presentation Layer]
     │ Modern React + TypeScript + Tailwind CSS dashboard with interactive risk scorecard & graph explorer
```

---

## 🔬 Core Acceptance Criteria (AC1 – AC6)

* **AC1 (Document Intake):** Validates and safely processes supported PDF/image documents or fails gracefully without crashes.
* **AC2 (Extraction Provenance):** Every extracted field contains the extracted value, confidence score, source page, and exact snippet reference.
* **AC3 (Cross-Document Conflict Detection):** Flags cross-document discrepancies (such as bank account name mismatch and PAN inconsistencies) linking both source references.
* **AC4 (Claim Verification):** Every AI-generated claim is deconstructed and classified as `SUPPORTED`, `CONTRADICTED`, or `INSUFFICIENT_EVIDENCE` with cited evidence IDs.
* **AC5 (Explainable Risk Indicators):** 0–100 composite risk score with granular breakdown across Identity, Document, Financial, Operational, Network, and Reputation vectors.
* **AC6 (Graph Intelligence):** Identifies planted anomalous patterns (e.g., shared directors across multiple entities or circular links) with inspectable graph topology.

---

## 🚀 Quickstart Guide

### 1. Backend Setup
```bash
# Navigate to backend
cd backend

# Install dependencies
pip install -r requirements.txt

# Run the FastAPI server
uvicorn app.main:app --reload --port 8000
```
API Documentation will be live at: `http://localhost:8000/docs`

### 2. Frontend Setup
```bash
# Navigate to frontend
cd frontend

# Install dependencies
npm install

# Run the development server
npm run dev
```
Access the dashboard at: `http://localhost:5173`

### 3. Sign In
The first backend start seeds a bootstrap admin from environment settings:

| | Default |
| --- | --- |
| Email | `admin@vendorguard.local` |
| Password | `Admin@12345` |

Change these via `ADMIN_EMAIL` / `ADMIN_PASSWORD` in your environment (see `.env.example`). New self-registered accounts start with least-privilege **procurement** access in their **own isolated workspace**; reviewer and admin roles are granted by a workspace administrator. All API endpoints except `/health` and `/api/auth/*` require a Bearer token; claim review and supplier status decisions additionally require the **reviewer** or **admin** role.

### 4. Seed the Demo Workspace
```bash
cd backend
python scripts/seed_demo.py --reset     # --reset wipes the dev DB first
```
This drives the **real product pipeline** (upload → OCR → extraction → checks → analysis) to
create six clearly-labelled synthetic suppliers, each demonstrating one thesis behaviour:

| Profile | What it shows | Expected outcome |
| --- | --- | --- |
| DEMO 1 · Veridian Packaging | Complete, consistent documents | `ASSESSED`, healthy score |
| DEMO 2 · Sunder Textiles | Bank-holder vs legal-name mismatch | `BANK_NAME_MISMATCH` finding |
| DEMO 3 · ABC Packaging *(fixture)* | Shared-director network | network signal, review recommended |
| DEMO 4 · Oceanic Polymer | Expired ISO certificate | `EXPIRED` finding, score penalty |
| DEMO 5 · Barely Known Traders | No documents at all | `NOT_ASSESSABLE`, **no numeric score** |
| DEMO 6 · Faded Scan Industries | Unreadable scan (image, no OCR) | document `NEEDS_OCR`, supplier `NOT_ASSESSABLE` |

The script asserts the two thesis-critical behaviours (5 and 6) and fails loudly if either
regresses. Set `VITE_PRODUCT_MODE=true` in `frontend/.env` to hide the academic footer for
product-style demos.

### 5. Run Automated Evaluation Tests
```bash
cd backend
pytest -v
```

---

## 🔐 Security Model

- **Authentication:** JWT bearer sessions (PyJWT, HS256). Passwords stored as PBKDF2-HMAC-SHA256 (390k iterations, per-user salt, constant-time verify). Login attempts are rate-limited per (IP, email) with a lockout window.
- **Authorization:** role hierarchy `procurement_officer < reviewer < admin`; review decisions and supplier status changes are reviewer/admin-only.
- **Multi-tenancy:** every tenant row carries an `org_id` (organizations table, schema in `docs/reference/schema.sql`). Each self-registration starts an isolated workspace; queries are transparently scoped to the session's org and cross-org writes are rejected (`app/core/tenancy.py`), with a PostgreSQL Row-Level-Security fence available via `backend/scripts/apply_rls_postgres.sql`. Isolation is proven by `tests/test_multi_tenant.py`.
- **Upload hardening:** streamed size enforcement (10 MB) before storage, magic-byte validation (no disguised executables), server-generated storage names (no path traversal), SHA-256 duplicate rejection, page caps on PDF parsing (parser-abuse defence), and UTF-8 validation for text uploads.
- **Unreadable content is never healthy:** scanned images without OCR or empty/encrypted files are marked `NEEDS_OCR` and force the assessment to HIGH risk ("nothing could be verified") instead of a falsely clean score. Install `pytesseract` + the Tesseract binary to enable image OCR; without it, images are flagged for manual review.
- **Output safety:** the HTML report export escapes every document-derived string (stored-XSS defence), and responses carry `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy` and `Cache-Control: no-store` headers.
- **CORS:** explicit origin allow-list (never `*` with credentials).
- **Known demo-grade limits (documented honestly):** the rate limiter is in-memory (single-process only), and JWTs live in `localStorage` (httpOnly cookies are the production hardening step). These are the next hardening steps before any shared deployment.

---

## 🔌 API Surface

| Endpoint | Method | Purpose |
| --- | --- | --- |
| `/api/suppliers` | POST | Create supplier profile (auto-seeds demo suppliers on first list) |
| `/api/suppliers/{id}` | PATCH | Edit profile fields / record human review status |
| `/api/suppliers/{id}/documents` | POST | Upload PDF/image/text document (OCR + entity extraction with provenance) |
| `/api/suppliers/{id}/analyze` | POST | Run full pipeline: cross-document consistency → graph → 6-vector risk → claim verification |
| `/api/suppliers/{id}/report` | GET | Retrieve the most recent stored analysis |
| `/api/suppliers/{id}/report/export?format=json\|html` | GET | Download the evidence-linked report |
| `/api/suppliers/{id}/alerts` | GET | Actionable alerts derived from the latest analysis |
| `/api/suppliers/{id}/graph` | GET | NetworkX relationship topology with anomaly signals |
| `/api/suppliers/compare` | POST | Side-by-side comparative risk evaluation |
| `/api/claims/verify` | POST | Verify an arbitrary claim against a supplier's evidence pool |
| `/api/claims/{claim_id}` | GET | Fetch a persisted claim with reviewer state |
| `/api/claims/{claim_id}/review` | POST | Record a human review decision (stored separately from model output) |
| `/api/chat` | POST | Evidence-grounded analyst Q&A with inline citations |

**How the analysis stays honest:** every attribute is derived from the entities extracted out of *uploaded* documents (GSTIN/PAN cross-checks, bank-holder vs legal name, certificate expiry, cross-document value conflicts, directors, incorporation vintage); demo-fixture evidence is used only for the seeded demo suppliers. The generated analyst summary is decomposed into atomic claims and each one is verified against the unified evidence pool — returning `SUPPORTED`, `CONTRADICTED`, or `INSUFFICIENT_EVIDENCE` — before the report is returned. The chat analyst answers extractively from retrieved passages with citations and explicitly refuses to answer beyond the evidence on file.

---

## 📖 Research Questions Investigated

1. **RQ1:** How accurately can selected supplier fields be extracted from heterogeneous documents, and which fields are most error-prone?
2. **RQ2:** Do cross-document consistency checks improve detection of discrepancies compared to isolated extraction?
3. **RQ3:** How well does claim-level verification distinguish supported, contradicted, and insufficient-evidence claims?
4. **RQ4:** Can supplier graphs surface planted or labeled suspicious patterns with acceptable false-positive rates?
5. **RQ5:** How does evidence-grounded generation compare with an unverified LLM answer in factual support and traceability?

---

## ⚖️ Responsible Use & Academic Disclaimer

VendorGuard AI is an **academic decision-support prototype**. It provides explainable risk indicators and evidence-grounded audits for human procurement reviewers; it does not issue binding legal determinations or definitive guarantees of supplier fraud.
