"""#46: a compliance check accepts only active, indexed policies, and a
policy's save records whether it reached the index. The embedder is stubbed
at TextDocumentProcessor.embed_template; the job publisher is stubbed."""

import pytest

from app.api import contract as contract_api
from app.exceptions import LLMUnavailable
from app.models.documentUploaded import ContractDocument
from app.models.policy import Clause, IndexStatus, PoStatus, Template
from app.repositories.policy import TemplateRepository
from app.services.embedding import ResponseSchema, TextDocumentProcessor
from tests.conftest import register


@pytest.fixture
def published(monkeypatch):
    sent = []

    async def fake_publish(job_type, job_id, contract_id):
        sent.append(job_id)

    monkeypatch.setattr(contract_api, "publish_job", fake_publish)
    return sent


async def _contract(user):
    contract = ContractDocument(
        file_name="nda.txt", file_id="f", content="v1", created_by=user["id"],
        clauses=[{"clause_id": "1", "text": "Unlimited liability.", "level": 1}],
    )
    return await contract.insert()


async def _policy(user, status=PoStatus.ACTIVE, index_status=IndexStatus.INDEXED, name="Liability"):
    return await Template(
        name=name, country="DZ", policy_type="Finance", status=status, created_by=user["email"],
        index_status=index_status, clauses=[Clause(title="Cap", text="Capped at 50%")],
    ).insert()


async def _check(api, contract, policy):
    return await api.post(f"/contract/{contract.id}/compliance-check", json={"policy_ids": [str(policy.id)]})


async def test_active_indexed_policy_starts_a_check(api, published):
    user = await register(api)
    res = await _check(api, await _contract(user), await _policy(user))
    assert res.status_code == 202, res.text
    assert len(published) == 1


async def test_legacy_policy_without_index_status_is_accepted(api, published):
    user = await register(api)
    res = await _check(api, await _contract(user), await _policy(user, index_status=None))
    assert res.status_code == 202, res.text


@pytest.mark.parametrize("status", [PoStatus.DRAFT, PoStatus.ARCHIVED])
async def test_inactive_policy_is_refused_with_a_reason(api, published, status):
    user = await register(api)
    res = await _check(api, await _contract(user), await _policy(user, status=status))
    assert res.status_code == 400
    assert res.json()["error"]["message"].startswith(f'Policy "Liability" is {status.value}: activate it')
    assert published == []


async def test_deleted_policy_does_not_exist(api, published):
    user = await register(api)
    res = await _check(api, await _contract(user), await _policy(user, status=PoStatus.DELETED))
    assert res.status_code == 400 and "do not exist in your library" in res.text
    assert published == []


async def test_unindexed_policy_is_refused(api, published):
    user = await register(api)
    res = await _check(api, await _contract(user), await _policy(user, index_status=IndexStatus.FAILED))
    assert res.status_code == 400 and "could not be indexed" in res.text
    assert published == []


async def test_save_records_whether_the_policy_was_indexed(db, monkeypatch):
    calls = {"fail": True}

    async def embed(template):
        if calls["fail"]:
            raise LLMUnavailable("embedder down")
        return ResponseSchema(success=True, message="ok", data={"clauses_count": 1, "dense_only": 0})

    monkeypatch.setattr(TextDocumentProcessor, "embed_template", embed)
    template = await TemplateRepository.create(Template(
        name="Liability", country="DZ", policy_type="Finance", created_by="a@b.c",
        clauses=[Clause(title="Cap", text="Capped at 50%")],
    ))
    stored = await Template.get(template.id)
    assert stored.index_status == IndexStatus.FAILED and stored.index_error == "embedder down"

    from app.dto.policy import TemplateUpdateSchema

    calls["fail"] = False
    await TemplateRepository.update(str(template.id), TemplateUpdateSchema(description="v2"))
    stored = await Template.get(template.id)
    assert stored.index_status == IndexStatus.INDEXED and stored.index_error is None


async def test_starter_policy_starts_a_check_and_a_strangers_does_not(api, published):
    user = await register(api)
    contract = await _contract(user)
    starter = await _policy({"email": "seed-script"}, name="Starter")
    res = await _check(api, contract, starter)
    assert res.status_code == 202, res.text

    stranger = await _policy({"email": "stranger@example.com"}, name="Stranger's")
    # Another contract: the first one's check is still running, which is a 409.
    res = await _check(api, await _contract(user), stranger)
    assert res.status_code == 400 and "do not exist in your library" in res.text
