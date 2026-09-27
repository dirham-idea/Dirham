import asyncio
from datetime import datetime, timezone
from typing import Optional

from beanie import PydanticObjectId
from beanie.operators import In

from app.models.documentUploaded import ContractStatus, StageStatus
from app.models.job import JobStatus, ProcessingJob
from app.repositories.contract import ContractRepository
from app.services.activity import log_activity
from app.services.compliance_check import check_compliance, convert_clauses_for_compliance
from app.services.segmenter import extract_clauses
from app.services.policy_discovery import (
    draft_policies,
    fetch_sources,
    search_sources,
    verify_candidates,
)
from app.models.notification import NotificationType
from app.services.notifications import create_notification


async def _set_stage(
    contract,
    field: str,
    status: StageStatus,
    error: Optional[str] = None,
    policy_ids: Optional[list[str]] = None,
) -> None:
    """Updates one of the contract's stage sub-documents (`extraction` or
    `compliance`) in place — kept separate from business `status` so the UI
    never has to infer "treated" from null clauses/risks (FR-PIPE-06)."""
    stage = {
        "status": status,
        "error": error,
        "updated_at": datetime.now(timezone.utc),
    }
    if policy_ids is not None:
        stage["policy_ids"] = policy_ids
    await contract.update({"$set": {field: stage}})

    # Only DONE/FAILED are meaningful transitions worth an audit entry —
    # RUNNING is just "still going". Org-less contracts have no chain to
    # append to (log_activity is scoped by org_id).
    org_id = getattr(contract, "org_id", None)
    if org_id and status in (StageStatus.DONE, StageStatus.FAILED):
        await log_activity(
            org_id=org_id,
            actor_id="system",
            action_type=f"contract.{field}_{status.value}",
            target_type="contract",
            target_id=str(contract.id),
            metadata={"error": error} if error else {},
        )


async def _notify_creator(contract, body: str) -> None:
    """Job outcomes are contract status changes, so they're gated by the
    same contract_updates preference as a manual status edit."""
    creator_id = getattr(contract, "created_by", None)
    if creator_id:
        await create_notification(
            user_id=creator_id,
            type=NotificationType.CONTRACT_STATUS_CHANGED,
            body=body,
            link=f"/contracts/{contract.id}",
        )


async def _mark(job: ProcessingJob, **fields) -> None:
    fields["updated_at"] = datetime.now(timezone.utc)
    await job.set(fields)


def job_payload(job: ProcessingJob) -> dict:
    return {
        "job_id": str(job.id),
        "job_type": job.job_type,
        "status": job.status,
        "progress": job.progress,
        "stage_message": job.stage_message,
        "result": job.result,
        "error": job.error,
    }


# If a job hasn't reported any progress in this long, treat it as orphaned
# (e.g. the worker crashed mid-job) rather than "active" — otherwise a
# contract could show "still processing" forever with nothing left running
# to ever finish it. The worker's own heartbeat/progress updates happen far
# more often than this during normal operation, so this only ever kicks in
# for a genuinely dead job.
STALE_JOB_THRESHOLD_SECONDS = 900


async def get_active_job_for_contract(contract_id: str) -> Optional[ProcessingJob]:
    """Latest non-terminal (pending/running) job for a contract, if any —
    excluding jobs that have gone quiet long enough to be considered dead."""
    job = (
        await ProcessingJob.find(
            ProcessingJob.contract_id == contract_id,
            In(ProcessingJob.status, [JobStatus.PENDING, JobStatus.RUNNING]),
        )
        .sort("-created_at")
        .first_or_none()
    )
    if not job:
        return None

    # Mongo can hand back naive datetimes even though we always write
    # tz-aware UTC ones — normalize before subtracting so this never raises
    # on a naive/aware mismatch.
    updated_at = job.updated_at
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    age_seconds = (datetime.now(timezone.utc) - updated_at).total_seconds()
    if age_seconds > STALE_JOB_THRESHOLD_SECONDS:
        return None

    return job


async def run_extract_clauses_job(job_id: str, contract_id: str) -> None:
    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return

    await _mark(job, status=JobStatus.RUNNING, progress=10, stage_message="Reading contract text")

    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    if not contract:
        await _mark(job, status=JobStatus.FAILED, error="Contract not found")
        return

    await _set_stage(contract, "extraction", StageStatus.RUNNING)

    try:
        await _mark(job, progress=30, stage_message="Segmenting contract into clauses")
        # extract_clauses is a blocking LLM call — run off the event loop so
        # the NATS connection this worker holds open can keep servicing its
        # own keepalive traffic while the job runs (a call this long would
        # otherwise starve the loop and risk the server treating the
        # connection as stale).
        result = await asyncio.to_thread(extract_clauses, contract.content or "")
        clauses_data = [clause.model_dump() for clause in result.clauses]

        await _mark(job, progress=80, stage_message="Saving extracted clauses")
        update_fields = {
            "clauses": clauses_data,
            "status": ContractStatus.UNDER_REVIEW,
        }
        # Only fill in a category the extraction agent guessed if the user
        # never set one themselves — never override an explicit choice.
        if not contract.category:
            update_fields["category"] = result.category.value
        await contract.update({"$set": update_fields})
        await _set_stage(contract, "extraction", StageStatus.DONE)

        await _mark(
            job,
            status=JobStatus.COMPLETED,
            progress=100,
            stage_message="Done",
            result={"clauses": clauses_data},
        )
    except Exception as e:
        await contract.update({"$set": {"status": ContractStatus.PROCESSING_FAILED}})
        await _set_stage(contract, "extraction", StageStatus.FAILED, error=str(e))
        await _mark(job, status=JobStatus.FAILED, error=f"Clause extraction failed: {e}")
        await _notify_creator(contract, f'Clause extraction failed for "{contract.file_name}"')


