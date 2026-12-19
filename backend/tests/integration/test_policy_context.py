"""#46: selected policies are searched per contract clause, not once with the
first 4,000 characters. The search is stubbed at
TextDocumentProcessor.retrieve_clauses_by_template_ids (no embedder)."""

from app.dto.policy import ClauseResponse
from app.models.policy import Clause, PoStatus, Template
from app.services import compliance_check as cc
from app.services.embedding import ResponseSchema, TextDocumentProcessor


def _hit(template_id, clause_id, score, title="t", text="x"):
    return ClauseResponse(clause_id=clause_id, template_id=template_id, title=title, text=text, score=score,
                          country="DZ", policy_type="Finance", version=1)


def test_merge_keeps_one_entry_per_policy_clause_with_the_clauses_it_served():
    merged = cc.merge_policy_hits(
        [("1", [_hit("p", "a", 0.4), _hit("p", "b", 0.9)]), ("7", [_hit("p", "a", 0.8)])], max_clauses=20,
    )
    assert [(h.clause_id, h.score, served) for h, served in merged] == [("b", 0.9, ["1"]), ("a", 0.8, ["1", "7"])]


def test_merge_is_capped_best_first():
    merged = cc.merge_policy_hits([("1", [_hit("p", str(i), i / 10) for i in range(5)])], max_clauses=2)
    assert [h.clause_id for h, _ in merged] == ["4", "3"]


def test_format_names_the_policy_and_the_contract_clauses():
    line = cc.format_policy_context([(_hit("p1", "a", 0.9, "Cap", "Liability capped at 50%"), ["24"])], {"p1": "Liability"})
    assert line == "[Policy: Liability | a | Finance - DZ | for contract clause(s) 24] Cap: Liability capped at 50%"
    assert [(e.name, e.clause_id, e.title) for e in line.entries] == [("Liability", "a", "Cap")]


async def test_every_clause_is_searched_even_past_the_first_page(db, monkeypatch):
    policy = await Template(
        name="Liability", country="DZ", policy_type="Finance", status=PoStatus.ACTIVE, created_by="a@b.c",
        clauses=[Clause(title="Cap", text="Liability capped at 50%")],
    ).insert()
    pid = str(policy.id)
    queries = []

    async def search(template_ids, text, top_k=None):
        queries.append((template_ids, text, top_k))
        hits = [_hit(pid, "cap", 0.9, "Cap", "Liability capped at 50%")] if "liability" in text.lower() else []
        return ResponseSchema(success=True, message="ok", data=hits)

    monkeypatch.setattr(TextDocumentProcessor, "retrieve_clauses_by_template_ids", search)
    filler = [cc.ClauseWithCompliance(clause_id=str(i), text="Lorem ipsum " * 60, level=0) for i in range(1, 24)]
    liability = cc.ClauseWithCompliance(clause_id="24", heading="Liability", text="Unlimited liability.", level=0)
    empty = cc.ClauseWithCompliance(clause_id="25", text="  ", level=0)

    context = await cc.resolve_policy_context([pid], filler + [liability, empty])

    assert len(queries) == 24  # one per clause with text; the blank one is skipped
    assert all(t == [pid] and k == 3 for t, _, k in queries)
    assert ("Liability\nUnlimited liability." in [q for _, q, _ in queries])
    assert context == "[Policy: Liability | cap | Finance - DZ | for contract clause(s) 24] Cap: Liability capped at 50%"


async def test_nothing_found_is_an_empty_context(db, monkeypatch):
    async def search(template_ids, text, top_k=None):
        return ResponseSchema(success=True, message="ok", data=[])

    async def count(template_ids):
        return indexed

    monkeypatch.setattr(TextDocumentProcessor, "retrieve_clauses_by_template_ids", search)
    monkeypatch.setattr(TextDocumentProcessor, "count_clauses_by_template_ids", count)
    clauses = [cc.ClauseWithCompliance(clause_id="1", text="a", level=0)]

    # Indexed, but no clause is about this contract: an answer, not a failure.
    indexed = 3
    context = await cc.resolve_policy_context(["x"], clauses)
    assert context == "" and context.no_match is True

    # Nothing indexed for the selected policies: the check cannot run.
    indexed = 0
    context = await cc.resolve_policy_context(["x"], clauses)
    assert context == "" and context.no_match is False
