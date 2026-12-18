"""Typed contract facts (FR-LAW-13, #4): the model reads facts, code checks them.

Which schemas a contract gets comes from the law domain registry: the base
domain's `CommonFacts` always, then the `facts_schema` of every domain the
contract falls under (its category, and keyword/law-reference signals).

One agent call returns every schema. Then, in code, each fact is checked: a
`found` fact needs a known `clause_id` and a `source_quote` that is in that
clause (same normalizer as the law citation check); otherwise it becomes
`unclear` with a note, and its value is dropped, because an unverified
value must never read as a fact. An agent failure raises a typed error and
never produces an all-`absent` record (NFR-01).
"""
import re
import time
from functools import lru_cache
from typing import Any, Dict, List, Optional, Tuple

from agno.agent import Agent
from pydantic import BaseModel, create_model

from app.config import settings
from app.dto.contract_facts import FACT_SCHEMAS, FactStatus
from app.logger import logger
from app.services.law_domains import registry
from app.services.llm import agent_model_kwargs, classify_llm_error, structured_content
from app.services.rule_engine import normalize

FACTS_VERSION = 1

FACT_INSTRUCTIONS = [
    "You read facts from a contract (English, French or Arabic). You never judge whether a fact is legal.",
    "Fill every field of every schema. For each fact:",
    "- found: it is stated in the contract. Give its value, the clause_id it is stated in, and source_quote: the exact words of that clause that state it, copied character for character.",
    "- absent: the contract does not state it. value, clause_id and source_quote are null.",
    "- unclear: the contract states it ambiguously or in contradictory ways. Give the clause_id and quote if there is one.",
    "Never compute, convert or guess a value the contract does not state. Durations keep the unit written (3 months stays 3 month).",
    "Text values stay in the contract's language, as written (never translate a court, a law or a party name).",
    "Use only the clauses below, identified by [Clause <id>].",
]


def schemas_for(category: Optional[str], clause_texts: List[str]) -> List[str]:
    """The facts schemas for a contract, CommonFacts first."""
    names: List[str] = []
    for slug in registry().domains_for_contract(category, clause_texts):
        name = registry().require(slug).facts_schema
        if name and name in FACT_SCHEMAS and name not in names:
            names.append(name)
    if "CommonFacts" in names:
        names.remove("CommonFacts")
    # FR-FIELD-07: the facts a cross-domain rule needs, when its triggers
    # fire, even if no clause was routed to the rule's domains.
    from app.services.cross_domain_rules import triggered_schemas

    names += [n for n in triggered_schemas(category, clause_texts) if n not in names and n != "CommonFacts"]
    return ["CommonFacts"] + names


def fact_checklist(names: List[str]) -> str:
    """Every fact to look for, by name and description. Without it the model
    left typed facts (durations, amounts) "absent" although the contract
    stated them: 3 of 16 found on a test employment contract on Brev, 9
    with it, every quote verified."""
    items = []
    for name in names:
        for key, field in FACT_SCHEMAS[name].model_fields.items():
            items.append(f"{name}.{key}" + (f" ({field.description})" if field.description else ""))
    return "Facts to look for: " + "; ".join(items) + ". Read every clause before answering absent."


def output_model(names: List[str]) -> type:
    return _output_model(tuple(names))


@lru_cache(maxsize=32)
def _output_model(names: Tuple[str, ...]) -> type:
    # One class per set of schemas, so a parsed answer is an instance of it.
    return create_model("ContractFactsOutput", **{name: (FACT_SCHEMAS[name], ...) for name in names})


def _prompt(clauses: List[Dict[str, Any]]) -> str:
    lines = []
    for c in clauses:
        heading = f" {c['heading']}:" if c.get("heading") else ""
        lines.append(f"[Clause {c['clause_id']}]{heading} {c.get('text') or ''}")
    return "\n\n".join(lines)