async def run_compliance_check_job(job_id: str, contract_id: str) -> None:
    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return

    await _mark(job, status=JobStatus.RUNNING, progress=10, stage_message="Loading clauses")

    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    if not contract:
        await _mark(job, status=JobStatus.FAILED, error="Contract not found")
        return

    if not contract.clauses:
        await _mark(job, status=JobStatus.FAILED, error="No clauses found. Run extraction first.")
        return

    await _set_stage(contract, "compliance", StageStatus.RUNNING, policy_ids=job.policy_ids)

    try:
        clauses = convert_clauses_for_compliance(contract.clauses)

        await _mark(
            job,
            progress=30,
            stage_message="Running compliance and tariff risk agents",
        )
        result = await asyncio.to_thread(
            check_compliance,
            clauses=clauses,
            contract_id=contract_id,
            collection_name="company_policies",
            policy_ids=job.policy_ids,
        )

        findings = [finding.model_dump() for finding in result.findings]
        compliance_score = result.metrics.overall_score

        # FR-PIPE-09/D-9: compliance completing never moves the contract
        # past under_review on its own — approved/rejected/signed come only
        # from a human (the status endpoint or the approval workflow).
        await _mark(job, progress=85, stage_message="Saving findings")
        await contract.update({
            "$set": {
                "risks": findings,
                "compliance_score": compliance_score,
                "status": ContractStatus.UNDER_REVIEW,
                "policy_ids": job.policy_ids or [],
                "executive_summary": result.executive_summary,
                "recommendation": result.recommendation,
                "required_actions": result.required_actions,
                "failed_checks": result.failed_checks,
            }
        })
        await _set_stage(contract, "compliance", StageStatus.DONE, policy_ids=job.policy_ids)

        await _mark(
            job,
            status=JobStatus.COMPLETED,
            progress=100,
            stage_message="Done",
            result={
                "status": "completed",
                "findings": findings,
                "metrics": result.metrics.model_dump(),
                "compliance_score": compliance_score,
                "executive_summary": result.executive_summary,
                "recommendation": result.recommendation,
                "required_actions": result.required_actions,
                "failed_checks": result.failed_checks,
            },
        )
        await _notify_creator(
            contract, f'Compliance check finished for "{contract.file_name}": under_review'
        )
    except Exception as e:
        await contract.update({"$set": {"status": ContractStatus.PROCESSING_FAILED}})
        await _set_stage(contract, "compliance", StageStatus.FAILED, error=str(e), policy_ids=job.policy_ids)
        await _mark(job, status=JobStatus.FAILED, error=f"Compliance check failed: {e}")
        await _notify_creator(contract, f'Compliance check failed for "{contract.file_name}"')


async def run_discover_policies_job(job_id: str, contract_id: Optional[str] = None) -> None:
    """FR-POL-05: search → fetch → draft → verify. Nothing is saved here —
    candidates live in job.result until the user picks some to add."""
    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return

    params = job.params or {}
    field = params.get("policy_type", "")
    country = params.get("country", "")

    try:
        await _mark(job, status=JobStatus.RUNNING, progress=10, stage_message="Searching the web")
        hits = await asyncio.to_thread(search_sources, field, country)
        if not hits:
            await _mark(
                job, status=JobStatus.COMPLETED, progress=100, stage_message="No sources found",
                result={"candidates": [], "sources": []},
            )
            return

        await _mark(job, progress=35, stage_message=f"Reading {len(hits)} sources")
        sources = await asyncio.to_thread(fetch_sources, hits)
        source_list = [{"url": s.url, "title": s.title} for s in sources]
        if not sources:
            await _mark(
                job, status=JobStatus.COMPLETED, progress=100, stage_message="No readable sources",
                result={"candidates": [], "sources": []},
            )
            return

        await _mark(job, progress=60, stage_message=f"Drafting policies from {len(sources)} sources")
        drafted = await asyncio.to_thread(draft_policies, field, country, sources)
        candidates = verify_candidates(drafted, sources, field, country)

        await _mark(
            job, status=JobStatus.COMPLETED, progress=100, stage_message="Done",
            result={"candidates": candidates, "sources": source_list},
        )
    except Exception as e:
        # HTTPBaseException carries a user-facing message; str() of anything
        # else is the best we have.
        message = getattr(e, "message", None) or str(e)
        await _mark(job, status=JobStatus.FAILED, error=f"Policy discovery failed: {message}")
