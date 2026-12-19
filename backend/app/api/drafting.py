"""Draft a contract from a law template (FR-DRAFT-01..03, #30).

Pick a template, fill its form, get a contract whose clauses come from the
template's skeletons (no free generation) and carry the articles they rest
on. The new contract is a normal contract, already split into clauses and
already checked: the template's own rules (mandatory elements, legal limits)
run in code at creation, so the findings are there when the contract opens.
The AI review can be queued on top (`ai_review`), and replaces that result
when it finishes.
"""
import re
import uuid
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

import yaml
from beanie import PydanticObjectId
from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, Field

from app import exceptions
from app.models.integrations import Integration, IntegrationProvider, IntegrationStatus
from app.models.project import Project
from app.models.documentUploaded import ContractDocument, ContractStatus, StageState, StageStatus
from app.models.job import JobType, ProcessingJob
from app.models.organization import Role, role_at_least
from app.models.user import User
from app.deps.deps import get_current_user
from app.services import contract_templates as ct
from app.services.activity import log_activity
from app.services.jetstream import publish_job
from app.services.organizations import get_or_create_personal_org, get_user_role_in_org

router = APIRouter(prefix="/drafting", tags=["Drafting"])


def _template_or_404(template_id: str) -> ct.ContractTemplate:
    t = ct.contract_templates().get(template_id)
    if not t:
        raise exceptions.NotFound(f"No template {template_id!r}.")
    return t


def _summary(t: ct.ContractTemplate) -> Dict[str, Any]:
    return {
        "template_id": t.template_id, "version": t.version, "title": t.title_fr, "title_ar": t.title_ar,
        "description": t.description_fr, "category": t.category, "law_domain": t.law_domain,
        "fields": [f.model_dump(exclude={"articles"})
                   | {"limit": f.limit.model_dump() | {"article_id": f.limit.article_id} if f.limit else None,
                      "articles": ct.field_articles(t, f)}
                   for f in t.fields],
        "elements": [{"id": e.id, "label": e.label_fr, "severity": e.severity, "fields": e.fields,
                      "article_id": e.article.article_id, "quote": e.article.quote} for e in t.elements],
        "clauses": [{"id": c.id, "heading": ct._HEADING_NUMBER.sub("", c.heading), "elements": c.elements,
                     "fields": sorted(set(ct._PLACEHOLDER.findall(c.text)))} for c in t.clauses],
        "examples": [{"id": k, "label": ex.label_fr, "description": ex.description_fr, "values": ex.values}
                     for k, ex in t.examples.items()],
        # The law text behind every chip, for hover cards (copied from the JO).
        "articles": ct.article_texts(t),
    }


async def _create_contract(t: ct.ContractTemplate, values: Dict[str, Any], org_id: str, user: User,
                           ai_review: bool, batch: Optional[Dict[str, Any]] = None,
                           project_id: Optional[str] = None):
    """One contract from a filled template, already rule-checked. Shared by
    the form (one contract) and the batch import (one per row)."""
    assessment = ct.assess(t, values)
    clauses = [{k: c[k] for k in ("clause_id", "heading", "text", "level", "elements", "articles")}
               for c in assessment["clauses"] if not c["omitted"]]
    check = ct.rule_check_result(t, assessment["findings"], assessment["checklist"], ai_review)
    now = datetime.utcnow()
    contract = ContractDocument(
        file_name=ct.contract_title(t, values),
        file_id=f"template:{t.template_id}",
        category=t.category,
        clauses=clauses,
        content="\n\n".join(f"{c['heading']}\n{c['text']}" for c in clauses),
        org_id=org_id,
        project_id=project_id,
        created_by=str(user.id),
        source="drafted",
        template={"template_id": t.template_id, "version": t.version, "values": values, **({"batch": batch} if batch else {})},
        # Clauses come split from the template: nothing to extract, and all
        # of the document is in them.
        extraction=StageState(status=StageStatus.DONE, updated_at=now),
        extraction_method="template",
        extraction_coverage=1.0,
        compliance=StageState(status=StageStatus.RUNNING if ai_review else StageStatus.DONE, updated_at=now),
        status=ContractStatus.UNDER_REVIEW,
    )
    for key, value in check.items():
        setattr(contract, key, value)
    await contract.insert()
    await log_activity(org_id=org_id, actor_id=str(user.id), action_type="contract.created",
                       target_type="contract", target_id=str(contract.id),
                       metadata={"file_name": contract.file_name, "template_id": t.template_id,
                                 **({"batch_id": batch["batch_id"]} if batch else {})})
    return contract, check


@router.get("/templates")
async def list_templates():
    return [_summary(t) for t in ct.contract_templates().values()]


@router.get("/templates/{template_id}")
async def get_template(template_id: str):
    return _summary(_template_or_404(template_id))


@router.post("/templates/{template_id}/preview")
async def preview(template_id: str, values: Dict[str, Any] = Body(default_factory=dict, embed=True)):
    """The contract as it stands, with the same rules that check it once
    created: mandatory elements, legal limits, and where each issue sits."""
    return ct.assess(_template_or_404(template_id), values)


