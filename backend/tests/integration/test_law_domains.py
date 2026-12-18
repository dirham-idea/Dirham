"""Per-domain law analysis through the compliance job (FR-FIELD-04/05,
#50). Law retrieval, the legal agents and the policy agents are stubbed."""
from app.models.contract_analysis import ContractAnalysis
from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobStatus, JobType, ProcessingJob
from app.models.organization import Membership, Organization, Role
from app.services import compliance_check as cc
from app.services import domain_analysis as da
from app.services import jobs as jobs_service
from app.services.law_retrieval import LawArticleContext, LawContext
from tests.conftest import register

CLAUSES = [
    {"clause_id": "1", "text": "Le salarié est soumis à une période d'essai de douze mois.", "level": 1},
    {"clause_id": "2", "text": "Le prestataire traite les données personnelles des clients.", "level": 1},
    {"clause_id": "3", "text": "Les parties élisent domicile à leurs adresses.", "level": 1},
]


def _art(aid, cids):
    return LawArticleContext(article_id=aid, law_id=aid.rsplit("-art", 1)[0], number=1, text_fr="Texte officiel.",
                             text_ar=None, law_title="Loi", jo_ref=None, source_url=None, review_status=None,
                             score=0.9, role="retrieved", clause_ids=cids)


ARTICLES = {"labor": "DZ-LOI-90-11-art-18", "data": "DZ-LOI-18-07-art-7", "civil": "DZ-ORD-75-58-art-106"}


def _stubs(monkeypatch, failing=(), calls=None):
    calls = calls if calls is not None else []

    async def resolve(clauses, qdrant, factory, domains=None, category=None, coverage=None, **kw):
        (slug,) = domains
        calls.append((slug, [c.clause_id for c in clauses]))
        return LawContext(jurisdiction="DZ", articles=[_art(ARTICLES[slug], [c.clause_id for c in clauses])])

    def reasoning(clauses, law):
        slug = next(s for s, a in ARTICLES.items() if law.articles and law.articles[0].article_id == a)
        if slug in failing:
            return [], {"status": "failed", "error": f"{slug} model down"}, [f"Legal reasoning: {slug} model down"]
        aid = law.articles[0].article_id
        return [{
            "finding_id": "LEGAL-001", "finding_type": "legal_risk", "domain": "legal", "severity": "high",
            "impact": "significant", "confidence_score": 0.8, "title": f"{slug} problem", "description": "d",
            "affected_clauses": [{"clause_id": clauses[0].clause_id, "excerpt": "x"}],
            "law_references": [{"article_id": aid, "quote": "Texte officiel."}],
            "source": "legal_reasoning_agent", "legal_verdict": "void",
        }], {"status": "done"}, []

    monkeypatch.setattr(jobs_service, "resolve_law_context", resolve)
    monkeypatch.setattr(da, "run_legal_reasoning", reasoning)
    monkeypatch.setattr(da, "run_checklist", lambda clauses, law: ([], {"status": "skipped", "reason": "none"}, []))
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: object()))
    for name in ("check_compliance_risks", "check_tariff_risks"):
        monkeypatch.setattr(cc, name, lambda *a, **k: {"findings": []})

    async def _record(*a, **k):
        return True

    monkeypatch.setattr(jobs_service, "record_findings", _record)
    return calls


async def _contract(api):
    owner = await register(api)
    org = Organization(name="Acme", created_by=owner["id"])
    await org.insert()
    await Membership(user_id=owner["id"], org_id=str(org.id), role=Role.ADMIN).insert()
    contract = ContractDocument(file_name="c.txt", file_id="f", content="v1", org_id=str(org.id),
                                created_by=owner["id"], clauses=CLAUSES)
    contract.extraction.status = StageStatus.DONE
    await contract.insert()
    return contract


async def _check(contract):
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))
    assert (await ProcessingJob.get(job.id)).status == JobStatus.COMPLETED
    return await ContractDocument.get(contract.id)


