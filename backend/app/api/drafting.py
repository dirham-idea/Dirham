"""Draft a contract from a law template (FR-DRAFT-01..03, #30).

Pick a template, fill its form, get a contract whose clauses come from the
template's skeletons (no free generation) and carry the articles they rest
on. The new contract is a normal `draft`, already split into clauses, and its
law check is queued at once, so the mandatory-elements checklist that guided
the form is the same one that then checks the result.
"""
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends

from app import exceptions
from app.models.documentUploaded import ContractDocument, StageState, StageStatus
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
    t = ct.get_template(template_id)
    if not t:
        raise exceptions.NotFound(f"No template {template_id!r}.")
    return t


def _summary(t: ct.ContractTemplate) -> Dict[str, Any]:
    return {
        "template_id": t.template_id, "version": t.version, "title": t.title_fr, "title_ar": t.title_ar,
        "description": t.description_fr, "category": t.category, "law_domain": t.law_domain,
        "fields": [f.model_dump() | {"limit": f.limit.model_dump() | {"article_id": f.limit.article_id} if f.limit else None}
                   for f in t.fields],
        "elements": [{"id": e.id, "label": e.label_fr, "severity": e.severity,
                      "article_id": e.article.article_id, "quote": e.article.quote} for e in t.elements],
        "clauses": [{"id": c.id, "heading": c.heading, "elements": c.elements,
                     "fields": sorted(set(ct._PLACEHOLDER.findall(c.text)))} for c in t.clauses],
    }


@router.get("/templates")
async def list_templates():
    return [_summary(t) for t in ct.load_templates().values()]


@router.get("/templates/{template_id}")
async def get_template(template_id: str):
    return _summary(_template_or_404(template_id))


def _progress(t: ct.ContractTemplate, values: Dict[str, Any]) -> list[Dict[str, Any]]:
    """Each mandatory element is done once every field its clauses use is
    filled: the side checklist turns green as the form is completed."""
    filled = {f.key for f in t.fields if str(values.get(f.key, f.default) or "").strip()}
    out = []
    for e in t.elements:
        needed = {k for c in t.clauses if e.id in c.elements for k in ct._PLACEHOLDER.findall(c.text)}
        out.append({"id": e.id, "label": e.label_fr, "article_id": e.article.article_id, "quote": e.article.quote,
                    "done": needed <= filled, "missing_fields": sorted(needed - filled)})
    return out


@router.post("/templates/{template_id}/preview")
async def preview(template_id: str, values: Dict[str, Any] = Body(default_factory=dict, embed=True)):
    t = _template_or_404(template_id)
    errors = [e.model_dump() for e in ct.validate_values(t, values) if str(values.get(e.key, "") or "").strip()
              or e.article_id]
    return {"clauses": ct.render(t, values), "checklist": _progress(t, values), "errors": errors}


@router.post("/templates/{template_id}/contracts", status_code=201)
async def create_from_template(
    template_id: str,
    values: Dict[str, Any] = Body(..., embed=True),
    org_id: Optional[str] = Body(default=None, embed=True),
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

    clauses = ct.render(t, values)
    now = datetime.utcnow()
    contract = ContractDocument(
        file_name=ct.contract_title(t, values),
        file_id=f"template:{t.template_id}",
        category=t.category,
        clauses=clauses,
        content="\n\n".join(f"{c['heading']}\n{c['text']}" for c in clauses),
        org_id=org_id,
        created_by=str(user.id),
        source="drafted",
        template={"template_id": t.template_id, "version": t.version, "values": values},
        # Clauses come split from the template: nothing to extract, and all
        # of the document is in them.
        extraction=StageState(status=StageStatus.DONE, updated_at=now),
        extraction_method="template",
        extraction_coverage=1.0,
    )
    await contract.insert()
    await log_activity(org_id=org_id, actor_id=str(user.id), action_type="contract.created",
                       target_type="contract", target_id=str(contract.id),
                       metadata={"file_name": contract.file_name, "template_id": t.template_id})

    job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
    await job.insert()
    await publish_job(JobType.COMPLIANCE_CHECK.value, str(job.id), str(contract.id))
    return {"contract_id": str(contract.id), "job_id": str(job.id)}
