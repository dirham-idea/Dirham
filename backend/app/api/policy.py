from fastapi import APIRouter, Depends, HTTPException
from typing import List, Optional
from app.models.job import JobStatus, JobType, ProcessingJob
from app.models.policy import Template, PoStatus
from app.models.user import User
from app.deps.deps import get_current_user
from app.dto.policy import (
    TemplateCreateSchema,
    TemplateUpdateSchema,
    TemplateReadSchema,
    TemplateImportSchema,
    TemplateFacetsSchema,
    TemplateBulkCreateSchema,
    TemplateBulkCreateResponse,
    TemplateCatalogSchema,
    TemplateDiscoverSchema,
)
from app.repositories.policy import TemplateRepository
from app.services.activity import log_activity
from app.services.jetstream import publish_job
from app.services.organizations import get_or_create_personal_org
from app.services.policy_access import visible_policy_owners
from app.services.policy_catalog import build_catalog

router = APIRouter(prefix="/templates", tags=["Templates"])

@router.post("/", response_model=TemplateReadSchema)
async def create_template(
    template_create: TemplateCreateSchema,
    user: User = Depends(get_current_user),
):
    # created_by is derived from the session for the same reason as
    # /import — it's the value the compliance-check ownership check and
    # "my library" filters trust.
    template = Template(**template_create.dict(), created_by=user.email)
    created = await TemplateRepository.create(template)

    org = await get_or_create_personal_org(str(user.id), user.full_name)
    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="policy.created",
        target_type="policy",
        target_id=str(created.id),
        metadata={"name": created.name},
    )
    return TemplateReadSchema(**created.dict())

@router.post("/bulk", response_model=TemplateBulkCreateResponse)
async def bulk_create_templates(
    payload: TemplateBulkCreateSchema,
    user: User = Depends(get_current_user),
):
    # Backs "Add policies": everything lands as a draft owned by the session
    # user, whatever the body says — web-drafted policies must be reviewed
    # before they can feed a compliance check (PRD N-3).
    owned = await TemplateRepository.list_templates(created_by=user.email)
    taken = {(t.name.strip().lower(), t.country) for t in owned}
    created: List[TemplateReadSchema] = []
    skipped: List[str] = []
    for item in payload.policies:
        key = (item.name.strip().lower(), item.country)
        if key in taken:
            skipped.append(item.name)
            continue
        taken.add(key)
        data = item.dict()
        data["status"] = PoStatus.DRAFT
        template = await TemplateRepository.create(Template(**data, created_by=user.email))
        created.append(TemplateReadSchema(**template.dict()))
    return TemplateBulkCreateResponse(created=created, skipped=skipped)

@router.post("/discover", status_code=202)
async def discover_templates(
    payload: TemplateDiscoverSchema,
    user: User = Depends(get_current_user),
):
    # Search + fetch + LLM takes tens of seconds, so it runs as a worker job
    # (PRD §10); the dialog follows it on /jobs/{id}/stream.
    job = ProcessingJob(
        job_type=JobType.DISCOVER_POLICIES,
        created_by=user.email,
        params={"country": payload.country, "policy_type": payload.policy_type},
    )
    await job.insert()
    await publish_job(JobType.DISCOVER_POLICIES.value, str(job.id))
    return {"job_id": str(job.id)}

@router.get("/discover/recent")
async def recent_discoveries(user: User = Depends(get_current_user)):
    """Policies earlier searches found (the user's and their teammates'),
    newest first. A search's candidates live on its job until someone adds
    them, so without this they were lost once the dialog closed."""
    owners = await visible_policy_owners(user)
    jobs = await ProcessingJob.find({
        "job_type": JobType.DISCOVER_POLICIES, "status": JobStatus.COMPLETED, "created_by": {"$in": owners},
    }).sort("-created_at").limit(50).to_list()
    seen, candidates = set(), []
    for job in jobs:
        for candidate in (job.result or {}).get("candidates") or []:
            key = (candidate.get("source_url"), (candidate.get("name") or "").strip().lower())
            if key in seen:
                continue
            seen.add(key)
            candidates.append({**candidate, "searched_at": job.created_at})
    return {"candidates": candidates}

@router.get("/facets", response_model=TemplateFacetsSchema)
async def get_template_facets():
    return await TemplateRepository.get_facets()

@router.get("/catalog", response_model=TemplateCatalogSchema)
async def get_template_catalog():
    return build_catalog(await TemplateRepository.get_facets())

@router.get("/{template_id}", response_model=TemplateReadSchema)
async def get_template(template_id: str):
    template = await TemplateRepository.get_by_id(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return TemplateReadSchema(**template.dict())

@router.get("/", response_model=List[TemplateReadSchema])
async def list_templates(
    country: Optional[str] = None,
    policy_type: Optional[str] = None,
    q: Optional[str] = None,
    status: Optional[PoStatus] = None,
    created_by: Optional[str] = None,
    library: bool = False,
    user: User = Depends(get_current_user),
):
    """
    created_by is an optional filter, not an auth boundary — with it unset
    this stays the global/public discovery browse. library=true is the
    caller's shared library: their own, their teammates' and the starter
    policies (the policies page, the check's policy picker).
    """
    owners = await visible_policy_owners(user) if library else None
    templates = await TemplateRepository.list_templates(country, policy_type, q, status, created_by, owners)
    return [TemplateReadSchema(**t.dict()) for t in templates]

@router.post("/import", response_model=TemplateReadSchema)
async def import_template(
    payload: TemplateImportSchema,
    user: User = Depends(get_current_user),
):
    # created_by is derived from the authenticated session, not the request
    # body — otherwise any caller could attribute an imported policy to an
    # arbitrary identity.
    imported = await TemplateRepository.import_template(
        source_policy_id=payload.source_policy_id,
        custom_name=payload.custom_name,
        created_by=user.email,
    )
    if not imported:
        raise HTTPException(status_code=404, detail="Source policy not found")
    return TemplateReadSchema(**imported.dict())

@router.patch("/{template_id}", response_model=TemplateReadSchema)
async def update_template(
    template_id: str,
    update_data: TemplateUpdateSchema,
    user: User = Depends(get_current_user),
):
    existing = await TemplateRepository.get_by_id(template_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Template not found")
    if existing.created_by != user.email:
        raise HTTPException(status_code=403, detail="You don't own this policy")

    updated = await TemplateRepository.update(template_id, update_data)

    org = await get_or_create_personal_org(str(user.id), user.full_name)
    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="policy.updated",
        target_type="policy",
        target_id=str(updated.id),
        metadata={"fields": list(update_data.dict(exclude_unset=True).keys())},
    )
    return TemplateReadSchema(**updated.dict())

@router.delete("/{template_id}")
async def delete_template(
    template_id: str,
    user: User = Depends(get_current_user),
):
    existing = await TemplateRepository.get_by_id(template_id)
    if not existing:
        raise HTTPException(status_code=404, detail="Template not found")
    if existing.created_by != user.email:
        raise HTTPException(status_code=403, detail="You don't own this policy")

    await TemplateRepository.soft_delete(template_id)

    org = await get_or_create_personal_org(str(user.id), user.full_name)
    await log_activity(
        org_id=str(org.id),
        actor_id=str(user.id),
        action_type="policy.deleted",
        target_type="policy",
        target_id=template_id,
        metadata={"name": existing.name},
    )
    return {"detail": "Template deleted successfully"}