async def test_each_domain_runs_with_its_clauses_and_its_own_articles(api, monkeypatch):
    calls = _stubs(monkeypatch)
    stored = await _check(await _contract(api))
    assert calls == [("labor", ["1"]), ("data", ["2"]), ("civil", ["1", "2", "3"])]
    assert set(stored.law_domains) == {"labor", "data", "civil"}
    assert all(r["status"] == "done" for r in stored.law_domains.values())
    by_domain = {r["law_domain"]: r for r in stored.risks if r.get("law_domain")}
    assert by_domain["labor"]["law_references"][0]["article_id"] == ARTICLES["labor"]
    assert by_domain["data"]["affected_clauses"][0]["clause_id"] == "2"
    assert stored.law_check["domains"]["labor"]["clause_ids"] == ["1"]

    status = (await api.get(f"/contract/{stored.id}/treatment-status")).json()
    assert status["law_domains"] == {"labor": "done", "data": "done", "civil": "done"}


async def test_a_failed_domain_is_excluded_and_the_others_are_kept(api, monkeypatch):
    _stubs(monkeypatch, failing=("data",))
    stored = await _check(await _contract(api))
    assert stored.law_domains["data"]["status"] == "failed" and "data model down" in stored.law_domains["data"]["error"]
    assert {r.get("law_domain") for r in stored.risks if r.get("law_domain")} == {"labor", "civil"}
    assert any(f.startswith("Personal data protection: ") for f in stored.failed_checks)
    assert stored.recommendation != "APPROVE"


async def test_retry_reruns_only_the_failed_domain(api, monkeypatch):
    _stubs(monkeypatch, failing=("data",))
    contract = await _contract(api)
    await _check(contract)

    published = []

    async def fake_publish(job_type, job_id, contract_id=None):
        published.append((job_type, job_id))

    monkeypatch.setattr("app.api.contract.publish_job", fake_publish)
    assert (await api.post(f"/contract/{contract.id}/retry?domain=tax")).status_code == 404
    res = await api.post(f"/contract/{contract.id}/retry?domain=data")
    assert res.status_code == 202, res.text
    job_id = res.json()["job_id"]
    assert published == [("law_domain", job_id)]

    calls = _stubs(monkeypatch)  # the model is back
    await jobs_service.run_law_domain_job(job_id, str(contract.id))
    assert calls == [("data", ["2"])]
    stored = await ContractDocument.get(contract.id)
    assert stored.law_domains["data"]["status"] == "done"
    assert not any(f.startswith("Personal data protection") for f in stored.failed_checks)
    assert sorted(r["law_domain"] for r in stored.risks if r.get("law_domain")) == ["civil", "data", "labor"]
    analysis = await ContractAnalysis.find_one(ContractAnalysis.contract_id == str(contract.id))
    assert any(f.get("law_domain") == "data" for f in analysis.findings)


async def test_content_edit_marks_every_domain_stale(api, monkeypatch):
    _stubs(monkeypatch)
    stored = await _check(await _contract(api))
    res = await api.put(f"/contract/{stored.id}", json={"content": "v2", "expected_version": stored.version})
    assert res.status_code == 200, res.text
    after = await ContractDocument.get(stored.id)
    assert all(r["stale"] for r in after.law_domains.values())
    status = (await api.get(f"/contract/{stored.id}/treatment-status")).json()
    assert set(status["law_domains"].values()) == {"stale"}


async def test_a_failed_routing_is_a_failed_law_check(api, monkeypatch):
    from app.exceptions import LLMUnavailable
    from app.services import law_coordinator

    _stubs(monkeypatch)

    def down(clauses, reg):
        raise LLMUnavailable("router down")

    monkeypatch.setattr(law_coordinator, "classify", down)
    stored = await _check(await _contract(api))
    assert stored.law_domains is None and stored.routing_plan["status"] == "failed"
    assert any(f.startswith("Law domain routing:") for f in stored.failed_checks)
    assert stored.recommendation == "REVIEW_REQUIRED"


