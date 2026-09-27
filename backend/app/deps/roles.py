from beanie import PydanticObjectId
from fastapi import Depends, HTTPException

from app.deps.deps import get_current_user
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role, role_at_least
from app.models.user import User
from app.repositories.contract import ContractRepository
from app.services.organizations import get_user_role_in_org


def require_contract_role(min_role: Role):
    """
    Dependency factory: gates a contract-scoped endpoint by the caller's
    role in that contract's owning org. Returns the fetched contract so the
    endpoint doesn't need to look it up again.

    Contracts created before this model existed (or with no org_id for any
    other reason) have no org to check membership against, so they fall
    back to "creator only" rather than "anyone" (D-8) — the creator gets
    full (admin-equivalent) access, everyone else is forbidden.
    """

    async def dependency(
        contract_id: PydanticObjectId,
        user: User = Depends(get_current_user),
    ) -> ContractDocument:
        contract = await ContractRepository.get_contract_by_id(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Contract not found")

        org_id = getattr(contract, "org_id", None)
        if not org_id:
            if getattr(contract, "created_by", None) == str(user.id):
                return contract
            raise HTTPException(
                status_code=403,
                detail="This contract has no organization; only its creator can access it",
            )

        role = await get_user_role_in_org(str(user.id), org_id)
        if not role or not role_at_least(role, min_role):
            raise HTTPException(
                status_code=403,
                detail=f"Requires {min_role.value} role or higher on this contract's organization",
            )

        return contract

    return dependency
