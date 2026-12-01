import uuid

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

# SQLite configuration (check_same_thread=False allows FastAPI multi-threading);
# Postgres / Neon uses pool_pre_ping + pool_recycle to recover cleanly after scale-to-zero.
_is_sqlite = "sqlite" in settings.DATABASE_URL
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=not _is_sqlite,
    pool_recycle=300 if not _is_sqlite else -1,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    Base.metadata.create_all(bind=engine)
    # Lightweight schema upgrade for SQLite
    if "sqlite" in settings.DATABASE_URL:
        import sqlite3
        db_path = settings.DATABASE_URL.replace("sqlite:///", "")
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("PRAGMA table_info(analysis_results)")
            existing_cols = {row[1] for row in cursor.fetchall()}
            new_cols = [
                ("assessment_state", "VARCHAR(30) DEFAULT 'ASSESSED'"),
                ("evidence_coverage", "FLOAT DEFAULT 0.0"),
                ("assessment_confidence", "FLOAT DEFAULT 0.0"),
                ("provisional_reason", "TEXT"),
                ("rule_version", "VARCHAR(50) DEFAULT 'v2.0.0-trust-core'"),
                ("is_evidence_grounded", "INTEGER DEFAULT 0"),
                ("system_notices", "JSON DEFAULT '[]'"),
            ]
            for col_name, col_type in new_cols:
                if col_name not in existing_cols:
                    cursor.execute(f"ALTER TABLE analysis_results ADD COLUMN {col_name} {col_type}")

            cursor.execute("PRAGMA table_info(claims)")
            existing_claim_cols = {row[1] for row in cursor.fetchall()}
            if "model_version" not in existing_claim_cols:
                cursor.execute("ALTER TABLE claims ADD COLUMN model_version VARCHAR(50) DEFAULT 'v2.0.0-trust-core'")

            cursor.execute("PRAGMA table_info(suppliers)")
            existing_sup_cols = {row[1] for row in cursor.fetchall()}
            if "organization" not in existing_sup_cols:
                cursor.execute("ALTER TABLE suppliers ADD COLUMN organization VARCHAR(200) DEFAULT 'GLA Enterprise'")

            cursor.execute("PRAGMA table_info(extracted_entities)")
            existing_ent_cols = {row[1] for row in cursor.fetchall()}
            if "bounding_box" not in existing_ent_cols:
                cursor.execute("ALTER TABLE extracted_entities ADD COLUMN bounding_box JSON DEFAULT NULL")

            _migrate_org_columns(cursor)
            conn.commit()
            conn.close()
        except Exception:
            pass


# Tables that carry the tenant foreign key (mirrors schema.sql ownership)
_TENANT_TABLES = [
    "users", "suppliers", "documents", "extracted_entities", "evidence_sources",
    "analysis_results", "claims", "reviewer_actions", "risk_reports",
    "tender_evaluations", "entity_relations", "audit_events", "pipeline_jobs",
    "supplier_invites", "supplier_timelines", "api_keys", "webhook_endpoints",
    "policy_rules", "eval_benchmark_runs",
]


