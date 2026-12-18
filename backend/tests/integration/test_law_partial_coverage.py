"""FR-LAW-16 (#19): a French-law contract with an Algerian party gets partial
coverage, and only overriding articles reach the agents. Qdrant, the graph
and the agents are stubbed at their boundary."""
from types import SimpleNamespace

from app.models.documentUploaded import ContractDocument, StageStatus
from app.models.job import JobType, ProcessingJob
from app.services import jobs as jobs_service
from app.services import law_retrieval as lr
from app.services.compliance_check import ComplianceCheckResult, ComplianceMetrics
from app.services.retrieval import Hit, Retrieval


def _found(v):
    return {"value": v, "status": "found", "clause_id": "1", "source_quote": "q"}


class _Qdrant:
    async def get_collections(self):
        return SimpleNamespace(collections=[SimpleNamespace(name="law_articles_bge_m3")])

    async def count(self, collection, count_filter=None, exact=True):
        return SimpleNamespace(count=3)


class _Driver:
    def __init__(self):
        self.calls = []

    async def execute_query(self, query, params, database_=None):
        self.calls.append(params)
        if "ids" in params:
            law = {"law_id": "DZ-LOI-90-11", "title_fr": "Loi 90-11", "jo_ref": "JO"}
            art = lambda n, **x: {"article_id": f"DZ-LOI-90-11-art-{n}", "law_id": "DZ-LOI-90-11", "number": n,
                                  "text_fr": f"Texte {n}", **x}
            rows = [{"seed": "DZ-LOI-90-11-art-1", "current": art(1, overriding=True), "law": law,
                     "article_repealed": False, "law_repealed": False, "refs": [art(2)]}]
            return SimpleNamespace(records=[SimpleNamespace(data=lambda r=r: r) for r in rows])
        return SimpleNamespace(records=[])


async def test_french_law_contract_with_an_algerian_party_is_partial(db, monkeypatch):
    filters, seen = [], {}

    async def retrieve(client, collection, text, text_of, query_filter=None, top_k=None, **kw):
        filters.append(query_filter)
        p = SimpleNamespace(payload={"article_id": "DZ-LOI-90-11-art-1", "text": "t"})
        return Retrieval(hits=[Hit(point=p, score=0.9)], candidates=1, hybrid=True, reranked=True)

    driver = _Driver()

    async def _driver_factory():
        return driver

    def _check(**kwargs):
        seen["law"] = kwargs["law"]
        return ComplianceCheckResult(
            findings=[], metrics=ComplianceMetrics(
                overall_score=1.0, completeness_score=1.0, total_findings=0, critical_count=0, high_count=0,
                medium_count=0, low_count=0, domains_analyzed=[], missing_critical_clauses=[]),
            contract_id="x", agents_used=[], failed_checks=[], executive_summary="s", recommendation="REVIEW",
            required_actions=[],
        )

    async def _record(*args, **kwargs):
        return True

    monkeypatch.setattr(lr.retrieval, "retrieve", retrieve)
    monkeypatch.setattr(jobs_service.LawGraph, "driver", _driver_factory)
    monkeypatch.setattr(jobs_service.TextDocumentProcessor, "_require_client", staticmethod(lambda: _Qdrant()))
    monkeypatch.setattr(jobs_service, "check_compliance", _check)
    monkeypatch.setattr(jobs_service, "record_findings", _record)
    # The legal review answers (nothing to report), so each domain is done.
    from app.services import legal_reasoning
    monkeypatch.setattr(legal_reasoning, "_reason_batch", lambda batch: [])
    monkeypatch.setattr(legal_reasoning, "_check_window", lambda elements, clauses: [])

    contract = ContractDocument(
        file_name="c.txt", file_id="f", content="v1",
        clauses=[{"clause_id": "1", "text": "Le salarié est recruté en Algérie.", "level": 1}],
        jurisdictions={"status": "done", "stale": False, "values": {
            "governing_law": _found("FR"),
            "parties": _found([{"name": "Batimed SPA", "country": "DZ"}, {"name": "Vinci SA", "country": "FR"}]),
            "place_of_performance": {"value": None, "status": "absent"},
        }},
    )
    contract.extraction.status = StageStatus.DONE
    await contract.insert()
    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await jobs_service.run_compliance_check_job(str(job.id), str(contract.id))

    law = seen["law"]
    assert (law.coverage, law.not_covered_law) == ("partial", "FR")
    assert law.article_ids == ["DZ-LOI-90-11-art-1"]  # the ordinary referenced article never reaches the agents
    assert filters and all(("overriding", True) in {(c.key, getattr(c.match, "value", None)) for c in f.must} for f in filters)
    assert all(p.get("overriding_only") is True for p in driver.calls if "jurisdiction" in p)
