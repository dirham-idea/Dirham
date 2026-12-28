"""Vault API (FR-INT-05): API key auth, exact bytes back, idempotent
deposits, org isolation, tampering detected. MinIO is replaced by a dict."""
import hashlib

import pytest

from app import exceptions
from app.minio import DocumentBucket
from app.services.activity import verify_org_chain
from tests.conftest import register

PDF = b"%PDF-1.4 attestation"


@pytest.fixture
def store(monkeypatch):
    objects: dict[str, bytes] = {}

    async def put_bytes(self, data, content_type, object_name=None, filename=None):
        objects[object_name] = data
        return object_name

    async def get(self, object_name):
        if object_name not in objects:
            raise exceptions.NotFound
        return objects[object_name], object_name, "application/pdf"

    monkeypatch.setattr(DocumentBucket, "put_bytes", put_bytes)
    monkeypatch.setattr(DocumentBucket, "get", get)
    return objects


async def _key(client) -> dict:
    await register(client)
    res = await client.post("/integrations/api/connect")
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['api_key']}"}


async def _deposit(client, headers, data=PDF, sha=None, ref="POL-1"):
    return await client.post(
        "/vault/documents", headers=headers, files={"file": ("a.pdf", data, "application/pdf")},
        data={"sha256": sha or hashlib.sha256(data).hexdigest(), "external_ref": ref,
              "doc_type": "Attestation", "title": "Attestation auto"},
    )


async def test_deposit_then_read_back_the_same_bytes(api, make_client, store):
    key = await _key(api)
    machine = make_client()  # no session cookie: the key alone must be enough
    first = await _deposit(machine, key)
    assert first.status_code == 201, first.text
    again = await _deposit(machine, key)
    assert again.json()["reference"] == first.json()["reference"]
    changed = await _deposit(machine, key, data=PDF + b" v2")
    assert changed.json()["reference"] != first.json()["reference"]

    url = f"/vault/documents/{first.json()['reference']}/file"
    assert (await machine.get(url, headers=key)).content == PDF

    listed = (await api.get("/integrations/api/documents")).json()
    assert len(listed) == 2
    assert (await api.get(f"/integrations/api/documents/{first.json()['reference']}/file")).content == PDF
    org_id = next(iter(store)).split("/")[0]
    assert (await verify_org_chain(org_id))["valid"]


async def test_key_is_required_hidden_and_revocable(api, make_client, store):
    key = await _key(api)
    machine = make_client()
    assert (await _deposit(machine, {})).status_code == 401
    assert (await _deposit(machine, {"Authorization": "Bearer drh_wrong"})).status_code == 401
    assert (await _deposit(api, {})).status_code == 401  # a session cookie is not a key
    listing = (await api.get("/integrations/")).text
    assert "key_sha256" not in listing and key["Authorization"].split()[1] not in listing

    await api.post("/integrations/api/connect")  # a new key revokes the old one
    assert (await _deposit(machine, key)).status_code == 401
    fresh = {"Authorization": f"Bearer {(await api.post('/integrations/api/connect')).json()['api_key']}"}
    assert (await _deposit(machine, fresh)).status_code == 201
    await api.post("/integrations/api/disconnect")
    assert (await _deposit(machine, fresh)).status_code == 401


async def test_bad_files_are_refused(api, store, monkeypatch):
    key = await _key(api)
    assert (await _deposit(api, key, data=b"<html>")).status_code == 415
    assert (await _deposit(api, key, sha="0" * 64)).status_code == 422
    from app.config import settings
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE", 10)
    assert (await _deposit(api, key)).status_code == 413
    assert store == {}


async def test_other_org_cannot_read_and_tampering_is_reported(api, make_client, store):
    key = await _key(api)
    ref = (await _deposit(api, key)).json()["reference"]
    other = make_client()
    other_key = await _key(other)
    assert (await other.get(f"/vault/documents/{ref}/file", headers=other_key)).status_code == 404
    assert (await other.get(f"/integrations/api/documents/{ref}/file")).status_code == 404

    store[next(iter(store))] = PDF + b" altered"
    assert (await api.get(f"/vault/documents/{ref}/file", headers=key)).status_code == 500
