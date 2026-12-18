import asyncio
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from beanie import PydanticObjectId
from beanie.operators import In

from app import exceptions
from app.config import get_config, settings
from app.minio import DocumentBucket
from app.logger import logger
from app.models.contract_analysis import ContractAnalysis
from app.models.review_round import ReviewRound
from app.services.owner_feedback import apply_requirement_check
from app.services.round_reconciliation import fingerprint
from app.services.versioning import attach_clauses_snapshot, clauses_snapshot, record_review_round
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus
from app.services.jurisdictions import coverage_gaps, merge_extracted, verify_codes
from app.models.job import JobStatus, JobType, ProcessingJob
from app.repositories.contract import ContractRepository
from app.services.activity import log_activity
from app.services.compliance_check import check_compliance, convert_clauses_for_compliance, resolve_policy_context
from app.services.embedding import TextDocumentProcessor
from app.services.extractor import DocumentExtractor
from app.services.fact_extractor import extract_facts, schemas_for
from app.services.domain_analysis import (
    clauses_for,
    domain_name,
    domain_order,
    merge_runs,
    rescore_with_domain,
    run_domain,
    run_domains,
)
from app.services.cross_domain_rules import risks as cross_domain_risks
from app.services.law_aggregator import aggregate, allowed_from_reports, summarize as summarize_law_report
from app.services.law_coordinator import route_clauses
from app.services.law_domains import registry as law_domain_registry
from app.services.llm import llm_call_timeout
from app.services.law_graph import LawGraph
from app.services.contract_templates import check_contract
from app.services.law_retrieval import LawContext, decide_coverage, format_law_context, record_findings, resolve_law_context
from app.services.segmenter import extract_clauses
from app.services.policy_discovery import (
    allowed_patterns,
    draft_policies,
    fetch_sources,
    search_sources,
    verify_candidates,
)
from app.models.notification import NotificationType
from app.models.organization import Membership, Role
from app.services.notifications import create_notification
from app.services.integrations.webhook import deliver_event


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


