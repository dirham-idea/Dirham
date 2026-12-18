"""Draft a contract from a law template (FR-DRAFT-01..03, #30).

Pick a template, fill its form, get a contract whose clauses come from the
template's skeletons (no free generation) and carry the articles they rest
on. The new contract is a normal contract, already split into clauses and
already checked: the template's own rules (mandatory elements, legal limits)
run in code at creation, so the findings are there when the contract opens.
The AI review can be queued on top (`ai_review`), and replaces that result
when it finishes.
"""
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Body, Depends

from app import exceptions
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
        created_by=str(user.id),
        source="drafted",
        template={"template_id": t.template_id, "version": t.version, "values": values},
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
                       metadata={"file_name": contract.file_name, "template_id": t.template_id})

    job_id = None
    if ai_review:
        job = ProcessingJob(contract_id=str(contract.id), job_type=JobType.COMPLIANCE_CHECK)
        await job.insert()
        await publish_job(JobType.COMPLIANCE_CHECK.value, str(job.id), str(contract.id))
        job_id = str(job.id)
    return {"contract_id": str(contract.id), "job_id": job_id,
            "compliance_score": check["compliance_score"], "findings": len(check["risks"])}
