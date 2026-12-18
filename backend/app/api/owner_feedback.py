"""Owner decisions on findings and requirements for the next version
(FR-REV-05/06). Decisions and requirements feed the review round (#78) and
the requirement check (#80); they are never sent to the compliance agents."""
from datetime import datetime, timezone
from typing import Optional

from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends, HTTPException
from pydantic import BaseModel

from app.deps.deps import get_current_user
from app.deps.roles import require_contract_role
from app.models.contract_analysis import ContractAnalysis
from app.models.job import JobType, ProcessingJob
from app.models.review_round import ReviewRound
from app.models.documentUploaded import ContractDocument
from app.models.organization import Role
from app.models.owner_feedback import DecisionKind, FindingDecision, OwnerRequirement, RequirementBound
from app.models.user import User
from app.services.activity import log_activity
from app.services.jetstream import publish_job
from app.services.jobs import get_active_job_for_contract
from app.services.owner_feedback import decision_error, requirement_error

router = APIRouter(prefix="/contract", tags=["Review rounds"])


def _decision_out(d: FindingDecision) -> dict:
    return {
        "id": str(d.id),
        "version": d.version,
        "fingerprint": d.fingerprint,
        "decision": d.decision.value,
        "justification": d.justification,
        "author_id": d.author_id,
        "author_name": d.author_name,
        "carried_from_version": d.carried_from_version,
        "updated_at": d.updated_at.isoformat(),
    }


def _requirement_out(r: OwnerRequirement) -> dict:
    return {
        "id": str(r.id),
        "for_version": r.for_version,
        "target_clause_id": r.target_clause_id,
        "target_topic": r.target_topic,
        "expected": r.expected,
        "bound": r.bound.model_dump(mode="json") if r.bound else None,
        "author_id": r.author_id,
        "updated_at": r.updated_at.isoformat(),
    }


async def _latest_analysis(contract_id: str) -> Optional[ContractAnalysis]:
    return await ContractAnalysis.find(ContractAnalysis.contract_id == contract_id).sort(
        "-version", "-checked_at"
    ).first_or_none()


async def _log(contract: ContractDocument, user: User, action: str, metadata: dict) -> None:
    if contract.org_id:
        await log_activity(
            org_id=contract.org_id, actor_id=str(user.id), action_type=action,
            target_type="contract", target_id=str(contract.id), metadata=metadata,
        )


