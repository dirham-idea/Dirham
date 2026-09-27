from beanie import PydanticObjectId
from fastapi import Depends, HTTPException

from app.deps.deps import get_current_user
from app.models.documentUploaded import ContractDocument
from app.models.job import ProcessingJob
from app.models.organization import Role, role_at_least
from app.models.user import User
from app.repositories.contract import ContractRepository
from app.services.organizations import get_user_role_in_org


async def check_contract_access(contract: ContractDocument, user: User, min_role: Role) -> None:
    """
    Raises 403 unless `user` has at least `min_role` in the contract's org.

    Contracts created before the org/roles model existed (or with no
    org_id for any other reason) have no org to check membership against,
    so they fall back to "creator only" rather than "anyone" (D-8) — the
    creator gets full (admin-equivalent) access, everyone else is
    forbidden.
    """
    org_id = getattr(contract, "org_id", None)
    if not org_id:
        if getattr(contract, "created_by", None) == str(user.id):
            return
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


def require_contract_role(min_role: Role):
    """
    Dependency factory: gates a contract-scoped endpoint (path param
    `contract_id`) by the caller's role in that contract's owning org.
    Returns the fetched contract so the endpoint doesn't need to look it up
    again.
    """

    async def dependency(
        contract_id: PydanticObjectId,
        user: User = Depends(get_current_user),
    ) -> ContractDocument:
        contract = await ContractRepository.get_contract_by_id(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Contract not found")

        await check_contract_access(contract, user, min_role)
        return contract

    return dependency


def require_job_contract_role(min_role: Role):
    """
    Same as require_contract_role, but for job-scoped endpoints (path param
    `job_id`) — a job carries no org of its own, so this authorizes through
    the org of the contract it belongs to (FR-PIPE-10). Returns the fetched
    job.
    """

    async def dependency(
        job_id: PydanticObjectId,
        user: User = Depends(get_current_user),
    ) -> ProcessingJob:
        job = await ProcessingJob.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")

        if job.contract_id is None:
            # Contract-less jobs (policy discovery) belong to whoever started
            # them; 404 rather than 403 so job ids can't be probed.
            if job.created_by != user.email:
                raise HTTPException(status_code=404, detail="Job not found")
            return job

        contract = await ContractRepository.get_contract_by_id(PydanticObjectId(job.contract_id))
        if not contract:
            raise HTTPException(status_code=404, detail="Contract not found")

        await check_contract_access(contract, user, min_role)
        return job

    return dependency