@router.post("/templates/{template_id}/contracts", status_code=201)
async def create_from_template(
    template_id: str,
    values: Dict[str, Any] = Body(..., embed=True),
    org_id: Optional[str] = Body(default=None, embed=True),
    ai_review: bool = Body(default=False, embed=True),
    user: User = Depends(get_current_user),
):
    t = _template_or_404(template_id)
    errors = ct.validate_values(t, values)
    if errors:
        raise exceptions.ValidationError(
            "Le formulaire contient des erreurs.", extra_details={"errors": [e.model_dump() for e in errors]})

    if org_id:
        role = await get_user_role_in_org(str(user.id), org_id)
        if not role or not role_at_least(role, Role.EDITOR):
            raise exceptions.Forbidden("You cannot create contracts in this organization.")
    else:
        org_id = str((await get_or_create_personal_org(str(user.id), user.full_name)).id)

    contract, check = await _create_contract(t, values, org_id, user, ai_review)
    job_id = None
    if ai_review:
        job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
        await job.insert()
        await publish_job(JobType.COMPLIANCE_CHECK.value, str(job.id), str(contract.id))
        job_id = str(job.id)
    return {"contract_id": str(contract.id), "job_id": job_id,
            "compliance_score": check["compliance_score"], "findings": len(check["risks"])}


# ============= Batch creation (CSV or CRM) =============
#
# One contract per row, each from the same template and checked by the same
# rules as the form. The rows come from a CSV the client exports from its HR
# or purchasing tool, or from a CRM list. A dry run reads every row and says
# what each contract would be (errors, findings, score) before anything is
# written, so a bad file is caught at the preview, not after 54 contracts.

BATCH_MAX_ROWS = 500
_DMY = re.compile(r"^\s*(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\s*$")


def normalize_row(t: ct.ContractTemplate, row: Dict[str, Any]) -> Dict[str, Any]:
    """A spreadsheet's way of writing values, made the form's: dates as
    31/12/2027 become ISO, amounts like "38 500 000" or "45000,00" become
    numbers. An empty cell is dropped so the template's default applies,
    as it would in the form. Anything else is passed as typed, so a bad
    value still fails validation with its field named."""
    by_key = {f.key: f for f in t.fields}
    out: Dict[str, Any] = {}
    for key, raw in row.items():
        f = by_key.get(key)
        if f is None or raw is None:
            continue
        v = raw.strip() if isinstance(raw, str) else raw
        if v == "":
            continue
        if f.type == "date" and isinstance(v, str):
            m = _DMY.match(v)
            if m:
                v = f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
        elif f.type == "number" and isinstance(v, str):
            num = re.sub(r"[\s\u00a0\u202f]|DA$|DZD$", "", v, flags=re.I).replace(",", ".")
            try:
                v = float(num) if "." in num else int(num)
            except ValueError:
                pass
        out[key] = v
    return out


class BatchSource(BaseModel):
    kind: Literal["csv", "crm"]
    label: Optional[str] = Field(default=None, max_length=200)


class BatchIn(BaseModel):
    rows: List[Dict[str, Any]] = Field(..., min_length=1)
    dry_run: bool = True
    org_id: Optional[str] = None
    project_id: Optional[str] = None
    source: Optional[BatchSource] = None


def _row_result(index: int, t: ct.ContractTemplate, values: Dict[str, Any]) -> Dict[str, Any]:
    errors = ct.validate_values(t, values)
    out: Dict[str, Any] = {"row": index, "title": ct.contract_title(t, values), "values": values,
                           "errors": [e.model_dump() for e in errors]}
    if errors:
        return out | {"status": "invalid", "score": None, "findings": []}
    assessment = ct.assess(t, values)
    check = ct.rule_check_result(t, assessment["findings"], assessment["checklist"], False)
    findings = [{"finding_id": f["finding_id"], "severity": f["severity"], "title": f["title"],
                 "article_id": (f.get("law_references") or [{}])[0].get("article_id")}
                for f in check["risks"]]
    return out | {"status": "flagged" if findings else "ok", "score": check["compliance_score"], "findings": findings}