def _migrate_org_columns(cursor) -> None:
    """Backfill the multi-tenant migration on pre-existing SQLite databases.

    Fresh databases already have ``org_id`` from create_all and no legacy rows,
    so every step below is a no-op there. Legacy single-workspace rows are
    grouped into Organizations by their free-text ``organization`` value and
    every tenant row is pointed at the matching org (children inherit via
    parent joins); anything unattributable lands in the default workspace.
    """
    # 1. Ensure every tenant table has the org_id column
    for table in _TENANT_TABLES:
        cursor.execute(f"PRAGMA table_info({table})")
        cols = {row[1] for row in cursor.fetchall()}
        if cols and "org_id" not in cols:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN org_id VARCHAR(36)")

    # 2. Create Organizations from every legacy free-text workspace name
    legacy_names = {"VendorGuard"}
    for table in ("users", "suppliers", "policy_rules", "api_keys", "webhook_endpoints"):
        cursor.execute(f"PRAGMA table_info({table})")
        if {row[1] for row in cursor.fetchall()} >= {"organization"}:
            cursor.execute(f"SELECT DISTINCT organization FROM {table} WHERE organization IS NOT NULL AND organization != ''")
            legacy_names.update(row[0] for row in cursor.fetchall())
    name_to_id: dict = {}
    for name in sorted(legacy_names):
        cursor.execute("SELECT org_id FROM organizations WHERE name = ?", (name,))
        row = cursor.fetchone()
        if row:
            name_to_id[name] = row[0]
        else:
            org_id = str(uuid.uuid4())
            cursor.execute(
                "INSERT INTO organizations (org_id, name, plan, created_at) VALUES (?, ?, 'standard', CURRENT_TIMESTAMP)",
                (org_id, name),
            )
            name_to_id[name] = org_id
    default_org_id = name_to_id.get("VendorGuard") or next(iter(name_to_id.values()), None)
    if not default_org_id:
        return  # nothing to migrate

    # 3. Map tables that carry the legacy string directly
    for table in ("users", "suppliers", "policy_rules", "webhook_endpoints"):
        cursor.execute(f"PRAGMA table_info({table})")
        if {row[1] for row in cursor.fetchall()} >= {"organization", "org_id"}:
            for name, org_id in name_to_id.items():
                cursor.execute(
                    f"UPDATE {table} SET org_id = ? WHERE org_id IS NULL AND organization = ?",
                    (org_id, name),
                )

    # 4. Child tables inherit the org of their parent row
    parent_joins = [
        ("documents", "suppliers", "documents.supplier_id = suppliers.supplier_id"),
        ("extracted_entities", "documents", "extracted_entities.document_id = documents.document_id"),
        ("analysis_results", "suppliers", "analysis_results.supplier_id = suppliers.supplier_id"),
        ("risk_reports", "suppliers", "risk_reports.supplier_id = suppliers.supplier_id"),
        ("pipeline_jobs", "suppliers", "pipeline_jobs.supplier_id = suppliers.supplier_id"),
        ("supplier_invites", "suppliers", "supplier_invites.supplier_id = suppliers.supplier_id"),
        ("supplier_timelines", "suppliers", "supplier_timelines.supplier_id = suppliers.supplier_id"),
        ("evidence_sources", "suppliers", "evidence_sources.supplier_id = suppliers.supplier_id"),
        ("claims", "analysis_results", "claims.analysis_id = analysis_results.analysis_id"),
        ("reviewer_actions", "claims", "reviewer_actions.claim_id = claims.claim_id"),
        ("audit_events", "users", "audit_events.user_id = users.user_id"),
        ("tender_evaluations", "users", "tender_evaluations.created_by = users.user_id"),
        ("api_keys", "users", "api_keys.user_id = users.user_id"),
    ]
    for table, parent, condition in parent_joins:
        cursor.execute(f"PRAGMA table_info({table})")
        if "org_id" not in {row[1] for row in cursor.fetchall()}:
            continue
        cursor.execute(f"PRAGMA table_info({parent})")
        if "org_id" not in {row[1] for row in cursor.fetchall()}:
            continue
        cursor.execute(
            f"UPDATE {table} SET org_id = ({parent}.org_id) FROM {parent} "
            f"WHERE {table}.org_id IS NULL AND {condition} AND {parent}.org_id IS NOT NULL"
        )

    # 5. Anything still unattributed belongs to the default workspace
    for table in _TENANT_TABLES:
        cursor.execute(f"PRAGMA table_info({table})")
        if "org_id" in {row[1] for row in cursor.fetchall()}:
            cursor.execute(f"UPDATE {table} SET org_id = ? WHERE org_id IS NULL", (default_org_id,))
