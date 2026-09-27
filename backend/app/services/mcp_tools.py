"""Business logic behind every MCP bridge tool (FR-AI-10, #62).

Kept separate from `mcp_bridge.py`'s thin protocol glue so it's plain,
directly testable async functions — every function here re-derives the
caller's access exactly the way the REST API does (`check_contract_access`,
the same org-scoped list query as `GET /contract/`), because the MCP
bridge is the only thing standing between Hermes and our data: Hermes
itself is never trusted with unscoped access.
"""
from typing import List, Optional

from beanie import PydanticObjectId

from app.deps.roles import check_contract_access
from app.exceptions import NotFound
from app.models.organization import Membership, Role
from app.models.user import User
from app.repositories.contract import ContractRepository
from app.repositories.policy import TemplateRepository
from app.services.mcp_identity import McpIdentity

# Keeps a single wide search/list from blowing up the prompt this feeds
# into — the assistant asks a follow-up tool call if it needs more.
MAX_RESULTS = 10


async def _resolve_user(identity: McpIdentity) -> User:
    user = await User.get(identity.user_id)
    if not user:
        raise NotFound("User not found")
    return user


async def list_my_contracts(identity: McpIdentity) -> List[dict]:
    """Every contract the caller can see — same org-membership scoping as
    `GET /contract/` (app/api/contract.py)."""
    user = await _resolve_user(identity)
    memberships = await Membership.find(Membership.user_id == str(user.id)).to_list()
    org_ids = [m.org_id for m in memberships]
    contracts = await ContractRepository.list_contracts(
        skip=0, limit=MAX_RESULTS * 2, org_ids=org_ids, user_id=str(user.id)
    )
    return [
        {
            "id": str(c.id),
            "file_name": c.file_name,
            "status": c.status.value,
            "category": c.category,
        }
        for c in contracts[:MAX_RESULTS]
    ]


async def get_contract(identity: McpIdentity, contract_id: str) -> dict:
    """One contract's status, category, compliance score and risk findings.
    Raises NotFound for anything the caller can't see — never a partial
    or vague-but-still-informative result (D-12: no fabricated/leaked
    detail through a side channel)."""
    user = await _resolve_user(identity)
    if not PydanticObjectId.is_valid(contract_id):
        raise NotFound("Contract not found")
    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    if not contract:
        raise NotFound("Contract not found")
    await check_contract_access(contract, user, Role.VIEWER)

    return {
        "id": str(contract.id),
        "file_name": contract.file_name,
        "status": contract.status.value,
        "category": contract.category,
        "compliance_score": contract.compliance_score,
        "risks": contract.risks or [],
        "clause_count": len(contract.clauses or []),
    }


async def search_clauses(identity: McpIdentity, contract_id: str, query: str) -> List[dict]:
    """Clauses of one contract whose heading or text contains `query`
    (plain substring — grounding, not semantic search). Same access check
    as get_contract."""
    user = await _resolve_user(identity)
    if not PydanticObjectId.is_valid(contract_id):
        raise NotFound("Contract not found")
    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    if not contract:
        raise NotFound("Contract not found")
    await check_contract_access(contract, user, Role.VIEWER)

    q = query.strip().lower()
    if not q:
        return []
    matches = [
        {"clause_id": c.clause_id, "heading": c.heading, "text": c.text}
        for c in (contract.clauses or [])
        if q in (c.text or "").lower() or q in (c.heading or "").lower()
    ]
    return matches[:MAX_RESULTS]


async def search_policies(
    identity: McpIdentity,
    query: Optional[str] = None,
    country: Optional[str] = None,
    policy_type: Optional[str] = None,
) -> List[dict]:
    """Policies from the caller's own library. Policies aren't org-scoped
    in this codebase (Template.created_by is the owner) — always scoped
    to the token's own email, which is the tenancy boundary for this
    tool. Never the global catalog: a policy someone else drafted, even
    in the same org, doesn't leak through here."""
    user = await _resolve_user(identity)
    templates = await TemplateRepository.list_templates(
        country=country, policy_type=policy_type, q=query, created_by=user.email
    )
    return [
        {
            "id": str(t.id),
            "name": t.name,
            "country": t.country,
            "policy_type": t.policy_type,
            "description": t.description,
        }
        for t in templates[:MAX_RESULTS]
    ]
