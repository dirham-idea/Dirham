import hashlib

import pymongo.errors
from beanie import PydanticObjectId

from app.exceptions import MediaNotSupported, NotFound, ValidationError, VaultIntegrityError
from app.minio import DocumentBucket
from app.models.vault import VaultDocument
from app.services.activity import log_activity


def _bucket() -> DocumentBucket:
    return DocumentBucket(file_prefix="vault")


async def deposit(
    org_id: str, actor_id: str, data: bytes, sha256: str, external_ref: str, doc_type: str, title: str
) -> VaultDocument:
    """Stores the exact bytes received. Sending the same file again returns
    the first deposit, so a client can retry safely after a timeout."""
    if not data.startswith(b"%PDF-"):
        raise MediaNotSupported("Only PDF files can be deposited")
    if hashlib.sha256(data).hexdigest() != sha256.lower():
        raise ValidationError("The file does not match its SHA-256 fingerprint")

    doc = VaultDocument(
        org_id=org_id, external_ref=external_ref, doc_type=doc_type, title=title,
        sha256=sha256.lower(), size=len(data),
    )
    # File first: a record must never point at bytes that were not stored.
    # The object name is the fingerprint, so a retry rewrites the same bytes.
    await _bucket().put_bytes(data, "application/pdf", object_name=doc.object_name, filename=f"{external_ref}.pdf")
    try:
        await doc.insert()
    except pymongo.errors.DuplicateKeyError:
        return await VaultDocument.find_one(
            VaultDocument.org_id == org_id,
            VaultDocument.external_ref == external_ref,
            VaultDocument.sha256 == doc.sha256,
        )
    await log_activity(
        org_id=org_id, actor_id=actor_id, action_type="vault.document_deposited",
        target_type="vault_document", target_id=str(doc.id),
        metadata={"external_ref": external_ref, "sha256": doc.sha256},
    )
    return doc


async def read(org_id: str, document_id: PydanticObjectId) -> tuple[VaultDocument, bytes]:
    doc = await VaultDocument.find_one(VaultDocument.id == document_id, VaultDocument.org_id == org_id)
    if not doc:
        raise NotFound("Document not found")
    data, _, _ = await _bucket().get(doc.object_name)
    if hashlib.sha256(data).hexdigest() != doc.sha256:
        raise VaultIntegrityError()
    return doc, data