@router.get("/{contract_id}/decisions")
async def list_decisions(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """The owner's decisions on the findings of the latest analysis. The
    findings themselves are unchanged on the contract: a dismissed finding
    keeps its verdict and is shown with "dismissed by X: reason"."""
    analysis = await _latest_analysis(str(contract_id))
    if analysis is None:
        return {"version": None, "decisions": []}
    rows = await FindingDecision.find(
        FindingDecision.contract_id == str(contract_id), FindingDecision.version == analysis.version
    ).to_list()
    return {"version": analysis.version, "decisions": [_decision_out(d) for d in rows]}


class DecisionIn(BaseModel):
    decision: DecisionKind
    justification: Optional[str] = None


@router.put("/{contract_id}/findings/{fingerprint}/decision")
async def put_decision(
    contract_id: PydanticObjectId,
    fingerprint: str,
    body: DecisionIn,
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-REV-05: decide on one finding of the latest analysis, by its
    fingerprint. Recording it changes nothing on the finding."""
    error = decision_error(body.decision, body.justification)
    if error:
        raise HTTPException(status_code=400, detail=error)
    analysis = await _latest_analysis(str(contract_id))
    if analysis is None or not any(f.get("fingerprint") == fingerprint for f in analysis.findings):
        raise HTTPException(status_code=404, detail="This finding is not in the latest analysis")

    justification = (body.justification or "").strip() or None
    existing = await FindingDecision.find_one(
        FindingDecision.contract_id == str(contract_id), FindingDecision.version == analysis.version,
        FindingDecision.fingerprint == fingerprint,
    )
    now = datetime.now(timezone.utc)
    if existing:
        existing.decision = body.decision
        existing.justification = justification
        existing.author_id = str(user.id)
        existing.author_name = user.full_name
        existing.carried_from_version = None
        existing.updated_at = now
        await existing.save()
        decision = existing
    else:
        decision = FindingDecision(
            org_id=contract.org_id, contract_id=str(contract_id), version=analysis.version,
            fingerprint=fingerprint, decision=body.decision, justification=justification,
            author_id=str(user.id), author_name=user.full_name,
        )
        await decision.insert()

    # Ids and the decision only: the reason is the owner's text and stays
    # out of the activity chain.
    await _log(contract, user, "finding.decision_recorded", {
        "fingerprint": fingerprint, "decision": body.decision.value, "version": analysis.version,
    })
    return _decision_out(decision)


@router.delete("/{contract_id}/findings/{fingerprint}/decision")
async def delete_decision(
    contract_id: PydanticObjectId,
    fingerprint: str,
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    analysis = await _latest_analysis(str(contract_id))
    existing = analysis and await FindingDecision.find_one(
        FindingDecision.contract_id == str(contract_id), FindingDecision.version == analysis.version,
        FindingDecision.fingerprint == fingerprint,
    )
    if not existing:
        raise HTTPException(status_code=404, detail="No decision on this finding")
    await existing.delete()
    await _log(contract, user, "finding.decision_cleared", {"fingerprint": fingerprint, "version": analysis.version})
    return {"status": "deleted"}


@router.get("/{contract_id}/requirements")
async def list_requirements(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.VIEWER)),
):
    """FR-REV-06: the contract's requirements, newest first. Each says the
    version it was written for; the round report (#81) says which were met."""
    rows = await OwnerRequirement.find(OwnerRequirement.contract_id == str(contract_id)).sort("-created_at").to_list()
    return [_requirement_out(r) for r in rows]


class RequirementIn(BaseModel):
    target_clause_id: Optional[str] = None
    target_topic: Optional[str] = None
    expected: str
    bound: Optional[RequirementBound] = None


def _check_requirement(body: RequirementIn, contract: ContractDocument) -> None:
    error = requirement_error(
        body.target_clause_id, body.target_topic, body.expected, body.bound.fact if body.bound else None,
        [c.clause_id for c in contract.clauses or []],
    )
    if error:
        raise HTTPException(status_code=400, detail=error)


@router.post("/{contract_id}/requirements", status_code=201)
async def create_requirement(
    contract_id: PydanticObjectId,
    body: RequirementIn,
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    _check_requirement(body, contract)
    requirement = OwnerRequirement(
        org_id=contract.org_id, contract_id=str(contract_id), for_version=contract.version + 1,
        target_clause_id=body.target_clause_id or None, target_topic=(body.target_topic or "").strip() or None,
        expected=body.expected.strip(), bound=body.bound, author_id=str(user.id),
    )
    await requirement.insert()
    await _log(contract, user, "requirement.created", {"requirement_id": str(requirement.id)})
    return _requirement_out(requirement)


async def _own_requirement(contract_id: str, requirement_id: str) -> OwnerRequirement:
    if not PydanticObjectId.is_valid(requirement_id):
        raise HTTPException(status_code=404, detail="Requirement not found")
    requirement = await OwnerRequirement.get(PydanticObjectId(requirement_id))
    # Scoped to this contract, which require_contract_role already scoped
    # to the caller's org: an id from another contract is a 404.
    if not requirement or requirement.contract_id != contract_id:
        raise HTTPException(status_code=404, detail="Requirement not found")
    return requirement


@router.patch("/{contract_id}/requirements/{requirement_id}")
async def update_requirement(
    contract_id: PydanticObjectId,
    requirement_id: str,
    body: RequirementIn = Body(...),
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    requirement = await _own_requirement(str(contract_id), requirement_id)
    _check_requirement(body, contract)
    requirement.target_clause_id = body.target_clause_id or None
    requirement.target_topic = (body.target_topic or "").strip() or None
    requirement.expected = body.expected.strip()
    requirement.bound = body.bound
    requirement.updated_at = datetime.now(timezone.utc)
    await requirement.save()
    await _log(contract, user, "requirement.updated", {"requirement_id": requirement_id})
    return _requirement_out(requirement)


@router.delete("/{contract_id}/requirements/{requirement_id}")
async def delete_requirement(
    contract_id: PydanticObjectId,
    requirement_id: str,
    user: User = Depends(get_current_user),
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    requirement = await _own_requirement(str(contract_id), requirement_id)
    await requirement.delete()
    await _log(contract, user, "requirement.deleted", {"requirement_id": requirement_id})
    return {"status": "deleted"}


@router.post("/{contract_id}/rounds/latest/requirements/retry", status_code=202)
async def retry_requirement_check(
    contract_id: PydanticObjectId,
    contract: ContractDocument = Depends(require_contract_role(Role.EDITOR)),
):
    """FR-REV-06: the Retry of a requirement check that failed, as a job."""
    round_ = await ReviewRound.find(
        ReviewRound.contract_id == str(contract_id), ReviewRound.status == "done"
    ).sort("-computed_at", "-_id").first_or_none()
    if round_ is None:
        raise HTTPException(status_code=404, detail="No review round to check")
    if await get_active_job_for_contract(str(contract_id)):
        raise HTTPException(status_code=409, detail="A job is already running for this contract")
    job = ProcessingJob(contract_id=str(contract_id), job_type=JobType.REQUIREMENT_CHECK)
    await job.insert()
    await publish_job(JobType.REQUIREMENT_CHECK.value, str(job.id), str(contract_id))
    return {"job_id": str(job.id)}
