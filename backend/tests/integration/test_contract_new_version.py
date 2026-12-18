"""FR-REV-01 (#76): a new version is uploaded into the same contract. The
previous file is kept, the version bumps, both stages go stale and
extraction is queued as a job. MinIO and the job publisher are stubbed (the
test app has no lifespan, see backend/AGENTS.md)."""
import pytest

from app.api import contract as contract_api
from app.minio import DocumentBucket
from app.models.activity import ActivityLog
from app.models.contract_version import ContractVersion
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from tests.conftest import register


@pytest.fixture
def storage(monkeypatch):
    stored: dict[str, tuple[bytes, str]] = {"f1": (b"v1 file", "v1.pdf")}

    async def fake_put(self, file, object_name=None):
        stored[object_name] = (await file.read(), file.filename)
        return object_name

    async def fake_get(self, object_name):
        if object_name not in stored:
            from app.exceptions import NotFound
            raise NotFound
        data, name = stored[object_name]
        return data, name, "application/pdf"

    monkeypatch.setattr(DocumentBucket, "put", fake_put)
    monkeypatch.setattr(DocumentBucket, "get", fake_get)
    return stored


@pytest.fixture
def published(monkeypatch):
    sent = []

    async def fake_publish(job_type, job_id, contract_id):
        sent.append((job_type, job_id))

    monkeypatch.setattr(contract_api, "publish_job", fake_publish)
    return sent


async def _contract(owner_id: str, status=ContractStatus.UNDER_REVIEW) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="v1.pdf", file_id="f1", content="Article 1. Old text.", status=status,
        org_id=str(org.id), created_by=owner_id,
        clauses=[{"clause_id": "1", "text": "Old text.", "level": 1}],
    )
    contract.extraction.status = StageStatus.DONE
    contract.compliance.status = StageStatus.DONE
    await contract.insert()
    return contract


async def test_file_version_keeps_old_file_bumps_version_and_queues_extraction(api, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"], status=ContractStatus.APPROVED)

    res = await api.post(
        f"/contract/{contract.id}/versions",
        data={"expected_version": str(contract.version)},
        files={"file": ("v2.pdf", b"v2 file", "application/pdf")},
    )
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["version"] == contract.version + 1

    updated = await ContractDocument.get(contract.id)
    assert updated.version == contract.version + 1
    assert updated.file_id != "f1" and updated.file_id in storage
    assert updated.content is None  # the extraction job reads the new file
    assert updated.extraction.status == StageStatus.STALE
    assert updated.compliance.status == StageStatus.STALE
    assert updated.status == ContractStatus.UNDER_REVIEW  # earlier approval no longer applies
    assert "f1" in storage  # never deleted

    entry = await ContractVersion.find_one(ContractVersion.contract_id == str(contract.id))
    assert entry.source == "upload"
    assert entry.file_id == updated.file_id and entry.file_name == "v2.pdf"
    assert entry.previous_file_id == "f1"

    job = await ProcessingJob.get(body["job_id"])
    assert job.job_type == JobType.EXTRACT_CLAUSES
    assert published == [(JobType.EXTRACT_CLAUSES.value, body["job_id"])]

    log = await ActivityLog.find_one(ActivityLog.action_type == "contract.version_uploaded")
    assert log.metadata == {"version": updated.version, "file_name": "v2.pdf"}

    listed = (await api.get(f"/contract/{contract.id}/versions")).json()
    assert listed[0]["has_file"] is True and listed[0]["previous_file_name"] == "v1.pdf"

    old = await api.get(f"/contract/{contract.id}/versions/1/file")
    assert old.status_code == 200 and old.content == b"v1 file"
    new = await api.get(f"/contract/{contract.id}/versions/{updated.version}/file")
    assert new.status_code == 200 and new.content == b"v2 file"


async def test_pasted_text_version_sets_content_and_has_no_file(api, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"])

    res = await api.post(f"/contract/{contract.id}/versions", data={"content": "Article 1. New text."})
    assert res.status_code == 202, res.text

    updated = await ContractDocument.get(contract.id)
    assert updated.content == "Article 1. New text."
    assert (await api.get(f"/contract/{contract.id}/versions/{updated.version}/file")).status_code == 404
    assert (await api.get(f"/contract/{contract.id}/versions/1/file")).status_code == 200

    listed = (await api.get(f"/contract/{contract.id}/versions")).json()
    assert listed[0]["source"] == "upload" and listed[0]["has_file"] is False


async def test_stale_expected_version_is_409_and_stores_nothing(api, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"])

    res = await api.post(
        f"/contract/{contract.id}/versions",
        data={"expected_version": str(contract.version - 1 if contract.version > 1 else 99)},
        files={"file": ("v2.pdf", b"v2 file", "application/pdf")},
    )
    assert res.status_code == 409
    assert res.json()["error"]["extra_details"]["current_version"] == contract.version
    assert list(storage) == ["f1"] and published == []


async def test_signed_contract_is_409(api, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"], status=ContractStatus.SIGNED)

    res = await api.post(f"/contract/{contract.id}/versions", data={"content": "New text."})
    assert res.status_code == 409
    assert "amendment" in res.json()["error"]["message"]
    assert (await ContractDocument.get(contract.id)).version == contract.version
    assert published == []


async def test_running_job_is_409(api, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"])
    await ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK).insert()

    res = await api.post(f"/contract/{contract.id}/versions", data={"content": "New text."})
    assert res.status_code == 409


async def test_viewer_gets_403_and_non_member_403(api, make_client, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"])
    viewer_client = make_client()
    viewer = await register(viewer_client)
    await Membership(user_id=viewer["id"], org_id=contract.org_id, role=Role.VIEWER).insert()
    outsider_client = make_client()
    await register(outsider_client)

    for client in (viewer_client, outsider_client):
        res = await client.post(f"/contract/{contract.id}/versions", data={"content": "New text."})
        assert res.status_code == 403
    assert (await viewer_client.get(f"/contract/{contract.id}/versions/1/file")).status_code == 200
    assert (await outsider_client.get(f"/contract/{contract.id}/versions/1/file")).status_code == 403


async def test_bad_input_is_400(api, storage, published):
    owner = await register(api)
    contract = await _contract(owner["id"])

    assert (await api.post(f"/contract/{contract.id}/versions", data={})).status_code == 400
    res = await api.post(
        f"/contract/{contract.id}/versions", files={"file": ("v2.exe", b"x", "application/octet-stream")}
    )
    assert res.status_code == 400
    assert list(storage) == ["f1"]


async def test_version_file_out_of_range_is_404(api, storage):
    owner = await register(api)
    contract = await _contract(owner["id"])
    assert (await api.get(f"/contract/{contract.id}/versions/{contract.version + 1}/file")).status_code == 404


async def test_retry_reruns_extraction_when_old_clauses_remain(api, published):
    owner = await register(api)
    contract = await _contract(owner["id"])
    contract.extraction.status = StageStatus.FAILED
    await contract.save()

    res = await api.post(f"/contract/{contract.id}/retry")
    assert res.status_code == 202
    job = await ProcessingJob.get(res.json()["job_id"])
    assert job.job_type == JobType.EXTRACT_CLAUSES
