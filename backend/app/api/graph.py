from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.models.entities import Supplier, Document, ExtractedEntity
from app.services.graph_engine import graph_engine
from app.core.security import get_current_user
from app.models.entities import User
from app.core.config import settings
from data.fixtures.demo_data import DEMO_SUPPLIERS

router = APIRouter()

@router.get("/{supplier_id}/graph")
def get_supplier_relationship_graph(
    supplier_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns NetworkX generated graph topology (nodes, edges, centrality signals)
    for interactive visualization.
    """
    demo_match = next((d for d in DEMO_SUPPLIERS if d["supplier_id"] == supplier_id), None)
    supplier = db.query(Supplier).filter(Supplier.supplier_id == supplier_id).first()
    
    if not supplier:
        raise HTTPException(status_code=404, detail="Supplier not found")

    docs = db.query(Document.document_id).filter_by(supplier_id=supplier_id)
    if not settings.DEMO_MODE or docs.first():
        demo_match = None
    names = db.query(ExtractedEntity.entity_value).filter(
        ExtractedEntity.document_id.in_([d.document_id for d in docs]),
        ExtractedEntity.entity_type == "DIRECTOR",
    ).distinct()
    supplier_data = demo_match if demo_match else {
        "supplier_id": supplier.supplier_id,
        "name": supplier.name,
        "address": supplier.address,
        "status": supplier.status,
        "directors": [{"name": name, "other_companies": []} for (name,) in names]
    }

    graph_payload = graph_engine.build_supplier_subgraph(supplier_data)
    return graph_payload
