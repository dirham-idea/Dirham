from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from app.config import settings
from app.deps.api_key import require_api_key
from app.exceptions import FileTooLarge
from app.models.integrations import Integration
from app.models.vault import VaultDocument
from app.services import vault

# Called by other applications with an API key, not by the browser: mounted
# in main.py without the cookie dependency.
router = APIRouter(prefix="/vault", tags=["Vault"])


def vault_response(doc: VaultDocument) -> dict:
    return {
        "reference": str(doc.id),
        "external_ref": doc.external_ref,
        "doc_type": doc.doc_type,
        "title": doc.title,
        "sha256": doc.sha256,
        "size": doc.size,
        "archived_at": doc.created_at.isoformat(),
    }


def pdf_response(doc: VaultDocument, data: bytes) -> Response:
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{doc.id}.pdf"', "Cache-Control": "no-store"},
    )


@router.post("/documents", status_code=201)
async def deposit_document(
    file: UploadFile = File(...),
    sha256: str = Form(..., pattern="^[0-9a-fA-F]{64}$"),
    external_ref: str = Form(..., min_length=1, max_length=100),
    doc_type: str = Form(..., min_length=1, max_length=50),
    title: str = Form(..., min_length=1, max_length=200),
    caller: Integration = Depends(require_api_key),
):
    data = await file.read(settings.MAX_UPLOAD_SIZE + 1)
    if len(data) > settings.MAX_UPLOAD_SIZE:
        raise FileTooLarge()
    doc = await vault.deposit(
        caller.org_id, caller.connected_by or "api", data, sha256, external_ref, doc_type, title
    )
    return vault_response(doc)


@router.get("/documents/{document_id}/file")
async def get_document_file(document_id: PydanticObjectId, caller: Integration = Depends(require_api_key)):
    return pdf_response(*await vault.read(caller.org_id, document_id))
