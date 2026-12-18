"""Stage state and the AI-can-never-approve rule (FR-PIPE-06/09, D-9, D-11)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.exceptions import ExtractionFailed
from app.models.documentUploaded import ContractDocument, ContractStatus, StageStatus
from app.models.job import JobStatus, JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.services import jobs as jobs_service
from app.services.compliance_check import ComplianceCheckResult, ComplianceMetrics
from app.services.law_retrieval import LawArticleContext, LawContext
from tests.conftest import register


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


@pytest.fixture(autouse=True)
def _no_law(monkeypatch):
    """No Qdrant or Neo4j here: law retrieval answers "nothing imported" and
    the graph write is a no-op, unless a test replaces them."""
    recorded = []

    async def _resolve(clauses, qdrant, driver_factory, jurisdiction=None, **kw):
        return LawContext(jurisdiction="DZ", skipped="no DZ law is imported yet (make law-import)")

    async def _record(org_id, contract_id, findings, law, driver_factory):
        recorded.append((org_id, contract_id, findings, law))
        return True

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))
    return recorded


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


async def test_orphaned_job_is_marked_failed_not_left_stuck(db):
    """A job whose heartbeat went quiet past STALE_JOB_THRESHOLD_SECONDS
    means the worker died mid-run (#68) — it must surface as a real
    failure, not stay pending/running looking identical to a contract
    that was simply never processed."""
    contract = ContractDocument(file_name="nda.txt", file_id="f2", content="v1")
    await contract.insert()

    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()
    stale_time = datetime.now(timezone.utc) - timedelta(
        seconds=jobs_service.STALE_JOB_THRESHOLD_SECONDS + 60
    )
    await job.set({"updated_at": stale_time})

    active = await jobs_service.get_active_job_for_contract(str(contract.id))
    assert active is None

    dead_job = await ProcessingJob.get(job.id)
    assert dead_job.status == JobStatus.FAILED
    assert dead_job.error

    updated_contract = await ContractDocument.get(contract.id)
    assert updated_contract.extraction.status == StageStatus.FAILED
    assert updated_contract.extraction.error == dead_job.error
    # compliance is a separate stage — untouched by an extraction job dying.
    assert updated_contract.compliance.status == StageStatus.PENDING


async def test_compliance_completion_notifies_org_admins(db, monkeypatch):
    """The creator alone can't approve (approving needs Admin) — every
    Admin in the contract's org must be told it's ready for review."""
    from app.models.notification import Notification

    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kwargs: _perfect_result())

    org = Organization(name="Acme", created_by="creator-1")
    await org.insert()
    await Membership(user_id="creator-1", org_id=str(org.id), role=Role.EDITOR).insert()
    await Membership(user_id="admin-1", org_id=str(org.id), role=Role.ADMIN).insert()
    await Membership(user_id="admin-2", org_id=str(org.id), role=Role.ADMIN).insert()
    await Membership(user_id="viewer-1", org_id=str(org.id), role=Role.VIEWER).insert()

    contract = ContractDocument(
        file_name="nda.txt",
        file_id="f3",
        content="v1",
        org_id=str(org.id),
        created_by="creator-1",
        clauses=[{"clause_id": "c1", "text": "...", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    admin_notifications = await Notification.find(Notification.user_id == "admin-1").to_list()
    assert len(admin_notifications) == 1
    assert "ready for review" in admin_notifications[0].body

    admin2_notifications = await Notification.find(Notification.user_id == "admin-2").to_list()
    assert len(admin2_notifications) == 1

    viewer_notifications = await Notification.find(Notification.user_id == "viewer-1").to_list()
    assert viewer_notifications == []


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

        class method:
            value = "numbering"

        coverage = 1.0

    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content, classify=True: _FakeResult())

    contract = ContractDocument(file_name="nda.txt", file_id="f3", content="v1")
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.extraction.status == StageStatus.DONE
    assert updated.status == ContractStatus.UNDER_REVIEW
    # #45: how the clauses were found, and how much of the document they hold.
    assert (updated.extraction_method, updated.extraction_coverage) == ("numbering", 1.0)


async def test_extraction_with_zero_clauses_fails_instead_of_treating(db, monkeypatch):
    """FR-PIPE-11: a zero-clause result is a failure, not a treated
    contract with nothing in it — the empty-findings anti-pattern NFR-01
    already forbids elsewhere."""
    class _EmptyResult:
        clauses = []

        class category:
            value = "nda"

        class method:
            value = "numbering"

        coverage = 1.0

    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content, classify=True: _EmptyResult())

    contract = ContractDocument(file_name="empty.txt", file_id="f4", content="v1")
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.extraction.status == StageStatus.FAILED
    assert "No clauses could be extracted" in updated.extraction.error
    assert updated.status == ContractStatus.PROCESSING_FAILED
    assert updated.clauses is None

    finished_job = await ProcessingJob.get(job.id)
    assert finished_job.status == JobStatus.FAILED


async def test_extraction_job_runs_raw_text_extraction_when_content_missing(db, monkeypatch):
    """FR-PIPE-02/FR-EXT-05 (#53): a file upload no longer OCRs/parses the
    document synchronously inside the request — it's deferred here, as the
    extraction job's first step, whenever `content` hasn't been set yet."""
    class _FakeClause:
        def model_dump(self):
            return {"clause_id": "c1", "text": "x", "level": 1}

    class _FakeResult:
        clauses = [_FakeClause()]

        class category:
            value = "nda"

        class method:
            value = "numbering"

        coverage = 1.0

    async def _fake_extract_raw_text(contract):
        assert contract.file_id == "f7"
        return "the real contract text"

    monkeypatch.setattr(jobs_service, "_extract_raw_text", _fake_extract_raw_text)
    monkeypatch.setattr(jobs_service, "extract_clauses", lambda content, classify=True: _FakeResult())

    contract = ContractDocument(file_name="scan.pdf", file_id="f7", content=None)
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.content == "the real contract text"
    assert updated.extraction.status == StageStatus.DONE
    assert updated.status == ContractStatus.UNDER_REVIEW


async def test_extraction_job_never_overwrites_content_set_during_ocr(db, monkeypatch):
    """A slow OCR call must never clobber a manual content edit
    (PUT /contract/{id}) that lands while it's still in flight — flagged in
    PR review as a stale-write race introduced by deferring extraction."""
    class _FakeClause:
        def model_dump(self):
            return {"clause_id": "c1", "text": "x", "level": 1}

    class _FakeResult:
        clauses = [_FakeClause()]

        class category:
            value = "nda"

        class method:
            value = "numbering"

        coverage = 1.0

    async def _fake_extract_raw_text(contract):
        # Simulates a concurrent PUT /contract/{id} landing while the OCR
        # call (this stand-in for it) is still in flight.
        concurrent = await ContractDocument.get(contract.id)
        await concurrent.update({"$set": {"content": "manually typed content"}})
        return "stale ocr text"

    segmented_with = []

    def _fake_extract_clauses(content, classify=True):
        segmented_with.append(content)
        return _FakeResult()

    monkeypatch.setattr(jobs_service, "_extract_raw_text", _fake_extract_raw_text)
    monkeypatch.setattr(jobs_service, "extract_clauses", _fake_extract_clauses)

    contract = ContractDocument(file_name="scan.pdf", file_id="f9", content=None)
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.content == "manually typed content"
    assert segmented_with == ["manually typed content"]


async def test_raw_text_extraction_failure_never_saves_error_as_content(db, monkeypatch):
    """The core FR-EXT-05/D-3 bug: an OCR/parsing failure must never be
    stored as if it were the contract's real content."""
    async def _boom(contract):
        raise ExtractionFailed("NVIDIA NIM OCR request failed: timeout")

    monkeypatch.setattr(jobs_service, "_extract_raw_text", _boom)

    contract = ContractDocument(file_name="scan.pdf", file_id="f8", content=None)
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    await jobs_service.run_extract_clauses_job(str(job.id), str(contract.id))

    updated = await ContractDocument.get(contract.id)
    assert updated.content is None
    assert updated.extraction.status == StageStatus.FAILED
    assert "NVIDIA NIM OCR request failed" in updated.extraction.error
    assert updated.status == ContractStatus.PROCESSING_FAILED

    finished_job = await ProcessingJob.get(job.id)
    assert finished_job.status == JobStatus.FAILED
    assert "NVIDIA NIM OCR request failed" in finished_job.error


async def test_treatment_status_reports_next_action(api):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="nda.txt", file_id="f4", content="v1", org_id=str(org.id), created_by=owner["id"])
    await contract.insert()

    res = await api.get(f"/contract/{contract.id}/treatment-status")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["treated"] is False
    assert body["next_action"] == "extract_clauses"

    contract.extraction.status = StageStatus.DONE
    await contract.save()
    res = await api.get(f"/contract/{contract.id}/treatment-status")
    assert res.json()["next_action"] == "compliance_check"

    contract.compliance.status = StageStatus.DONE
    await contract.save()
    res = await api.get(f"/contract/{contract.id}/treatment-status")
    body = res.json()
    assert body["treated"] is True
    assert body["next_action"] is None

    contract.compliance.status = StageStatus.FAILED
    await contract.save()
    res = await api.get(f"/contract/{contract.id}/treatment-status")
    assert res.json()["next_action"] == "retry_compliance"


async def test_duplicate_job_is_rejected_with_409(api, monkeypatch):
    from app.api import contract as contract_api

    async def _fake_publish(*args, **kwargs):
        return None

    monkeypatch.setattr(contract_api, "publish_job", _fake_publish)

    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="nda.txt", file_id="f5", content="v1", org_id=str(org.id), created_by=owner["id"])
    await contract.insert()

    first = await api.post(f"/contract/{contract.id}/extract-clauses")
    assert first.status_code == 202, first.text
    second = await api.post(f"/contract/{contract.id}/extract-clauses")
    assert second.status_code == 409