async def _notify_org_admins_ready_for_review(contract) -> None:
    """The creator alone can't act on a contract that reaches
    under_review — approving requires the Admin role (FR-PIPE-09). Without
    this, nobody who *can* decide is ever told a decision is needed."""
    org_id = getattr(contract, "org_id", None)
    if not org_id:
        return

    admins = await Membership.find(Membership.org_id == org_id, Membership.role == Role.ADMIN).to_list()
    for admin in admins:
        await create_notification(
            user_id=admin.user_id,
            type=NotificationType.CONTRACT_STATUS_CHANGED,
            body=f'"{contract.file_name}" is ready for review',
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
        await _fail_orphaned_job(job, contract_id)
        return None

    return job


async def _extract_raw_text(contract) -> str:
    """Fetches the originally uploaded file from MinIO and OCRs/parses it,
    off the event loop. This used to run synchronously inside
    `upload_contract` (FR-EXT-05/D-3): a slow OCR round-trip blocked the
    request, and a raw `"Error: ..."` string from a failed extraction was
    saved straight into `content` as if it were the real contract text.
    Moving it here means it now shares the extraction stage's normal
    running/failed lifecycle instead."""
    if not contract.file_id:
        raise exceptions.ExtractionFailed("No file or content available to extract")

    doc_bucket = DocumentBucket(file_prefix="contracts")
    data, filename, _content_type = await doc_bucket.get(contract.file_id)

    suffix = Path(filename).suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(data)
        tmp_path = Path(tmp.name)

    try:
        document_extract = DocumentExtractor(get_config())
        return await asyncio.to_thread(document_extract.extract, tmp_path)
    finally:
        tmp_path.unlink(missing_ok=True)


_ORPHANED_JOB_ERROR = "Stopped responding — the worker may have crashed or lost the message."


async def _fail_orphaned_job(job: ProcessingJob, contract_id: str) -> None:
    """A job stuck at pending/running with no heartbeat for
    STALE_JOB_THRESHOLD_SECONDS almost certainly means the worker that owned
    it died or lost the message. Surface that as a real failure — on both
    the job and the contract's matching stage — instead of leaving the
    contract stuck looking identical to one that was simply never
    processed (#68)."""
    await _mark(job, status=JobStatus.FAILED, error=_ORPHANED_JOB_ERROR)

    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    if not contract:
        return
    # Only the two treatment stages live on the contract; a dead
    # requirement-check job (FR-REV-06) must not mark compliance failed.
    if job.job_type not in (JobType.EXTRACT_CLAUSES, JobType.COMPLIANCE_CHECK):
        return
    field = "extraction" if job.job_type == JobType.EXTRACT_CLAUSES else "compliance"
    await _set_stage(contract, field, StageStatus.FAILED, error=_ORPHANED_JOB_ERROR)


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
        content = contract.content
        if content is None:
            await _mark(job, progress=15, stage_message="Extracting document text")
            ocr_text = await _extract_raw_text(contract)

            # The OCR call above can run long enough for a manual edit
            # (PUT /contract/{id}) to have set real content in the
            # meantime — re-check before persisting so a now-stale OCR
            # result can never clobber content someone already saved.
            current = await ContractRepository.get_contract_by_id(contract.id)
            if current and current.content is not None:
                contract = current
                content = current.content
            else:
                await contract.update({"$set": {"content": ocr_text}})
                content = ocr_text

        await _mark(job, progress=30, stage_message="Segmenting contract into clauses")
        # extract_clauses makes blocking LLM calls — run off the event loop so
        # the NATS connection this worker holds open can keep servicing its
        # own keepalive traffic while the job runs (a call this long would
        # otherwise starve the loop and risk the server treating the
        # connection as stale).
        # A category the user chose is never overridden, so don't spend a
        # model call guessing one.
        result = await asyncio.to_thread(extract_clauses, content or "", not contract.category)
        clauses_data = [clause.model_dump() for clause in result.clauses]

        # FR-PIPE-11: zero clauses is a failure, not a treated contract
        # with nothing in it (NFR-01) — e.g. garbled OCR text or a
        # near-empty document. Never let this look like success.
        if not clauses_data:
            raise exceptions.ExtractionFailed(
                "No clauses could be extracted from this document — check the source file"
            )

        await _mark(job, progress=80, stage_message="Saving extracted clauses")
        update_fields = {
            "clauses": clauses_data,
            "status": ContractStatus.UNDER_REVIEW,
            "extraction_method": result.method.value,
            "extraction_coverage": result.coverage,
        }
        # Only fill in a category the extraction agent guessed if the user
        # never set one themselves — never override an explicit choice.
        if not contract.category and result.category:
            update_fields["category"] = result.category.value
        await contract.update({"$set": update_fields})
        await _set_stage(contract, "extraction", StageStatus.DONE)
        # FR-COMP-09: which laws the contract touches, right after its
        # clauses. A failure is recorded, never an all-absent record, and
        # does not fail the extraction: the clauses are good.
        await _mark(job, progress=90, stage_message="Reading jurisdictions")
        jurisdictions = await _contract_jurisdictions(contract, clauses_data)
        await contract.update({"$set": {"jurisdictions": jurisdictions}})
        # FR-FIELD-02: which law domains each clause goes to. Recorded as
        # failed when the router fails (never a silent base-only plan), and
        # does not fail the extraction either.
        await _mark(job, progress=93, stage_message="Routing clauses to law domains")
        category = update_fields.get("category") or contract.category
        await contract.update({"$set": {"routing_plan": await _routing_plan(contract, clauses_data, category)}})
        # FR-REV-02: the clauses of this version, kept for comparison with
        # the next one. The contract's version is not bumped by extraction.
        await attach_clauses_snapshot(
            contract_id, contract.version, clauses_data, contract.created_by or "", content,
        )

        await _mark(
            job,
            status=JobStatus.COMPLETED,
            progress=100,
            stage_message="Done",
            result={"clauses": clauses_data, "method": result.method.value, "coverage": result.coverage},
        )
    except Exception as e:
        await contract.update({"$set": {"status": ContractStatus.PROCESSING_FAILED}})
        await _set_stage(contract, "extraction", StageStatus.FAILED, error=str(e))
        await _mark(job, status=JobStatus.FAILED, error=f"Extraction failed: {e}")
        await _notify_creator(contract, f'Extraction failed for "{contract.file_name}"')


async def _coverage_gaps(contract, policy_ids: list) -> list:
    """Contract jurisdictions (found, current or stale) that the selected
    active policies' countries do not cover."""
    from app.models.policy import PoStatus, Template

    record = getattr(contract, "jurisdictions", None) or {}
    ids = [PydanticObjectId(p) for p in policy_ids if PydanticObjectId.is_valid(p)]
    policies = await Template.find({"_id": {"$in": ids}, "status": PoStatus.ACTIVE.value}).to_list()
    return coverage_gaps(record.get("values"), [p.country for p in policies])


JURISDICTION_INSTRUCTIONS = (
    "Countries are ISO 3166-1 alpha-2 codes (DZ, FR, DE), or EU: convert a country written in words to its code.",
    "governing_law is the law the contract says governs it, never the language it is written in.",
)


async def _contract_jurisdictions(contract, clauses: list) -> dict:
    """FR-COMP-09: the jurisdiction facts, verified (quotes, then country
    codes), merged over what an editor set, or a failed record."""
    current = await ContractDocument.get(contract.id)
    existing = getattr(current, "jurisdictions", None) if current else None
    try:
        record = await asyncio.wait_for(
            asyncio.to_thread(
                extract_facts, clauses, ["JurisdictionFacts"], "fast",
                settings.LLM_REASONING_JURISDICTION, JURISDICTION_INSTRUCTIONS,
            ),
            timeout=llm_call_timeout() + 30,
        )
    except asyncio.TimeoutError:
        return {**(existing or {}), "status": "failed", "error": "Reading jurisdictions timed out", "stale": False}
    except Exception as e:  # noqa: BLE001 - typed LLM errors and bugs alike end as a failed record
        error = getattr(e, "message", None) or f"{type(e).__name__}: {e}"
        logger.error(f"[jurisdictions] contract={contract.id} failed: {error}")
        return {**(existing or {}), "status": "failed", "error": error, "stale": False}
    values = verify_codes(record["facts"]["JurisdictionFacts"])
    merged = merge_extracted(existing, values)
    merged["extracted_at"] = datetime.now(timezone.utc).isoformat()
    return merged


def _clause_dicts(clauses) -> list:
    return [{"clause_id": str(c.clause_id), "heading": c.heading, "text": c.text} for c in clauses]


async def _current_routing_plan(contract, clauses) -> dict:
    """The routing plan of these clauses: the stored one while it is done
    and current, otherwise a new one (stored too)."""
    plan = getattr(contract, "routing_plan", None) or {}
    ids = {str(c.clause_id) for c in clauses}
    if plan.get("status") == "done" and not plan.get("stale") and set(plan.get("clauses") or {}) == ids:
        return plan
    plan = await _routing_plan(contract, _clause_dicts(clauses), contract.category)
    await contract.update({"$set": {"routing_plan": plan}})
    return plan


async def _law_by_domain(job, contract, clauses, coverage):
    """(merged law context, per-domain legal results, rule findings,
    law_domains record). A failed routing is a failed law check, never a
    base-only analysis (FR-FIELD-02, NFR-01)."""
    reg = law_domain_registry()
    plan = await _current_routing_plan(contract, clauses)
    if plan.get("status") != "done":
        reason = f"routing clauses to law domains failed ({plan.get('error') or 'unknown error'})"
        law = LawContext(jurisdiction=settings.LAW_JURISDICTION, coverage=coverage.kind,
                         not_covered_law=coverage.not_covered_law, coverage_reason=coverage.reason,
                         skipped=reason, failed=True)
        skipped = {"status": "skipped", "reason": reason}
        legal = {"findings": [], "reasoning": dict(skipped), "checklist": dict(skipped),
                 "failed_checks": [f"Law domain routing: {plan.get('error') or 'failed'}"]}
        return law, legal, [], None

    async def progress(message: str) -> None:
        await _mark(job, progress=40, stage_message=message)

    runs = await run_domains(
        domain_order(plan["clauses"], reg), plan["clauses"], clauses, reg, progress=progress,
        resolve=resolve_law_context, qdrant=TextDocumentProcessor._require_client(),
        graph_driver_factory=LawGraph.driver, category=contract.category, coverage=coverage,
    )
    crashed = [r for r in runs if r.exception is not None]
    if runs and len(crashed) == len(runs):
        # Every domain hit the same outage (e.g. the law index is down): the
        # check did not run at all, so the job fails, as before domains.
        raise crashed[0].exception
    merged = merge_runs(runs, reg, settings.LAW_JURISDICTION)
    return merged["law"], merged["legal"], merged["rule_findings"], {r.slug: r.record() for r in runs}


async def _law_report(findings: list, law_domains: dict, law, law_check: Optional[dict],
                      previous_natures: Optional[dict] = None) -> dict:
    """FR-FIELD-06: aggregate, then the optional summary. A summary failure
    is said on the report, never hides it."""
    natures = {**(previous_natures or {}), **{a.article_id: a.nature for a in (getattr(law, "articles", None) or [])}}
    report = aggregate(
        findings, law_domains, natures=natures, allowed=allowed_from_reports((law_check or {}).get("reasoning")),
        law_coverage=(law_check or {}).get("coverage"), law_coverage_reason=(law_check or {}).get("coverage_reason"),
    )
    report["stale"] = False
    if not report["findings"] and not report["conflicts"] and not report["cross_domain_risks"]:
        report["summary"], report["summary_error"] = None, None
        return report
    try:
        report["summary"] = await asyncio.wait_for(asyncio.to_thread(summarize_law_report, report),
                                                   timeout=llm_call_timeout() + 30)
        report["summary_error"] = None
    except asyncio.TimeoutError:
        report["summary"], report["summary_error"] = None, "The summary timed out"
    except Exception as e:  # noqa: BLE001 - the results stand without a summary
        report["summary"] = None
        report["summary_error"] = getattr(e, "message", None) or f"{type(e).__name__}: {e}"
    return report


async def _routing_plan(contract, clauses: list, category) -> dict:
    """FR-FIELD-02: the clause → domains plan, or a failed record."""
    started = datetime.now(timezone.utc).isoformat()
    try:
        plan = await asyncio.wait_for(
            asyncio.to_thread(route_clauses, clauses, category, law_domain_registry()),
            timeout=llm_call_timeout() * 3 + 30,
        )
    except asyncio.TimeoutError:
        return {"status": "failed", "error": "Routing clauses to law domains timed out", "stale": False, "routed_at": started}
    except Exception as e:  # noqa: BLE001 - typed LLM errors and bugs alike end as a failed record
        error = getattr(e, "message", None) or f"{type(e).__name__}: {e}"
        logger.error(f"[routing] contract={contract.id} failed: {error}")
        return {"status": "failed", "error": error, "stale": False, "routed_at": started}
    return {**plan, "status": "done", "stale": False, "routed_at": started}


async def _contract_facts(contract, clauses) -> dict:
    """The contract's typed facts record, or a failed one with its error.
    Facts feed the law rules later (#8); a failure here is recorded on the
    record, never turned into all-`absent` facts (NFR-01)."""
    clause_dicts = [{"clause_id": c.clause_id, "heading": c.heading, "text": c.text} for c in clauses]
    names = schemas_for(contract.category, [c["text"] for c in clause_dicts])
    base = {"schemas": names, "contract_version": contract.version, "stale": False,
            "extracted_at": datetime.now(timezone.utc).isoformat()}
    try:
        record = await asyncio.wait_for(
            asyncio.to_thread(extract_facts, clause_dicts, names), timeout=llm_call_timeout() + 30
        )
    except asyncio.TimeoutError:
        return {**base, "status": "failed", "error": exceptions.LLMTimeout().message}
    except exceptions.HTTPBaseException as e:
        return {**base, "status": "failed", "error": e.message}
    return {**base, **record, "status": "done"}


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

    facts_task = None
    try:
        clauses = convert_clauses_for_compliance(contract.clauses)

        await _mark(
            job,
            progress=30,
            stage_message="Running compliance and tariff risk agents",
        )
        # Facts run beside the compliance agents (FR-LAW-13): they read the
        # same clauses and nothing here waits on them until the save.
        facts_task = asyncio.create_task(_contract_facts(contract, clauses))
        # Resolve the selected policies here, on the worker's event loop —
        # the shared Mongo/Qdrant clients can't be used from check_compliance's
        # thread (see resolve_policy_context).
        policy_context = await resolve_policy_context(job.policy_ids, clauses) if job.policy_ids else None
        # FR-LAW-09/16: the contract's governing law decides what is checked.
        coverage = decide_coverage(getattr(contract, "jurisdictions", None), settings.LAW_JURISDICTION)
        # FR-FIELD-04 (#50): the law pipeline runs per law domain of the
        # routing plan (#49), each with its clauses and its own articles,
        # resolved here on the worker's loop like the policies.
        law, domain_legal, law_rule_findings, law_domains = await _law_by_domain(job, contract, clauses, coverage)
        # FR-LAW-07 (#10): when the contract's category has a law template,
        # its mandatory elements are also checked in code, against the same
        # template that drafts it (kept apart from the agents' checklist).
        checklist, checklist_findings = check_contract(clauses, getattr(contract, "category", None))
        result = await asyncio.to_thread(
            check_compliance,
            clauses=clauses,
            contract_id=contract_id,
            policy_ids=job.policy_ids,
            policy_context=policy_context,
            law_context=format_law_context(law),
            law_skipped=law.skipped,
            law_failed=law.failed,
            law=law,
            # FR-LAW-07: deterministic, before and independent of the agents
            # (per domain, against each domain's own limits).
            rule_findings=law_rule_findings + checklist_findings,
            domain_legal=domain_legal,
            law_domains=law_domains,
        )
        if checklist:
            result.law_check = {**(result.law_check or {}), "template_checklist": checklist}
        # FR-COMP-09: jurisdictions no selected active policy covers. Any gap
        # means the check is not complete for this contract.
        if job.policy_ids:
            gaps = await _coverage_gaps(contract, job.policy_ids)
            result.policy_check = {**(result.policy_check or {}), "coverage_gaps": gaps}
            if gaps:
                result.recommendation = "REVIEW_REQUIRED"
                result.executive_summary = f"{result.executive_summary} Not checked against: {', '.join(gaps)}."

        previous_risks = list(contract.risks or [])
        findings = [finding.model_dump() for finding in result.findings]
        # FR-REV-03: each finding's identity across versions, from the
        # clauses it was computed on (its finding_id is per run).
        snapshot = [c.model_dump() for c in clauses_snapshot(contract.clauses)]
        for finding in findings:
            finding["fingerprint"] = fingerprint(finding, snapshot)
        compliance_score = result.metrics.overall_score
        facts = await facts_task
        # FR-FIELD-07: risks from facts combined across domains, raised by
        # data rules with library-verified citations. A legal risk: the
        # contract is never eligible for approval with one.
        cross = cross_domain_risks(facts)
        for finding in cross:
            finding["fingerprint"] = fingerprint(finding, snapshot)
        if cross:
            findings += cross
            result.recommendation = "REVIEW_REQUIRED"
            result.executive_summary += f" {len(cross)} risk(s) appear when the fields of law are read together."
            result.required_actions = (result.required_actions + [f["title"] for f in cross])[:10]
        # FR-FIELD-06: the law review across domains, from the verified findings.
        law_report = await _law_report(findings, law_domains, law, result.law_check) if law_domains else None

        # FR-PIPE-09/D-9: compliance completing never moves the contract
        # past under_review on its own — approved/rejected/signed come only
        # from a human (the status endpoint or the approval workflow).
        await _mark(job, progress=85, stage_message="Saving findings")
        await contract.update({
            "$set": {
                "risks": findings,
                "compliance_score": compliance_score,
                "compliance_score_version": result.metrics.score_version,
                "status": ContractStatus.UNDER_REVIEW,
                "policy_ids": job.policy_ids or [],
                "executive_summary": result.executive_summary,
                "recommendation": result.recommendation,
                "required_actions": result.required_actions,
                "failed_checks": result.failed_checks,
                "law_check": result.law_check,
                "policy_check": result.policy_check,
                "facts": facts,
                "law_domains": law_domains,
                "law_report": law_report,
            }
        })
        await _set_stage(contract, "compliance", StageStatus.DONE, policy_ids=job.policy_ids)
        # FR-REV-02: the same analysis, kept per version, so the next check
        # (or the next version's) never erases it.
        analysis = ContractAnalysis(
            contract_id=contract_id,
            org_id=getattr(contract, "org_id", None),
            version=contract.version,
            job_id=str(job.id),
            policy_ids=job.policy_ids or [],
            findings=findings,
            compliance_score=compliance_score,
            compliance_score_version=result.metrics.score_version,
            metrics=result.metrics.model_dump(),
            executive_summary=result.executive_summary,
            recommendation=result.recommendation,
            required_actions=result.required_actions,
            failed_checks=result.failed_checks,
            law_check=result.law_check,
            policy_check=result.policy_check,
            facts=facts,
            clauses_snapshot=snapshot,
        )
        await analysis.insert()
        # FR-REV-03/04: the follow-up with the previous version. A bug here
        # must not undo a finished check, and must not pass for "nothing
        # changed" either: the round is stored as failed, with its error.
        try:
            # A clause fix marks the findings it addressed on the contract
            # (repositories/contract.update_clause), read before this check
            # replaced them.
            addressed = {
                f["fingerprint"]: f["addressed_in_version"]
                for f in previous_risks if f.get("fingerprint") and f.get("addressed_in_version")
            }
            round_ = await record_review_round(analysis, addressed)
            # FR-REV-06: the owner's requirements, checked on this version.
            # Its own failures end as `not_checked` on the round.
            if round_ is not None:
                await apply_requirement_check(round_, contract.clauses, facts)
        except Exception as round_error:  # noqa: BLE001
            logger.exception("Review round reconciliation failed for %s", contract_id)
            await ReviewRound(
                contract_id=contract_id, org_id=analysis.org_id, from_version=0, to_version=analysis.version,
                to_analysis_id=str(analysis.id), status="failed", error=str(round_error),
            ).insert()

        org_id = getattr(contract, "org_id", None)
        await record_findings(org_id, contract_id, result.findings, law, LawGraph.driver)
        if org_id:
            await deliver_event(
                org_id,
                "compliance.completed",
                {
                    "contract_id": contract_id,
                    "file_name": contract.file_name,
                    "compliance_score": compliance_score,
                    "required_actions": result.required_actions,
                },
            )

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
                "law_check": result.law_check,
                "policy_check": result.policy_check,
            },
        )
        await _notify_creator(
            contract, f'Compliance check finished for "{contract.file_name}": under_review'
        )
        await _notify_org_admins_ready_for_review(contract)
    except Exception as e:
        if facts_task and not facts_task.done():
            facts_task.cancel()
        await contract.update({"$set": {"status": ContractStatus.PROCESSING_FAILED}})
        await _set_stage(contract, "compliance", StageStatus.FAILED, error=str(e), policy_ids=job.policy_ids)
        await _mark(job, status=JobStatus.FAILED, error=f"Compliance check failed: {e}")
        await _notify_creator(contract, f'Compliance check failed for "{contract.file_name}"')


