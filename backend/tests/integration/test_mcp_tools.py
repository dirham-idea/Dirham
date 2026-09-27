"""MCP bridge tool authorization matrix (#62): every tool must re-derive the
caller's real access, exactly like the REST API, since Hermes itself is
never trusted with unscoped data."""
import pytest

from app.exceptions import NotFound
from app.models.documentUploaded import ContractDocument
from app.models.organization import Membership, Organization, Role
from app.models.policy import PoStatus, Template
from app.models.user import User
from app.services import mcp_tools
from app.services.mcp_identity import McpIdentity


async def _user(email: str) -> User:
    user = User(email=email, hashed_password="x", full_name="Test User")
    await user.insert()
    return user


async def _org_with_contract(owner: User) -> ContractDocument:
    org = Organization(name="Acme", created_by=str(owner.id))
    await org.insert()
    await Membership(user_id=str(owner.id), org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        org_id=str(org.id),
        created_by=str(owner.id),
        clauses=[{"clause_id": "1", "text": "Confidentiality survives termination.", "heading": "Confidentiality", "level": 1}],
    )
    await contract.insert()
    return contract, org


async def test_outsider_cannot_get_contract(db):
    owner = await _user("owner@example.com")
    outsider = await _user("outsider@example.com")
    contract, _ = await _org_with_contract(owner)

    identity = McpIdentity(user_id=str(outsider.id), email=outsider.email)
    with pytest.raises(Exception):
        await mcp_tools.get_contract(identity, str(contract.id))


async def test_owner_can_get_contract(db):
    owner = await _user("owner2@example.com")
    contract, _ = await _org_with_contract(owner)

    identity = McpIdentity(user_id=str(owner.id), email=owner.email)
    result = await mcp_tools.get_contract(identity, str(contract.id))
    assert result["id"] == str(contract.id)
    assert result["file_name"] == "nda.txt"


async def test_viewer_can_get_contract_but_outsider_cannot(db):
    owner = await _user("owner3@example.com")
    viewer = await _user("viewer3@example.com")
    outsider = await _user("outsider3@example.com")
    contract, org = await _org_with_contract(owner)
    await Membership(user_id=str(viewer.id), org_id=str(org.id), role=Role.VIEWER).insert()

    viewer_identity = McpIdentity(user_id=str(viewer.id), email=viewer.email)
    result = await mcp_tools.get_contract(viewer_identity, str(contract.id))
    assert result["id"] == str(contract.id)

    outsider_identity = McpIdentity(user_id=str(outsider.id), email=outsider.email)
    with pytest.raises(Exception):
        await mcp_tools.get_contract(outsider_identity, str(contract.id))


async def test_get_contract_404s_on_malformed_or_missing_id(db):
    owner = await _user("owner4@example.com")
    identity = McpIdentity(user_id=str(owner.id), email=owner.email)

    with pytest.raises(NotFound):
        await mcp_tools.get_contract(identity, "not-an-object-id")
    with pytest.raises(NotFound):
        await mcp_tools.get_contract(identity, "0" * 24)


async def test_search_clauses_scoped_like_get_contract(db):
    owner = await _user("owner5@example.com")
    outsider = await _user("outsider5@example.com")
    contract, _ = await _org_with_contract(owner)

    owner_identity = McpIdentity(user_id=str(owner.id), email=owner.email)
    results = await mcp_tools.search_clauses(owner_identity, str(contract.id), "confidentiality")
    assert len(results) == 1
    assert results[0]["clause_id"] == "1"

    outsider_identity = McpIdentity(user_id=str(outsider.id), email=outsider.email)
    with pytest.raises(Exception):
        await mcp_tools.search_clauses(outsider_identity, str(contract.id), "confidentiality")


async def test_list_my_contracts_scoped_to_caller_org(db):
    owner = await _user("owner6@example.com")
    outsider = await _user("outsider6@example.com")
    await _org_with_contract(owner)

    owner_identity = McpIdentity(user_id=str(owner.id), email=owner.email)
    owner_results = await mcp_tools.list_my_contracts(owner_identity)
    assert len(owner_results) == 1

    outsider_identity = McpIdentity(user_id=str(outsider.id), email=outsider.email)
    outsider_results = await mcp_tools.list_my_contracts(outsider_identity)
    assert outsider_results == []


async def test_search_policies_scoped_to_callers_own_library(db):
    owner = await _user("owner7@example.com")
    other = await _user("other7@example.com")
    mine = Template(
        name="My NDA Policy", country="QA", policy_type="Commercial",
        created_by=owner.email, status=PoStatus.ACTIVE,
    )
    await mine.insert()
    theirs = Template(
        name="Their NDA Policy", country="QA", policy_type="Commercial",
        created_by=other.email, status=PoStatus.ACTIVE,
    )
    await theirs.insert()

    identity = McpIdentity(user_id=str(owner.id), email=owner.email)
    results = await mcp_tools.search_policies(identity)
    names = {r["name"] for r in results}
    assert "My NDA Policy" in names
    assert "Their NDA Policy" not in names