async def test_treatment_status_reports_queued_job_as_treating(api):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="nda.txt", file_id="f6", content="v1", org_id=str(org.id), created_by=owner["id"])
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.EXTRACT_CLAUSES)
    await job.insert()

    body = (await api.get(f"/contract/{contract.id}/treatment-status")).json()
    assert body["extraction"]["status"] == "pending"
    assert body["next_action"] is None
    assert body["active_job"]["job_id"] == str(job.id)


async def test_policy_context_is_resolved_on_the_job_loop_and_passed_in(db, monkeypatch):
    # Resolving policies inside check_compliance's thread (asyncio.run on a
    # second loop) failed with "Cannot use AsyncMongoClient in different
    # event loop" — the job must resolve it itself and hand it over.
    import asyncio

    job_loop = asyncio.get_running_loop()
    seen = {}

    async def _fake_resolve(policy_ids, clauses):
        seen["loop"] = asyncio.get_running_loop()
        return "[Policy: Payment Terms Policy | Finance - Global] Max term: 30 days"

    def _fake_check(**kwargs):
        seen["policy_context"] = kwargs.get("policy_context")
        return _perfect_result()

    monkeypatch.setattr(jobs_service, "resolve_policy_context", _fake_resolve)
    monkeypatch.setattr(jobs_service, "check_compliance", _fake_check)

    contract = ContractDocument(
        file_name="nda.txt", file_id="fpc", content="v1",
        clauses=[{"clause_id": "c1", "text": "...", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK, policy_ids=["p1"])
    await job.insert()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    assert seen["loop"] is job_loop
    assert seen["policy_context"].startswith("[Policy: Payment Terms Policy")
    assert (await ProcessingJob.get(job.id)).status == JobStatus.COMPLETED


async def _compliance_job(org_id="org-1"):
    contract = ContractDocument(
        file_name="nda.txt", file_id="flaw", content="v1", org_id=org_id,
        clauses=[{"clause_id": "c1", "text": "Les données sont transférées à l'étranger.", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    return contract, job


async def test_law_context_is_resolved_on_the_job_loop_and_labelled_as_law(db, monkeypatch, _no_law):
    import asyncio

    job_loop = asyncio.get_running_loop()
    seen = {}
    law = LawContext(jurisdiction="DZ", articles=[LawArticleContext(
        article_id="DZ-LOI-18-07-art-44", law_id="DZ-LOI-18-07", number=44,
        text_fr="Le transfert de données vers un Etat étranger ne peut être effectué que si...",
        text_ar=None, law_title="Loi 18-07", jo_ref="JO n°34 du 2018-06-10",
        source_url="https://www.joradp.dz/x.pdf#page=17", review_status="draft", score=0.9, role="retrieved",
    )])

    async def _resolve(clauses, qdrant, driver_factory, jurisdiction=None, **kw):
        seen["loop"] = asyncio.get_running_loop()
        seen["law_clauses"] = [c.clause_id for c in clauses]
        return law

    def _fake_check(**kwargs):
        seen.update(kwargs)
        return _perfect_result()

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    monkeypatch.setattr(jobs_service, "check_compliance", _fake_check)
    contract, job = await _compliance_job()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    assert seen["loop"] is job_loop and seen["law_clauses"] == ["c1"]
    assert seen["law_context"].startswith("[Law article_id=DZ-LOI-18-07-art-44 | Loi 18-07 | article 44")
    assert "not yet reviewed" in seen["law_context"]
    assert seen["law_skipped"] is None and seen["law_failed"] is False
    # the findings go to the graph, scoped to the contract's org, with the law that was given
    assert [(o, c, lw) for o, c, _, lw in _no_law] == [("org-1", str(contract.id), law)]
    assert (await ProcessingJob.get(job.id)).status == JobStatus.COMPLETED


async def test_skipped_law_is_passed_on_not_hidden(db, monkeypatch, _no_law):
    seen = {}
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kw: seen.update(kw) or _perfect_result())
    contract, job = await _compliance_job()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    assert seen["law_context"] is None
    assert seen["law_skipped"].startswith("no DZ law is imported")
    assert (await ProcessingJob.get(job.id)).status == JobStatus.COMPLETED


async def test_unreachable_law_index_fails_the_job(db, monkeypatch):
    from app.exceptions import LLMUnavailable

    async def _resolve(*a, **kw):
        raise LLMUnavailable("Qdrant is unreachable")

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    monkeypatch.setattr(jobs_service, "check_compliance", lambda **kw: _perfect_result())
    contract, job = await _compliance_job()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    stored = await ProcessingJob.get(job.id)
    assert stored.status == JobStatus.FAILED
    assert (await ContractDocument.get(contract.id)).compliance_score is None


async def test_numeric_law_limits_become_stored_rule_findings(db, monkeypatch):
    from app.services import compliance_check as cc
    from app.services.rule_engine import LawLimit

    async def _resolve(clauses, qdrant, driver_factory, jurisdiction=None, **kw):
        return LawContext(jurisdiction="DZ", limits=[LawLimit(
            article_id="DZ-LOI-18-07-art-35", law_title="Loi 18-07", number=35, topic="data.rectification_delay",
            max=10, unit="day", quote="dans un délai de dix (10) jours de sa saisine")])

    monkeypatch.setattr(jobs_service, "resolve_law_context", _resolve)
    for name in ("check_compliance_risks", "check_tariff_risks"):
        monkeypatch.setattr(cc, name, lambda *a, **k: {"findings": []})
    contract = ContractDocument(
        file_name="dpa.txt", file_id="frule", content="v1", org_id="org-1",
        clauses=[{"clause_id": "7", "text": "Le sous-traitant effectue toute rectification sous trente (30) jours.", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    stored = await ContractDocument.get(contract.id)
    (risk,) = stored.risks
    assert risk["source"] == "rule_engine" and risk["law_references"][0]["article_id"] == "DZ-LOI-18-07-art-35"
    assert stored.recommendation == "REVIEW_REQUIRED" and stored.status == ContractStatus.UNDER_REVIEW
    assert stored.law_check["rule_findings"] == 1
    assert (await ProcessingJob.get(job.id)).result["law_check"]["rule_findings"] == 1
    # #44: the score comes from the findings (one high rule finding at
    # confidence 0.9: 1 - 0.2 * 0.9), with the formula version next to it.
    assert stored.compliance_score == 0.82 and stored.compliance_score_version == 1


async def test_policy_citation_not_given_is_persisted_without_it_and_counted(db, monkeypatch):
    # FR-COMP-08 (#17): the agents are stubbed; check_compliance itself runs
    # the verifier, and the counts land on the job and the contract.
    from app.services import compliance_check as cc
    from app.services.law_retrieval import LawContext

    ctx = cc.format_policy_context(
        [(type("Hit", (), {"template_id": "p1", "clause_id": "cap", "policy_type": "Finance", "country": "DZ",
                           "title": "Cap", "text": "Liability capped at 50%"})(), ["c1"])],
        {"p1": "Liability"},
    )

    async def _resolve(policy_ids, clauses):
        return ctx

    async def _no_law(*args, **kwargs):
        return LawContext(jurisdiction="DZ", skipped="no DZ law is imported yet")

    async def _record(*args, **kwargs):
        return True

    finding = {
        "finding_id": "COMP-001", "finding_type": "policy_violation", "domain": "legal", "severity": "high",
        "impact": "severe", "confidence_score": 0.8, "title": "Unlimited liability", "description": "d",
        "affected_clauses": [{"clause_id": "c1"}, {"clause_id": "c9"}],
        "policy_violations": [{"policy_name": "Invented Policy", "requirement": "r"},
                              {"policy_name": "Liability", "policy_clause_id": "cap", "requirement": "r"}],
    }
    monkeypatch.setattr(jobs_service, "resolve_policy_context", _resolve)
    monkeypatch.setattr(jobs_service, "resolve_law_context", _no_law)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))
    monkeypatch.setattr(cc, "check_compliance_risks", lambda *a, **k: {"findings": [finding]})
    monkeypatch.setattr(cc, "check_tariff_risks", lambda *a, **k: {"findings": []})

    contract = ContractDocument(
        file_name="nda.txt", file_id="fpv", content="v1",
        clauses=[{"clause_id": "c1", "text": "The supplier's liability is unlimited.", "level": 1}],
    )
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK, policy_ids=["p1"])
    await job.insert()

    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    stored = await ContractDocument.get(contract.id)
    (risk,) = stored.risks
    assert [p["policy_name"] for p in risk["policy_violations"]] == ["Liability"]
    assert risk["policy_violations"][0]["policy_clause_title"] == "Cap"
    assert [c["clause_id"] for c in risk["affected_clauses"]] == ["c1"]
    expected = {"removed_policy": 1, "removed_clause": 1, "removed_excerpt": 0, "unsourced_findings": 0}
    assert stored.policy_check["citation_checks"] == expected
    assert (await ProcessingJob.get(job.id)).result["policy_check"]["citation_checks"] == expected