@router.post("/templates/{template_id}/batch")
async def batch_create(template_id: str, body: BatchIn, user: User = Depends(get_current_user)):
    t = _template_or_404(template_id)
    if len(body.rows) > BATCH_MAX_ROWS:
        raise exceptions.ValidationError(f"Au plus {BATCH_MAX_ROWS} lignes par import.")
    results = [_row_result(i + 1, t, normalize_row(t, row)) for i, row in enumerate(body.rows)]
    summary = {
        "total": len(results),
        "ok": sum(r["status"] == "ok" for r in results),
        "flagged": sum(r["status"] == "flagged" for r in results),
        "invalid": sum(r["status"] == "invalid" for r in results),
    }
    if body.dry_run:
        return {"dry_run": True, "batch_id": None, "summary": summary, "results": results}

    org_id = body.org_id
    if org_id:
        role = await get_user_role_in_org(str(user.id), org_id)
        if not role or not role_at_least(role, Role.EDITOR):
            raise exceptions.Forbidden("You cannot create contracts in this organization.")
    else:
        org_id = str((await get_or_create_personal_org(str(user.id), user.full_name)).id)
    if body.project_id:
        project = await Project.get(PydanticObjectId(body.project_id)) if PydanticObjectId.is_valid(body.project_id) else None
        if not project or project.org_id != org_id:
            raise exceptions.NotFound("Chantier introuvable dans cette organisation.")

    batch = {"batch_id": uuid.uuid4().hex[:12], "source": body.source.model_dump() if body.source else None,
             "created_at": datetime.utcnow().isoformat()}
    for r in results:
        if r["status"] == "invalid":
            continue
        contract, _ = await _create_contract(t, r["values"], org_id, user, False,
                                             batch=batch | {"row": r["row"]}, project_id=body.project_id)
        r["contract_id"] = str(contract.id)
    await log_activity(org_id=org_id, actor_id=str(user.id), action_type="contract.batch_created",
                       target_type="template", target_id=t.template_id,
                       metadata={"batch_id": batch["batch_id"], "created": summary["ok"] + summary["flagged"],
                                 "flagged": summary["flagged"], "skipped": summary["invalid"]})
    return {"dry_run": False, "batch_id": batch["batch_id"], "summary": summary, "results": results}


# ============= CRM and recruitment sources =============

# One sample file per tool (demo_data/sources/<provider>.yaml), read with the
# tool's own field names. CRMs come first, then recruitment tools (ATS), in
# the order a Batimed buyer would look for them.
SOURCES_DIR = Path(__file__).resolve().parent.parent / "demo_data" / "sources"
SOURCE_ORDER = ("hubspot", "zoho-crm", "odoo", "pipedrive", "bitrix24",
                "zoho-recruit", "workable", "recruitee", "teamtailor", "odoo-recrutement")
_PLACEHOLDER = re.compile(r"\{([\w-]+)\}")


@lru_cache(maxsize=None)
def _crm_sample(provider: str) -> Dict[str, Any]:
    return yaml.safe_load((SOURCES_DIR / f"{provider}.yaml").read_text(encoding="utf-8"))


def map_record(properties: Dict[str, Any], mapping: Dict[str, str]) -> Dict[str, Any]:
    """A CRM record's properties as form values: each mapping entry is a
    property name, or a pattern of {property} placeholders. A pattern whose
    properties are all empty gives nothing, not a string of separators."""
    out: Dict[str, Any] = {}
    for key, expr in mapping.items():
        names = _PLACEHOLDER.findall(expr)
        if not names:
            v = properties.get(expr)
            if v is not None and str(v).strip() != "":
                out[key] = v
            continue
        if not any(str(properties.get(n) or "").strip() for n in names):
            continue
        out[key] = _PLACEHOLDER.sub(lambda m: str(properties.get(m.group(1)) or ""), expr).strip(" ,")
    return out


async def _hubspot_connected(user: User) -> bool:
    org = await get_or_create_personal_org(str(user.id), user.full_name)
    return bool(await Integration.find_one(Integration.org_id == str(org.id),
                                           Integration.provider == IntegrationProvider.HUBSPOT,
                                           Integration.status == IntegrationStatus.CONNECTED))


@router.get("/crm/sources")
async def crm_sources(user: User = Depends(get_current_user)):
    out = []
    hubspot = await _hubspot_connected(user)
    for provider in SOURCE_ORDER:
        data = _crm_sample(provider)
        out.append({
            "provider": provider, "label": data["label"], "kind": data["kind"], "reads": data["reads"],
            "portal": data["portal"], "note": data["note"],
            # Only the demo portal's lists are read today; a connected portal
            # is reported so the screen can say which one it is reading.
            "connected": hubspot if provider == "hubspot" else False,
            "sample": True,
            "lists": [{"id": li["id"], "label": li["label"], "object": li["object"],
                       "template_id": li["template_id"], "count": len(li["records"])} for li in data["lists"]],
        })
    return out


@router.get("/crm/{provider}/lists/{list_id}")
async def crm_list(provider: str, list_id: str):
    if provider not in SOURCE_ORDER:
        raise exceptions.NotFound(f"No CRM source {provider!r}.")
    data = _crm_sample(provider)
    li = next((x for x in data["lists"] if x["id"] == list_id), None)
    if not li:
        raise exceptions.NotFound(f"No list {list_id!r} in {data['label']}.")
    return {
        "id": li["id"], "label": li["label"], "object": li["object"], "template_id": li["template_id"],
        "mapping": li["mapping"], "portal": data["portal"], "sample": True,
        "provider": provider, "provider_label": data["label"], "kind": data["kind"],
        "records": [{"id": r["id"], "properties": r["properties"], "values": map_record(r["properties"], li["mapping"])}
                    for r in li["records"]],
    }
