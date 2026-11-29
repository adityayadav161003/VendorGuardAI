"""
Multi-tenant isolation layer (schema.sql adoption).

Every tenant-owned row carries an ``org_id`` foreign key to ``organizations``.
Isolation is enforced in two independent layers:

1. **Application layer (always active, any database):** SQLAlchemy session
   events scoped to the per-request session.
   - Reads: every ORM query executed on a session that carries an org context
     is transparently filtered to that org via ``with_loader_criteria`` —
     a cross-tenant read is impossible even if a router forgets a filter.
   - Writes: rows inserted without an org are stamped with the session's org;
     inserting or mutating a row belonging to a *different* org raises
     ``CrossTenantWriteError``.

2. **Database layer (PostgreSQL deployments):** Row Level Security policies
   (``scripts/apply_rls_postgres.sql``) using ``current_setting('app.current_org')``.
   The session begins each transaction with ``SET LOCAL app.current_org`` so a
   query that somehow bypasses the application layer is still fenced by the
   database itself.

The org context lives in ``session.info["org_id"]`` (set by
``get_current_user``), not in a ContextVar: dependency and endpoint code runs
across threadpool tasks, and the session object is the one thing every part of
a request shares. Sessions opened outside a request (seed scripts, background
pipeline workers) carry no org and operate unfiltered by design; the two
worker sites propagate the request's org explicitly.
"""

import uuid
from typing import Optional

from sqlalchemy import Column, ForeignKey, String, event, text
from sqlalchemy.orm import Session, declared_attr, with_loader_criteria

ORG_SESSION_KEY = "org_id"


class OrgScopedMixin:
    """Mixin for every tenant-owned table (mirrors schema.sql).

    ``declared_attr`` is required so every mapped subclass receives its own
    ForeignKey object rather than a shared instance (SQLAlchemy mixin rules).
    Nullable at the database level so legacy SQLite rows can be backfilled by
    ``init_db``; the application layer stamps every new row (see write guard).
    """

    @declared_attr
    def org_id(cls):
        return Column(String(36), ForeignKey("organizations.org_id"), index=True, nullable=True)


class CrossTenantWriteError(Exception):
    """A session with an org context attempted to write another org's row."""


def set_session_org(db: Session, org_id: Optional[str]) -> None:
    """Bind an org to a session (request handler or propagated worker session)."""
    db.info[ORG_SESSION_KEY] = org_id


def get_session_org(db: Session) -> Optional[str]:
    return db.info.get(ORG_SESSION_KEY)


def is_valid_org_id(org_id: Optional[str]) -> bool:
    try:
        uuid.UUID(str(org_id))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def ensure_org(db: Session, name: str) -> "tuple[str, str]":
    """Find-or-create an Organization by name. Returns (org_id, effective_name).

    Org names are unique; on collision a numeric suffix is appended so
    self-registration never fails because of a taken display name.
    """
    from app.models.entities import Organization  # lazy: avoid circular import

    base_name = (name or "Workspace").strip()[:140] or "Workspace"
    existing = db.query(Organization).filter(Organization.name == base_name).first()
    if existing:
        return existing.org_id, existing.name

    candidate = base_name
    suffix = 2
    while db.query(Organization).filter(Organization.name == candidate).first():
        candidate = f"{base_name} ({suffix})"
        suffix += 1
    org = Organization(name=candidate)
    db.add(org)
    db.commit()
    db.refresh(org)
    return org.org_id, org.name


# ---------------------------------------------------------------- read guard

@event.listens_for(Session, "do_orm_execute")
def _filter_reads_to_org(execute_state):
    """Restrict every ORM SELECT on an org-scoped session to that org."""
    if execute_state.is_column_load or execute_state.is_relationship_load:
        return
    org_id = execute_state.session.info.get(ORG_SESSION_KEY)
    if not org_id:
        return
    execute_state.statement = execute_state.statement.options(
        with_loader_criteria(
            OrgScopedMixin,
            lambda cls: cls.org_id == org_id,
            include_aliases=True,
        )
    )


# ---------------------------------------------------------------- write guard

@event.listens_for(Session, "before_flush")
def _guard_org_writes(session, flush_context, instances):
    """Stamp new rows with the session's org; reject cross-org writes."""
    org_id = session.info.get(ORG_SESSION_KEY)
    if not org_id:
        return
    for obj in list(session.new) + list(session.dirty):
        if isinstance(obj, OrgScopedMixin):
            if obj.org_id is None:
                obj.org_id = org_id
            elif obj.org_id != org_id:
                raise CrossTenantWriteError(
                    f"Blocked write to a row owned by another organization "
                    f"(row org {obj.org_id!r}, session org {org_id!r})."
                )


# ------------------------------------------------------- postgres RLS bridge

@event.listens_for(Session, "after_begin")
def _set_postgres_org_setting(session, transaction, connection):
    """Open each transaction with the tenant GUC consumed by the RLS policies."""
    if connection.dialect.name != "postgresql":
        return
    org_id = session.info.get(ORG_SESSION_KEY)
    if org_id and is_valid_org_id(org_id):
        connection.execute(
            text("SELECT set_config('app.current_org', :org, true)"), {"org": org_id}
        )
