"""FR-SIGN-01/02: real signature capture on the signed transition, and a
paginated PDF export. MinIO isn't available to the test app (no lifespan —
see backend/AGENTS.md), so DocumentBucket.put_bytes/get are stubbed at
their boundary, same as this repo stubs LLM agents."""
import base64

from app.minio import DocumentBucket
from app.models.activity import ActivityLog
from app.models.documentUploaded import ContractDocument, ContractStatus
from app.models.organization import Membership, Organization, Role
from app.services.pdf_export import generate_contract_pdf
from tests.conftest import register

_PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
_SIGNATURE_DATA_URL = "data:image/png;base64," + base64.b64encode(_PNG_1PX).decode()


async def _fake_put_bytes(self, data, content_type, object_name=None, filename=None):
    return "fake-signature-key"


async def _fake_get(self, object_name):
    return _PNG_1PX, "signature.png", "image/png"


async def _approved_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        clauses=[{"clause_id": "1", "text": "Some clause text.", "level": 1}],
        org_id=str(org.id),
        created_by=owner_id,
        status=ContractStatus.APPROVED,
    )
    await contract.insert()
    return contract


async def test_signing_requires_a_signature(api):
    owner = await register(api)
    contract = await _approved_contract(owner["id"])

    res = await api.put(f"/contract/{contract.id}/status", json={"new_status": "signed"})
    assert res.status_code == 400
    assert "signature" in res.json()["error"]["message"].lower()


async def test_signing_stores_signature_and_audits_it(api, monkeypatch):
    monkeypatch.setattr(DocumentBucket, "put_bytes", _fake_put_bytes)

    owner = await register(api)
    contract = await _approved_contract(owner["id"])

    res = await api.put(
        f"/contract/{contract.id}/status",
        json={"new_status": "signed", "signature_image": _SIGNATURE_DATA_URL},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["signature"]["signer_id"] == owner["id"]
    assert body["signature"]["signer_name"] == owner["full_name"]
    assert body["signature"]["image_key"] == "fake-signature-key"

    updated = await ContractDocument.get(contract.id)
    assert updated.status == ContractStatus.SIGNED
    assert updated.signature.image_key == "fake-signature-key"

    signed_events = await ActivityLog.find(
        ActivityLog.org_id == contract.org_id, ActivityLog.action_type == "contract.signed"
    ).to_list()
    assert len(signed_events) == 1
    assert signed_events[0].metadata["signer_name"] == owner["full_name"]


async def test_signing_rejects_a_malformed_payload(api, monkeypatch):
    monkeypatch.setattr(DocumentBucket, "put_bytes", _fake_put_bytes)
    owner = await register(api)
    contract = await _approved_contract(owner["id"])

    res = await api.put(
        f"/contract/{contract.id}/status",
        json={"new_status": "signed", "signature_image": "not-a-data-url"},
    )
    assert res.status_code == 400


async def test_export_pdf_produces_real_pdf_bytes(db):
    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        clauses=[{"clause_id": "1", "text": "Some clause text.", "heading": "Clause 1", "level": 1}],
    )
    await contract.insert()

    pdf_bytes = await generate_contract_pdf(contract)
    assert pdf_bytes.startswith(b"%PDF")


async def test_export_pdf_includes_signature_block_when_signed(db, monkeypatch):
    monkeypatch.setattr(DocumentBucket, "get", _fake_get)

    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        clauses=[{"clause_id": "1", "text": "Some clause text.", "level": 1}],
        status=ContractStatus.SIGNED,
    )
    contract.signature = {
        "image_key": "fake-signature-key",
        "signer_id": "user-1",
        "signer_name": "Jane Doe",
    }
    await contract.insert()
    reloaded = await ContractDocument.get(contract.id)

    pdf_bytes = await generate_contract_pdf(reloaded)
    # Page content streams are Flate-compressed, so the signer's name isn't
    # searchable in the raw bytes — confirm the signature branch actually
    # ran (fetched the image via DocumentBucket.get) and produced a valid,
    # larger PDF instead.
    assert pdf_bytes.startswith(b"%PDF")
    unsigned = await generate_contract_pdf(
        ContractDocument(file_name="nda.txt", file_id="f1", content="v1", clauses=reloaded.clauses)
    )
    assert len(pdf_bytes) > len(unsigned)


async def test_export_pdf_endpoint_returns_pdf(api):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt", file_id="f1", content="v1", org_id=str(org.id), created_by=owner["id"]
    )
    await contract.insert()

    res = await api.get(f"/contract/{contract.id}/export.pdf")
    assert res.status_code == 200
    assert res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF")
