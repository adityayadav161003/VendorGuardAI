# Reference materials

Archived external submissions (originally received as `files (1).zip`) kept as
design references. Nothing here is imported by the application.

## `schema.sql` — multi-tenant PostgreSQL schema  **(ADOPTED 2026-11-07)**

The tenant model in this file is now implemented:

- `organizations` table, `org_id` foreign key on every tenant-owned table —
  see `app/core/tenancy.py` (`OrgScopedMixin`) and `app/models/entities.py`.
- Application-layer isolation for **all** databases: reads are transparently
  filtered to the session's org and writes are stamped/validated
  (`do_orm_execute` + `before_flush` session events).
- PostgreSQL deployments additionally get the row-level-security fence from
  `backend/scripts/apply_rls_postgres.sql` (the `FORCE ROW LEVEL SECURITY` +
  `current_setting('app.current_org')` design is taken from this file).
- Row-level isolation is proven by `backend/tests/test_multi_tenant.py`.

Deliberate deviations from the file as written: identifiers stay 36-char UUID
strings (consistent with the existing SQLAlchemy models), roles keep the
`procurement_officer` naming, and `users` SELECT is permissive under RLS so
pre-auth login can resolve an email before an org context exists.

## `india.py` / `test_india_validators.py` — offline identifier validators

**Not integrated: functionally a duplicate.** The backend already implements
the same checks in `backend/app/services/validators.py` (GSTIN base-36
checksum, state codes, embedded-PAN rule, PAN holder types, IFSC pattern,
GSTIN↔PAN cross-check) and additionally validates CIN. The zip's tests import
from a module path (`app.validators.india`) that does not exist in this repo;
equivalent coverage already lives in `backend/tests/test_validators.py`.
Kept here in case a leaner re-implementation is ever wanted.
