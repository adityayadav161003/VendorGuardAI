-- VendorGuard AI: multi-tenant schema (PostgreSQL 15+)
-- Every tenant-owned table carries org_id and is protected by Row Level Security.
-- The API sets:  SET LOCAL app.current_org = '<org uuid>';  at the start of each request.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE organizations (
  org_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name        VARCHAR(150) NOT NULL,
  plan        VARCHAR(20)  NOT NULL DEFAULT 'trial',
  created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE users (
  user_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        UUID NOT NULL REFERENCES organizations(org_id),
  name          VARCHAR(100) NOT NULL,
  email         VARCHAR(150) NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  role          VARCHAR(20) NOT NULL CHECK (role IN ('procurement','reviewer','admin')),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE suppliers (
  supplier_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        UUID NOT NULL REFERENCES organizations(org_id),
  name          VARCHAR(150) NOT NULL,
  business_type VARCHAR(50),
  industry      VARCHAR(50),
  website       VARCHAR(150),
  address       TEXT,
  gstin         VARCHAR(15),
  pan           VARCHAR(10),
  status        VARCHAR(20) NOT NULL DEFAULT 'active'
                CHECK (status IN ('active','under_review','blacklisted')),
  created_by    UUID REFERENCES users(user_id),
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ON suppliers (org_id, gstin);

CREATE TABLE documents (
  document_id    UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id         UUID NOT NULL REFERENCES organizations(org_id),
  supplier_id    UUID NOT NULL REFERENCES suppliers(supplier_id) ON DELETE CASCADE,
  document_type  VARCHAR(50),               -- GST, PAN, ISO, BANK, INVOICE...
  storage_key    TEXT NOT NULL,             -- object-storage key, never a public path
  sha256         CHAR(64) NOT NULL,         -- dedupe + tamper evidence
  extracted_text TEXT,
  metadata       JSONB NOT NULL DEFAULT '{}',
  uploaded_by    UUID REFERENCES users(user_id),
  uploaded_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  status         VARCHAR(20) NOT NULL DEFAULT 'queued'
                 CHECK (status IN ('queued','processing','processed','failed'))
);

CREATE TABLE extracted_entities (
  entity_id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id           UUID NOT NULL REFERENCES organizations(org_id),
  document_id      UUID NOT NULL REFERENCES documents(document_id) ON DELETE CASCADE,
  entity_type      VARCHAR(50) NOT NULL,    -- name, gstin, pan, date, amount, ifsc...
  entity_value     VARCHAR(255) NOT NULL,
  confidence_score NUMERIC(4,3),
  page_number      INTEGER,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE evidence_sources (
  evidence_id       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id            UUID NOT NULL REFERENCES organizations(org_id),
  supplier_id       UUID NOT NULL REFERENCES suppliers(supplier_id) ON DELETE CASCADE,
  source_type       VARCHAR(50) NOT NULL,   -- kyb_api, sanctions, news, website, document
  provider          VARCHAR(50),            -- which vendor/API returned it
  title             VARCHAR(255),
  url               VARCHAR(500),
  snippet           TEXT,
  raw_response      JSONB,                  -- keep the provider payload for audit
  retrieved_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  reliability_score NUMERIC(4,3)
);

CREATE TABLE analysis_results (
  analysis_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id        UUID NOT NULL REFERENCES organizations(org_id),
  supplier_id   UUID NOT NULL REFERENCES suppliers(supplier_id) ON DELETE CASCADE,
  risk_score    NUMERIC(5,2),
  risk_level    VARCHAR(10) CHECK (risk_level IN ('low','medium','high')),
  summary       TEXT,
  indicators    JSONB NOT NULL DEFAULT '[]',  -- each: definition, reason, evidence ids
  model_version VARCHAR(50) NOT NULL,         -- rule/model version for reproducibility
  generated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE claims (
  claim_id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id           UUID NOT NULL REFERENCES organizations(org_id),
  analysis_id      UUID NOT NULL REFERENCES analysis_results(analysis_id) ON DELETE CASCADE,
  document_id      UUID REFERENCES documents(document_id),
  claim_text       TEXT NOT NULL,
  claim_type       VARCHAR(50),
  status           VARCHAR(20) NOT NULL DEFAULT 'review'
                   CHECK (status IN ('supported','contradicted','insufficient','review')),
  confidence_score NUMERIC(4,3),
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Your ER diagram shows Claim N:1 EvidenceSource; many-to-many is more accurate in practice
CREATE TABLE claim_evidence (
  claim_id    UUID REFERENCES claims(claim_id) ON DELETE CASCADE,
  evidence_id UUID REFERENCES evidence_sources(evidence_id) ON DELETE CASCADE,
  relation    VARCHAR(12) NOT NULL CHECK (relation IN ('supports','contradicts')),
  PRIMARY KEY (claim_id, evidence_id)
);

CREATE TABLE reviewer_actions (
  review_id   UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id      UUID NOT NULL REFERENCES organizations(org_id),
  claim_id    UUID NOT NULL REFERENCES claims(claim_id) ON DELETE CASCADE,
  reviewer_id UUID NOT NULL REFERENCES users(user_id),
  action      VARCHAR(20) NOT NULL CHECK (action IN ('approve','reject','needs_more_info')),
  comment     TEXT,
  reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE risk_reports (
  report_id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  org_id             UUID NOT NULL REFERENCES organizations(org_id),
  analysis_id        UUID NOT NULL UNIQUE REFERENCES analysis_results(analysis_id),
  supplier_id        UUID NOT NULL REFERENCES suppliers(supplier_id),
  generated_by       UUID REFERENCES users(user_id),
  overall_risk_score NUMERIC(5,2),
  key_findings       JSONB NOT NULL DEFAULT '[]',
  recommendation     TEXT,
  report_storage_key TEXT,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_events (
  event_id    BIGSERIAL PRIMARY KEY,
  org_id      UUID NOT NULL REFERENCES organizations(org_id),
  user_id     UUID REFERENCES users(user_id),
  action      VARCHAR(50) NOT NULL,         -- upload, analyze, report_view, review...
  object_type VARCHAR(50),
  object_id   UUID,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()  -- never store raw document content here
);

-- Row Level Security: a request can only see its own organization's rows.
DO $$
DECLARE t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['users','suppliers','documents','extracted_entities',
    'evidence_sources','analysis_results','claims','reviewer_actions',
    'risk_reports','audit_events']
  LOOP
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format($p$CREATE POLICY tenant_isolation ON %I
      USING (org_id = current_setting('app.current_org')::uuid)
      WITH CHECK (org_id = current_setting('app.current_org')::uuid)$p$, t);
  END LOOP;
END $$;