async def run_law_domain_job(job_id: str, contract_id: str) -> None:
    """FR-FIELD-05: re-runs one law domain of the last check (its Retry),
    and swaps only that domain's findings and failed checks on the contract."""
    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return
    slug = (job.params or {}).get("domain", "")
    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    if not contract:
        await _mark(job, status=JobStatus.FAILED, error="Contract not found")
        return
    plan = contract.routing_plan or {}
    if slug not in (contract.law_domains or {}) or plan.get("status") != "done" or plan.get("stale"):
        await _mark(job, status=JobStatus.FAILED, error="Run a full check: this domain's last result no longer matches the contract")
        return
    reg = law_domain_registry()
    name = domain_name(slug, reg)
    await _mark(job, status=JobStatus.RUNNING, progress=20, stage_message=f"{name}: rechecking")
    try:
        clauses = convert_clauses_for_compliance(contract.clauses)
        coverage = decide_coverage(getattr(contract, "jurisdictions", None), settings.LAW_JURISDICTION)
        run = await run_domain(
            slug, clauses_for(slug, plan["clauses"], clauses, reg), clauses,
            resolve=resolve_law_context, qdrant=TextDocumentProcessor._require_client(),
            graph_driver_factory=LawGraph.driver, category=contract.category, coverage=coverage,
        )
        update = rescore_with_domain(contract, run, reg, clauses_snapshot(contract.clauses))
        update["law_report"] = await _law_report(
            update["risks"], update["law_domains"], run.law, update["law_check"],
            previous_natures=(contract.law_report or {}).get("natures"),
        )
        await contract.update({"$set": update})
        analysis = await ContractAnalysis.find(
            ContractAnalysis.contract_id == contract_id, ContractAnalysis.version == contract.version,
        ).sort("-checked_at", "-_id").first_or_none()
        if analysis:
            await analysis.update({"$set": {
                "findings": update["risks"], "compliance_score": update["compliance_score"],
                "recommendation": update["recommendation"], "failed_checks": update["failed_checks"],
                "law_check": update["law_check"],
            }})
        await _mark(job, status=JobStatus.COMPLETED, progress=100, stage_message=f"{name}: {run.status}",
                    result={"domain": slug, "status": run.status, "error": run.error})
    except Exception as e:  # noqa: BLE001
        await _mark(job, status=JobStatus.FAILED, error=f"{name} recheck failed: {e}")