async def test_law_report_is_stored_per_domain_and_stands_without_its_summary(api, monkeypatch):
    # FR-FIELD-06 (#51): conftest's summary stub fails, as a down model would.
    _stubs(monkeypatch, failing=("data",))
    stored = await _check(await _contract(api))
    report = stored.law_report
    assert set(report["domains"]) == {"labor", "data", "civil"}
    assert report["domains"]["data"]["coverage"] == "failed" and report["domains"]["data"]["clean"] is None
    assert report["domains"]["labor"]["by_verdict"] == {"void": 1}
    assert report["coverage"] == "failed" and report["summary"] is None and report["summary_error"]
    assert "score" not in repr(report["domains"])
    # Clause 1 is void under labor (90-11) and under civil (75-58): the same
    # verdict on two articles is two findings, not a conflict.
    assert report["conflicts"] == []
    assert sorted(f["law_domain"] for f in report["findings"]) == ["civil", "labor"]


async def test_retry_rebuilds_the_law_report(api, monkeypatch):
    _stubs(monkeypatch, failing=("data",))
    contract = await _contract(api)
    await _check(contract)
    monkeypatch.setattr("app.api.contract.publish_job", _async_noop)
    job_id = (await api.post(f"/contract/{contract.id}/retry?domain=data")).json()["job_id"]
    _stubs(monkeypatch)
    await jobs_service.run_law_domain_job(job_id, str(contract.id))
    stored = await ContractDocument.get(contract.id)
    assert stored.law_report["domains"]["data"]["coverage"] == "covered"
    assert stored.law_report["coverage"] == "covered"


async def _async_noop(*a, **k):
    return None


async def test_subordination_facts_raise_the_requalification_risk_in_the_law_report(api, monkeypatch):
    # FR-FIELD-07 (#52): a service agreement whose facts show subordination.
    _stubs(monkeypatch)
    seen = {}

    def facts(clauses, names, *a, **k):
        seen["names"] = names
        found = lambda v, c: {"value": v, "status": "found", "clause_id": c, "source_quote": "q"}
        return {"version": 1, "schemas": names, "counts": {}, "facts": {"SubordinationFacts": {
            "works_under_direction": found(True, "1"), "imposed_working_hours": found(True, "1"),
            "fixed_periodic_pay": found(True, "3"),
        }}}

    monkeypatch.setattr(jobs_service, "extract_facts", facts)
    contract = await _contract(api)
    await contract.update({"$set": {"category": "Commercial"}})
    stored = await _check(await ContractDocument.get(contract.id))
    assert "SubordinationFacts" in seen["names"]
    (risk,) = stored.law_report["cross_domain_risks"]
    assert risk["law_domains"] == ["commercial", "labor"] and risk["source"] == "cross_domain_rule"
    assert risk["law_references"][0]["article_id"] == "DZ-LOI-90-11-art-2"
    assert any(r.get("source") == "cross_domain_rule" for r in stored.risks)
    assert stored.recommendation == "REVIEW_REQUIRED"
    assert stored.law_report["domains"]["labor"]["by_verdict"].get("requalification_risk") == 1


async def test_summary_retry_rewrites_only_the_summary(api, monkeypatch):
    # FR-FIELD-06 (#53): the summary failed (conftest), its Retry writes it.
    _stubs(monkeypatch)
    contract = await _contract(api)
    stored = await _check(contract)
    assert stored.law_report["summary"] is None and stored.law_report["summary_error"]
    monkeypatch.setattr("app.api.contract.publish_job", _async_noop)
    res = await api.post(f"/contract/{contract.id}/law-report/summary")
    assert res.status_code == 202, res.text
    monkeypatch.setattr(jobs_service, "summarize_law_report", lambda report: "Labor law: one void clause.")
    await jobs_service.run_law_summary_job(res.json()["job_id"], str(contract.id))
    after = await ContractDocument.get(contract.id)
    assert after.law_report["summary"] == "Labor law: one void clause." and after.law_report["summary_error"] is None
    assert after.law_report["domains"] == stored.law_report["domains"]

    await api.put(f"/contract/{contract.id}", json={"content": "v2", "expected_version": after.version})
    assert (await api.post(f"/contract/{contract.id}/law-report/summary")).status_code == 404
