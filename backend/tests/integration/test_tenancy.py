"""Cross-org access and org-less contracts (D-8, FR-PIPE-10)."""
from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from tests.conftest import register


async def _org_with_contract(owner_id: str) -> ContractDocument:
    org = Organization(name="Acme", created_by=owner_id)
    await org.insert()
    await Membership(user_id=owner_id, org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="nda.txt", file_id="f1", content="v1", org_id=str(org.id), created_by=owner_id)
    await contract.insert()
    return contract


async def test_creator_can_access_org_less_contract(api):
    owner = await register(api)
    contract = ContractDocument(file_name="draft.txt", file_id="f2", content="v1", created_by=owner["id"])
    await contract.insert()
    res = await api.put(f"/contract/{contract.id}", json={"content": "v2"})
    assert res.status_code == 200, res.text


async def test_non_creator_cannot_access_org_less_contract(api, make_client):
    owner = await register(api)
    contract = ContractDocument(file_name="draft.txt", file_id="f3", content="v1", created_by=owner["id"])
    await contract.insert()
    other_client = make_client()
    await register(other_client)
    res = await other_client.put(f"/contract/{contract.id}", json={"content": "hacked"})
    assert res.status_code == 403
