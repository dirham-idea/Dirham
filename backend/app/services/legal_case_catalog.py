"""Dirham Avocat's case types, read from `law_corpus/case_types.yaml`, and
the facts each case needs, read from its documents' templates.

Nothing here lists a fact by hand: a case needs exactly the fields of the
templates it produces (`law_corpus/templates/*.yaml`, see
`contract_templates`), plus the few deadline dates its type declares. A new
template, or a new field in one, changes what the model looks for in the
meeting and what the app asks the lawyer, with no code change.
"""
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from pydantic import BaseModel, model_validator

from app.services import contract_templates as ct
from app.services.contract_templates import ContractTemplate, TemplateField

CASE_TYPES_FILE = Path(__file__).resolve().parent.parent / "law_corpus" / "case_types.yaml"

# Filled by the server when a document is rendered, never by the model.
SYSTEM_FIELDS = tuple(sorted(ct.ACT_SYSTEM_PLACEHOLDERS))


class Deadline(BaseModel):
    id: str
    label: str
    # Counted from the date held in this field.
    from_field: str
    days: int = 0
    months: int = 0
    basis: str
    verified: bool = False


class CaseType(BaseModel):
    slug: str
    label: str
    label_ar: str
    law_domain: str  # a slug of law_corpus/domains.yaml
    description: str
    prerequisite: Optional[str] = None
    documents: List[str]
    fields: List[TemplateField] = []
    deadlines: List[Deadline] = []


class Catalog(BaseModel):
    common_documents: List[str]
    case_types: List[CaseType]

    @model_validator(mode="after")
    def _consistent(self):
        templates = ct.load_templates()
        for c in self.case_types:
            unknown = set(self.common_documents + c.documents) - set(templates)
            if unknown:
                raise ValueError(f"case type {c.slug}: unknown templates {sorted(unknown)}")
            keys = {f.key for f in _fields(self.common_documents + c.documents, c.fields)}
            for d in c.deadlines:
                if d.from_field not in keys:
                    raise ValueError(f"case type {c.slug}: deadline {d.id} counts from unknown field {d.from_field}")
        return self


class CaseField(BaseModel):
    """A fact the case needs, as the app and the model see it."""
    key: str
    label: str
    label_ar: str
    kind: str
    type: str
    required: bool
    question: str
    # The templates that print it (empty: a deadline date only).
    documents: List[str]


def _fields(document_ids: List[str], extra: List[TemplateField]) -> List[TemplateField]:
    """Every field of these templates, once, in document order. A field
    required by one document is required for the case."""
    templates = ct.load_templates()
    out: Dict[str, TemplateField] = {}
    for f in [f for d in document_ids for f in templates[d].fields] + list(extra):
        if f.key in out:
            if f.required and not out[f.key].required:
                out[f.key] = out[f.key].model_copy(update={"required": True})
        else:
            out[f.key] = f
    return list(out.values())


@lru_cache(maxsize=1)
def load_catalog() -> Catalog:
    return Catalog.model_validate(yaml.safe_load(CASE_TYPES_FILE.read_text(encoding="utf-8")))


def case_types() -> Dict[str, CaseType]:
    return {c.slug: c for c in load_catalog().case_types}


def get_case_type(slug: Optional[str]) -> Optional[CaseType]:
    return case_types().get(slug or "")


def documents_for(case_type: Optional[CaseType]) -> List[str]:
    return load_catalog().common_documents + (case_type.documents if case_type else [])


def templates_for(case_type: Optional[CaseType]) -> List[ContractTemplate]:
    templates = ct.load_templates()
    return [templates[d] for d in documents_for(case_type)]


def fields_for(case_type: Optional[CaseType]) -> List[CaseField]:
    docs = documents_for(case_type)
    templates = ct.load_templates()
    used_by: Dict[str, List[str]] = {}
    for d in docs:
        for f in templates[d].fields:
            used_by.setdefault(f.key, []).append(d)
    return [
        CaseField(
            key=f.key, label=f.label_fr, label_ar=f.label_ar or "", kind=f.mark, type=f.type,
            required=f.required, question=f.ask_fr or f.hint_fr or f"{f.label_fr} ?",
            documents=used_by.get(f.key, []),
        )
        for f in _fields(docs, case_type.fields if case_type else [])
    ]


def catalog_payload() -> list[dict]:
    """The catalog as the API serves it."""
    templates = ct.load_templates()
    return [
        {
            "slug": c.slug, "label": c.label, "label_ar": c.label_ar, "law_domain": c.law_domain,
            "description": c.description, "prerequisite": c.prerequisite,
            "fields": [f.model_dump() for f in fields_for(c)],
            "documents": [{"template_id": t, "title": templates[t].title_fr, "title_ar": templates[t].title_ar}
                          for t in documents_for(c)],
            "deadlines": [{**d.model_dump(), "deadline_id": d.id} for d in c.deadlines],
        }
        for c in case_types().values()
    ]
