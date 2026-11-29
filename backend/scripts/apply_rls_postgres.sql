-- VendorGuard AI — PostgreSQL Row Level Security layer (schema.sql adoption)
--
-- The application already scopes every query by org (app/core/tenancy.py).
-- This script adds the database-level fence for PostgreSQL deployments: even
-- a query that bypasses the application layer can only see the tenant named
-- by the per-transaction GUC `app.current_org`, which the app sets on every
-- transaction (see _set_postgres_org_setting).
--
-- HOW TO APPLY
--   1. Start the stack once so tables exist and the bootstrap admin is seeded
--      (docker compose up, or uvicorn startup against the Postgres URL).
--   2. Run this script as the database owner:
--        psql "$DATABASE_URL" -f scripts/apply_rls_postgres.sql
--   3. Connect the APPLICATION with a non-superuser role that does not own
--      the tables (RLS bypasses superusers and table owners unless FORCE is
--      set; the script forces RLS, so either role works — a dedicated app
--      role is still the right hygiene).
--
-- NOTE ON `users`: login and registration must look a user up by email
-- BEFORE any org context exists, so SELECT on users is permissive by design
-- (emails are globally unique). All other tenant tables are strictly fenced.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$
DECLARE
  t TEXT;
  strict_tables TEXT[] := ARRAY[
    'suppliers', 'documents', 'extracted_entities', 'evidence_sources',
    'analysis_results', 'claims', 'reviewer_actions', 'risk_reports',
    'tender_evaluations', 'entity_relations', 'audit_events', 'pipeline_jobs',
    'supplier_invites', 'supplier_timelines', 'api_keys', 'webhook_endpoints',
    'policy_rules', 'eval_benchmark_runs'
  ];
BEGIN
  -- Tenant fence for every strictly-scoped table
  FOREACH t IN ARRAY strict_tables LOOP
    IF NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = t) THEN
      RAISE NOTICE 'skipping % (table not created yet)', t;
      CONTINUE;
    END IF;
    EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
    EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
    EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t);
    EXECUTE format($p$CREATE POLICY tenant_isolation ON %I
      USING (org_id = current_setting('app.current_org', true)::uuid)
      WITH CHECK (org_id = current_setting('app.current_org', true)::uuid)$p$, t);
  END LOOP;

  -- users: readable for auth flows, fenced for writes
  IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'users') THEN
    ALTER TABLE users ENABLE ROW LEVEL SECURITY;
    ALTER TABLE users FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON users;
    EXECUTE 'CREATE POLICY tenant_isolation ON users FOR SELECT USING (true)';
    EXECUTE $p$CREATE POLICY tenant_write_isolation ON users
      USING (org_id = current_setting('app.current_org', true)::uuid)
      WITH CHECK (org_id = current_setting('app.current_org', true)::uuid)$p$;
  END IF;
END $$;

-- Rows written without an org context (NULL org_id) are invisible to every
-- tenant — the application layer stamps them (core/tenancy.py), so a NULL
-- here means something bypassed the app and is quarantined by default.
-- Verify after applying:
--   SELECT table_name, policy_name FROM pg_policies WHERE schemaname = 'public'
--     ORDER BY table_name;