_CLAUSE_PREFIX = re.compile(r"^\[?\s*(?:clause|article|art\.?|المادة|البند)?\s*", re.IGNORECASE)


def clause_key(raw: Any) -> Optional[str]:
    """The clause id as the prompt gave it: models often answer "Clause 6"
    or "[Clause 6]" for clause 6."""
    if raw is None:
        return None
    return _CLAUSE_PREFIX.sub("", str(raw)).strip().rstrip("]").strip() or None


def verify(raw: Dict[str, Dict[str, Any]], clauses: List[Dict[str, Any]]) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, int]]:
    """Checks each fact against the clauses. Returns (facts, counts)."""
    texts = {str(c["clause_id"]): normalize(c.get("text") or "") for c in clauses}
    counts = {"found": 0, "absent": 0, "unclear": 0, "downgraded": 0}
    out: Dict[str, Dict[str, Any]] = {}
    for schema, fields in raw.items():
        out[schema] = {}
        for key, fact in fields.items():
            fact = dict(fact)
            fact["note"] = None  # code's field: a model's own remark is not a source
            if fact.get("clause_id") is not None:
                key_ = clause_key(fact["clause_id"])
                fact["clause_id"] = key_ if key_ in texts else str(fact["clause_id"])
            status = FactStatus(fact.get("status"))
            reason = None
            if status == FactStatus.FOUND:
                clause = str(fact.get("clause_id")) if fact.get("clause_id") is not None else None
                quote = normalize(fact.get("source_quote") or "")
                if fact.get("value") in (None, "", []):
                    reason = "found without a value"
                elif clause not in texts:
                    reason = f"clause {clause} is not in this contract"
                elif not quote or quote not in texts[clause]:
                    reason = f"quote is not in clause {clause}"
            elif status == FactStatus.ABSENT:
                fact.update(value=None, clause_id=None, source_quote=None)
            elif fact.get("clause_id") is not None:
                clause = str(fact["clause_id"])
                quote = normalize(fact.get("source_quote") or "")
                if clause not in texts or (quote and quote not in texts[clause]):
                    fact.update(clause_id=None, source_quote=None)
            if reason:
                fact.update(status=FactStatus.UNCLEAR.value, value=None, note=f"Not verified: {reason}")
                counts["downgraded"] += 1
            counts[FactStatus(fact["status"]).value] += 1
            fact["status"] = FactStatus(fact["status"]).value
            out[schema][key] = fact
    return out, counts


def extract_facts(
    clauses: List[Dict[str, Any]],
    names: List[str],
    role: str = "primary",
    reasoning: Optional[str] = None,
    extra_instructions: Tuple[str, ...] = (),
) -> Dict[str, Any]:
    """Blocking agent call; run it with asyncio.to_thread. Returns the
    verified facts record (without `status`, set by the caller). The
    jurisdiction read (FR-COMP-09) reuses it on the fast model."""
    model = output_model(names)
    agent = Agent(
        name="FactExtractor",
        **agent_model_kwargs(role, reasoning if reasoning is not None else settings.LLM_REASONING_FACTS),
        instructions=FACT_INSTRUCTIONS + list(extra_instructions) + [fact_checklist(names)],
        stream=False,
        output_schema=model,
    )
    started = time.monotonic()
    try:
        response = agent.run(_prompt(clauses))
    except Exception as e:
        logger.error(f"[FactExtractor] model={agent.model.id} failed after {time.monotonic() - started:.1f}s: {e}")
        raise classify_llm_error(e) from e
    result: BaseModel = structured_content(response, model, "FactExtractor")
    facts, counts = verify(result.model_dump(mode="json"), clauses)
    logger.info(
        f"[FactExtractor] model={agent.model.id} {time.monotonic() - started:.1f}s schemas={names} "
        f"found={counts['found']} absent={counts['absent']} unclear={counts['unclear']} downgraded={counts['downgraded']}"
    )
    return {"version": FACTS_VERSION, "schemas": names, "facts": facts, "counts": counts}
