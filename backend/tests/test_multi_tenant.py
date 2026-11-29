"""
Multi-tenant isolation tests (schema.sql adoption).

Self-registration always starts its own organization. These tests prove that
one workspace's suppliers, documents, reports and audit trail are invisible to
another workspace — through the API and at the session-guard level — and that
the seeded workspace members still see each other's data.
"""
import io

import pytest

from tests.conftest import anon_client, admin_client, client


def _register_org(name: str, email: str):
    """Register a fresh user -> isolated org. Returns (auth-headers client, user)."""
    c = anon_client()
    res = c.post("/api/auth/register", json={
        "name": name, "email": email, "password": "Isolated@123",
    })
    assert res.status_code == 201, res.text
    token = res.json()["access_token"]
    user = res.json()["user"]
    c.headers.update({"Authorization": f"Bearer {token}"})
    return c, user


def _create_supplier(c, name: str) -> dict:
    res = c.post("/api/suppliers", json={"name": name})
    assert res.status_code in (200, 201), res.text
    return res.json()


def _upload_text_doc(c, supplier_id: str, name: str, body: str) -> dict:
    res = c.post(
        f"/api/suppliers/{supplier_id}/documents",
        files={"file": (name, io.BytesIO(body.encode()), "text/plain")},
        data={"document_type": "GST"},
    )
    assert res.status_code in (200, 201), res.text
    return res.json()


# ---------------------------------------------------------------- workspace creation

def test_each_registration_gets_its_own_workspace():
    _, user_a = _register_org("Org Alpha Owner", "alpha.owner@test.local")
    _, user_b = _register_org("Org Beta Owner", "beta.owner@test.local")
    assert user_a["organization"] != user_b["organization"]


# ---------------------------------------------------------------- read isolation

def test_cross_tenant_supplier_and_report_invisible():
    client_a, _ = _register_org("Alpha Viewer", "alpha.data@test.local")
    client_b, _ = _register_org("Beta Viewer", "beta.data@test.local")

    supplier = _create_supplier(client_a, "Alpha Confidential Manufacturing")
    sid = supplier["supplier_id"] if "supplier_id" in supplier else supplier["id"]

    _upload_text_doc(client_a, sid, "alpha_gst.txt",
                     "Tax Registration: GSTIN 27AAPFU0939F1Z5 PAN AAPFU0939F")

    # B's supplier list never contains A's supplier
    listed = client_b.get("/api/suppliers").json()
    items = listed if isinstance(listed, list) else listed.get("suppliers", listed.get("items", []))
    ids = {s.get("supplier_id", s.get("id")) for s in items}
    assert sid not in ids

    # Direct detail, report and graph access are all 404 for the other org
    assert client_b.get(f"/api/suppliers/{sid}").status_code == 404
    assert client_b.get(f"/api/suppliers/{sid}/report").status_code == 404
    assert client_b.get(f"/api/suppliers/{sid}/graph").status_code == 404
    assert client_b.get(f"/api/suppliers/{sid}/alerts").status_code == 404

    # ...while the owning org still sees everything
    assert client_a.get(f"/api/suppliers/{sid}").status_code == 200


def test_cross_tenant_claim_verification_has_no_evidence_pool():
    client_a, _ = _register_org("Alpha Claimant", "alpha.claims@test.local")
    client_b, _ = _register_org("Beta Claimant", "beta.claims@test.local")

    supplier = _create_supplier(client_a, "Alpha Evidence Holder")
    sid = supplier["supplier_id"] if "supplier_id" in supplier else supplier["id"]
    _upload_text_doc(client_a, sid, "alpha_pan.txt", "PAN AAPFU0939F holder Alpha Ltd")

    # B cannot verify claims against A's evidence pool — it resolves as empty,
    # so the endpoint reports no evidence (400) rather than A's documents
    res = client_b.post("/api/claims/verify", json={
        "claim_text": "The supplier PAN is AAPFU0939F",
        "supplier_id": sid,
    })
    assert res.status_code == 400, res.text
    assert "No evidence" in res.json()["detail"]


def test_admin_member_list_is_org_scoped():
    _, outsider = _register_org("Outsider Person", "outsider.member@test.local")

    # The workspace admin (TestOrg) must not see users from other orgs...
    emails = [u["email"] for u in admin_client.get("/api/admin/users").json()]
    assert "outsider.member@test.local" not in emails
    assert "admin@test.local" in emails  # ...but does see own members

    # ...and cannot change an outsider's role (invisible -> 404)
    res = admin_client.patch(f"/api/admin/users/{outsider['user_id']}", json={"role": "reviewer"})
    assert res.status_code == 404


# ---------------------------------------------------------------- write guard

def test_cross_tenant_write_is_blocked_at_session_level():
    from app.core.database import SessionLocal
    from app.core.tenancy import CrossTenantWriteError, set_session_org
    from app.models.entities import Supplier

    db = SessionLocal()
    try:
        alpha = db.query(Supplier).filter(
            Supplier.name == "Alpha Confidential Manufacturing").first()
        assert alpha, "isolation test requires the supplier created earlier"

        # A session bound to a different org cannot write that row
        other_org = (alpha.org_id or "") + "-different"
        set_session_org(db, other_org)
        alpha.name = "Hijacked Name"
        with pytest.raises(CrossTenantWriteError):
            db.flush()
        db.rollback()

        # New rows are stamped with the session's org automatically
        set_session_org(db, other_org)
        stamped = Supplier(name="Org Stamped Supplier")
        db.add(stamped)
        db.flush()
        assert stamped.org_id == other_org
        db.rollback()
    finally:
        db.close()


# ---------------------------------------------------------------- shared workspace

def test_seeded_workspace_members_still_share_their_org():
    """The regression guard: multi-tenancy isolates orgs, not colleagues.
    The seeded procurement user's suppliers stay visible to their workspace."""
    supplier = _create_supplier(client, "Shared Workspace Supplier")
    sid = supplier["supplier_id"] if "supplier_id" in supplier else supplier["id"]

    from tests.conftest import reviewer_client
    res = reviewer_client.get(f"/api/suppliers/{sid}")
    assert res.status_code == 200, "same-org colleague must see the supplier"
