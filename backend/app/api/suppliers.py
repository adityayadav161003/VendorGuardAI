from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.entities import Supplier, Document, ExtractedEntity, EvidenceSource
from app.schemas.supplier import SupplierCreate, SupplierResponse, SupplierUpdate
from app.services.audit import record_event
from app.services.evidence_store import stable_evidence_id
from app.services.registry_lookup import verify_ifsc_live
from app.core.security import get_current_user, require_roles
from app.models.entities import User
from app.core.config import settings
from data.fixtures.demo_data import DEMO_SUPPLIERS

router = APIRouter()

@router.get("", response_model=List[SupplierResponse])
def list_suppliers(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all registered suppliers, seeded with demo fixtures if empty."""
    suppliers = db.query(Supplier).order_by(Supplier.created_at).offset(max(0, skip)).limit(max(1, min(limit, 200))).all()
    if settings.DEMO_MODE and not suppliers and not skip:
        # Seed initial demo suppliers
        for ds in DEMO_SUPPLIERS:
            s = Supplier(
                supplier_id=ds["supplier_id"],
                name=ds["name"],
                business_type=ds["business_type"],
                industry=ds["industry"],
                website=ds.get("website"),
                address=ds.get("address"),
                status=ds.get("status", "REVIEW_PENDING")
            )
            db.add(s)
        db.commit()
        suppliers = db.query(Supplier).all()
    return suppliers

@router.get("/{supplier_id}", response_model=SupplierResponse)
def get_supplier(supplier_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    supplier = db.query(Supplier).filter(Supplier.supplier_id == supplier_id).first()
    if not supplier:
        if not settings.DEMO_MODE:
            raise HTTPException(status_code=404, detail="Supplier not found")
        # Fallback check demo fixtures
        for ds in DEMO_SUPPLIERS:
            if ds["supplier_id"] == supplier_id:
                s = Supplier(
                    supplier_id=ds["supplier_id"],
                    name=ds["name"],
                    business_type=ds["business_type"],
                    industry=ds["industry"],
                    website=ds.get("website"),
                    address=ds.get("address"),
                    status=ds.get("status", "REVIEW_PENDING")
                )
                db.add(s)
                db.commit()
                return s
        raise HTTPException(status_code=404, detail="Supplier not found")
    return supplier

@router.post("", response_model=SupplierResponse, status_code=201)
def create_supplier(payload: SupplierCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    supplier = Supplier(
        name=payload.name,
        business_type=payload.business_type,
        industry=payload.industry,
        website=payload.website,
        address=payload.address,
        status="REVIEW_PENDING"
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    record_event(db, "SUPPLIER_CREATED", supplier.supplier_id, user_id=current_user.user_id, details={"name": supplier.name})
    db.commit()
    supplier.created_by = current_user.user_id
    db.commit()
    return supplier


VALID_SUPPLIER_STATUSES = {"REVIEW_PENDING", "VERIFIED", "FLAGGED", "REJECTED"}


@router.patch("/{supplier_id}", response_model=SupplierResponse)
def update_supplier(
    supplier_id: str,
    payload: SupplierUpdate,
    db: Session = Depends(get_db),
    reviewer: User = Depends(require_roles("reviewer")),
):
    """Edit supplier profile fields / record the human review status decision."""
    supplier = db.query(Supplier).filter(Supplier.supplier_id == supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="No fields to update provided")

    if "status" in changes and changes["status"] not in VALID_SUPPLIER_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status '{changes['status']}'. Allowed: {', '.join(sorted(VALID_SUPPLIER_STATUSES))}"
        )

    for field, value in changes.items():
        setattr(supplier, field, value)

    db.commit()
    db.refresh(supplier)
    record_event(db, "SUPPLIER_UPDATED", supplier_id, user_id=reviewer.user_id, details={"changed_fields": sorted(changes.keys())})
    db.commit()
    return supplier


@router.post("/{supplier_id}/verify-ifsc")
def verify_supplier_ifsc(
    supplier_id: str,
    ifsc: Optional[str] = Query(default=None, description="IFSC code to verify; defaults to extracted IFSC on file"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Verifies a supplier's IFSC code via Razorpay's public IFSC API and records provenance."""
    supplier = db.query(Supplier).filter(Supplier.supplier_id == supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    target_ifsc = (ifsc or "").strip().upper()
    if not target_ifsc:
        ent = (
            db.query(ExtractedEntity)
            .join(Document, ExtractedEntity.document_id == Document.document_id)
            .filter(Document.supplier_id == supplier_id, ExtractedEntity.entity_type == "IFSC")
            .order_by(ExtractedEntity.created_at.desc())
            .first()
        )
        if not ent:
            raise HTTPException(status_code=422, detail="No IFSC code provided or extracted for this supplier.")
        target_ifsc = ent.entity_value.strip().upper()

    result = verify_ifsc_live(target_ifsc)
    evidence_id = None
    if result.get("verified") is not None:
        evidence_id = stable_evidence_id("ev-ifsc", supplier_id, target_ifsc)
        existing = db.query(EvidenceSource).filter(EvidenceSource.evidence_id == evidence_id).first()
        if not existing:
            db.add(EvidenceSource(
                evidence_id=evidence_id,
                supplier_id=supplier_id,
                source_type="EXTERNAL_REGISTRY",
                title=f"IFSC Directory Lookup ({target_ifsc})",
                url=result.get("url"),
                snippet=result.get("snippet", ""),
                reliability_score=0.95 if result["verified"] else 0.90,
            ))
        record_event(
            db,
            "REGISTRY_IFSC_CHECKED",
            supplier_id,
            user_id=current_user.user_id,
            details={"ifsc": target_ifsc, "verified": result["verified"]},
        )
        db.commit()

    return {**result, "supplier_id": supplier_id, "evidence_id": evidence_id}

@router.post("/{supplier_id}/verify-cin")
def verify_supplier_cin(
    supplier_id: str,
    cin: str = Query(..., max_length=32),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Compare a public CIN with the supplier's legal name via GLEIF."""
    from app.services.registry_lookup import lookup_cin

    supplier = db.query(Supplier).filter_by(supplier_id=supplier_id).first()
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")
    try:
        result = lookup_cin(cin, supplier.name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    evidence_id = None
    if "snippet" in result:
        evidence_id = stable_evidence_id("ev-cin", supplier_id, result["cin"], result["snippet"], result["url"])
        if not db.query(EvidenceSource).filter_by(evidence_id=evidence_id).first():
            db.add(EvidenceSource(evidence_id=evidence_id, supplier_id=supplier_id,
                                  source_type="EXTERNAL_REGISTRY", title="GLEIF CIN cross-check",
                                  url=result["url"], snippet=result["snippet"]))
    record_event(db, "REGISTRY_CIN_CHECKED", supplier_id, user_id=current_user.user_id,
                 details={"cin": result["cin"], "verified": result["verified"], "evidence_id": evidence_id})
    db.commit()
    return {**result, "supplier_id": supplier_id, "evidence_id": evidence_id}
