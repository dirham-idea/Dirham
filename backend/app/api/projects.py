from datetime import datetime

from fastapi import APIRouter, Depends

from app.deps.deps import get_current_user
from app.exceptions import NotFound
from app.models.user import User
from app.services.projects import (
    claim_letter,
    get_project_for_user,
    list_projects,
    project_dashboard,
    unpaid_insight,
)

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("/")
async def list_projects_endpoint(user: User = Depends(get_current_user)):
    return [
        {
            "id": str(p.id),
            "reference": p.reference,
            "name": p.name,
            "client": p.client,
            "contract_amount": p.contract_amount,
        }
        for p in await list_projects(str(user.id))
    ]


@router.get("/{project_id}")
async def get_project_dashboard(project_id: str, user: User = Depends(get_current_user)):
    """L2: the project's contracts and the insights computed from its
    obligations and from the contracts' open findings."""
    project = await get_project_for_user(project_id, str(user.id))
    if not project:
        raise NotFound("Project not found")
    return await project_dashboard(project)


@router.post("/{project_id}/obligations/{obligation_id}/claim-letter")
async def claim_letter_endpoint(project_id: str, obligation_id: str, user: User = Depends(get_current_user)):
    project = await get_project_for_user(project_id, str(user.id))
    if not project:
        raise NotFound("Project not found")
    now = datetime.utcnow()
    unpaid = unpaid_insight(project.obligations, project.late_interest_rate, now)
    item = next((i for i in unpaid["items"] if i["obligation_id"] == obligation_id), None)
    if not item:
        raise NotFound("No unpaid amount with this id on the project")
    return {"obligation_id": obligation_id, "text": claim_letter(project, item, now)}