async def run_law_summary_job(job_id: str, contract_id: str) -> None:
    """FR-FIELD-06: the law report's summary again (its Retry), over the
    report as stored; the findings are not recomputed."""
    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return
    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    report = (contract.law_report or {}) if contract else {}
    if not report or report.get("stale"):
        await _mark(job, status=JobStatus.FAILED, error="Run a full check: the law report no longer matches the contract")
        return
    await _mark(job, status=JobStatus.RUNNING, progress=30, stage_message="Writing the summary")
    try:
        summary = await asyncio.wait_for(asyncio.to_thread(summarize_law_report, report), timeout=llm_call_timeout() + 30)
        error = None
    except asyncio.TimeoutError:
        summary, error = None, "The summary timed out"
    except Exception as e:  # noqa: BLE001 - said on the report, which stands without it
        summary, error = None, getattr(e, "message", None) or f"{type(e).__name__}: {e}"
    await contract.update({"$set": {"law_report.summary": summary, "law_report.summary_error": error}})
    if error:
        await _mark(job, status=JobStatus.FAILED, error=f"Summary failed: {error}")
    else:
        await _mark(job, status=JobStatus.COMPLETED, progress=100, stage_message="Done")


async def run_requirement_check_job(job_id: str, contract_id: str) -> None:
    """FR-REV-06: re-runs the requirement check of the contract's latest
    round (its Retry), on the clauses and facts the contract has now."""
    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return
    await _mark(job, status=JobStatus.RUNNING, progress=20, stage_message="Checking requirements")
    contract = await ContractRepository.get_contract_by_id(PydanticObjectId(contract_id))
    round_ = await ReviewRound.find(
        ReviewRound.contract_id == contract_id, ReviewRound.status == "done"
    ).sort("-computed_at", "-_id").first_or_none()
    if not contract or round_ is None:
        await _mark(job, status=JobStatus.FAILED, error="No review round to check")
        return
    round_ = await apply_requirement_check(round_, contract.clauses, contract.facts)
    if round_.requirement_check.get("status") == "failed":
        await _mark(job, status=JobStatus.FAILED, error=round_.requirement_check.get("error"))
        return
    await _mark(job, status=JobStatus.COMPLETED, progress=100, stage_message="Done",
                result={"requirement_results": round_.requirement_results})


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
        await _mark(job, status=JobStatus.RUNNING, progress=10, stage_message="Searching official sources")
        # FR-POL-06: only the country's configured official hosts are read.
        # Finding none is an explicit answer, not a failure and not a silent
        # empty list (search itself failing raises WebSearchUnavailable).
        if not allowed_patterns(country):
            await _mark(
                job, status=JobStatus.COMPLETED, progress=100, stage_message="No official source found",
                result={"candidates": [], "sources": [], "no_official_source": True,
                        "reason": f"No official sources are configured for {country} yet."},
            )
            return
        hits = await asyncio.to_thread(search_sources, field, country)
        if not hits:
            await _mark(
                job, status=JobStatus.COMPLETED, progress=100, stage_message="No official source found",
                result={"candidates": [], "sources": [], "no_official_source": True,
                        "reason": f"The search found no {field} page on the official sources for {country}."},
            )
            return

        await _mark(job, progress=35, stage_message=f"Reading {len(hits)} official sources")
        sources = await asyncio.to_thread(fetch_sources, hits, field)
        source_list = [{"url": s.url, "title": s.title} for s in sources]
        if not sources:
            await _mark(
                job, status=JobStatus.COMPLETED, progress=100, stage_message="No readable sources",
                result={"candidates": [], "sources": [], "no_official_source": True,
                        "reason": "The official pages found could not be read."},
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


async def _transcribe_recording(case, object_name: str) -> None:
    """A recording to text, appended to the case's notes. The audio is read
    from MinIO on this loop and sent to Whisper over async HTTP: nothing here
    needs a thread. Raises on any failure (no empty transcript)."""
    from app.models.legal_case import LegalCase
    from app.services.transcription import transcribe

    rec = next((r for r in case.recordings if r.object_name == object_name), None)
    if not rec:
        raise exceptions.NotFound("Recording not found on the case")
    data, filename, content_type = await DocumentBucket(file_prefix="meetings").get(object_name)
    transcript = await transcribe(data, rec.filename or filename, rec.content_type or content_type, rec.language)
    fresh = await LegalCase.get(case.id)
    fresh.intake_text = f"{fresh.intake_text.rstrip()}\n\n{transcript}".strip()
    # The text changed: earlier highlights are read again from the whole text.
    fresh.highlights = []
    for r in fresh.recordings:
        if r.object_name == object_name:
            r.transcribed = True
    fresh.updated_at = datetime.now(timezone.utc)
    await fresh.save()


async def run_analyze_intake_job(job_id: str, contract_id: Optional[str] = None) -> None:
    """Dirham Lawyer: reads a case's intake note into highlights and facts.
    The note is read on this loop first; only plain text goes to the thread.
    A failure is written on the case (analysis.status=failed), never an empty
    reading that would look like "nothing important was said" (NFR-01)."""
    from app.models.legal_case import AnalysisStatus, LegalCase
    from app.services.legal_cases import apply_reading, read_intake

    job = await ProcessingJob.get(PydanticObjectId(job_id))
    if not job:
        return
    case_id = (job.params or {}).get("case_id")
    case = await LegalCase.get(PydanticObjectId(case_id)) if case_id else None
    if not case:
        await _mark(job, status=JobStatus.FAILED, error="Case not found")
        return
    recording = (job.params or {}).get("recording")
    try:
        if recording:
            await _mark(job, status=JobStatus.RUNNING, progress=10, stage_message="Transcribing the recording")
            await _transcribe_recording(case, recording)
            case = await LegalCase.get(case.id)
            case.analysis.stage = "reading"
            await case.save()
        text = case.intake_text
        await _mark(job, status=JobStatus.RUNNING, progress=50, stage_message="Reading the meeting notes")
        reading = await asyncio.wait_for(asyncio.to_thread(read_intake, text), timeout=llm_call_timeout() + 30)
        case = await LegalCase.get(case.id)
        if case.intake_text != text:
            # Edited while it was read: offsets would point at the wrong words.
            raise exceptions.CaseConflict("The notes changed during the analysis; run it again.")
        apply_reading(case, reading)
        case.analysis.status = AnalysisStatus.DONE
        case.analysis.stage = None
        case.analysis.error = None
        case.analysis.updated_at = case.updated_at = datetime.now(timezone.utc)
        await case.save()
        await _mark(job, status=JobStatus.COMPLETED, progress=100, stage_message="Done",
                    result={"highlights": len(case.highlights), "dropped": case.analysis.dropped})
    except Exception as e:
        message = getattr(e, "message", None) or str(e) or type(e).__name__
        fresh = await LegalCase.get(case.id)
        if fresh and fresh.analysis.job_id == job_id:
            fresh.analysis.status = AnalysisStatus.FAILED
            fresh.analysis.error = message
            fresh.analysis.stage = None
            fresh.analysis.updated_at = datetime.now(timezone.utc)
            await fresh.save()
        await _mark(job, status=JobStatus.FAILED, error=f"Intake analysis failed: {message}")
