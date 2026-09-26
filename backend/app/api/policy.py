from fastapi import APIRouter, Depends, HTTPException
from typing import List, Optional
from app.models.policy import Template, PoStatus
from app.models.user import User
from app.deps.deps import get_current_user
from app.dto.policy import (
    TemplateCreateSchema,
    TemplateUpdateSchema,
    TemplateReadSchema,
    TemplateImportSchema,
    TemplateFacetsSchema,
)
from app.repositories.policy import TemplateRepository

router = APIRouter(prefix="/templates", tags=["Templates"])

@router.post("/", response_model=TemplateReadSchema)
async def create_template(template_create: TemplateCreateSchema):
    template = Template(**template_create.dict())
    created = await TemplateRepository.create(template)
    return TemplateReadSchema(**created.dict())

@router.get("/facets", response_model=TemplateFacetsSchema)
async def get_template_facets():
    return await TemplateRepository.get_facets()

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
):
    templates = await TemplateRepository.list_templates(country, policy_type, q, status)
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
async def update_template(template_id: str, update_data: TemplateUpdateSchema):
    updated = await TemplateRepository.update(template_id, update_data)
    if not updated:
        raise HTTPException(status_code=404, detail="Template not found")
    return TemplateReadSchema(**updated.dict())

@router.delete("/{template_id}")
async def delete_template(template_id: str):
    deleted = await TemplateRepository.soft_delete(template_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"detail": "Template deleted successfully"}
