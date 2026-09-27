"""Stage state and the AI-can-never-approve rule (FR-PIPE-06/09, D-9, D-11)."""
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus
from app.models.job import JobStatus, JobType, ProcessingJob
from app.services import jobs as jobs_service
from app.services.compliance_check import ComplianceCheckResult, ComplianceMetrics


def _perfect_result() -> ComplianceCheckResult:
    """A stubbed agent result with a perfect score and an APPROVE
    recommendation — the case D-9 warns about: this alone must never move
    the contract past under_review."""
    return ComplianceCheckResult(
        findings=[],
        metrics=ComplianceMetrics(
            overall_score=1.0,
            completeness_score=1.0,
            total_findings=0,
            critical_count=0,
            high_count=0,
            medium_count=0,
            low_count=0,
            domains_analyzed=[],
            missing_critical_clauses=[],
        ),
        contract_id="doesn't matter",
        agents_used=[],
        failed_checks=[],
        executive_summary="Looks great.",
        recommendation="APPROVE",
        required_actions=[],
    )


async def test_compliance_completion_never_auto_approves(db, monkeypatch):
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kwargs: _perfect_result())

    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f1",
        content="v1",
        clauses=[{"clause_id": "c1", "text": "...", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.status == ContractStatus.UNDER_REVIEW
    assert updated.compliance.status == StageStatus.DONE
    assert updated.executive_summary == "Looks great."
    assert updated.recommendation == "APPROVE"

    finished_job = await ProcessingJob.get(job.id)
    assert finished_job.status == JobStatus.COMPLETED


async def test_compliance_failure_marks_stage_failed(db, monkeypatch):
    def _boom(**kwargs):
        raise RuntimeError("agent exploded")

    monkeypatch.setattr(jobs_service, "check_compliance", _boom)

    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f2",
        content="v1",
        clauses=[{"clause_id": "c1", "text": "...", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.status == ContractStatus.PROCESSING_FAILED
    assert updated.compliance.status == StageStatus.FAILED
    assert "agent exploded" in updated.compliance.error


async def test_extraction_marks_stage_done(db, monkeypatch):
    class _FakeClause:
        def model_dump(self):
            return {"clause_id": "c1", "text": "x", "level": 1}

    class _FakeResult:
        clauses = [_FakeClause()]

        class category:
            value = "nda"

    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content: _FakeResult())

    contract = ContractDocument(file_name="nda.txt", file_id="f3", content="v1")
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.extraction.status == StageStatus.DONE
    assert updated.status == ContractStatus.UNDER_REVIEW
